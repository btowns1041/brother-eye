// The triage screen. It shows what the API returns and sends decisions back.
// Hiding the buttons from viewers is only for convenience: the server checks
// every request, because anyone can change this file in their browser.

const QUEUE_COLUMNS = [
  "score", "alert_type", "flight_id", "reason", "raised_by", "window_start", "status",
];

const state = {
  token: sessionStorage.getItem("token"),
  user: null,
  alertType: null, // the Alert definition from the ontology
};

const $ = (selector) => document.querySelector(selector);

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json" };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  const response = await fetch(path, { ...options, headers });

  if (response.status === 401 && path !== "/api/login") {
    signedOut();
    throw new Error("Your session has ended. Sign in again.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "The request failed.");
  }
  return response.status === 204 ? null : response.json();
}

function showMessage(text) {
  $("#message").textContent = text;
  $("#message").hidden = !text;
}

// Build table cells with textContent, never innerHTML, so text from the
// database is always shown as text and never run as code.
function cell(text, className) {
  const td = document.createElement("td");
  td.textContent = text;
  if (className) td.className = className;
  return td;
}

function header(labels) {
  const row = document.createElement("tr");
  for (const label of labels) {
    const th = document.createElement("th");
    th.textContent = label;
    row.append(th);
  }
  return row;
}

function emptyRow(columns, text) {
  const row = document.createElement("tr");
  const td = cell(text, "empty");
  td.colSpan = columns;
  row.append(td);
  return row;
}

function formatValue(value, property) {
  if (value === null || value === undefined) return "";
  if (property.type === "timestamp") return new Date(value).toLocaleString();
  if (property.type === "float") return Number(value).toFixed(2);
  if (property.type === "enum") return String(value).replaceAll("_", " ");
  return String(value);
}

async function loadQueue() {
  const status = $("#status-filter").value;
  const alerts = await api(
    `/api/objects/Alert?status=${encodeURIComponent(status)}&sort=score&descending=true`,
  );
  const properties = state.alertType.properties;
  const canDecide = state.user.role === "operator";
  const table = $("#queue");

  const labels = ["#", ...QUEUE_COLUMNS.map((name) => properties[name].label), "Incident"];
  if (canDecide) labels.push("Decision");
  table.replaceChildren(header(labels));

  if (alerts.length === 0) {
    table.append(emptyRow(labels.length, `No ${status} alerts.`));
  }
  alerts.forEach((alert, index) => {
    const row = document.createElement("tr");
    row.append(cell(String(index + 1), "number"));
    for (const name of QUEUE_COLUMNS) {
      const property = properties[name];
      const numeric = ["float", "integer"].includes(property.type);
      row.append(cell(formatValue(alert[name], property), numeric ? "number" : ""));
    }
    const link = document.createElement("a");
    link.href = `incident.html?alert=${encodeURIComponent(alert.id)}`;
    link.textContent = "View in 3D";
    const incidentCell = cell("");
    incidentCell.append(link);
    row.append(incidentCell);
    if (canDecide) {
      const td = cell("", "actions");
      if (alert.status === "pending") {
        td.append(
          decisionButton("Approve", "approve", alert.id, "approved"),
          decisionButton("Reject", "reject", alert.id, "rejected"),
        );
      }
      row.append(td);
    }
    table.append(row);
  });
}

function decisionButton(label, className, alertId, decision) {
  const button = document.createElement("button");
  button.type = "button";
  button.textContent = label;
  button.className = className;
  button.addEventListener("click", () => decide(alertId, decision, label));
  return button;
}

async function decide(alertId, decision, label) {
  // The prompt doubles as a confirmation: Cancel sends nothing.
  const reason = window.prompt(`${label} alert ${alertId}? Add a reason (optional):`, "");
  if (reason === null) return;
  try {
    await api(`/api/alerts/${alertId}/decision`, {
      method: "POST",
      body: JSON.stringify({ decision, reason: reason.trim() || null }),
    });
    showMessage("");
    await Promise.all([loadQueue(), loadAudit()]);
  } catch (error) {
    showMessage(error.message);
  }
}

async function loadAudit() {
  const entries = await api("/api/audit");
  const table = $("#audit");
  table.replaceChildren(header(["When", "Who", "Action", "Alert", "Reason or details"]));
  if (entries.length === 0) table.append(emptyRow(5, "Nothing recorded yet."));
  for (const entry of entries) {
    const row = document.createElement("tr");
    const details = entry.details || {};
    const note = "reason" in details ? details.reason || "" : JSON.stringify(details);
    row.append(
      cell(new Date(entry.created_at).toLocaleString()),
      cell(entry.user || "System"),
      cell(entry.action),
      cell(entry.alert_id === null ? "" : String(entry.alert_id), "number"),
      cell(note),
    );
    table.append(row);
  }
}

function showTab(name) {
  for (const tab of document.querySelectorAll(".tab")) {
    tab.setAttribute("aria-pressed", String(tab.dataset.tab === name));
  }
  $("#queue-tab").hidden = name !== "queue";
  $("#audit-tab").hidden = name !== "audit";
}

async function signedIn(user) {
  state.user = user;
  $("#user-name").textContent = user.display_name;
  $("#user-role").textContent = user.role;
  $("#who").hidden = false;
  $("#login").hidden = true;
  $("#app").hidden = false;
  $("#view-only").hidden = user.role === "operator";

  const ontology = await api("/api/ontology");
  state.alertType = ontology.object_types.Alert;
  const select = $("#status-filter");
  select.replaceChildren(
    ...state.alertType.properties.status.values.map((value) => new Option(value, value)),
  );
  select.value = "pending";
  await Promise.all([loadQueue(), loadAudit()]);
}

function signedOut() {
  state.token = null;
  state.user = null;
  sessionStorage.removeItem("token");
  $("#who").hidden = true;
  $("#app").hidden = true;
  $("#login").hidden = false;
}

$("#login").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = new FormData(event.target);
  try {
    const result = await api("/api/login", {
      method: "POST",
      body: JSON.stringify({ username: form.get("username"), password: form.get("password") }),
    });
    state.token = result.token;
    sessionStorage.setItem("token", result.token);
    event.target.reset();
    showMessage("");
    await signedIn(result.user);
  } catch (error) {
    showMessage(error.message);
  }
});

$("#logout").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST" }).catch(() => {});
  signedOut();
});

$("#status-filter").addEventListener("change", () => loadQueue().catch((e) => showMessage(e.message)));
$("#refresh").addEventListener("click", () => {
  Promise.all([loadQueue(), loadAudit()]).catch((e) => showMessage(e.message));
});
for (const tab of document.querySelectorAll(".tab")) {
  tab.addEventListener("click", () => showTab(tab.dataset.tab));
}

// On page load, reuse a token from earlier in this browser tab if it still works.
(async () => {
  if (!state.token) return signedOut();
  try {
    await signedIn(await api("/api/me"));
  } catch (error) {
    signedOut();
  }
})();
