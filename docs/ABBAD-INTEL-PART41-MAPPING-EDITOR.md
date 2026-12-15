# Mapping Editor — PART41

## Overview
The JSON Source Management UI includes a field mapping editor that lets operators define how raw
JSON payloads map to the system's canonical fields, per category.

## Supported Target Fields by Category

### news
`title`, `summary`, `url`, `author`, `published_at`, `content`

### events
`title`, `description`, `start_time`, `end_time`, `location_name`, `latitude`, `longitude`

### social
`text`, `author`, `platform`, `external_id`, `posted_at`, `url`

### geolocation
`name`, `country`, `region`, `latitude`, `longitude`, `feature_type`

### cameras
`name`, `stream_url`, `snapshot_url`, `latitude`, `longitude`, `camera_type`, `status`

### satellites
`name`, `satellite`, `sensor`, `acquisition_time`, `cloud_cover`, `thumbnail_url`

### maritime
`vessel_name`, `mmsi`, `imo`, `latitude`, `longitude`, `speed_knots`, `heading`, `timestamp`

### aviation
`callsign`, `icao24`, `latitude`, `longitude`, `altitude`, `velocity`, `heading`, `timestamp`

### disasters
`title`, `description`, `severity`, `latitude`, `longitude`, `event_time`, `alert_level`

### weather
`station_name`, `temperature`, `humidity`, `wind_speed`, `pressure`, `observed_at`

### environment
`name`, `parameter`, `value`, `unit`, `latitude`, `longitude`, `measured_at`

### other
Any target field name (passthrough mode)

## Mapping Transforms

| Transform | Description |
|---|---|
| `iso8601` | Parse date-time string to ISO 8601 UTC |
| `float` | Convert string/int to float |
| `int` | Convert string/float to int |
| `strip` | Trim whitespace from strings |
| `null` (passthrough) | No transformation, value as-is |

## Required Flag
When `required` is true, the connector rejects records missing that mapped field and logs a warning.
Required fields are validated at collection time, not at save time.

## Record Path
Operators specify `record_path` (e.g. `$.items`) to locate the array of records inside the
response envelope. The connector supports:
- `[*]` wildcard (e.g. `$.data[*].items`)
- Nested paths (e.g. `$.results.features`)
- Direct array root (`$`)

## Known Limitations
- Target field validation is advisory in the UI; backend enforces per-category schemas.
- Mapping changes take effect on next collection run; existing records are not re-mapped.
- `auth_config` transforms are applied before request; secrets are never echoed in preview output.
- The sample JSON preview in the UI is local-only and never sent to the server.