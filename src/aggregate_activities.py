#!/usr/bin/env python3
"""Aggregate Intervals.icu activity records into a daily heatmap dataset.

The default metric is timer-active duration from icu_recording_time
(seconds). An optional intervals_load metric uses icu_training_load.
Only the private activities.json file is read; GPS/map data is not needed.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

TIMEZONE = "Europe/Rome"
METRICS = {
    "timer_time": ("icu_recording_time", 3600.0),
    "intervals_load": ("icu_training_load", 1.0),
    # Backwards-compatible alias for earlier CLI usage.
    "training_load": ("icu_training_load", 1.0),
}


def resolve_window(
    timezone_name: str,
    start: date | None = None,
    end: date | None = None,
) -> tuple[date, date]:
    """Resolve the inclusive rolling 365-day window in the requested timezone."""
    if (start is None) != (end is None):
        raise ValueError("Pass both --start and --end, or neither.")

    if start is None:
        try:
            end = datetime.now(ZoneInfo(timezone_name)).date()
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unknown timezone: {timezone_name!r}") from exc
        start = end - timedelta(days=364)

    if start > end:
        raise ValueError("--start must be on or before --end.")
    return start, end


def read_activity_payload(path: Path) -> list[dict]:
    """Read the versioned Intervals.icu activity envelope."""
    if not path.is_file():
        raise FileNotFoundError(f"Activity JSON does not exist: {path}")

    with path.open("r", encoding="utf-8") as handle:
        payload = json.load(handle)

    if not isinstance(payload, dict):
        raise ValueError("Activity JSON must contain a top-level object.")

    activities = payload.get("activities")
    if not isinstance(activities, list):
        raise ValueError("Activity JSON must contain an 'activities' array.")

    if payload.get("activity_count") != len(activities):
        raise ValueError("Activity JSON activity_count does not match its array.")

    return activities


def aggregate_activities(
    activities: list[dict],
    start: date,
    end: date,
    metric: str = "timer_time",
) -> tuple[dict[date, float], int, int]:
    """Sum a metric by Intervals.icu local calendar date.

    Returns daily totals in hours for timer_time or raw load units for
    training_load, plus the number of records skipped for a missing metric and
    the number of records included in the requested date window.
    """
    if metric not in METRICS:
        raise ValueError(f"Unsupported metric: {metric!r}")

    field, divisor = METRICS[metric]
    totals: defaultdict[date, float] = defaultdict(float)
    skipped_missing = 0
    in_window = 0
    seen_ids: set[str] = set()

    for index, activity in enumerate(activities):
        if not isinstance(activity, dict):
            raise ValueError(f"Activity at index {index} is not an object.")

        activity_id = activity.get("id")
        if activity_id is None:
            raise ValueError(f"Activity at index {index} has no id.")
        activity_id = str(activity_id)
        if activity_id in seen_ids:
            raise ValueError(f"Duplicate activity id: {activity_id}")
        seen_ids.add(activity_id)

        local_start = activity.get("start_date_local")
        if not isinstance(local_start, str) or len(local_start) < 10:
            raise ValueError(
                f"Activity {activity_id} has no valid start_date_local value."
            )
        try:
            activity_day = datetime.fromisoformat(local_start).date()
        except ValueError as exc:
            raise ValueError(
                f"Activity {activity_id} has invalid start_date_local: {local_start!r}"
            ) from exc

        if not start <= activity_day <= end:
            continue
        in_window += 1

        raw_value = activity.get(field)
        if raw_value is None:
            skipped_missing += 1
            continue
        if isinstance(raw_value, bool):
            raise ValueError(f"Activity {activity_id} has a boolean {field} value.")

        try:
            value = float(raw_value)
        except (TypeError, ValueError) as exc:
            raise ValueError(
                f"Activity {activity_id} has invalid {field}: {raw_value!r}"
            ) from exc

        if not math.isfinite(value) or value < 0:
            raise ValueError(
                f"Activity {activity_id} has invalid non-finite or negative {field}."
            )

        if value > 0:
            totals[activity_day] += value / divisor

    return dict(totals), skipped_missing, in_window


def write_daily_csv(path: Path, totals: dict[date, float]) -> None:
    """Write positive daily totals in the generic date,value Quilt format."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["date", "value"])
        for day in sorted(totals):
            value = totals[day]
            if value > 0:
                writer.writerow([day.isoformat(), f"{value:.6f}"])


def write_daily_json(
    path: Path,
    totals: dict[date, float],
    start: date,
    end: date,
    timezone_name: str = TIMEZONE,
) -> None:
    """Write a zero-filled timer-time JSON calendar matching the existing schema."""
    days = []
    cursor = start
    while cursor <= end:
        days.append({
            "date": cursor.isoformat(),
            "moving_time": round(totals.get(cursor, 0.0), 6),
        })
        cursor += timedelta(days=1)

    payload = {
        "schema_version": 1,
        "generated_at": datetime.now(timezone.utc).replace(microsecond=0)
        .isoformat().replace("+00:00", "Z"),
        "timezone": timezone_name,
        "window": {"start": start.isoformat(), "end": end.isoformat()},
        "days": days,
    }

    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2, allow_nan=False)
        handle.write("\n")
    temporary.replace(path)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="Private activities.json file.")
    parser.add_argument("--output-csv", type=Path, required=True, help="Daily CSV for Quilt.")
    parser.add_argument("--summary-json", type=Path, help="Optional zero-filled daily JSON output.")
    parser.add_argument("--timezone", default=TIMEZONE)
    parser.add_argument("--start", type=date.fromisoformat)
    parser.add_argument("--end", type=date.fromisoformat)
    parser.add_argument(
        "--metric",
        choices=tuple(METRICS),
        default="timer_time",
        help="timer_time uses icu_recording_time in hours; intervals_load uses icu_training_load.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    try:
        start, end = resolve_window(args.timezone, args.start, args.end)
        if args.summary_json and args.metric != "timer_time":
            raise ValueError("--summary-json is supported only with --metric timer_time.")

        activities = read_activity_payload(args.input)
        totals, skipped_missing, in_window = aggregate_activities(
            activities, start, end, args.metric
        )
        write_daily_csv(args.output_csv, totals)

        if args.summary_json:
            write_daily_json(args.summary_json, totals, start, end, args.timezone)

        print(f"Activities in window: {in_window}")
        print(f"Activities skipped because {METRICS[args.metric][0]} was missing: {skipped_missing}")
        print(f"Active days: {sum(value > 0 for value in totals.values())}")
        print(f"Metric: {args.metric}")
        print(f"Window: {start.isoformat()} to {end.isoformat()} ({args.timezone})")
        print(f"Daily CSV: {args.output_csv}")
        if args.summary_json:
            print(f"Daily JSON: {args.summary_json}")
        return 0
    except (FileNotFoundError, ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
