(function () {
  var KEY = window.VM_PUSH_KEY || "";
  var out = document.getElementById("push-status");
  function b64ToBytes(b64) {
    var pad = "=".repeat((4 - b64.length % 4) % 4);
    var raw = atob((b64 + pad).replace(/-/g, "+").replace(/_/g, "/"));
    var bytes = new Uint8Array(raw.length);
    for (var i = 0; i < raw.length; i++) { bytes[i] = raw.charCodeAt(i); }
    return bytes;
  }
  function chosen() {
    var list = [];
    if (document.getElementById("push-aurora").checked) { list.push("aurora"); }
    if (document.getElementById("push-pass").checked) { list.push("pass"); }
    return list;
  }
  function supported() {
    return "serviceWorker" in navigator && "PushManager" in window && "Notification" in window;
  }
  document.getElementById("push-on").addEventListener("click", function () {
    if (!supported()) {
      out.textContent = "This browser can't receive notifications. On iPhone, add SkyMap X to your home screen first.";
      return;
    }
    if (!KEY) { out.textContent = "Notifications aren't set up on the server yet."; return; }
    var alerts = chosen();
    if (!alerts.length) { out.textContent = "Choose at least one kind of alert."; return; }
    Notification.requestPermission().then(function (perm) {
      if (perm !== "granted") {
        out.textContent = "Notifications are blocked. Allow them in your browser settings, then try again.";
        return;
      }
      return navigator.serviceWorker.ready.then(function (reg) {
        return reg.pushManager.getSubscription().then(function (existing) {
          return existing || reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: b64ToBytes(KEY) });
        });
      }).then(function (sub) {
        return fetch("/api/push/subscribe", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            subscription: sub.toJSON(),
            place_id: Number(document.getElementById("push-place").value),
            alerts: alerts
          })
        }).then(function (r) {
          return r.json().then(function (d) {
            if (!r.ok) { throw new Error(d.error || "the server refused it"); }
            return d;
          });
        });
      }).then(function () {
        out.textContent = "Notifications are on for this place. To switch place, choose it and press the button again.";
      }).catch(function (e) {
        out.textContent = "Couldn't turn notifications on: " + e.message;
      });
    });
  });
  function saveAlerts() {
    if (!("serviceWorker" in navigator)) { return; }
    navigator.serviceWorker.ready.then(function (reg) {
      return reg.pushManager.getSubscription().then(function (sub) {
        if (!sub) { return; }
        var alerts = chosen();
        if (!alerts.length) { out.textContent = "Choose at least one kind of alert, or press Turn off."; return; }
        return fetch("/api/push/alerts", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ endpoint: sub.endpoint, alerts: alerts })
        }).then(function (r) {
          out.textContent = r.ok ? "Alert choices saved." : "Couldn't save your choices. Try again.";
        });
      });
    });
  }
  ["push-aurora", "push-pass"].forEach(function (id) {
    document.getElementById(id).addEventListener("change", saveAlerts);
  });
  document.getElementById("push-off").addEventListener("click", function () {
    if (!("serviceWorker" in navigator)) { return; }
    navigator.serviceWorker.ready.then(function (reg) {
      return reg.pushManager.getSubscription().then(function (sub) {
        if (!sub) { out.textContent = "Notifications were not on."; return; }
        var endpoint = sub.endpoint;
        return sub.unsubscribe().then(function () {
          return fetch("/api/push/unsubscribe", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ endpoint: endpoint })
          });
        }).then(function () { out.textContent = "Notifications are off on this device."; });
      });
    });
  });
})();
