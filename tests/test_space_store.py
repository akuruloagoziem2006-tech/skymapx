"""Store tests against the live database. Skipped unless DATABASE_URL is set. Uses source 'test_store'
only, and removes its own rows afterwards. It never touches real provider rows."""
import os
import unittest

from space_now.event_store import record_attempt, upsert_event

HAS_DB = bool(os.environ.get("DATABASE_URL"))


def sample(external_id, title):
    return {"source": "test_store", "external_id": external_id, "event_type": "rocket_launch",
            "title": title, "summary": None, "status": "scheduled", "event_time": "2026-12-07T15:50+00:00",
            "source_updated_at": None, "fetched_at": "2026-12-08T03:00+00:00", "source_url": None,
            "evidence_type": "news_report", "confidence": None, "location_lat": None, "location_lon": None,
            "related_objects": "[]", "raw_data": "{}"}


@unittest.skipUnless(HAS_DB, "DATABASE_URL not set")
class StoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app
        app._extra_schema_5()
        cls.db = app.connect()

    @classmethod
    def tearDownClass(cls):
        cls.db.execute("DELETE FROM space_events WHERE source = ?", ("test_store",))
        cls.db.execute("DELETE FROM space_source_status WHERE source = ?", ("test_store",))
        cls.db.commit()
        cls.db.close()

    def count(self):
        return self.db.execute("SELECT COUNT(*) FROM space_events WHERE source = ?", ("test_store",)).fetchone()[0]

    def test_insert_then_update_does_not_duplicate(self):
        self.assertEqual(upsert_event(self.db, sample("t-1", "First")), "inserted")
        self.assertEqual(upsert_event(self.db, sample("t-1", "Renamed")), "updated")
        self.db.commit()
        self.assertEqual(self.count(), 1)
        title = self.db.execute("SELECT title FROM space_events WHERE source = ? AND external_id = ?",
                                ("test_store", "t-1")).fetchone()[0]
        self.assertEqual(title, "Renamed")

    def test_missing_from_provider_is_kept(self):
        upsert_event(self.db, sample("t-2", "Kept"))
        self.db.commit()
        upsert_event(self.db, sample("t-3", "Other"))
        self.db.commit()
        self.assertGreaterEqual(self.count(), 2)

    def test_failure_increments_and_success_resets(self):
        record_attempt(self.db, "test_store", ok=False, error="timeout")
        record_attempt(self.db, "test_store", ok=False, error="timeout")
        row = self.db.execute("SELECT status, consecutive_failures, last_error FROM space_source_status WHERE source = ?",
                              ("test_store",)).fetchone()
        self.assertEqual((row[0], row[1], row[2]), ("error", 2, "timeout"))
        record_attempt(self.db, "test_store", ok=True, source_updated_at="2026-12-08T02:30+00:00")
        row = self.db.execute("SELECT status, consecutive_failures, last_error FROM space_source_status WHERE source = ?",
                              ("test_store",)).fetchone()
        self.assertEqual((row[0], row[1], row[2]), ("ok", 0, None))


if __name__ == "__main__":
    unittest.main()
