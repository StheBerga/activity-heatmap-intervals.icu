# Intervals.icu activity data sync

A Python collector for Intervals.icu activity summaries and route maps. The
collector code lives here; activity-level data and GPS-derived route data are
written only to the private
[StheBerga/running-heatmap-data](https://github.com/StheBerga/running-heatmap-data)
repository.

## Data flow

1. Query the Intervals.icu activity endpoint in monthly date windows.
2. Upsert activity records by their Intervals.icu `id`.
3. For activities whose `stream_types` contains `latlng`, query the activity
   map endpoint and encode its coordinates as a Google encoded polyline.
4. Save map retrieval status separately, so a failed map request can be retried
   without re-downloading every successful route.
5. Commit both JSON datasets to the private data repository.

The collector preserves activity summary fields as returned by Intervals.icu:
field names, values, booleans, nulls and units are not normalised or converted.
It does not calculate heatmap-specific daily summaries.

## Private output datasets

The workflow writes these files under `data/` in the private repository.

### `activities.json`

A versioned envelope containing:
- `schema_version`, `source`, `generated_at`, `timezone` and the sync
  `window`;
- `activity_count`;
- `activities`, the original API activity objects.

Activities are keyed by `id` during upsert and emitted in chronological order.
Records outside the requested sync window are retained.

### `activity_maps.json`

A separate collection keyed by activity `id`. Each map record includes:
- `status`: `available`, `empty_map`, `error` or `no_gps_stream`;
- `attempted_at` and `point_count`;
- `start_latlng`, `end_latlng` and `summary_polyline` when available.

Maps with status `available` are retained and are not downloaded again.
Missing maps and failed/empty map requests are eligible for retry after seven
days. The retry scan covers the complete retained activity history, not only
the most recent activity-query window. An activity previously marked as having
no GPS stream is checked again if a refreshed activity record later advertises
`latlng`.

GPS coordinates and polylines are personal activity data: keep the destination
repository private.

## First run

Add these **Actions secrets** to this repository:

| Secret | Purpose |
| --- | --- |
| `INTERVALS_API_KEY` | Intervals.icu API key |
| `DATA_REPO_TOKEN` | Fine-grained GitHub token with Contents read/write access to `StheBerga/running-heatmap-data` |

Then open **Actions → Sync Intervals.icu activities → Run workflow** and keep
the default oldest date (`2025-01-01`) for the initial backfill. The backfill
queries one calendar month at a time to avoid relying on a single large API
response.

Scheduled runs execute daily and query a rolling 30-day window. Existing
activity IDs are updated in place; records older than the rolling window remain
in the dataset.

## Run locally

Python 3.11+ is recommended.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export INTERVALS_API_KEY="your-api-key"
python -m src.sync_intervals --data-dir ./data --oldest 2025-01-01
```

Local runs only write JSON files into the selected data directory. They do not
commit or upload data.

Run the unit tests with:

```bash
python -m unittest discover -s tests -v
```

## Repository structure

```text
src/
  sync_intervals.py
tests/
  test_polyline.py
  test_sync.py
.github/
  workflows/
    sync_activities.yml
requirements.txt
```

## Privacy boundary

This repository contains code only. Never commit API keys, activity-level
metadata, GPS coordinates, or route polylines here. The private data repository
is the sole storage destination for those datasets.
