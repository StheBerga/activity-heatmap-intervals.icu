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
  sum icu_recording_time (seconds)
  convert to decimal hours
             |
             v
  daily date,value CSV (temporary)
             |
        +----+----+
        |         |
        v         v
   Quilt light  Quilt dark
        |         |
        v         v
   public SVGs in activity-heatmap-intervals.icu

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

The optional training_load metric sums icu_training_load for each local
calendar date. It is not part of the automatic daily workflow; it can be
selected from the workflow_dispatch input for comparison.

## Workflow coordination

The Generate activity heatmap workflow runs after the Sync Intervals.icu
activities workflow completes successfully on main. This ensures aggregation
uses the latest private JSON commit. It can also be started manually.

The workflow commits two independent outputs:
- Public: activity-heatmap-light.svg and activity-heatmap-dark.svg.
- Private: data/activity_data_intervals.json.

The private summary uses a distinct filename so it cannot overwrite the
original repository's data/activity_data.json while both pipelines are active.

## Privacy boundary

The raw activities JSON, GPS map JSON, and temporary daily CSV are never
committed to the public repository. The heatmap stage checks out only the
activity summary JSON; it does not read or download GPS maps. The derived
daily JSON remains private. The public SVG reveals activity dates and
relative daily duration, as intended.
