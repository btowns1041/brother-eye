// The triage screen. It shows what the API returns and sends decisions back.
// Hiding the buttons from viewers is only for convenience: the server checks
// every request, because anyone can change this file in their browser.

const state = {
  user: null,
  alertType: null, // the Alert definition from the ontology
  status: "pending",
};

function cell(className, label, ...children) {
  const td = make("td", className, ...children);
  if (label) td.dataset.label = label;
  return td;
}

function fillTable(table, labels, rows, emptyText) {
  const head = make("thead", "", make("tr", "", ...labels.map((label) => make("th", "", label))));
  if (rows.length === 0) {
    const td = make("td", "empty", emptyText);
    td.colSpan = labels.length;
    rows = [make("tr", "", td)];
  }
  table.replaceChildren(head, make("tbody", "", ...rows));
}

function alertRow(alert, canDecide) {
  const properties = state.alertType.properties;
  const show = (name) => formatValue(alert[name], properties[name]);
  const quiet = (name) => cell("quiet number", properties[name].label, show(name));

  const href = `incident.html?alert=${encodeURIComponent(alert.id)}`;
  const link = make("a", "alert-link", show("alert_type"));
  link.href = href;
  const open = make("a", "button", "Open");
  open.href = href;
  open.setAttribute("aria-label", `Open alert ${alert.id} in 3D`);

  const actions = make("div", "actions", open);
  const row = make(
    "tr", "",
    cell("score number", "", show("score")),
    cell("what", "", link, make("span", "alert-number number", `#${alert.id}`), make("p", "reason", show("reason"))),
    quiet("flight_id"), quiet("raised_by"), quiet("window_start"),
    cell("actions-cell", "", actions),
  );
  if (canDecide && alert.status === "pending") {
    actions.append(
      decisionButton("Approve", "approve", alert, "approved", row),
      decisionButton("Reject", "reject", alert, "rejected", row),
    );
  }
  return row;
}

function decisionButton(label, className, alert, decision, row) {
  const button = make("button", className, label);
  button.type = "button";
  button.setAttribute("aria-label", `${label} alert ${alert.id}`);
  button.addEventListener("click", async () => {
    if (!(await decide(alert, decision, button))) return;
    row.classList.add("leaving");
    setTimeout(refresh, 200);
  });
  return button;
}

async function loadQueue() {
  const status = state.status;
  const alerts = await api(
    `/api/objects/Alert?status=${encodeURIComponent(status)}&sort=score&descending=true`,
  );
  if (status !== state.status) return; // another filter was picked meanwhile
  const label = (name) => state.alertType.properties[name].label;
  fillTable(
    $("#queue"),
    [label("score"), "Alert", label("flight_id"), label("raised_by"), label("window_start"), ""],
    alerts.map((alert) => alertRow(alert, state.user.role === "operator")),
    status === "pending" ? "Nothing is waiting for a decision." : `No ${status} alerts yet.`,
  );
}

function describe(details) {
  if ("reason" in details) return details.reason || "";
  return Object.entries(details)
    .map(([key, value]) => {
      const text = Array.isArray(value) ? value.map(words).join(", ") || "nothing" : String(value);
      return `${words(key)}: ${text}`;
    })
    .join(" · ");
}

async function loadAudit() {
  const entries = await api("/api/audit");
  fillTable(
    $("#audit"),
    ["When", "Who", "What", "Alert", "Details"],
    entries.map((entry) =>
      make(
        "tr", "",
        cell("quiet number", "", formatTime(entry.created_at)),
        cell("quiet", "", entry.user || "System"),
        cell("quiet", "", words(entry.action.replace(".", " "))),
        cell("number", "", entry.alert_id === null ? "" : `#${entry.alert_id}`),
        cell("note", "", describe(entry.details || {})),
      ),
    ),
    "Nothing recorded yet.",
  );
}

function refresh() {
  return Promise.all([loadQueue(), loadAudit()]).then(
    () => showMessage(""),
    (error) => showMessage(error.message),
  );
}

function showStatusFilter() {
  const group = $("#status-filter");
  const thumb = make("span", "thumb");
  const buttons = state.alertType.properties.status.values.map((value) => {
    const button = make("button", "", value);
    button.type = "button";
    button.addEventListener("click", () => {
      state.status = value;
      mark();
      loadQueue().catch((error) => showMessage(error.message));
    });
    return button;
  });
  function mark() {
    for (const button of buttons) {
      const chosen = button.textContent === state.status;
      button.setAttribute("aria-pressed", String(chosen));
      if (chosen) {
        thumb.style.width = `${button.offsetWidth}px`;
        thumb.style.transform = `translateX(${button.offsetLeft}px)`;
      }
    }
  }
  group.replaceChildren(thumb, ...buttons);
  mark();
  // Also when the page is first shown, or the text size changes.
  new ResizeObserver(mark).observe(group);
}

function showPage() {
  const audit = window.location.hash === "#audit";
  $("#queue-page").hidden = audit;
  $("#audit-page").hidden = !audit;
  document.querySelectorAll(".bar nav a").forEach((link, index) => {
    if (index === (audit ? 1 : 0)) link.setAttribute("aria-current", "page");
    else link.removeAttribute("aria-current");
  });
}

async function signedIn(user) {
  state.user = user;
  showUser(user);
  $("#login").hidden = true;
  $(".bar nav").hidden = false;
  $("#view-only").hidden = user.role === "operator";
  state.alertType = (await api("/api/ontology")).object_types.Alert;
  showPage();
  showStatusFilter();
  await refresh();
}

function signedOut() {
  state.user = null;
  $("#who").hidden = true;
  $(".bar nav").hidden = true;
  $("#queue-page").hidden = true;
  $("#audit-page").hidden = true;
  $("#login").hidden = false;
}
onSessionEnd = signedOut;

$("#login").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  const problem = $("#login-error");
  try {
    const result = await api("/api/login", {
      method: "POST",
      body: JSON.stringify({ username: form.get("username"), password: form.get("password") }),
    });
    sessionStorage.setItem("token", result.token);
    event.target.reset();
    problem.hidden = true;
    showMessage("");
    await signedIn(result.user);
  } catch (error) {
    problem.textContent = error.message;
    problem.hidden = false;
  }
});

$("#refresh").addEventListener("click", refresh);
window.addEventListener("hashchange", () => state.user && showPage());

// On page load, reuse a token from earlier in this browser tab if it still works.
(async () => {
  if (!sessionStorage.getItem("token")) return signedOut();
  try {
    await signedIn(await api("/api/me"));
  } catch (error) {
    signedOut();
  }
})();
