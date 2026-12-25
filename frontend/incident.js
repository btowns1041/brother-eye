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
const MODEL_URL = "models/CesiumDrone.glb"; // see frontend/models/README.md
// Cesium points a model's nose east at heading 0, but the drone reports a
// compass heading, clockwise from north. The model's camera is its nose.
const MODEL_HEADING_OFFSET_DEG = -90;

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

async function api(path, options = {}) {
  const response = await fetch(path, {
    ...options,
    headers: { Authorization: `Bearer ${token}` },
  });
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

function onGround(point) {
  return Cesium.Cartesian3.fromDegrees(point.longitude, point.latitude);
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

// The flight path in the air, with a dark outline so it stands out on the
// imagery, and its shadow draped on the ground below, so height is easy to read.
function addTrack(viewer, points, scale, css, width) {
  viewer.entities.add({
    polyline: {
      positions: points.map((p) => toCartesian(p, scale)),
      width,
      material: new Cesium.PolylineOutlineMaterialProperty({
        color: color(css),
        outlineColor: Cesium.Color.BLACK.withAlpha(0.7),
        outlineWidth: 1,
      }),
    },
  });
  viewer.entities.add({
    polyline: {
      positions: points.map(onGround),
      // Drawn onto the ground itself, so it cannot flicker against the imagery.
      clampToGround: true,
      width: 2,
      material: Cesium.Color.BLACK.withAlpha(0.35),
    },
  });
}

// Turn the model the way the drone says it is heading. The heading comes from
// its flight controller, so the model keeps pointing true even while the GPS
// position is being faked.
function headingOverTime(track, scale) {
  const orientation = new Cesium.SampledProperty(Cesium.Quaternion);
  for (const point of track) {
    if (!Number.isFinite(point.heading_deg)) continue; // never turn by NaN
    const turn = new Cesium.HeadingPitchRoll(
      Cesium.Math.toRadians(point.heading_deg + MODEL_HEADING_OFFSET_DEG),
      0,
      0,
    );
    orientation.addSample(
      julian(point.recorded_at),
      Cesium.Transforms.headingPitchRollQuaternion(toCartesian(point, scale), turn),
    );
  }
  return orientation;
}

// A line from the drone straight down to the ground, redrawn every frame.
function addDropLine(viewer, drone, css) {
  viewer.entities.add({
    polyline: {
      positions: new Cesium.CallbackProperty((time) => {
        const top = drone.position.getValue(time);
        if (!top || !drone.isAvailable(time)) return [];
        const below = Cesium.Cartographic.fromCartesian(top);
        return [top, Cesium.Cartesian3.fromRadians(below.longitude, below.latitude, 0)];
      }, false),
      width: 1.5,
      material: color(css).withAlpha(0.9),
    },
  });
}

// The 3D quadcopter that flies along the track as the replay clock runs.
function addDrone(viewer, callsign, track, scale, css) {
  const position = new Cesium.SampledPositionProperty();
  for (const point of track) position.addSample(julian(point.recorded_at), toCartesian(point, scale));
  const drone = viewer.entities.add({
    availability: new Cesium.TimeIntervalCollection([
      new Cesium.TimeInterval({
        start: julian(track[0].recorded_at),
        stop: julian(track.at(-1).recorded_at),
      }),
    ]),
    position,
    orientation: headingOverTime(track, scale),
    model: {
      uri: MODEL_URL,
      // Real size would be a speck from a kilometre away, so keep it visible.
      minimumPixelSize: 56,
      maximumScale: 400,
      silhouetteColor: color(css),
      silhouetteSize: 2,
      runAnimations: true, // spins the propellers
    },
    label: {
      text: callsign,
      font: "600 13px system-ui, sans-serif",
      fillColor: color(css),
      showBackground: true,
      backgroundColor: Cesium.Color.fromCssColorString("#0b1220").withAlpha(0.8),
      pixelOffset: new Cesium.Cartesian2(0, -40),
      // Always drawn on top, so the ground never cuts it off.
      disableDepthTestDistance: Number.POSITIVE_INFINITY,
    },
  });
  addDropLine(viewer, drone, css);
  return drone;
}

// Draw everything. Returns the alerted drone, so the camera can follow it.
function draw(viewer, data, scale) {
  viewer.entities.removeAll();
  for (const part of splitByWindow(data.track)) {
    const css = part.inWindow ? COLORS.window : COLORS.track;
    addTrack(viewer, part.points, scale, css, part.inWindow ? 4 : 3);
  }
  for (const other of data.nearby) {
    const css = other.alert_ids.length ? COLORS.nearbyHit : COLORS.nearby;
    addTrack(viewer, other.track, scale, css, 2);
    addDrone(viewer, other.drone.callsign, other.track, scale, css);
  }
  return addDrone(viewer, data.drone.callsign, data.track, scale, COLORS.track);
}

// Point the camera at the alert window and the drones near it, from the side
// and a little above, rather than at the whole flight from far away.
function frameIncident(viewer, data, scale) {
  const points = [
    ...data.track.filter((point) => point.in_window),
    ...data.nearby.flatMap((other) => other.track),
  ].map((point) => toCartesian(point, scale));
  const sphere = Cesium.BoundingSphere.fromPoints(points);
  viewer.camera.flyToBoundingSphere(sphere, {
    duration: 0,
    offset: new Cesium.HeadingPitchRange(
      Cesium.Math.toRadians(20),
      Cesium.Math.toRadians(-25),
      Math.max(sphere.radius * 2.4, 800),
    ),
  });
}

// Light the models from a fixed sun high in the south-west. The real sun at
// the replay's time could be below the horizon, which would turn them black.
function fixedSun(viewer, data) {
  const centre = onGround(data.track[Math.floor(data.track.length / 2)]);
  const toLocal = Cesium.Transforms.eastNorthUpToFixedFrame(centre);
  const direction = Cesium.Matrix4.multiplyByPointAsVector(
    toLocal,
    new Cesium.Cartesian3(0.4, 0.5, -0.77), // pointing north-east and down
    new Cesium.Cartesian3(),
  );
  viewer.scene.light = new Cesium.DirectionalLight({
    direction: Cesium.Cartesian3.normalize(direction, direction),
  });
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
  const viewer = new Cesium.Viewer("map", {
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
    // Draw at the screen's real pixel density, so lines and imagery are sharp
    // on high-resolution screens, and smooth the edges of lines and models.
    useBrowserRecommendedResolution: false,
    msaaSamples: 4,
  });
  viewer.scene.globe.maximumScreenSpaceError = 1.5; // sharper imagery
  viewer.creditDisplay.addStaticCredit(
    new Cesium.Credit("Drone model: AGI, Ed Mackey (CC BY 4.0)"),
  );
  return viewer;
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
    ...["score", "alert_type", "raised_by", "reason", "suggested_action", "status", "window_start", "window_end"].map(
      (name) => {
        const property = alertType.properties[name];
        let value = data.alert[name];
        if (property.type === "timestamp") value = new Date(value).toLocaleString();
        if (property.type === "float") value = Number(value).toFixed(2);
        if (property.type === "enum") value = value.replaceAll("_", " ");
        return [property.label, String(value)];
      },
    ),
  ];
  fillList(list, rows);
}

function fillList(list, rows) {
  list.replaceChildren();
  for (const [label, value] of rows) {
    const dt = document.createElement("dt");
    dt.textContent = label;
    const dd = document.createElement("dd");
    dd.textContent = value;
    list.append(dt, dd);
  }
}

function showEvidence(evidence) {
  const link = evidence.radio_link;
  const rows = link.note
    ? [["Radio link", link.note]]
    : [
        ["Reports lost", `${link.reports_lost_percent}%`],
        ["Longest silence", `${link.longest_silence_s} s`],
        ["Average delay", `${link.average_delay_s} s`],
      ];
  const commands = evidence.commands.map(
    (item) => `${item.command.replaceAll("_", " ")} (${item.source})`,
  );
  rows.push(["Commands", commands.join(", ") || "None"]);
  const others = evidence.other_alerts_at_the_same_time;
  if (others.length) {
    rows.push(["Also happening", others.map((o) => o.alert_type.replaceAll("_", " ")).join(", ")]);
  }
  fillList($("#evidence"), rows);
}

async function showProposals(alert) {
  const proposals = await api(
    `/api/objects/Proposal?alert_id=${encodeURIComponent(alert.id)}&sort=id&descending=true`,
  );
  $("#proposals").replaceChildren(
    ...proposals.map((proposal) => {
      const item = document.createElement("li");
      const action = document.createElement("strong");
      action.textContent = proposal.action.replaceAll("_", " ");
      item.append(action, ` ${proposal.reason}`);
      return item;
    }),
  );
}

function setUpAgent(alert, user) {
  const button = $("#ask-agent");
  // Only for convenience: the server checks the role as well.
  button.hidden = user.role !== "operator" || alert.status !== "pending";
  button.addEventListener("click", async () => {
    button.disabled = true;
    button.textContent = "Reading the evidence…";
    try {
      const { proposals } = await api(`/api/alerts/${alert.id}/suggest`, { method: "POST" });
      showMessage(proposals.length ? "" : "The AI agent had nothing to suggest.");
      await showProposals(alert);
    } catch (error) {
      showMessage(error.message);
    }
    button.disabled = false;
    button.textContent = "Ask the AI agent again";
  });
}

const WINDOW_OPENS = {
  gps_spoofing: "Alert starts: GPS stops matching the drone",
  jamming: "Alert starts: radio link trouble",
  command_attack: "Alert starts: suspicious command",
};

function showEvents(viewer, data) {
  const events = [
    { at: data.replay.start, text: "Replay starts" },
    { at: data.alert.window_start, text: WINDOW_OPENS[data.alert.alert_type] },
    { at: data.alert.window_end, text: "Alert ends" },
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
  const [data, ontology, user] = await Promise.all([
    api(`/api/alerts/${encodeURIComponent(alertId)}/incident`),
    api("/api/ontology"),
    api("/api/me"),
  ]);

  $("#title").textContent = `Incident: alert #${data.alert.id}, ${data.drone.callsign}`;
  showAlert(data, ontology.object_types.Alert);
  showEvidence(data.evidence);
  setUpAgent(data.alert, user);
  await showProposals(data.alert);

  const viewer = makeViewer();
  setBasemap(viewer, "satellite");
  $("#basemap").addEventListener("change", (event) => setBasemap(viewer, event.target.value));
  setUpClock(viewer, data.replay);
  fixedSun(viewer, data);

  // An airliner is high enough to see already, so do not stretch its height.
  if (Math.max(...data.track.map((point) => point.altitude_m)) > 1000) {
    $("#exaggerate").checked = false;
  }
  const scale = () => ($("#exaggerate").checked ? HEIGHT_SCALE : 1);
  let drone = draw(viewer, data, scale());
  frameIncident(viewer, data, scale());
  $("#follow-name").textContent = data.drone.callsign;
  const follow = () => {
    viewer.trackedEntity = $("#follow").checked ? drone : undefined;
    if (!$("#follow").checked) frameIncident(viewer, data, scale());
  };
  $("#follow").addEventListener("change", follow);
  $("#exaggerate").addEventListener("change", () => {
    drone = draw(viewer, data, scale());
    follow();
  });

  showEvents(viewer, data);
  showNearby(viewer, data);
}

main().catch((error) => showMessage(error.message));
