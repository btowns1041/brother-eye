// The incident page: one alert in 3D, replayed over time.
//
// The map uses Esri satellite imagery (or OpenStreetMap) and flat terrain, so
// it needs no Cesium ion account or any other key. Both show their credit line
// on the map, which their terms require. All text from the server is set with
// textContent, never innerHTML, so it is shown as text and never run as code.

const COLORS = {
  track: "#4fc3f7",
  window: "#ff5252",
  nearby: "#ffd54f",
  nearbyHit: "#ff9800",
};
const HEIGHT_SCALE = 5; // drones fly 50-120 m up, which is hard to see over km

// Esri's public World Imagery service. Asked for without a token, so nothing
// ties the page to an account.
const ESRI_IMAGERY =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer";

const BASEMAPS = {
  satellite: () =>
    Cesium.ImageryLayer.fromProviderAsync(
      Cesium.ArcGisMapServerImageryProvider.fromUrl(ESRI_IMAGERY, { enablePickFeatures: false }),
    ),
  streets: () =>
    new Cesium.ImageryLayer(
      new Cesium.OpenStreetMapImageryProvider({ url: "https://tile.openstreetmap.org/" }),
    ),
};

const $ = (selector) => document.querySelector(selector);
const token = sessionStorage.getItem("token");
const alertId = new URLSearchParams(window.location.search).get("alert");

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

const julian = (iso) => Cesium.JulianDate.fromIso8601(iso);
const color = (css) => Cesium.Color.fromCssColorString(css);
const timeOf = (iso) => new Date(iso).toLocaleTimeString();

function toCartesian(point, scale) {
  return Cesium.Cartesian3.fromDegrees(point.longitude, point.latitude, point.altitude_m * scale);
}

// Split the track where it enters or leaves the alert window, so each part can
// have its own colour. Neighbouring parts share a point, so the line has no gap.
function splitByWindow(track) {
  const parts = [];
  for (const point of track) {
    const last = parts.at(-1);
    if (last && last.inWindow === point.in_window) {
      last.points.push(point);
    } else {
      if (last) last.points.push(point);
      parts.push({ inWindow: point.in_window, points: [point] });
    }
  }
  return parts;
}

// A dot that moves along the track as the replay clock runs, with a short tail.
function addMovingDrone(viewer, callsign, track, scale, css) {
  const position = new Cesium.SampledPositionProperty();
  for (const point of track) position.addSample(julian(point.recorded_at), toCartesian(point, scale));
  viewer.entities.add({
    availability: new Cesium.TimeIntervalCollection([
      new Cesium.TimeInterval({
        start: julian(track[0].recorded_at),
        stop: julian(track.at(-1).recorded_at),
      }),
    ]),
    position,
    point: { pixelSize: 12, color: color(css), outlineColor: Cesium.Color.BLACK, outlineWidth: 2 },
    label: {
      text: callsign,
      font: "13px system-ui, sans-serif",
      style: Cesium.LabelStyle.FILL_AND_OUTLINE,
      outlineWidth: 3,
      outlineColor: Cesium.Color.BLACK,
      pixelOffset: new Cesium.Cartesian2(0, -22),
    },
    path: { leadTime: 0, trailTime: 30, width: 3, material: color(css) },
  });
}

function addLine(viewer, points, scale, css, width) {
  viewer.entities.add({
    polyline: { positions: points.map((p) => toCartesian(p, scale)), width, material: color(css) },
  });
  // A faint copy on the ground, so height is easy to judge when tilted.
  viewer.entities.add({
    polyline: {
      positions: points.map((p) => Cesium.Cartesian3.fromDegrees(p.longitude, p.latitude)),
      width: 1,
      material: color(css).withAlpha(0.35),
    },
  });
}

function draw(viewer, data, scale) {
  viewer.entities.removeAll();
  for (const part of splitByWindow(data.track)) {
    const css = part.inWindow ? COLORS.window : COLORS.track;
    addLine(viewer, part.points, scale, css, part.inWindow ? 4 : 2);
  }
  addMovingDrone(viewer, data.drone.callsign, data.track, scale, COLORS.track);

  for (const other of data.nearby) {
    const css = other.alert_ids.length ? COLORS.nearbyHit : COLORS.nearby;
    addLine(viewer, other.track, scale, css, 2);
    addMovingDrone(viewer, other.drone.callsign, other.track, scale, css);
  }
}

// Swap the map underneath. If the satellite service cannot be reached, fall
// back to the street map rather than leaving the globe blank.
function setBasemap(viewer, name) {
  viewer.imageryLayers.removeAll();
  const layer = BASEMAPS[name]();
  viewer.imageryLayers.add(layer);
  $("#basemap").value = name;
  if (name === "satellite") {
    layer.errorEvent.addEventListener(() => {
      showMessage("Satellite imagery did not load, so the street map is shown instead.");
      setBasemap(viewer, "streets");
    });
  }
}

function makeViewer() {
  return new Cesium.Viewer("map", {
    baseLayer: false, // set by setBasemap
    terrainProvider: new Cesium.EllipsoidTerrainProvider(),
    baseLayerPicker: false,
    geocoder: false,
    homeButton: false,
    sceneModePicker: false,
    navigationHelpButton: false,
    fullscreenButton: false,
    infoBox: false,
    selectionIndicator: false,
  });
}

function setUpClock(viewer, replay) {
  const start = julian(replay.start);
  const stop = julian(replay.end);
  viewer.clock.startTime = start.clone();
  viewer.clock.stopTime = stop.clone();
  viewer.clock.currentTime = start.clone();
  viewer.clock.clockRange = Cesium.ClockRange.LOOP_STOP;
  viewer.clock.multiplier = 5; // five seconds of flight per real second
  viewer.clock.shouldAnimate = true;
  viewer.timeline.zoomTo(start, stop);
}

function jumpTo(viewer, iso) {
  viewer.clock.currentTime = julian(iso);
}

function showAlert(data, alertType) {
  const list = $("#alert-details");
  list.replaceChildren();
  const rows = [
    ["Drone", data.drone.callsign],
    ...["score", "reason", "suggested_action", "status", "window_start", "window_end"].map(
      (name) => {
        const property = alertType.properties[name];
        let value = data.alert[name];
        if (property.type === "timestamp") value = new Date(value).toLocaleString();
        if (property.type === "float") value = Number(value).toFixed(2);
        return [property.label, String(value)];
      },
    ),
  ];
  for (const [label, value] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value;
    list.append(dt, dd);
  }
}

function showEvents(viewer, data) {
  const events = [
    { at: data.replay.start, text: "Replay starts" },
    { at: data.alert.window_start, text: "Alert window opens: reported position jumps" },
    { at: data.alert.window_end, text: "Alert window closes" },
    { at: data.replay.end, text: "Replay ends" },
    ...data.nearby.map((other) => ({
      at: other.closest_at,
      text: `Closest to ${other.drone.callsign}: ${Math.round(other.closest_m)} m`,
    })),
  ].sort((a, b) => new Date(a.at) - new Date(b.at));

  $("#events").replaceChildren(
    ...events.map((event) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "event";
      button.textContent = `${timeOf(event.at)}  ${event.text}`;
      button.addEventListener("click", () => jumpTo(viewer, event.at));
      const item = document.createElement("li");
      item.append(button);
      return item;
    }),
  );
}

function showNearby(viewer, data) {
  const table = $("#nearby");
  const head = document.createElement("tr");
  for (const label of ["Drone", "Closest", "When", "Own alert"]) {
    const th = document.createElement("th");
    th.textContent = label;
    head.append(th);
  }
  table.replaceChildren(head);

  if (data.nearby.length === 0) {
    const row = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 4;
    td.className = "empty";
    td.textContent = "No other drone came within 1 km.";
    row.append(td);
    table.append(row);
  }
  for (const other of data.nearby) {
    const row = document.createElement("tr");
    const when = document.createElement("button");
    when.type = "button";
    when.className = "event";
    when.textContent = timeOf(other.closest_at);
    when.addEventListener("click", () => jumpTo(viewer, other.closest_at));

    const cells = [other.drone.callsign, `${Math.round(other.closest_m)} m`, when, null];
    const alerts = document.createElement("td");
    if (other.alert_ids.length === 0) alerts.textContent = "None";
    for (const id of other.alert_ids) {
      const link = document.createElement("a");
      link.href = `incident.html?alert=${encodeURIComponent(id)}`;
      link.textContent = `#${id}`;
      alerts.append(link, " ");
    }
    for (const value of cells.slice(0, 3)) {
      const td = document.createElement("td");
      td.append(value);
      row.append(td);
    }
    row.append(alerts);
    table.append(row);
  }
}

async function main() {
  if (!token) {
    showMessage("Sign in on the triage screen first, then open the incident from there.");
    return;
  }
  if (!alertId) {
    showMessage("No alert chosen. Open an incident from the triage queue.");
    return;
  }
  const [data, ontology] = await Promise.all([
    api(`/api/alerts/${encodeURIComponent(alertId)}/incident`),
    api("/api/ontology"),
  ]);

  $("#title").textContent = `Incident: alert #${data.alert.id}, ${data.drone.callsign}`;
  showAlert(data, ontology.object_types.Alert);

  const viewer = makeViewer();
  setBasemap(viewer, "satellite");
  $("#basemap").addEventListener("change", (event) => setBasemap(viewer, event.target.value));
  setUpClock(viewer, data.replay);
  const scale = () => ($("#exaggerate").checked ? HEIGHT_SCALE : 1);
  draw(viewer, data, scale());
  viewer.zoomTo(
    viewer.entities,
    new Cesium.HeadingPitchRange(0, Cesium.Math.toRadians(-35), 0),
  );
  $("#exaggerate").addEventListener("change", () => draw(viewer, data, scale()));

  showEvents(viewer, data);
  showNearby(viewer, data);
}

main().catch((error) => showMessage(error.message));
