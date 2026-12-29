// The link graph: drones, flights, alerts and people as nodes, and the
// ontology's links between them. Clicking a node asks the server for whatever
// is linked to it and adds that to the picture.
//
// Cytoscape draws labels on a canvas, and everything else here uses
// textContent, so text from the database is never run as code.

const TYPE_COLORS = {
  // Mid-tones, so they show up on a light and a dark page.
  Drone: "#3b7fd4",
  Flight: "#5f93a3",
  Alert: "#d5493a",
  Operator: "#8b6cc9",
  Command: "#bd8420",
  Proposal: "#36946a",
};

const expanded = new Set();
let objectTypes = {};
let cy = null;

// Add only what is not there yet. Returns the new nodes.
function addToGraph({ nodes, edges }, position) {
  const fresh = nodes.filter((node) => cy.getElementById(node.id).empty());
  const added = cy.add(
    fresh.map((data) => ({ group: "nodes", data, position: position && { ...position } })),
  );
  cy.add(
    edges
      .filter((edge) => cy.getElementById(edge.id).empty())
      .map((edge) => ({ group: "edges", data: edge })),
  );
  $("#count").textContent = `${cy.nodes().length} objects, ${cy.edges().length} links`;
  return added;
}

function arrangeAll() {
  cy.layout({
    name: "cose",
    animate: false,
    randomize: true,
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

// Let new nodes grow out of the one that was clicked, each into the emptiest
// spot around it. Nothing else moves, so you do not lose your place.
function growFrom(centre, added) {
  const taken = cy.nodes().difference(added).map((node) => node.position());
  for (const node of added) {
    let best = null;
    for (const radius of [110, 160, 220]) {
      for (let step = 0; step < 16; step += 1) {
        const angle = (Math.PI * step) / 8;
        const spot = {
          x: centre.x + radius * Math.cos(angle),
          y: centre.y + radius * Math.sin(angle),
        };
        const room = Math.min(...taken.map((other) => Math.hypot(other.x - spot.x, other.y - spot.y)));
        if (!best || room > best.room + 25) best = { spot, room };
      }
    }
    taken.push(best.spot);
    if (reducedMotion.matches) node.position(best.spot);
    else node.animate({ position: best.spot }, { duration: 350, easing: "ease-out" });
  }
  return taken.slice(-added.length);
}

// Move the view so these positions fill it, without getting closer than is useful.
function moveTo(positions) {
  const xs = positions.map((position) => position.x);
  const ys = positions.map((position) => position.y);
  const [left, right] = [Math.min(...xs) - 90, Math.max(...xs) + 90];
  const [top, bottom] = [Math.min(...ys) - 60, Math.max(...ys) + 60];
  const zoom = Math.min(1.1, cy.width() / (right - left), cy.height() / (bottom - top));
  const pan = {
    x: cy.width() / 2 - (zoom * (left + right)) / 2,
    y: cy.height() / 2 - (zoom * (top + bottom)) / 2,
  };
  if (reducedMotion.matches) cy.viewport({ zoom, pan });
  else cy.stop().animate({ zoom, pan }, { duration: 350, easing: "ease-out" });
}

function showDetails(node) {
  $("#selected-title").textContent = node.title;
  $("#selected-hint").textContent = objectTypes[node.type].label;
  fillList(
    $("#selected"),
    Object.entries(objectTypes[node.type].properties).map(([name, property]) => [
      property.label, formatValue(node.properties[name], property),
    ]),
  );
  const link = $("#open-incident");
  link.hidden = node.type !== "Alert";
  link.href = `incident.html?alert=${encodeURIComponent(node.key)}`;
}

async function expand(element) {
  const node = element.data();
  showDetails(node);
  const centre = { ...element.position() };
  const neighbours = () => element.closedNeighborhood().nodes();
  if (expanded.has(node.id)) {
    moveTo(neighbours().map((other) => other.position()));
    return;
  }
  const result = await api(`/api/graph/${node.type}/${node.key}`);
  expanded.add(node.id);
  const added = addToGraph(result, centre);
  const spots = added.length ? growFrom(centre, added) : [];
  // Links may have appeared to nodes that were already there, so look again.
  const old = neighbours().difference(added).map((other) => other.position());
  moveTo([centre, ...old, ...spots]);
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
  arrangeAll();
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

// Cytoscape draws on a canvas, which cannot use CSS variables, so look up what
// a variable comes to in the current light or dark theme.
function themeColor(name) {
  const probe = make("span");
  probe.style.color = `var(${name})`;
  document.body.append(probe);
  const value = getComputedStyle(probe).color;
  probe.remove();
  return value;
}

function graphStyle() {
  const text = themeColor("--text");
  const line = themeColor("--muted");
  const page = themeColor("--bg");
  return [
    {
      selector: "node",
      style: {
        label: "data(title)",
        color: text,
        "font-family": "system-ui, sans-serif",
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
    { selector: "node:selected", style: { "border-width": 4, "border-color": text } },
    {
      selector: "edge",
      style: {
        label: "data(label)",
        "font-size": 12,
        color: line,
        "text-background-color": page,
        "text-background-opacity": 0.85,
        "text-rotation": "autorotate",
        width: 1.5,
        "line-color": line,
        opacity: 0.75,
        "target-arrow-color": line,
        "target-arrow-shape": "triangle",
        "curve-style": "bezier",
      },
    },
    { selector: 'edge[label = "affected nearby"]', style: { "line-color": TYPE_COLORS.Alert, "line-style": "dashed" } },
  ];
}

async function main() {
  if (!sessionStorage.getItem("token")) {
    showMessage("Sign in from the queue first, then open the graph from there.");
    return;
  }
  if (typeof cytoscape === "undefined") {
    showMessage("The graph library could not load. Check your internet connection, then reload.");
    return;
  }
  const [ontology, user] = await Promise.all([api("/api/ontology"), api("/api/me")]);
  objectTypes = ontology.object_types;
  showUser(user);
  showLegend();
  cy = cytoscape({
    container: $("#graph"),
    minZoom: 0.1,
    maxZoom: 2.5,
    style: graphStyle(),
  });
  window.matchMedia("(prefers-color-scheme: dark)").addEventListener("change", () => {
    cy.style(graphStyle());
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
