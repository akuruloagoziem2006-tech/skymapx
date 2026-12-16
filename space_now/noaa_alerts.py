"""NOAA SWPC alerts: turn each alert or warning into a space_events row. No network or database access here."""
import re
from datetime import datetime, timezone

SOURCE = "noaa_swpc_alerts"
ALERT_URL = "https://services.swpc.noaa.gov/products/alerts.json"
TIMEOUT_SECONDS = 20
_TS = re.compile(r"(\d{4}) (\w{3}) (\d{2}) (\d{2})(\d{2}) UTC")
_MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], 1)}

# Product codes the mapping covers. Anything else is rejected, not guessed.
PRODUCTS = {
    "K04W": ("geomagnetic_storm", "scheduled", "predicted"),
    "K05W": ("geomagnetic_storm", "scheduled", "predicted"),
    "A20F": ("geomagnetic_storm", "scheduled", "predicted"),
    "K04A": ("geomagnetic_storm", "completed", "official_report"),
    "K05A": ("geomagnetic_storm", "completed", "official_report"),
    "EF3A": ("celestial_event", "completed", "official_report"),
    "TIIA": ("celestial_event", "completed", "official_report"),
    "TIVA": ("celestial_event", "completed", "official_report"),
}


def parse_noaa_time(text):
    """'2026 Dec 15 1006 UTC' -> '2026-12-15T10:06+00:00'. Raises ValueError on anything else."""
    m = _TS.search(text or "")
    if not m:
        raise ValueError("unrecognised NOAA time: " + str(text))
    year, mon, day, hh, mm = m.groups()
    if mon not in _MONTHS:
        raise ValueError("unknown month: " + mon)
    dt = datetime(int(year), _MONTHS[mon], int(day), int(hh), int(mm), tzinfo=timezone.utc)
    return dt.isoformat(timespec="minutes")


def _field(message, label):
    m = re.search(r"^" + re.escape(label) + r":\s*(.+)$", message, re.M)
    if not m:
        raise ValueError("missing field: " + label)
    return m.group(1).strip()


def normalize_alert(record, fetched_at):
    """Map one NOAA alert record to space_events columns. Raises ValueError if it can't be trusted."""
    product = record.get("product_id")
    if product not in PRODUCTS:
        raise ValueError("unmapped product: " + str(product))
    message = record.get("message") or ""
    serial = _field(message, "Serial Number")
    if not serial.isdigit():
        raise ValueError("bad serial number: " + serial)
    issued = parse_noaa_time(_field(message, "Issue Time"))
    event_type, status, evidence = PRODUCTS[product]
    summary_line = ""
    m = re.search(r"^(WARNING|ALERT|WATCH|SUMMARY):\s*(.+)$", message, re.M)
    if m:
        summary_line = m.group(2).strip()
    window_start = window_end = None
    if product in ("K04W", "K05W"):
        window_start = parse_noaa_time(_field(message, "Valid From"))
        end_label = "Now Valid Until" if re.search(r"^Now Valid Until:", message, re.M) else "Valid To"
        window_end = parse_noaa_time(_field(message, end_label))
    # A watch (A20F) gives a per-day forecast with no window: its event time is its issue time.
    return {
        "source": SOURCE,
        "external_id": f"{serial}:{product}",
        "event_type": event_type,
        "title": f"NOAA {product}: {summary_line or event_type}"[:200],
        "summary": " ".join(message.split())[:1000],
        "status": status,
        "event_time": window_start or issued,
        "source_updated_at": issued,
        "fetched_at": fetched_at,
        "source_url": "https://www.swpc.noaa.gov/products/alerts-watches-and-warnings",
        "evidence_type": evidence,
        "confidence": None,
        "location_lat": None,
        "location_lon": None,
        "related_objects": "[]",
        "raw_data": '{"product_id": "%s", "serial": "%s", "window_end": %s}' % (
            product, serial, ('"%s"' % window_end) if window_end else "null"),
    }
