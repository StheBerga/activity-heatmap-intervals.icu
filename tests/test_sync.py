import unittest

from src.sync_intervals import activities_due_for_map, map_is_due


class MapRetryTests(unittest.TestCase):
    def test_old_failed_map_is_retried_even_outside_recent_window(self):
        activities = {
            "old-gps": {"id": "old-gps", "stream_types": ["time", "latlng"]},
            "recent-gps": {"id": "recent-gps", "stream_types": ["latlng"]},
            "no-gps": {"id": "no-gps", "stream_types": ["time"]},
        }
        maps = {
            "old-gps": {
                "id": "old-gps",
                "status": "error",
                "attempted_at": "2000-01-01T00:00:00Z",
            },
            "recent-gps": {
                "id": "recent-gps",
                "status": "available",
                "attempted_at": "2999-01-01T00:00:00Z",
            },
            "no-gps": {
                "id": "no-gps",
                "status": "no_gps_stream",
                "attempted_at": "2000-01-01T00:00:00Z",
            },
        }

        due = activities_due_for_map(activities, maps, retry_days=7)

        self.assertEqual([x["id"] for x in due], ["old-gps"])

    def test_successful_map_is_not_re_fetched_even_if_old(self):
        record = {
            "id": "activity",
            "status": "available",
            "attempted_at": "2000-01-01T00:00:00Z",
        }

        self.assertFalse(map_is_due(record, retry_days=7))

    def test_missing_map_is_due(self):
        activities = {
            "missing": {"id": "missing", "stream_types": ["time", "latlng"]}
        }

        due = activities_due_for_map(activities, {}, retry_days=7)

        self.assertEqual([x["id"] for x in due], ["missing"])

    def test_no_gps_activity_is_not_queried_for_a_map(self):
        activities = {
            "indoor": {"id": "indoor", "stream_types": ["time", "watts"]}
        }

        self.assertEqual(activities_due_for_map(activities, {}, retry_days=7), [])

    def test_no_gps_status_is_due_if_activity_now_advertises_gps(self):
        record = {
            "id": "activity",
            "status": "no_gps_stream",
            "attempted_at": "2999-01-01T00:00:00Z",
        }

        self.assertTrue(map_is_due(record, retry_days=7))


if __name__ == "__main__":
    unittest.main()
