// Shared by all three pages: talking to the API, the bar at the top, messages,
// and the sheet that asks for a decision.
//
// Text from the server is only ever set with textContent or append(string),
// never innerHTML, so it is shown as text and never run as code.

const $ = (selector) => document.querySelector(selector);
const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
// The triage page replaces this to show its sign-in form.
let onSessionEnd = () => {};

function make(tag, className, ...children) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.append(...children);
  return element;
}

async function api(path, options = {}) {
  const token = sessionStorage.getItem("token");
  const headers = { "Content-Type": "application/json" };
  if (token) headers.Authorization = `Bearer ${token}`;
  const response = await fetch(path, { ...options, headers });

  if (response.status === 401 && path !== "/api/login") {
    sessionStorage.removeItem("token");
    onSessionEnd();
    throw new Error("Your session has ended. Sign in again from the queue.");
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

let toastTimer;
function toast(text) {
  $("#toast").textContent = text;
  $("#toast").classList.add("shown");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => $("#toast").classList.remove("shown"), 4000);
}

function words(value) {
  const text = String(value).replaceAll("_", " ").replace(/\bgps\b/, "GPS");
  return text.charAt(0).toUpperCase() + text.slice(1);
}

function formatTime(iso) {
  return new Date(iso).toLocaleString(undefined, {
    month: "short", day: "numeric", hour: "numeric", minute: "2-digit", second: "2-digit",
  });
}

function formatValue(value, property) {
  if (value === null || value === undefined) return "";
  if (property.type === "timestamp") return formatTime(value);
  if (property.type === "float") return Number(value).toFixed(2);
  if (property.type === "enum") return words(value);
  return String(value);
}

function fillList(list, rows) {
  list.replaceChildren(
    ...rows.flatMap(([label, value]) => [make("dt", "", label), make("dd", "", value)]),
  );
}

function showUser(user) {
  $("#user-name").textContent = user.display_name;
  $("#user-role").textContent = `(${user.role})`;
  $("#who").hidden = false;
}

$("#logout").addEventListener("click", async () => {
  await api("/api/logout", { method: "POST" }).catch(() => {});
  sessionStorage.removeItem("token");
  window.location.href = "/";
});

// Ask for a reason, then save the decision. A decision is final, so this step
// is also the confirmation. Resolves to true once it is saved.
function decide(alert, decision, trigger) {
  const approving = decision === "approved";
  const reason = make("textarea");
  reason.maxLength = 1000;
  const problem = make("p", "problem");
  problem.setAttribute("role", "alert");
  const cancel = make("button", "", "Cancel");
  cancel.type = "button";
  const confirm = make("button", approving ? "approve solid" : "reject solid",
    approving ? "Approve alert" : "Reject alert");
  const title = make("h2", "", `${approving ? "Approve" : "Reject"} alert ${alert.id}?`);
  title.id = "sheet-title";
  const form = make(
    "form", "", title,
    make("p", "", approving
      ? "You are saying this attack looks real. Nothing is sent to the drone."
      : "You are saying this was a false alarm."),
    make("p", "hint", "This goes in the audit log and cannot be changed later."),
    make("label", "", "Reason (optional)", reason),
    problem,
    make("div", "actions", cancel, confirm),
  );
  const sheet = make("dialog", "sheet", form);
  sheet.setAttribute("aria-labelledby", title.id);
  document.body.append(sheet);
  sheet.showModal();

  // Grow from the button that was pressed. Layout size, so the opening
  // animation does not skew the measurement.
  const from = trigger.getBoundingClientRect();
  const x = from.left + from.width / 2 - (window.innerWidth - sheet.offsetWidth) / 2;
  const y = from.top + from.height / 2 - (window.innerHeight - sheet.offsetHeight) / 2;
  sheet.style.transformOrigin = `${x}px ${y}px`;

  return new Promise((resolve) => {
    let saved = false;
    cancel.addEventListener("click", () => sheet.close());
    form.addEventListener("submit", async (event) => {
      event.preventDefault();
      confirm.disabled = true;
      try {
        await api(`/api/alerts/${alert.id}/decision`, {
          method: "POST",
          body: JSON.stringify({ decision, reason: reason.value.trim() || null }),
        });
        saved = true;
        sheet.close();
        toast(`Alert ${alert.id} ${decision}.`);
      } catch (error) {
        problem.textContent = error.message;
        confirm.disabled = false;
      }
    });
    sheet.addEventListener("close", () => {
      setTimeout(() => sheet.remove(), 500); // after it has animated away
      resolve(saved);
    });
  });
}
