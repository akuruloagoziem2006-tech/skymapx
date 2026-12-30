// Offline test: runs the page's own focusEvent and showEventDetail with stubbed scene objects.
const rows = [], calls = [];
let inameEl = {}, irowsEl = { set textContent(v) { if (v === "") rows.length = 0; } };
const document = { getElementById: () => ({ style: {} }) };
const addRow = (k, v) => rows.push([k, v]);
const sunMesh = { name: "sun" };
const eventTarget = { position: { set() {}, clone() { return { normalize() { return { x: 0, y: 0, z: 1 }; } }; } }, userData: {} };
const view = { el: 0, az: 0 };
const window = {};
function select(t) { calls.push(["select", t === sunMesh ? "sun" : (t === eventTarget ? "event" : "other")]); }
function scene_add() {}
let rebuildDock = () => {};
  function focusEvent(ev) {
    var t = null;
    if (ev.location_lat !== null && ev.location_lon !== null) {
      var la = ev.location_lat * Math.PI / 180, lo = ev.location_lon * Math.PI / 180;
      eventTarget.position.set(Math.cos(la) * Math.cos(lo) * 1.06, Math.sin(la) * 1.06, -Math.cos(la) * Math.sin(lo) * 1.06);
      eventTarget.userData = { kind: "event", name: ev.title, event: ev };
      t = eventTarget;
    } else if (ev.event_type === "geomagnetic_storm" || ev.event_type === "celestial_event") {
      t = sunMesh;
    }
    if (t === eventTarget) {
      var nrm = eventTarget.position.clone().normalize();
      view.el = Math.asin(nrm.y);
      view.az = Math.atan2(nrm.x, nrm.z);
    }
    if (t) { select(t); }
    window.eventDetailOpen = true;
    showEventDetail(ev);
  }
  function showEventDetail(ev) {
    var box = document.getElementById("info");
    inameEl.textContent = ev.title;
    irowsEl.textContent = "";
    addRow("Category", ev.event_type.replace(/_/g, " "));
    addRow("Status", ev.status.replace(/_/g, " "));
    addRow("Evidence", ev.evidence_type.replace(/_/g, " "));
    addRow("Event time (UTC)", ev.event_time || "not provided");
    addRow("Provider updated (UTC)", ev.source_updated_at || "not provided");
    addRow("Collected by SkyMap X (UTC)", ev.fetched_at || "not provided");
    var hasPlace = ev.location_lat !== null && ev.location_lon !== null;
    addRow("Location", hasPlace ? "Shown on the Earth" : (ev.event_type === "geomagnetic_storm" || ev.event_type === "celestial_event" ? "Solar event: the Sun is shown" : "No reliable location: details only"));
    if (ev.event_type === "rocket_launch") { addRow("Note", "Illustrative pad marker. Not a flight path or telemetry."); }
    box.style.display = "block";
  }

function run(ev) { rows.length = 0; calls.length = 0; window.eventDetailOpen = false; focusEvent(ev); }
const nonSolarNoLoc = { title: "Test launch", event_type: "rocket_launch", status: "scheduled", evidence_type: "news_report",
  location_lat: null, location_lon: null, event_time: "2027-01-01T00:00+00:00", source_updated_at: null, fetched_at: "2026-12-30T01:00+00:00" };
const solarNoLoc = Object.assign({}, nonSolarNoLoc, { title: "Test storm", event_type: "geomagnetic_storm" });
const launchWithLoc = Object.assign({}, nonSolarNoLoc, { location_lat: 5.2, location_lon: -52.8 });
let ok = true;
function check(name, cond) { console.log((cond ? "PASS " : "FAIL ") + name); if (!cond) ok = false; }
run(nonSolarNoLoc);
check("non-solar no-location: camera not moved", !calls.some(c => c[0] === "select"));
check("non-solar no-location: detail still opens", window.eventDetailOpen === true);
check("non-solar no-location: location row is honest", rows.some(r => r[0] === "Location" && r[1] === "No reliable location: details only"));
run(solarNoLoc);
check("solar no-location: the Sun is selected", calls.some(c => c[0] === "select" && c[1] === "sun"));
check("solar no-location: detail opens", window.eventDetailOpen === true);
run(launchWithLoc);
check("launch with coordinates: the event target is selected", calls.some(c => c[0] === "select" && c[1] === "event"));
console.log(ok ? "ALL PASS" : "SOME FAILED");
process.exit(ok ? 0 : 1);
