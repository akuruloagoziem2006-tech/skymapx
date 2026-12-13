"""Offline tests for the Launch Library 2 normaliser, using a record shaped like the live API response."""
import copy
import json
import unittest

from space_now.normalizer import normalize_launch
from space_now.validator import launch_problems, parse_utc

SAMPLE = {
    "id": "b0dc988c-ea4a-423f-81b6-6b0fbe7cc17c",
    "url": "https://ll.thespacedevs.com/2.3.0/launches/b0dc988c-ea4a-423f-81b6-6b0fbe7cc17c/",
    "name": "Falcon 9 Block 5 | OneWeb 21",
    "status": {"id": 3, "name": "Launch Successful", "abbrev": "Success"},
    "last_updated": "2026-12-08T02:30:14Z",
    "net": "2026-12-07T15:50:00Z",
    "pad": {"id": 16, "name": "Space Launch Complex 4E", "latitude": 34.632, "longitude": -120.61},
    "launch_service_provider": {"id": 121, "name": "SpaceX"},
    "rocket": {"id": 9266, "configuration": {"id": 164, "full_name": "Falcon 9 Block 5"}},
    "mission": {"id": 7865, "name": "OneWeb 21", "description": "A batch of 32 satellites."},
}
FETCHED = "2026-12-08T03:00:00+00:00"


class NormalizeLaunch(unittest.TestCase):
    def test_settled_launch_maps_all_fields(self):
        row = normalize_launch(SAMPLE, FETCHED)
        self.assertEqual(row["source"], "launch_library_2")
        self.assertEqual(row["external_id"], SAMPLE["id"])
        self.assertEqual(row["event_type"], "rocket_launch")
        self.assertEqual(row["title"], "Falcon 9 Block 5 | OneWeb 21")
        self.assertEqual(row["status"], "completed")
        self.assertEqual(row["evidence_type"], "official_report")
        self.assertEqual(row["event_time"], "2026-12-07T15:50+00:00")
        self.assertEqual(row["source_updated_at"], "2026-12-08T02:30+00:00")
        self.assertEqual(row["fetched_at"], "2026-12-08T03:00+00:00")
        self.assertIsNone(row["confidence"])
        self.assertAlmostEqual(row["location_lat"], 34.632)
        self.assertAlmostEqual(row["location_lon"], -120.61)
        kinds = [r["kind"] for r in json.loads(row["related_objects"])]
        self.assertEqual(kinds, ["rocket", "mission", "pad", "agency"])

    def test_pad_name_is_stored_as_related_object(self):
        row = normalize_launch(SAMPLE, FETCHED)
        pads = [r["name"] for r in json.loads(row["related_objects"]) if r["kind"] == "pad"]
        self.assertEqual(pads, ["Space Launch Complex 4E"])

    def test_scheduled_launch_is_news_report(self):
        rec = copy.deepcopy(SAMPLE)
        rec["status"] = {"abbrev": "Go"}
        row = normalize_launch(rec, FETCHED)
        self.assertEqual(row["status"], "scheduled")
        self.assertEqual(row["evidence_type"], "news_report")

    def test_unknown_status_is_unconfirmed_not_guessed(self):
        rec = copy.deepcopy(SAMPLE)
        rec["status"] = {"abbrev": "Partial Failure"}
        row = normalize_launch(rec, FETCHED)
        self.assertEqual(row["status"], "unconfirmed")
        self.assertEqual(row["evidence_type"], "unconfirmed")

    def test_missing_id_is_rejected(self):
        rec = copy.deepcopy(SAMPLE)
        del rec["id"]
        self.assertIn("missing id", launch_problems(rec))
        with self.assertRaises(ValueError):
            normalize_launch(rec, FETCHED)

    def test_naive_timestamp_is_rejected(self):
        rec = copy.deepcopy(SAMPLE)
        rec["net"] = "2026-12-07T15:50:00"
        self.assertTrue(any("bad net" in p for p in launch_problems(rec)))

    def test_out_of_range_coordinates_are_rejected(self):
        rec = copy.deepcopy(SAMPLE)
        rec["pad"]["latitude"] = 120
        self.assertIn("pad coordinates out of range", launch_problems(rec))

    def test_missing_pad_gives_no_location(self):
        rec = copy.deepcopy(SAMPLE)
        del rec["pad"]
        row = normalize_launch(rec, FETCHED)
        self.assertIsNone(row["location_lat"])
        self.assertIsNone(row["location_lon"])

    def test_parse_utc_converts_offsets_to_utc(self):
        self.assertEqual(parse_utc("2026-12-07T17:50:00+02:00"), "2026-12-07T15:50+00:00")


if __name__ == "__main__":
    unittest.main()
