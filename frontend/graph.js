// The link graph: drones, flights, alerts and people as nodes, and the
// ontology's links between them. Clicking a node asks the server for whatever
// is linked to it and adds that to the picture.
//
// Cytoscape draws labels on a canvas, and everything else here uses
// textContent, so text from the database is never run as code.

const TYPE_COLORS = {
  Drone: "#1f5fbf",
  Flight: "#5d8f9e",
  Alert: "#c0392b",
  Operator: "#6b4fa0",
  Command: "#b9770e",
  Proposal: "#2e7d5b",
};

const $ = (selector) => document.querySelector(selector);
const token = sessionStorage.getItem("token");
const expanded = new Set();
let objectTypes = {};
let cy = null;

function showMessage(text) {
  $("#message").textContent = text;
  $("#message").hidden = !text;
}

async function api(path) {
  const response = await fetch(path, { headers: { Authorization: `Bearer ${token}` } });
  if (response.status === 401) throw new Error("Your session has ended. Sign in on the triage screen.");
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "The request failed.");
  }
  return response.json();
}

// Add only what is not there yet. Returns the new nodes. New ones start next to
// the node they came from, so the picture grows from where you clicked.
function addToGraph({ nodes, edges }, near) {
  const fresh = nodes.filter((node) => cy.getElementById(node.id).empty());
  cy.add(
    fresh.map((node, index) => {
      const element = { group: "nodes", data: node };
      if (near) {
        const angle = (2 * Math.PI * index) / fresh.length;
        element.position = { x: near.x + 90 * Math.cos(angle), y: near.y + 90 * Math.sin(angle) };
      }
      return element;
    }),
  );
  cy.add(
    edges
      .filter((edge) => cy.getElementById(edge.id).empty())
      .map((edge) => ({ group: "edges", data: edge })),
  );
  $("#count").textContent = `${cy.nodes().length} objects, ${cy.edges().length} links`;
  return fresh;
}

function arrange(first) {
  cy.layout({
    name: "cose",
    animate: !first,
    randomize: first,
    fit: true,
    padding: 20,
    // Leave room for the labels, so nodes do not sit on top of each other.
    nodeDimensionsIncludeLabels: true,
    nodeOverlap: 20,
    idealEdgeLength: () => 45,
    edgeElasticity: () => 100,
    nodeRepulsion: () => 30000,
    gravity: 1,
    numIter: 3000,
    componentSpacing: 20,
  }).run();
}

function formatValue(value, property) {
  if (value === null || value === undefined) return "";
  if (property.type === "timestamp") return new Date(value).toLocaleString();
  if (property.type === "float") return Number(value).toFixed(2);
  if (property.type === "enum") return String(value).replaceAll("_", " ");
  return String(value);
}

function showDetails(node) {
  $("#selected-title").textContent = node.title;
  $("#selected-hint").textContent = objectTypes[node.type].label;
  const list = $("#selected");
  list.replaceChildren();
  for (const [name, property] of Object.entries(objectTypes[node.type].properties)) {
    const dt = document.createElement("dt");
    dt.textContent = property.label;
    const dd = document.createElement("dd");
    dd.textContent = formatValue(node.properties[name], property);
    list.append(dt, dd);
  }
  const link = $("#open-incident");
  link.hidden = node.type !== "Alert";
  link.href = `incident.html?alert=${encodeURIComponent(node.key)}`;
}

async function expand(element) {
  const node = element.data();
  showDetails(node);
  if (expanded.has(node.id)) return;
  expanded.add(node.id);
  const result = await api(`/api/graph/${node.type}/${node.key}`);
  if (addToGraph(result, element.position()).length) arrange(false);
}

async function load() {
  const form = new FormData($("#filter"));
  const query = new URLSearchParams();
  for (const name of ["since", "until"]) {
    // The box holds local time. The server expects a full timestamp.
    if (form.get(name)) query.set(name, new Date(form.get(name)).toISOString());
  }
  const result = await api(`/api/graph?${query}`);
  expanded.clear();
  cy.elements().remove();
  addToGraph(result);
  arrange(true);
  showMessage(result.nodes.length ? "" : "No alerts in that stretch of time.");
}

function showLegend() {
  $("#legend").replaceChildren(
    ...Object.entries(TYPE_COLORS).map(([type, css]) => {
      const item = document.createElement("li");
      const dot = document.createElement("span");
      dot.className = "dot";
      dot.style.background = css;
      item.append(dot, objectTypes[type].label);
      return item;
    }),
  );
}

async function main() {
  if (!token) {
    showMessage("Sign in on the triage screen first, then open the graph from there.");
    return;
  }
  objectTypes = (await api("/api/ontology")).object_types;
  showLegend();
  cy = cytoscape({
    container: $("#graph"),
    minZoom: 0.1,
    maxZoom: 2.5,
    style: [
      {
        selector: "node",
        style: {
          label: "data(title)",
          "background-color": (element) => TYPE_COLORS[element.data("type")] || "#888888",
          "font-size": 16,
          "text-valign": "bottom",
          "text-margin-y": 4,
          "text-wrap": "ellipsis",
          "text-max-width": 120,
          width: 28,
          height: 28,
        },
      },
      { selector: 'node[type = "Alert"]', style: { shape: "triangle", width: 30, height: 30 } },
      { selector: "node:selected", style: { "border-width": 4, "border-color": "#1c2430" } },
      {
        selector: "edge",
        style: {
          label: "data(label)",
          "font-size": 12,
          color: "#5d6878",
          "text-background-color": "#ffffff",
          "text-background-opacity": 0.85,
          "text-rotation": "autorotate",
          width: 1.5,
          "line-color": "#c3cad4",
          "target-arrow-color": "#c3cad4",
          "target-arrow-shape": "triangle",
          "curve-style": "bezier",
        },
      },
      { selector: 'edge[label = "affected nearby"]', style: { "line-color": "#c0392b", "line-style": "dashed" } },
    ],
  });
  cy.on("tap", "node", (event) => expand(event.target).catch((e) => showMessage(e.message)));
  $("#filter").addEventListener("submit", (event) => {
    event.preventDefault();
    load().catch((error) => showMessage(error.message));
  });
  $("#clear").addEventListener("click", () => {
    $("#filter").reset();
    load().catch((error) => showMessage(error.message));
  });
  $("#fit").addEventListener("click", () => cy.fit(undefined, 40));
  await load();
}

main().catch((error) => showMessage(error.message));
