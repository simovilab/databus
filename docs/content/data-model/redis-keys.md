---
icon: lucide/key
---

# Redis keys

`state` (Redis) holds the live state of the system. This page lists every key and its fields.

Run keys are defined in `backend/runs/domain/telemetry/keys.py`. Each telemetry hash also has a module next to it that checks values strictly on write and reads them leniently. A bad value is rejected on the way in, and a missing one only leaves a field out of the feed.

## Vehicle keys

| Key | Type | Written by | Holds |
| --- | --- | --- | --- |
| `vehicle:<id>:position` | hash | MQTT consumer | Last position |
| `vehicle:<id>:occupancy` | hash | MQTT consumer | Last occupancy |
| `vehicle:<id>:metadata` | hash | `create-run` | `id`, `label`, `license_plate`, `wheelchair_accessible` |
| `vehicle:<id>:current_run` | string | `create-run` | Run ID assigned to the vehicle |

The consumer drops messages from a vehicle with no `current_run`.

## Assignment keys

| Key | Type | Holds |
| --- | --- | --- |
| `operator:<id>:current_run` | string | Run ID assigned to the operator |
| `trip:<trip_id>:current_run` | string | Run ID assigned to the trip |

They stop one vehicle, operator or trip from being used by two runs. All three `current_run` keys are deleted when the run ends.

## Run keys

| Key | Type | Written by | Holds |
| --- | --- | --- | --- |
| `run:<id>` | hash | Lifecycle actions | The run: trip, vehicle, operator and state |
| `run:<id>:trip` | hash | Lifecycle actions | GTFS Realtime trip descriptor |
| `run:<id>:vehicle_stop_status` | hash | Map matching | Where the vehicle is relative to a stop |
| `run:<id>:stop_time_updates` | string (JSON) | ETA step | Predicted arrivals. Expires after 60 s |
| `run:<id>:congestion_level` | hash | Nothing yet | Reserved |
| `runs:last_seen:<id>` | string | MQTT consumer | Time of the last message (ISO 8601) |

These keys are deleted when the run is completed, cancelled, interrupted, short-turned or loses its signal for too long.

## Run sets

| Key | Contains | Used by |
| --- | --- | --- |
| `runs:tracking` | Runs that have sent telemetry | Silent run scan |
| `runs:in_progress` | Runs in `In Progress` or `No Signal` | Feed builders |

A run in `No Signal` stays in both sets. Its old position is filtered out of VehiclePositions by [age](../architecture/publishing.md).

## Fields

### `run:<id>`

`run_id`, `route_id`, `trip_id`, `direction_id`, `shape_id`, `schedule_relationship`, `start_date` (`YYYYMMDD`), `start_time` (`HH:MM:SS`), `vehicle`, `operator`, `run_lifecycle_state`.

### `run:<id>:trip`

`trip_id`, `route_id`, `direction_id`, `schedule_relationship`, `start_date`, `start_time`.

### `vehicle:<id>:position`

| Field | Type | Required |
| --- | --- | --- |
| `latitude`, `longitude` | float, WGS 84 degrees | Yes |
| `bearing` | float, degrees from north | |
| `speed` | float, m/s | |
| `odometer` | float, meters | |
| `timestamp` | int, Unix seconds | |

### `vehicle:<id>:occupancy`

| Field | Type | Required |
| --- | --- | --- |
| `occupancy_status` | GTFS OccupancyStatus | Yes |
| `occupancy_percentage` | int | |
| `occupancy_count` | int. Not published in the feed | |

The server ignores the status sent by the device and computes it from the percentage.

| Percentage | `occupancy_status` |
| --- | --- |
| none | `NO_DATA_AVAILABLE` |
| below 20 | `MANY_SEATS_AVAILABLE` |
| below 50 | `FEW_SEATS_AVAILABLE` |
| below 80 | `STANDING_ROOM_ONLY` |
| 80 or more | `FULL` |

### `run:<id>:vehicle_stop_status`

| Field | Type | Required |
| --- | --- | --- |
| `current_status` | `INCOMING_AT`, `STOPPED_AT` or `IN_TRANSIT_TO` | Yes |
| `current_stop_sequence` | int | |
| `stop_id` | string | |

### `run:<id>:stop_time_updates`

Read it with `GET`, not `HGETALL`. All fields are required.

```json
[{"stop_sequence": 42, "stop_id": "STOP_ID", "arrival_time": 1718800000,
  "departure_time": 1718800000, "uncertainty": 60}]
```

Times are Unix seconds. `departure_time` currently equals `arrival_time`.

### `run:<id>:congestion_level`

`congestion_level`, one of `UNKNOWN_CONGESTION_LEVEL`, `RUNNING_SMOOTHLY`, `STOP_AND_GO`, `CONGESTION`, `SEVERE_CONGESTION`.

## Ops keys

The `ops` app uses these for the [operations snapshot](../interfaces/rest-api.md). They hold diagnostics, not run state.

| Key | Holds |
| --- | --- |
| `ops:feed:vehicle_positions`, `ops:feed:trip_updates` | Result of the last feed build |
| `ops:mqtt:last_message_at`, `ops:mqtt:recent` | Recent MQTT traffic |
| `ops:poll:positions` | Result of the last HTTP poll |
| `ops:task:<name>`, `ops:task:_tracking_since` | Last run of each task |
| `ops:guard_rejections:<YYYYmmddHHMM>` | Refused state changes |
| `ops:snapshot:v1`, `ops:redis_inventory:v*` | Caches |
| `ops:gtfs_coverage:v*`, `ops:gtfs_schedule:v*` | Caches |
