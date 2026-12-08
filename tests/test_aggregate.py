"""Unit tests for Intervals.icu daily aggregation."""
import csv
import json
import tempfile
import unittest
from datetime import date
from pathlib import Path

from src.aggregate_activities import (
    aggregate_activities,
    read_activity_payload,
    resolve_window,
    write_daily_csv,
    write_daily_json,
)


class AggregateActivitiesTests(unittest.TestCase):
    def setUp(self):
        self.activities = [
            {
                "id": "a",
                "start_date_local": "2026-12-01T08:00:00",
                "icu_recording_time": 1800,
                "moving_time": 1500,
                "icu_training_load": 20,
            },
            {
                "id": "b",
                "start_date_local": "2026-12-01T17:00:00",
                "icu_recording_time": 3600,
                "moving_time": 3000,
                "icu_training_load": 35,
            },
            {
                "id": "c",
                "start_date_local": "2026-12-02T07:00:00",
                "icu_recording_time": 900,
                "moving_time": 800,
                "icu_training_load": None,
            },
            {
                "id": "outside",
                "start_date_local": "2025-12-01T07:00:00",
                "icu_recording_time": 7200,
                "icu_training_load": 90,
            },
        ]

    def test_timer_time_uses_recording_time_and_local_date(self):
        totals, skipped, in_window = aggregate_activities(
            self.activities, date(2026, 12, 1), date(2026, 12, 2), "timer_time"
        )
        self.assertAlmostEqual(totals[date(2026, 12, 1)], 1.5)
        self.assertAlmostEqual(totals[date(2026, 12, 2)], 0.25)
        self.assertEqual(skipped, 0)
        self.assertEqual(in_window, 3)

    def test_training_load_is_summed_and_missing_values_are_skipped(self):
        totals, skipped, in_window = aggregate_activities(
            self.activities, date(2026, 12, 1), date(2026, 12, 2), "training_load"
        )
        self.assertEqual(totals[date(2026, 12, 1)], 55)
        self.assertNotIn(date(2026, 12, 2), totals)
        self.assertEqual(skipped, 1)
        self.assertEqual(in_window, 3)

    def test_intervals_load_is_summed_and_missing_values_are_skipped(self):
        totals, skipped, in_window = aggregate_activities(
            self.activities, date(2026, 12, 1), date(2026, 12, 2), "intervals_load"
        )
        self.assertEqual(totals[date(2026, 12, 1)], 55)
        self.assertNotIn(date(2026, 12, 2), totals)
        self.assertEqual(skipped, 1)
        self.assertEqual(in_window, 3)

    def test_training_load_alias_remains_compatible(self):
        totals, skipped, in_window = aggregate_activities(
            self.activities, date(2026, 12, 1), date(2026, 12, 2), "training_load"
        )
        self.assertEqual(totals[date(2026, 12, 1)], 55)
        self.assertEqual((skipped, in_window), (1, 3))

    def test_duplicate_activity_ids_are_rejected(self):
        duplicate = self.activities + [self.activities[0]]
        with self.assertRaisesRegex(ValueError, "Duplicate activity id"):
            aggregate_activities(
                duplicate, date(2026, 12, 1), date(2026, 12, 2), "timer_time"
            )

    def test_daily_csv_has_generic_quilt_columns_and_only_active_days(self):
        totals = {date(2026, 12, 1): 1.5, date(2026, 12, 2): 0.0}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "daily.csv"
            write_daily_csv(path, totals)
            with path.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
            self.assertEqual(rows, [{"date": "2026-12-01", "value": "1.500000"}])

    def test_daily_json_is_zero_filled_and_keeps_legacy_field_name(self):
        totals = {date(2026, 12, 1): 1.5}
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "summary.json"
            write_daily_json(path, totals, date(2026, 12, 1), date(2026, 12, 3))
            payload = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(payload["schema_version"], 1)
        self.assertEqual(
            payload["days"],
            [
                {"date": "2026-12-01", "moving_time": 1.5},
                {"date": "2026-12-02", "moving_time": 0.0},
                {"date": "2026-12-03", "moving_time": 0.0},
            ],
        )

    def test_activity_payload_count_is_validated(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "activities.json"
            path.write_text(
                json.dumps({"activity_count": 1, "activities": [{"id": "a"}]}),
                encoding="utf-8",
            )
            self.assertEqual(len(read_activity_payload(path)), 1)
            path.write_text(
                json.dumps({"activity_count": 2, "activities": [{"id": "a"}]}),
                encoding="utf-8",
            )
            with self.assertRaisesRegex(ValueError, "activity_count"):
                read_activity_payload(path)

    def test_default_window_is_365_days(self):
        start, end = resolve_window("Europe/Rome")
        self.assertEqual((end - start).days + 1, 365)

    def test_partial_window_is_rejected(self):
        with self.assertRaisesRegex(ValueError, "Pass both"):
            resolve_window("Europe/Rome", date(2026, 1, 1), None)


if __name__ == "__main__":
    unittest.main()
