# Architecture and privacy model

## Repositories

| Repository | Visibility | Responsibility |
| --- | --- | --- |
| StheBerga/activity-heatmap-intervals.icu | Public | Intervals.icu collector, aggregation code, Quilt renderer, tests, workflows, SVG outputs |
| StheBerga/running-heatmap-data | Private | Raw Intervals.icu activity summaries, GPS map records, derived daily summary JSON |

The collector workflow is unchanged. It writes activities.json and
activity_maps.json to the private data repository. The heatmap workflow reads
only activities.json; it does not need to access GPS routes.

## Production pipeline

~~~text
Private running-heatmap-data repository
  data/activities.json
             |
             | sparse checkout (activities.json only)
             v
activity-heatmap-intervals.icu GitHub Actions runner
  validate activity envelope
             |
             v
  group by start_date_local (Europe/Rome)
      |                         |
      v                         v
  sum icu_recording_time    sum icu_training_load
  convert seconds to hours  keep raw load units
      |                         |
      v                         v
  Quilt timer-time          Quilt intervals-load
  steps: 0.5 h              boundaries: 0.5, 25, 50, 75
      |                         |
      +------------+------------+
                   |
                   v
        public light/dark SVGs

Timer-time daily JSON is also written to the private repository as
data/activity_data_intervals.json.
~~~

## Metric definition

The default metric is timer-active activity duration. Intervals.icu exposes
icu_recording_time in seconds and describes it as the total activity time with
recording gaps longer than 30 seconds removed. This is a closer match to the
original heatmap's FIT timer-time metric than the API moving_time field, which
represents time spent moving. The aggregator therefore uses icu_recording_time
and divides the daily sum by 3600 before rendering.

The intervals_load metric sums icu_training_load for each local calendar date
without rescaling. Quilt's steps argument represents successive interval
widths, so the workflow passes [0.5, 24.5, 25, 25] to obtain cumulative
boundaries [0.5, 25, 50, 75]. The first three boundaries separate the four
positive-load colors; 75 is the nominal upper end of the darkest band.

## Workflow coordination

The Generate activity heatmap workflow runs after the Sync Intervals.icu
activities workflow completes successfully on main. This ensures aggregation
uses the latest private JSON commit. It can also be started manually to render
both metrics or either one.

The workflow commits two independent outputs:
- Public: timer-time and Intervals.icu-load light/dark SVGs.
- Private: data/activity_data_intervals.json.

The private summary uses a distinct filename so it cannot overwrite the
original repository's data/activity_data.json while both pipelines are active.

## Privacy boundary

The raw activities JSON, GPS map JSON, and temporary daily CSV are never
committed to the public repository. The heatmap stage checks out only the
activity summary JSON; it does not read or download GPS maps. The derived
daily JSON remains private. The public SVG reveals activity dates and
relative daily duration, as intended.
