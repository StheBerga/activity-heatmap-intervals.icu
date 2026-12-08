"""Offline validation tests for the Quilt rendering wrapper."""
import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from src.activity_palette import (
    ACTIVITY_DEFAULT_THEME,
    ACTIVITY_THEMES,
    validate_activity_palettes,
)
from src.render_heatmap import parse_args, parse_steps, validate_daily_csv


class RenderHeatmapTests(unittest.TestCase):
    def test_accepts_daily_date_value_csv(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "daily.csv"
            with path.open("w", newline="", encoding="utf-8") as handle:
                writer = csv.writer(handle)
                writer.writerow(["date", "value"])
                writer.writerow(["2026-12-01", "1.5"])
                writer.writerow(["2026-12-02", "0.25"])
            self.assertEqual(
                validate_daily_csv(path, date(2026, 12, 1), date(2026, 12, 2)),
                2,
            )

    def test_rejects_duplicate_dates(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "daily.csv"
            path.write_text(
                "date,value\n2026-12-01,1\n2026-12-01,2\n", encoding="utf-8"
            )
            with self.assertRaisesRegex(ValueError, "Duplicate daily record"):
                validate_daily_csv(path, date(2026, 12, 1), date(2026, 12, 1))

    def test_rejects_non_positive_values(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "daily.csv"
            path.write_text("date,value\n2026-12-01,0\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "must be finite and > 0"):
                validate_daily_csv(path, date(2026, 12, 1), date(2026, 12, 1))

    def test_rejects_dates_outside_window(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "daily.csv"
            path.write_text("date,value\n2026-11-30,1\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "outside"):
                validate_daily_csv(path, date(2026, 12, 1), date(2026, 12, 2))

    def test_steps_accept_one_or_four_positive_widths(self):
        self.assertEqual(parse_steps("0.5"), 0.5)
        self.assertEqual(parse_steps("0.5,1,1.5,2"), (0.5, 1.0, 1.5, 2.0))
        self.assertIsNone(parse_steps(None))
        with self.assertRaisesRegex(ValueError, "exactly four"):
            parse_steps("1,2")
        with self.assertRaisesRegex(ValueError, "greater than zero"):
            parse_steps("0")

    def test_palettes_have_five_valid_colors(self):
        validate_activity_palettes()
        self.assertEqual(len(ACTIVITY_THEMES), 2)
        for palette in ACTIVITY_THEMES.values():
            self.assertEqual(len(palette), 5)
            for color in palette:
                self.assertRegex(color, r"^#[0-9a-fA-F]{6}$")

    def test_default_theme_is_project_palette(self):
        with patch("sys.argv", ["render_heatmap.py", "daily.csv"]):
            args = parse_args()
        self.assertEqual(args.theme, ACTIVITY_DEFAULT_THEME)


if __name__ == "__main__":
    unittest.main()
