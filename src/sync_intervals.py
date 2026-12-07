#!/usr/bin/env python3
"""Intervals.icu activity and route-map synchroniser."""
from __future__ import annotations

import argparse
import json
import logging
import os
import time
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import quote

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

API = "https://intervals.icu/api/v1"
TZ = "Europe/Rome"
LOG = logging.getLogger("activity_sync")


def now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def windows(start, end):
    cursor = start
    while cursor <= end:
        next_month = date(cursor.year + (cursor.month == 12), cursor.month % 12 + 1, 1)
        last = min(end, next_month - timedelta(days=1))
        yield cursor, last
        cursor = last + timedelta(days=1)


def session_for(key):
    s = requests.Session()
    s.auth = ("API_KEY", key)
    s.headers["Accept"] = "application/json"
    retry = Retry(total=5, connect=5, read=5, status=5, backoff_factor=1,
                  status_forcelist=(429, 500, 502, 503, 504),
                  allowed_methods=frozenset(["GET"]), respect_retry_after_header=True)
    adapter = HTTPAdapter(max_retries=retry)
    s.mount("https://", adapter)
    return s


def get_json(session, endpoint, params=None):
    response = session.get(API + endpoint, params=params, timeout=(15, 120))
    response.raise_for_status()
    return response.json()


def load_records(path, key):
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        payload = json.load(f)
    records = payload if isinstance(payload, list) else payload.get(key, [])
    if not isinstance(records, list):
        raise ValueError(f"{path}: expected '{key}' to be an array")
    return {str(x["id"]): x for x in records if isinstance(x, dict) and x.get("id") is not None}


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2, allow_nan=False)
        f.write("\n")
    tmp.replace(path)


def encode_polyline(points):
    out, prev_lat, prev_lon = [], 0, 0

    def enc(n):
        n = ~(n << 1) if n < 0 else n << 1
        chars = []
        while n >= 0x20:
            chars.append(chr((0x20 | (n & 0x1f)) + 63))
            n >>= 5
        chars.append(chr(n + 63))
        return "".join(chars)

    for lat, lon in points:
        lat, lon = round(lat * 1e5), round(lon * 1e5)
        out.extend((enc(lat - prev_lat), enc(lon - prev_lon)))
        prev_lat, prev_lon = lat, lon
    return "".join(out)


def extract_coordinates(payload):
    raw = payload.get("latlngs", []) if isinstance(payload, dict) else []
    result = []
    for p in raw if isinstance(raw, list) else []:
        if not isinstance(p, (list, tuple)) or len(p) < 2:
            continue
        try:
            lat, lon = float(p[0]), float(p[1])
        except (TypeError, ValueError):
            continue
        if -90 <= lat <= 90 and -180 <= lon <= 180:
            result.append((lat, lon))
    return result


def map_is_due(record, retry_days):
    if record is None:
        return True
    if record.get("status") == "no_gps_stream":
        return True
    # Successful route data is immutable unless the activity's GPS stream
    # metadata changes; avoid repeatedly downloading large maps.
    if record.get("status") == "available":
        return False
    attempted = record.get("attempted_at")
    if not attempted:
        return True
    try:
        when = datetime.fromisoformat(attempted.replace("Z", "+00:00"))
        return datetime.now(timezone.utc) - when >= timedelta(days=retry_days)
    except ValueError:
        return True


def activities_due_for_map(activities, maps, retry_days):
    """Return all retained GPS-capable activities whose map is missing or due."""
    due = []
    for activity in activities.values():
        if "latlng" not in (activity.get("stream_types") or []):
            continue
        activity_id = str(activity["id"])
        if map_is_due(maps.get(activity_id), retry_days):
            due.append(activity)
    return due


def fetch_map(session, activity_id):
    stamp = now()
    try:
        data = get_json(session, f"/activity/{quote(activity_id, safe='')}/map")
        points = extract_coordinates(data)
        if len(points) < 2:
            return {"id": activity_id, "status": "empty_map", "attempted_at": stamp,
                    "point_count": len(points), "start_latlng": None,
                    "end_latlng": None, "summary_polyline": None}
        return {"id": activity_id, "status": "available", "attempted_at": stamp,
                "point_count": len(points), "start_latlng": list(points[0]),
                "end_latlng": list(points[-1]), "summary_polyline": encode_polyline(points)}
    except requests.RequestException as exc:
        LOG.warning("Map request failed for %s: %s", activity_id, exc)
        return {"id": activity_id, "status": "error", "attempted_at": stamp,
                "error": str(exc)[:500], "point_count": 0, "start_latlng": None,
                "end_latlng": None, "summary_polyline": None}


def sync(data_dir, oldest, newest, retry_days):
    key = os.environ.get("INTERVALS_API_KEY")
    if not key:
        raise RuntimeError("Missing INTERVALS_API_KEY")
    activities_path = data_dir / "activities.json"
    maps_path = data_dir / "activity_maps.json"
    activities = load_records(activities_path, "activities")
    maps = load_records(maps_path, "maps")
    session = session_for(key)

    fetched = {}
    ranges = list(windows(oldest, newest))
    for i, (start, end) in enumerate(ranges, 1):
        LOG.info("Activity query %s to %s (%d/%d)", start, end, i, len(ranges))
        batch = get_json(session, "/athlete/0/activities",
                         {"oldest": start.isoformat(), "newest": end.isoformat()})
        if not isinstance(batch, list):
            raise ValueError(f"Expected activity array for {start}..{end}")
        for item in batch:
            if isinstance(item, dict) and item.get("id") is not None:
                fetched[str(item["id"])] = item

    activities.update(fetched)
    eligible = [a for a in fetched.values() if "latlng" in (a.get("stream_types") or [])]
    due_maps = activities_due_for_map(activities, maps, retry_days)
    LOG.info(
        "Fetched %d activities; %d advertise latlng GPS streams; %d maps due "
        "for retrieval/retry across the retained dataset",
        len(fetched), len(eligible), len(due_maps)
    )

    # Retry maps for the complete retained activity collection, not only the
    # most recent activity-query window. This allows old failed requests to
    # recover on a later scheduled run.
    for activity in due_maps:
        aid = str(activity["id"])
        maps[aid] = fetch_map(session, aid)
        time.sleep(0.12)

    # Keep one explicit map-status record for every activity, including
    # activities that have never advertised GPS coordinates.
    for activity in activities.values():
        aid = str(activity["id"])
        if "latlng" not in (activity.get("stream_types") or []) and aid not in maps:
            maps[aid] = {"id": aid, "status": "no_gps_stream", "attempted_at": now(),
                         "point_count": 0, "start_latlng": None, "end_latlng": None,
                         "summary_polyline": None}

    ordered = sorted(activities.values(),
                     key=lambda a: (a.get("start_date") or a.get("start_date_local") or "", str(a.get("id"))))
    generated = now()
    save(activities_path, {"schema_version": 1, "source": "Intervals.icu",
          "generated_at": generated, "timezone": TZ,
          "window": {"start": oldest.isoformat(), "end": newest.isoformat()},
          "activity_count": len(ordered), "activities": ordered})
    map_list = sorted(maps.values(), key=lambda x: str(x.get("id")))
    save(maps_path, {"schema_version": 1, "source": "Intervals.icu",
          "generated_at": generated, "map_count": len(map_list), "maps": map_list})
    LOG.info("Saved %d activity records and %d map records", len(ordered), len(map_list))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--oldest", default="2025-01-01")
    parser.add_argument("--newest", default=date.today().isoformat())
    parser.add_argument("--retry-days", type=int, default=7)
    args = parser.parse_args()
    start, end = date.fromisoformat(args.oldest), date.fromisoformat(args.newest)
    if start > end or args.retry_days < 0:
        parser.error("Invalid date range or retry interval")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    sync(args.data_dir, start, end, args.retry_days)


if __name__ == "__main__":
    main()
