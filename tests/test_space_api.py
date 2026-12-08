"""Offline tests for the freshness labels. No database or network access."""
import unittest

from space_now.api import source_label


class FreshnessLabels(unittest.TestCase):
    def test_error_status_always_reports_error(self):
        self.assertEqual(source_label("error", 5, 30), "error")

    def test_never_collected(self):
        self.assertEqual(source_label("ok", None, 30), "never_collected")

    def test_recent_is_current(self):
        self.assertEqual(source_label("ok", 20, 30), "current")

    def test_beyond_twice_cadence_is_stale(self):
        self.assertEqual(source_label("ok", 61, 30), "stale")

    def test_no_cadence_is_not_judged(self):
        self.assertEqual(source_label("ok", 500, None), "no_cadence_set")


if __name__ == "__main__":
    unittest.main()
