# Intervals.icu activity heatmap

A GitHub-style calendar heatmap generated from activity summaries collected by
Intervals.icu. It mirrors the public output of the
[original activity-heatmap repository](https://github.com/StheBerga/activity-heatmap),
while using the JSON-based collection pipeline in this repository.

![Activity heatmap dark](activity-heatmap-dark.svg)
![Activity heatmap light](activity-heatmap-light.svg)

### Intervals.icu load

![Intervals.icu load dark](activity-intervals-load-heatmap-dark.svg)
![Intervals.icu load light](activity-intervals-load-heatmap-light.svg)

## What the default heatmap shows

Each square represents one Europe/Rome calendar day. Its intensity reflects
the total timer-active activity duration for that date. Multiple activities
are summed together, and all activity types are included.

- Source field: Intervals.icu icu_recording_time, in seconds.
- Daily values are divided by 3600 and passed to Quilt as decimal hours.
- The displayed range is a rolling 365-calendar-day window, including today.
- The SVG is rendered with Quilt using the project-owned five-color palettes
  and fixed 0.5-hour intensity steps.
- The moving_time API field is not used for this default metric: Intervals.icu
  defines it as time spent moving, whereas icu_recording_time is the recorded
  activity duration with recording gaps longer than 30 seconds removed.

The additional intervals_load metric uses Intervals.icu's icu_training_load
field. Daily values are summed without rescaling and rendered with cumulative
intensity boundaries of 0.5, 25, 50 and 75. Its SVGs use separate filenames,
so the timer-time heatmap remains unchanged. Quilt accepts successive interval
widths, so the renderer receives 0.5,24.5,25,25 to produce those boundaries.

## Architecture

The data collector and heatmap renderer are independent stages:

1. The existing Sync Intervals.icu activities workflow updates
   activities.json and activity_maps.json in the private
   StheBerga/running-heatmap-data repository.
2. On successful completion of that sync workflow, this repository checks out
   only the private activities.json file.
3. The daily aggregator groups records by start_date_local and sums the
   chosen metric. GPS/map data is not read by the heatmap stage.
4. Quilt generates the light and dark SVG files.
5. The SVGs are committed to this public repository. A zero-filled daily
   timer-time JSON summary is separately committed to the private repository
   as data/activity_data_intervals.json.

The existing private data/activity_data.json file is not overwritten. This
allows the original heatmap and the Intervals.icu-based mirror to coexist while
you compare their output.

See [the architecture and privacy notes](docs/ARCHITECTURE.md) and the
[daily JSON contract](docs/JSON_DATA.md).

## Repository secrets

Configure this Actions secret in this repository:

| Secret | Purpose |
| --- | --- |
| DATA_REPO_TOKEN | Fine-grained GitHub token with Contents read/write access to StheBerga/running-heatmap-data |

The workflow uses the automatically provided GITHUB_TOKEN to update SVGs
in this public repository. The private token is used only to read the private
activity dataset and publish the derived daily summary to the private repo.

## Local development

Python 3.11+ is recommended.

Install the collector and renderer dependencies:

~~~bash
python -m pip install -r requirements.txt -r requirements-heatmap.txt
~~~

Run the tests:

~~~bash
python -m unittest discover -s tests -v
~~~

Generate the default timer-time daily dataset and SVG locally:

~~~bash
python -m src.aggregate_activities \
  --input /path/to/activities.json \
  --output-csv /tmp/daily-activities.csv \
  --summary-json /tmp/activity_data_intervals.json \
  --timezone Europe/Rome \
  --metric timer_time

python -m src.render_heatmap /tmp/daily-activities.csv \
  --timezone Europe/Rome \
  --theme stheberga-dark \
  --label "Activity time (hours)" \
  --week-start monday \
  --steps 0.5 \
  --output /tmp/activity-heatmap-dark.svg
~~~

To generate an Intervals.icu-load heatmap locally, use --metric intervals_load
and render with --label "Intervals.icu load" and --steps 0.5,24.5,25,25.
The summary JSON option is available only for timer time.

## Privacy

The private activity dataset contains activity-level metadata. The separate
GPS map dataset contains route coordinates and encoded polylines. Neither is
copied into this public repository. Both timer-time and Intervals.icu-load SVGs are published by the automatic
workflow after a successful sync. The daily summary JSON remains
in the private data repository.
