"""Turn a Launch Library 2 launch record into a space_events row. No network or database access."""
import json
from .validator import launch_problems, parse_utc

SOURCE = "launch_library_2"
SUMMARY_LIMIT = 1000

# Only statuses the provider states explicitly. Anything else is 'unconfirmed', never guessed.
STATUS_MAP = {
    "Go": "scheduled",
    "TBD": "scheduled",
    "In Flight": "in_progress",
    "Hold": "delayed",
    "Success": "completed",
    "Failure": "completed",
}
EVIDENCE_BY_STATUS = {
    "scheduled": "news_report",
    "in_progress": "news_report",
    "delayed": "news_report",
    "completed": "official_report",
    "unconfirmed": "unconfirmed",
}


def map_status(record):
    abbrev = (record.get("status") or {}).get("abbrev")
    return STATUS_MAP.get(abbrev, "unconfirmed")


def _clean_text(value, limit):
    text = " ".join(str(value or "").split())
    return text[:limit] if text else None


def _related(record):
    names = []
    rocket = (record.get("rocket") or {}).get("configuration") or {}
    if rocket.get("full_name"):
        names.append({"kind": "rocket", "name": rocket["full_name"], "id": rocket.get("id")})
    mission = record.get("mission") or {}
    if mission.get("name"):
        names.append({"kind": "mission", "name": mission["name"], "id": mission.get("id")})
    pad = record.get("pad") or {}
    if pad.get("name"):
        names.append({"kind": "pad", "name": pad["name"], "id": pad.get("id")})
    provider = record.get("launch_service_provider") or {}
    if provider.get("name"):
        names.append({"kind": "agency", "name": provider["name"], "id": provider.get("id")})
    return names


def normalize_launch(record, fetched_at):
    """Map one provider record to space_events columns. fetched_at is our collection time, UTC ISO text."""
    problems = launch_problems(record)
    if problems:
        raise ValueError("; ".join(problems))
    status = map_status(record)
    pad = record.get("pad") if isinstance(record.get("pad"), dict) else {}
    mission = record.get("mission") if isinstance(record.get("mission"), dict) else {}
    lat = float(pad["latitude"]) if pad.get("latitude") is not None else None
    lon = float(pad["longitude"]) if pad.get("longitude") is not None else None
    return {
        "source": SOURCE,
        "external_id": str(record["id"]),
        "event_type": "rocket_launch",
        "title": _clean_text(record["name"], 200),
        "summary": _clean_text(mission.get("description"), SUMMARY_LIMIT),
        "status": status,
        "event_time": parse_utc(record["net"]),
        "source_updated_at": parse_utc(record["last_updated"]) if record.get("last_updated") else None,
        "fetched_at": parse_utc(fetched_at),
        "source_url": record.get("url"),
        "evidence_type": EVIDENCE_BY_STATUS[status],
        "confidence": None,
        "location_lat": lat,
        "location_lon": lon,
        "related_objects": json.dumps(_related(record)),
        "raw_data": json.dumps({
            "id": record["id"],
            "name": record["name"],
            "status": (record.get("status") or {}).get("abbrev"),
            "net": record["net"],
            "last_updated": record.get("last_updated"),
        }),
    }
