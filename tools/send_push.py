"""Send browser push alerts: aurora when Kp is 5 or higher, and bright passes over a subscriber's place.
Each kind is sent at most once per subscriber per UTC day (push_log). Subscriptions the push
service reports as gone (404 or 410) are removed."""
import datetime as dt
import json
import os
from urllib.parse import urlparse, unquote

import pg8000.dbapi
import requests
from pywebpush import WebPushException, webpush

SITE = "https://skymapx.onrender.com"
CLAIMS = {"sub": "mailto:skymapx397@gmail.com"}
MIN_KP = 5.0
MIN_PEAK = 40.0
PASS_WINDOW = dt.timedelta(minutes=60)


def load_vapid():
    """Accept the private key as the PEM file from `vapid --gen`, or as the raw base64 form."""
    import base64
    from py_vapid import Vapid
    b64 = os.environ.get("VAPID_PRIVATE_KEY_B64", "").strip()
    if b64:
        return Vapid.from_pem(base64.b64decode(b64))
    key = os.environ["VAPID_PRIVATE_KEY"].strip()
    if "BEGIN" in key:
        return Vapid.from_pem(key.encode())
    return Vapid.from_string(key)


def connect():
    u = urlparse(os.environ["DATABASE_URL"])
    return pg8000.dbapi.connect(user=unquote(u.username), password=unquote(u.password), host=u.hostname,
                                port=u.port, database=u.path.lstrip("/"), ssl_context=True)


def fetch_json(path):
    r = requests.get(SITE + path, timeout=60)
    r.raise_for_status()
    return r.json()


def parse_time(text):
    t = dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone.utc)


def send_test(cur, subs):
    """One fixed message to every subscriber, ignoring the rules. Run by hand only."""
    sent = failed = 0
    for endpoint, p256dh, auth, place_id, alerts in subs:
        try:
            webpush(subscription_info={"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}},
                    data=json.dumps({"title": "SkyMap X test", "body": "Notifications are working.", "url": "/notify"}),
                    vapid_private_key=load_vapid(), vapid_claims=dict(CLAIMS))
            sent += 1
        except WebPushException as e:
            failed += 1
            print("push failed", getattr(e.response, "status_code", None), flush=True)
    print(f"test: sent {sent}, failed {failed}", flush=True)


def main():
    db = connect()
    cur = db.cursor()
    cur.execute("CREATE TABLE IF NOT EXISTS push_subscriptions (endpoint TEXT PRIMARY KEY, p256dh TEXT NOT NULL, "
                "auth TEXT NOT NULL, place_id INTEGER NOT NULL, alerts TEXT NOT NULL, created_at TEXT NOT NULL)")
    cur.execute("CREATE TABLE IF NOT EXISTS push_log (endpoint TEXT NOT NULL, alert TEXT NOT NULL, day TEXT NOT NULL, "
                "PRIMARY KEY (endpoint, alert, day))")
    db.commit()
    cur.execute("SELECT endpoint, p256dh, auth, place_id, alerts FROM push_subscriptions")
    subs = cur.fetchall()
    if os.environ.get("PUSH_TEST") == "1":
        send_test(cur, subs)
        db.close()
        return
    if not subs:
        print("no subscribers", flush=True)
        db.close()
        return
    now = dt.datetime.now(dt.timezone.utc)
    today = now.strftime("%Y-%m-%d")
    try:
        kp = fetch_json("/api/space-summary").get("kp")
    except Exception as e:
        print("kp unavailable:", e, flush=True)
        kp = None
    passes_cache = {}
    sent = failed = 0
    for endpoint, p256dh, auth, place_id, alerts in subs:
        wanted = alerts.split(",")
        messages = []
        if "aurora" in wanted and kp is not None and float(kp) >= MIN_KP:
            messages.append(("aurora", "Aurora possible tonight",
                             f"Kp is {kp}. Look north from a dark sky, away from city lights.", "/aurora"))
        if "pass" in wanted:
            if place_id not in passes_cache:
                try:
                    passes_cache[place_id] = fetch_json(f"/api/passes/{place_id}").get("passes", [])
                except Exception as e:
                    print("passes unavailable for place", place_id, e, flush=True)
                    passes_cache[place_id] = []
            for p in passes_cache[place_id]:
                try:
                    start = parse_time(p["start"])
                    peak = float(p.get("max_altitude_deg") or 0)
                except (KeyError, ValueError, TypeError):
                    continue
                if now <= start <= now + PASS_WINDOW and peak >= MIN_PEAK:
                    messages.append(("pass", f"{p['satellite']} passes soon",
                                     f"Peaks at {round(peak)} degrees at {start:%H:%M} UTC. Look up from your place.",
                                     f"/places/{place_id}"))
                    break
        for kind, title, body, url in messages:
            cur.execute("SELECT 1 FROM push_log WHERE endpoint = %s AND alert = %s AND day = %s", (endpoint, kind, today))
            if cur.fetchone():
                continue
            try:
                webpush(subscription_info={"endpoint": endpoint, "keys": {"p256dh": p256dh, "auth": auth}},
                        data=json.dumps({"title": title, "body": body, "url": url}),
                        vapid_private_key=load_vapid(), vapid_claims=dict(CLAIMS))
                cur.execute("INSERT INTO push_log (endpoint, alert, day) VALUES (%s, %s, %s)", (endpoint, kind, today))
                sent += 1
            except WebPushException as e:
                status = getattr(e.response, "status_code", None)
                if status in (404, 410):
                    cur.execute("DELETE FROM push_subscriptions WHERE endpoint = %s", (endpoint,))
                failed += 1
                print("push failed", status, flush=True)
    db.commit()
    db.close()
    print(f"sent {sent}, failed {failed}, kp {kp}", flush=True)


if __name__ == "__main__":
    main()
