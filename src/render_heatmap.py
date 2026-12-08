#!/usr/bin/env python3
"""Render a daily Intervals.icu activity summary as a Quilt SVG heatmap.

Input CSV schema: date,value. The aggregator supplies hours for timer_time or
raw Intervals.icu training-load units for training_load.
"""
from __future__ import annotations

import argparse
import csv
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .activity_palette import (
    ACTIVITY_DEFAULT_THEME,
    ACTIVITY_THEMES,
    register_activity_palettes,
)

EXPECTED_COLUMNS = ["date", "value"]
DEFAULT_TIMEZONE = "Europe/Rome"
SUPPORTED_THEMES = (
    *ACTIVITY_THEMES,
    "github",
    "blue",
    "purple",
    "mono",
    "dark",
)


def parse_args() -> argparse.Namespace:
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input_csv", type=Path, help="Daily date,value CSV.")
    parser.add_argument(
        "--output",
        type=Path,
        default=root / "activity-heatmap.svg",
        help="SVG output path.",
    )
    parser.add_argument("--timezone", default=DEFAULT_TIMEZONE)
    parser.add_argument("--theme", default=ACTIVITY_DEFAULT_THEME, choices=SUPPORTED_THEMES)
    parser.add_argument("--label", default="Activity time (hours)")
    parser.add_argument("--week-start", choices=("sunday", "monday"), default="monday")
    parser.add_argument(
        "--steps",
        default="0.5",
        metavar="WIDTH[,WIDTH,WIDTH,WIDTH]",
        help="Positive Quilt step width in metric units, or four comma-separated widths.",
    )
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument("--month-label-font-size", type=float, default=12)
    parser.add_argument("--weekday-label-font-size", type=float, default=12)
    parser.add_argument("--title-font-size", type=float, default=18)
    parser.add_argument("--legend-font-size", type=float, default=12)
    return parser.parse_args()


def resolve_window(args: argparse.Namespace) -> tuple[date, date]:
    if (args.start is None) != (args.end is None):
        raise ValueError("Pass both --start and --end, or neither.")
    if args.start is not None:
        start, end = args.start, args.end
    else:
        try:
            end = datetime.now(ZoneInfo(args.timezone)).date()
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {args.timezone!r}") from exc
        start = end - timedelta(days=364)
    if start > end:
        raise ValueError("--start must be on or before --end.")
    return start, end


def parse_steps(raw: str | None) -> float | tuple[float, float, float, float] | None:
    if raw is None:
        return None
    try:
        values = tuple(float(part.strip()) for part in raw.split(","))
    except ValueError as exc:
        raise ValueError("--steps must contain positive numeric widths.") from exc
    if len(values) not in (1, 4):
        raise ValueError("--steps must be one positive number or exactly four numbers.")
    if any(not math.isfinite(value) or value <= 0 for value in values):
        raise ValueError("--steps values must be finite and greater than zero.")
    return values[0] if len(values) == 1 else values


def validate_daily_csv(path: Path, start: date, end: date) -> int:
    if not path.is_file():
        raise FileNotFoundError(f"Input CSV does not exist: {path}")

    seen: set[date] = set()
    rows_seen = 0
    with path.open("r", newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != EXPECTED_COLUMNS:
            raise ValueError(
                "Daily CSV must contain exactly date,value in that order. "
                f"Found: {reader.fieldnames!r}"
            )
        for line_number, row in enumerate(reader, start=2):
            try:
                day = date.fromisoformat(row["date"])
                value = float(row["value"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"Invalid date or value on CSV line {line_number}.") from exc
            if not math.isfinite(value) or value <= 0:
                raise ValueError(f"Value on CSV line {line_number} must be finite and > 0.")
            if day in seen:
                raise ValueError(f"Duplicate daily record found for {day.isoformat()}.")
            if not start <= day <= end:
                raise ValueError(
                    f"CSV date {day.isoformat()} is outside {start.isoformat()} to {end.isoformat()}."
                )
            seen.add(day)
            rows_seen += 1
    return rows_seen


def render_activity_svg(
    input_csv: Path,
    start: date,
    end: date,
    *,
    theme: str = ACTIVITY_DEFAULT_THEME,
    label: str = "Activity time (hours)",
    week_start: str = "monday",
    steps: str | None = "0.5",
    month_label_font_size: float = 12,
    weekday_label_font_size: float = 12,
    title_font_size: float = 18,
    legend_font_size: float = 12,
) -> str:
    try:
        from habit_heatmap import load_events, render_svg
    except ImportError as exc:
        raise RuntimeError(
            "Quilt is not installed. Install it with "
            "'python -m pip install -r requirements-heatmap.txt'."
        ) from exc

    register_activity_palettes()
    counts = load_events(input_csv, date_col="date", value_col="value")
    return render_svg(
        counts,
        start=start,
        end=end,
        theme=theme,
        label=label,
        week_start=week_start,
        steps=parse_steps(steps),
        month_label_font_size=month_label_font_size,
        weekday_label_font_size=weekday_label_font_size,
        title_font_size=title_font_size,
        legend_font_size=legend_font_size,
    )


def main() -> int:
    args = parse_args()
    try:
        start, end = resolve_window(args)
        input_csv = args.input_csv.expanduser().resolve()
        output_svg = args.output.expanduser().resolve()
        if output_svg.suffix.lower() != ".svg":
            raise ValueError("SVG output path must use the .svg extension.")

        rows = validate_daily_csv(input_csv, start, end)
        svg = render_activity_svg(
            input_csv,
            start,
            end,
            theme=args.theme,
            label=args.label,
            week_start=args.week_start,
            steps=args.steps,
            month_label_font_size=args.month_label_font_size,
            weekday_label_font_size=args.weekday_label_font_size,
            title_font_size=args.title_font_size,
            legend_font_size=args.legend_font_size,
        )
        if "<svg" not in svg[:2048]:
            raise RuntimeError("Quilt did not return a valid SVG document.")

        output_svg.parent.mkdir(parents=True, exist_ok=True)
        output_svg.write_text(svg, encoding="utf-8")
        if not output_svg.is_file() or output_svg.stat().st_size == 0:
            raise RuntimeError(f"Empty SVG output: {output_svg}")

        print(f"Validated daily records: {rows}")
        print(f"Displayed window: {start.isoformat()} to {end.isoformat()} ({args.timezone})")
        print(f"Palette: {args.theme}")
        print(f"Heatmap: {output_svg}")
        return 0
    except (FileNotFoundError, ValueError, RuntimeError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
