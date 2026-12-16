"""Collect NOAA SWPC alerts and store them. One request per run, with a timeout. A run is 'ok' only when
the response parses and at least one valid alert is stored. Failures are recorded as health, never raised."""
import requests

from .event_store import record_attempt, upsert_event
from .noaa_alerts import ALERT_URL, SOURCE, TIMEOUT_SECONDS, normalize_alert


def collect_noaa_alerts(db, fetched_at):
    summary = {"fetched": 0, "stored": 0, "inserted": 0, "updated": 0, "rejected": 0, "error": None}
    try:
        r = requests.get(ALERT_URL, timeout=TIMEOUT_SECONDS, headers={"Accept": "application/json"})
        r.raise_for_status()
        payload = r.json()
        if not isinstance(payload, list):
            raise ValueError("response is not a list of alerts")
    except (requests.RequestException, ValueError) as e:
        summary["error"] = f"{e.__class__.__name__}: {e}"
        record_attempt(db, SOURCE, ok=False, error=summary["error"])
        return summary

    summary["fetched"] = len(payload)
    latest = None
    for record in payload:
        try:
            row = normalize_alert(record, fetched_at)
        except ValueError:
            summary["rejected"] += 1
            continue
        outcome = upsert_event(db, row)
        summary[outcome] += 1
        summary["stored"] += 1
        if latest is None or row["source_updated_at"] > latest:
            latest = row["source_updated_at"]
    db.commit()

    if summary["stored"] == 0:
        summary["error"] = "no valid alerts in response"
        record_attempt(db, SOURCE, ok=False, error=summary["error"])
    else:
        record_attempt(db, SOURCE, ok=True, source_updated_at=latest)
    return summary
