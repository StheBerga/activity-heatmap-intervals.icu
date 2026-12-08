# Daily activity JSON contract

The heatmap workflow writes the default timer-time calendar to
data/activity_data_intervals.json in the private
StheBerga/running-heatmap-data repository. It intentionally retains the
original daily JSON field names and structure, but uses a distinct filename
to avoid overwriting the original pipeline output.

## Example

~~~json
{
  "schema_version": 1,
  "generated_at": "2026-12-08T03:45:00Z",
  "timezone": "Europe/Rome",
  "window": {
    "start": "2025-12-10",
    "end": "2026-12-08"
  },
  "days": [
    {
      "date": "2026-12-08",
      "moving_time": 1.5
    }
  ]
}
~~~

A production file contains exactly 365 entries in days.

## Fields

| Field | Type | Meaning |
| --- | --- | --- |
| schema_version | integer | Contract version; currently 1 |
| generated_at | string | UTC generation timestamp in ISO 8601 format |
| timezone | string | Calendar timezone; Europe/Rome |
| window.start | string | First date in the rolling window (YYYY-MM-DD) |
| window.end | string | Last date in the rolling window (YYYY-MM-DD) |
| days | array | One daily record for every date in the window, inclusive |
| days[].date | string | Europe/Rome calendar date (YYYY-MM-DD) |
| days[].moving_time | number | Total daily timer-active duration in decimal hours |

## Data rules

- The source metric is the sum of activity icu_recording_time values in seconds.
- Intervals.icu local calendar dates are taken from start_date_local.
- Daily totals are divided by 3600 once and stored in decimal hours.
- Every calendar date in the rolling 365-day window is present and ordered.
- Inactive dates have moving_time: 0.
- No activity-level records, GPS coordinates, polylines, heart-rate values, or
  other metrics are included.
- The JSON file remains private.
