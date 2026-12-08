"""Collect upcoming launches from Launch Library 2 and store them. One HTTP request per run, with a
timeout. A run is 'ok' only when the response parses and yields at least one valid record."""
import requests

from .event_store import record_attempt, upsert_event
from .normalizer import SOURCE, normalize_launch
from .validator import launch_problems

LL2_URL = "https://ll.thespacedevs.com/2.3.0/launches/upcoming/?limit=20"
TIMEOUT_SECONDS = 20


def collect_launches(db, fetched_at):
    """Fetch, validate, store. Returns a summary dict. Never raises: failures are recorded as health."""
    summary = {"fetched": 0, "stored": 0, "inserted": 0, "updated": 0, "rejected": 0, "error": None}
    try:
        r = requests.get(LL2_URL, timeout=TIMEOUT_SECONDS, headers={"Accept": "application/json"})
        r.raise_for_status()
        payload = r.json()
        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list):
            raise ValueError("response has no results list")
    except (requests.RequestException, ValueError) as e:
        summary["error"] = f"{e.__class__.__name__}: {e}"
        record_attempt(db, SOURCE, ok=False, error=summary["error"])
        return summary

    summary["fetched"] = len(results)
    latest_update = None
    for record in results:
        if launch_problems(record):
            summary["rejected"] += 1
            continue
        row = normalize_launch(record, fetched_at)
        outcome = upsert_event(db, row)
        summary[outcome] += 1
        summary["stored"] += 1
        if row["source_updated_at"] and (latest_update is None or row["source_updated_at"] > latest_update):
            latest_update = row["source_updated_at"]
    db.commit()

    if summary["stored"] == 0:
        summary["error"] = "no valid launch records in response"
        record_attempt(db, SOURCE, ok=False, error=summary["error"])
    else:
        record_attempt(db, SOURCE, ok=True, source_updated_at=latest_update)
    return summary
