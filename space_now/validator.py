"""Validate Launch Library 2 launch records before normalising them. No network or database access."""
from datetime import datetime, timezone

REQUIRED_LAUNCH_FIELDS = ("id", "name", "net")


def parse_utc(text):
    """Return a UTC ISO-8601 string. Naive timestamps are rejected rather than guessed."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError("missing timestamp")
    t = text.strip()
    if t.endswith("Z"):
        t = t[:-1] + "+00:00"
    dt = datetime.fromisoformat(t)
    if dt.tzinfo is None:
        raise ValueError("timestamp has no time zone: " + text)
    return dt.astimezone(timezone.utc).isoformat(timespec="minutes")


def launch_problems(record):
    """Return a list of problems. An empty list means the record is usable."""
    if not isinstance(record, dict):
        return ["record is not an object"]
    problems = []
    for field in REQUIRED_LAUNCH_FIELDS:
        if record.get(field) in (None, ""):
            problems.append("missing " + field)
    if "net" not in problems and record.get("net") not in (None, ""):
        try:
            parse_utc(record["net"])
        except ValueError as e:
            problems.append("bad net: " + str(e))
    if record.get("last_updated") not in (None, ""):
        try:
            parse_utc(record["last_updated"])
        except ValueError as e:
            problems.append("bad last_updated: " + str(e))
    if not isinstance(record.get("status"), dict):
        problems.append("status is not an object")
    pad = record.get("pad") if isinstance(record.get("pad"), dict) else {}
    lat, lon = pad.get("latitude"), pad.get("longitude")
    if lat is not None or lon is not None:
        try:
            lat, lon = float(lat), float(lon)
        except (TypeError, ValueError):
            problems.append("bad pad coordinates")
        else:
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                problems.append("pad coordinates out of range")
    return problems
