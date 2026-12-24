---
icon: lucide/rss
---

# GTFS feeds

Databús serves these files to trip planners and apps. Paths are on `orchestrator`, for example `http://localhost:8000/feed/realtime/trip_updates.pb`.

| Path | Content | Updated |
| --- | --- | --- |
| `/feed/schedule/feed.zip` | GTFS Schedule | Daily |
| `/feed/realtime/vehicle_positions.pb` | VehiclePositions | 15 s |
| `/feed/realtime/trip_updates.pb` | TripUpdates | 15 s |
| `/feed/realtime/vehicle_positions.json` | Same, readable | 15 s |
| `/feed/realtime/trip_updates.json` | Same, readable | 15 s |
| `/feed/` | Status page | |

Use the `.pb` files in production. The `.json` files are for debugging. There is no ServiceAlerts feed yet.

The header has `gtfs_realtime_version` `2.0` and `incrementality` `FULL_DATASET`. The entity ID is the vehicle ID. [Feeds and live updates](../architecture/publishing.md) explains which runs are included.

## Read a feed

```python
from urllib.request import urlopen
from google.transit import gtfs_realtime_pb2

feed = gtfs_realtime_pb2.FeedMessage()
feed.ParseFromString(urlopen("http://localhost:8000/feed/realtime/vehicle_positions.pb").read())
print(len(feed.entity))
```

## VehiclePositions fields

Optional fields are left out when there is no value.

| Field | Source |
| --- | --- |
| `vehicle.trip.trip_id`, `route_id`, `direction_id` | The run's trip |
| `vehicle.trip.start_date`, `start_time` | The run's trip. Left out if not valid |
| `vehicle.trip.schedule_relationship` | The run's trip, default `SCHEDULED` |
| `vehicle.vehicle.id`, `label`, `license_plate` | Vehicle metadata |
| `vehicle.position.latitude`, `longitude`, `bearing`, `speed`, `odometer` | Last [position](mqtt-telemetry.md#position) |
| `vehicle.timestamp` | Time of the position, or build time |
| `vehicle.current_stop_sequence`, `stop_id`, `current_status` | [Map matching](../architecture/data-flow.md#3-match-to-the-route) |
| `vehicle.occupancy_status`, `occupancy_percentage` | Last [occupancy](mqtt-telemetry.md#occupancy) |
| `vehicle.congestion_level` | Reserved. Nothing produces it yet |

A run is left out if it has no vehicle, or no position, occupancy or stop status.

## TripUpdates fields

| Field | Source |
| --- | --- |
| `trip_update.trip`, `trip_update.vehicle` | As above |
| `trip_update.timestamp` | Time of the position, or build time |
| `trip_update.stop_time_update[]` | `stop_sequence`, `stop_id`, `arrival` and `departure`, each with `time` and `uncertainty` |

A run is left out if it has neither a position nor a stop status. With no prediction, `stop_time_update` is empty.
