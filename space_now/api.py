"""Read-only Space Now API, registered by app.py. Every response comes from the database. No provider
is called here, so visitors never trigger external requests."""
import json
from datetime import datetime, timezone

from flask import abort, jsonify, request

from .validator import parse_utc

EVENT_TYPES = {"rocket_launch", "rocket_milestone", "spacecraft_movement", "spacecraft_docking", "spacewalk",
               "solar_flare", "coronal_mass_ejection", "geomagnetic_storm", "satellite_event",
               "celestial_event", "space_discovery"}
EVENT_STATUSES = {"scheduled", "in_progress", "completed", "delayed", "scrubbed", "cancelled", "unconfirmed"}
COLUMNS = ("id", "source", "external_id", "event_type", "title", "summary", "status", "event_time",
           "source_updated_at", "fetched_at", "source_url", "evidence_type", "confidence",
           "location_lat", "location_lon", "related_objects", "raw_data")
# Expected collection cadence per source, in minutes. Sources without an entry get 'no_cadence_set'.
SOURCE_CADENCE_MIN = {"launch_library_2": 30, "noaa_swpc_alerts": 30, "globe_snapshot": 15, "planet_calculation": 60}
MAX_LIMIT = 100
FRESHNESS_NOTE = ("'current' means SkyMap X collected this source recently. It does not mean the "
                  "provider published new information; see source_updated_at for that.")


def _now():
    return datetime.now(timezone.utc)


def _age_minutes(iso):
    if not iso:
        return None
    t = datetime.fromisoformat(iso)
    if t.tzinfo is None:
        t = t.replace(tzinfo=timezone.utc)
    return round((_now() - t).total_seconds() / 60, 1)


def source_label(status, age_minutes, cadence_minutes):
    """Freshness label for one source. Pure function, so it can be tested without a database."""
    if status != "ok":
        return "error"
    if age_minutes is None:
        return "never_collected"
    if cadence_minutes is None:
        return "no_cadence_set"
    if age_minutes > 2 * cadence_minutes:
        return "stale"
    return "current"


def _event_out(row):
    out = {c: row[c] for c in COLUMNS}
    out["related_objects"] = json.loads(row["related_objects"]) if row["related_objects"] else []
    out["raw_data"] = json.loads(row["raw_data"]) if row["raw_data"] else {}
    return out


def _int_arg(name, default, low, high):
    raw = request.args.get(name)
    if raw is None:
        return default
    try:
        value = int(raw)
    except ValueError:
        abort(400, description=f"{name} must be a whole number")
    return max(low, min(high, value))


def _time_arg(name):
    raw = request.args.get(name)
    if not raw:
        return None
    try:
        return parse_utc(raw)
    except ValueError:
        abort(400, description=f"{name} must be an ISO-8601 time with a time zone")


def _source_health(db):
    rows = db.execute("SELECT source, status, last_attempt_at, last_success_at, source_updated_at, "
                      "last_error, consecutive_failures FROM space_source_status ORDER BY source").fetchall()
    out = []
    for r in rows:
        age = _age_minutes(r["last_success_at"])
        cadence = SOURCE_CADENCE_MIN.get(r["source"])
        out.append({
            "source": r["source"],
            "status": r["status"],
            "freshness": source_label(r["status"], age, cadence),
            "last_attempt_at": r["last_attempt_at"],
            "last_success_at": r["last_success_at"],
            "source_updated_at": r["source_updated_at"],
            "age_minutes": age,
            "expected_every_minutes": cadence,
            "consecutive_failures": r["consecutive_failures"],
            "last_error": r["last_error"],
        })
    return out


def register_space_routes(app, get_db):
    @app.route("/api/space-now/events")
    def space_events_list():
        where, params = [], []
        event_type = request.args.get("type")
        if event_type:
            if event_type not in EVENT_TYPES:
                abort(400, description="unknown type")
            where.append("event_type = ?")
            params.append(event_type)
        status = request.args.get("status")
        if status:
            if status not in EVENT_STATUSES:
                abort(400, description="unknown status")
            where.append("status = ?")
            params.append(status)
        since, until = _time_arg("since"), _time_arg("until")
        if since:
            where.append("event_time >= ?")
            params.append(since)
        if until:
            where.append("event_time <= ?")
            params.append(until)
        clause = (" WHERE " + " AND ".join(where)) if where else ""
        limit = _int_arg("limit", 25, 1, MAX_LIMIT)
        offset = _int_arg("offset", 0, 0, 100000)
        db = get_db()
        total = db.execute("SELECT COUNT(*) AS n FROM space_events" + clause, tuple(params)).fetchone()["n"]
        rows = db.execute(f"SELECT {', '.join(COLUMNS)} FROM space_events{clause} "
                          "ORDER BY event_time DESC, id DESC LIMIT ? OFFSET ?",
                          tuple(params) + (limit, offset)).fetchall()
        return jsonify({"generated_at": _now().isoformat(timespec="minutes"), "total": total,
                        "limit": limit, "offset": offset, "events": [_event_out(r) for r in rows]})

    @app.route("/api/space-now/events/<int:event_id>")
    def space_event_detail(event_id):
        row = get_db().execute(f"SELECT {', '.join(COLUMNS)} FROM space_events WHERE id = ?", (event_id,)).fetchone()
        if not row:
            abort(404)
        return jsonify(_event_out(row))

    @app.route("/api/space-now/freshness")
    def space_freshness():
        return jsonify({"generated_at": _now().isoformat(timespec="minutes"), "note": FRESHNESS_NOTE,
                        "sources": _source_health(get_db())})

    @app.route("/api/space-now/health")
    def space_health():
        sources = _source_health(get_db())
        healthy = all(s["freshness"] == "current" for s in sources) and bool(sources)
        return jsonify({"generated_at": _now().isoformat(timespec="minutes"),
                        "status": "ok" if healthy else "degraded", "sources": sources})
