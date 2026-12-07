# Intervals.icu activity data sync

A small, API-first collector for Intervals.icu activity summaries and route maps.

The workflow writes activity-level JSON datasets to the private
[`StheBerga/running-heatmap-data`](https://github.com/StheBerga/running-heatmap-data)
repository. It does not publish personal activity data in this repository.

## Data flow

1. Retrieve activity summaries from the Intervals.icu API, in monthly date windows.
2. Upsert activities by Intervals.icu activity ID.
3. Retrieve maps for activities whose `stream_types` include `latlng`.
4. Store map status separately from activity metadata.
5. Commit the JSON datasets to the private data repository.

## Output files

The private data repository receives:

- `data/activities.json`: original activity summary fields returned by Intervals.icu,
  wrapped in a versioned dataset envelope.
- `data/activity_maps.json`: route polyline and start/end coordinates keyed by
  activity ID, with retrieval status and timestamps.

The collector preserves API field names, values, booleans, nulls and units. It
does not convert distances, rewrite flags, or derive heatmap-specific daily
aggregates. Consumers can derive their own daily summaries.

## Initial configuration

Add these Actions repository secrets to this repository:

- `INTERVALS_API_KEY`: your Intervals.icu API key.
- `DATA_REPO_TOKEN`: a fine-grained GitHub token with **Contents: Read and write**
  access to `StheBerga/running-heatmap-data`.

The workflow defaults to collecting activities from `2025-01-01`. Change
`OLDEST_DATE` in the workflow if you want a different starting date.

The workflow uses `Europe/Rome` as the dataset timezone metadata. API activity
records themselves are retained unchanged.

## Run locally

Python 3.11+ is recommended.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

export INTERVALS_API_KEY="your-api-key"
python -m src.sync_intervals --data-dir ./data --oldest 2025-01-01
```

The local run writes `activities.json` and `activity_maps.json` into `./data`.
It never commits or uploads them.

## Scheduling

The GitHub Actions workflow runs daily and can also be started manually.
Manual runs accept an optional oldest date for backfills.

## Privacy

This repository contains collection code only. Activity summaries, GPS
coordinates and route polylines belong in the private data repository. Never
commit API keys, personal activity JSON, or map data here.
