"""Offline tests for the NOAA alert normaliser, using the message format from the live feed."""
import copy
import unittest

from space_now.noaa_alerts import normalize_alert, parse_noaa_time

WARNING = {
    "product_id": "K04W",
    "issue_datetime": "2026-12-15 10:06:26.887",
    "message": ("Space Weather Message Code: WARK04\r\nSerial Number: 5465\r\n"
                "Issue Time: 2026 Dec 15 1006 UTC\r\n\r\nWARNING: Geomagnetic K-index of 4 expected\n"
                "Valid From: 2026 Dec 15 1006 UTC\nValid To: 2026 Dec 15 1500 UTC\n"
                "Warning Conditions: Onset\n"),
}
FETCHED = "2026-12-15T10:10+00:00"


class ParseTimes(unittest.TestCase):
    def test_noaa_time_becomes_utc_iso(self):
        self.assertEqual(parse_noaa_time("2026 Dec 15 1006 UTC"), "2026-12-15T10:06+00:00")

    def test_bad_time_is_rejected(self):
        with self.assertRaises(ValueError):
            parse_noaa_time("15/12/2026 10:06")


class NormalizeAlert(unittest.TestCase):
    def test_warning_is_a_prediction_with_a_window(self):
        row = normalize_alert(WARNING, FETCHED)
        self.assertEqual(row["external_id"], "5465:K04W")
        self.assertEqual(row["event_type"], "geomagnetic_storm")
        self.assertEqual(row["status"], "scheduled")
        self.assertEqual(row["evidence_type"], "predicted")
        self.assertEqual(row["event_time"], "2026-12-15T10:06+00:00")
        self.assertEqual(row["source_updated_at"], "2026-12-15T10:06+00:00")
        self.assertIn("window_end", row["raw_data"])
        self.assertIn("2026-12-15T15:00+00:00", row["raw_data"])

    def test_extended_warning_with_now_valid_until(self):
        rec = {"product_id": "K04W", "issue_datetime": "2026-12-04 23:13:00",
               "message": ("Serial Number: 5461\nIssue Time: 2026 Dec 04 2313 UTC\n"
                           "EXTENDED WARNING: Geomagnetic K-index of 4 expected\n"
                           "Valid From: 2026 Dec 04 0429 UTC\n"
                           "Now Valid Until: 2026 Dec 05 1200 UTC\n")}
        row = normalize_alert(rec, FETCHED)
        self.assertEqual(row["external_id"], "5461:K04W")
        self.assertEqual(row["event_time"], "2026-12-04T04:29+00:00")
        self.assertIn("2026-12-05T12:00+00:00", row["raw_data"])

    def test_watch_without_window_is_accepted_as_a_forecast(self):
        rec = {"product_id": "A20F", "issue_datetime": "2026-12-02 17:03:10",
               "message": ("Serial Number: 1142\nIssue Time: 2026 Dec 02 1703 UTC\n"
                           "WATCH: Geomagnetic Storm Category G1 Predicted\n"
                           "Dec 04:  G1 (Minor)   Dec 05:  G1 (Minor)\n")}
        row = normalize_alert(rec, FETCHED)
        self.assertEqual(row["status"], "scheduled")
        self.assertEqual(row["evidence_type"], "predicted")
        self.assertEqual(row["event_time"], "2026-12-02T17:03+00:00")

    def test_observed_alert_is_completed_official(self):
        rec = copy.deepcopy(WARNING)
        rec["product_id"] = "K04A"
        row = normalize_alert(rec, FETCHED)
        self.assertEqual(row["status"], "completed")
        self.assertEqual(row["evidence_type"], "official_report")

    def test_radiation_alert_is_celestial_event(self):
        rec = copy.deepcopy(WARNING)
        rec["product_id"] = "EF3A"
        self.assertEqual(normalize_alert(rec, FETCHED)["event_type"], "celestial_event")

    def test_unmapped_product_is_rejected(self):
        rec = copy.deepcopy(WARNING)
        rec["product_id"] = "ZZZZ"
        with self.assertRaises(ValueError):
            normalize_alert(rec, FETCHED)

    def test_missing_serial_is_rejected(self):
        rec = copy.deepcopy(WARNING)
        rec["message"] = rec["message"].replace("Serial Number: 5465", "")
        with self.assertRaises(ValueError):
            normalize_alert(rec, FETCHED)


if __name__ == "__main__":
    unittest.main()
