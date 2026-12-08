"""Persist normalised events and source health. Takes a database handle (the app's DB wrapper), so it
doesn't import app.py. Events are only inserted or updated, never deleted: a provider that stops
returning an event must not erase it."""
from datetime import datetime, timezone

EVENT_COLUMNS = (
    "source", "external_id", "event_type", "title", "summary", "status", "event_time",
    "source_updated_at", "fetched_at", "source_url", "evidence_type", "confidence",
    "location_lat", "location_lon", "related_objects", "raw_data",
)


def _now_iso():
    return datetime.now(timezone.utc).isoformat(timespec="minutes")


def upsert_event(db, row):
    """Insert a new event, or update the existing one with the same (source, external_id).
    created_at is kept from the first insert. Returns 'inserted' or 'updated'."""
    existing = db.execute("SELECT 1 FROM space_events WHERE source = ? AND external_id = ?",
                          (row["source"], row["external_id"])).fetchone()
    now = _now_iso()
    values = [row[c] for c in EVENT_COLUMNS]
    if existing:
        assignments = ", ".join(f"{c} = ?" for c in EVENT_COLUMNS if c not in ("source", "external_id"))
        params = [row[c] for c in EVENT_COLUMNS if c not in ("source", "external_id")] + [now, row["source"], row["external_id"]]
        db.execute(f"UPDATE space_events SET {assignments}, updated_at = ? WHERE source = ? AND external_id = ?", params)
        return "updated"
    placeholders = ", ".join("?" for _ in EVENT_COLUMNS)
    db.execute(f"INSERT INTO space_events ({', '.join(EVENT_COLUMNS)}, created_at, updated_at) "
               f"VALUES ({placeholders}, ?, ?)", values + [now, now])
    return "inserted"


def record_attempt(db, source, ok, error=None, source_updated_at=None):
    """Record one collection attempt. A success clears the failure count. Health is only 'ok' after a
    successful, valid fetch, so the caller must pass ok=False when the returned data was rejected."""
    now = _now_iso()
    row = db.execute("SELECT consecutive_failures FROM space_source_status WHERE source = ?", (source,)).fetchone()
    if ok:
        values = ("ok", now, now, source_updated_at, None, 0, source)
        if row:
            db.execute("UPDATE space_source_status SET status = ?, last_attempt_at = ?, last_success_at = ?, "
                       "source_updated_at = ?, last_error = ?, consecutive_failures = ? WHERE source = ?", values)
        else:
            db.execute("INSERT INTO space_source_status (status, last_attempt_at, last_success_at, source_updated_at, "
                       "last_error, consecutive_failures, source) VALUES (?, ?, ?, ?, ?, ?, ?)", values)
    else:
        failures = (row["consecutive_failures"] if row else 0) + 1
        status = "error"
        message = str(error)[:500] if error else "unknown error"
        if row:
            db.execute("UPDATE space_source_status SET status = ?, last_attempt_at = ?, last_error = ?, "
                       "consecutive_failures = ? WHERE source = ?", (status, now, message, failures, source))
        else:
            db.execute("INSERT INTO space_source_status (status, last_attempt_at, last_error, consecutive_failures, source) "
                       "VALUES (?, ?, ?, ?, ?)", (status, now, message, failures, source))
    db.commit()
