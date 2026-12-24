---
icon: lucide/box
---

# Database models

PostgreSQL (`database`) stores the durable records. Live state is in [Redis](redis-keys.md). Models are in `backend/<app>/models.py`.

## Runs (`runs`)

### `Run`

One execution of a trip.

| Field | Type | Notes |
| --- | --- | --- |
| `id` | UUIDv7 | Primary key |
| `vehicle`, `operator` | many-to-many | Normally one of each |
| `trip_id`, `route_id`, `direction_id`, `shape_id` | text, integer | GTFS values |
| `start_date`, `start_time` | date, duration | Service date and scheduled start |
| `schedule_relationship` | choice | `SCHEDULED`, `ADDED`, `UNSCHEDULED`, `CANCELED`, `DUPLICATED`, `DELETED` |
| `run_lifecycle_state` | choice | [State name](../runs/lifecycle-states.md#state-names), default `Requested` |
| `request_timestamp`, `last_event_at` | datetime | Created, and last state change |

### `RunLifecycleTransition`

One row per state change, written before the change's side effects. `GET /api/runs/<id>/history/` returns them.

| Field | Notes |
| --- | --- |
| `run` | The run. Rows are deleted with it |
| `event_name`, `from_state`, `to_state` | What happened |
| `guards`, `actions` | JSON results of checks and side effects |
| `timestamp`, `created_at` | Event time and insert time |

### Telemetry history

`Position`, `VehicleStopStatus`, `CongestionLevel` and `OccupancyStatus` are reserved for historical data. No code writes them yet.

## Operations (`operations`)

| Model | What it is |
| --- | --- |
| `Company` | A transit operator. Linked to any number of GTFS agencies |
| `Operator` | A person, linked to one Django user and to companies. Flags for driver, dispatcher and administrator |
| `Vehicle` | A vehicle of one company: `label`, `license_plate`, `wheelchair_accessible` |
| `Equipment` | An on-board device, linked to a vehicle and a data provider |
| `Sensor` | A data source on a device. Says what it provides and how: `mqtt`, `http` or `both` |
| `DataProvider` | Who supplies the data |
| `EquipmentLog` | A snapshot of `Equipment`, added on every save |

The [HTTP poller](../interfaces/mqtt-telemetry.md#http-polling-ingestion-path) reads `ACTIVE` sensors with `provides_position` and `source_type` `http` or `both`. It uses their `source_http_url` and `source_json_mapping`.

## GTFS data (`feed`)

GTFS Schedule tables extend the base classes in `gtfs-django`. Each row belongs to a `Feed`. The feed with `is_current` set is the active one.

| Models | Content |
| --- | --- |
| `Agency`, `Stop`, `Route`, `Trip`, `StopTime`, `Shape` | Core GTFS files |
| `Calendar`, `CalendarDate` | Service days |
| `FareAttribute`, `FareRule`, `FeedInfo` | Fares and feed information |
| `GeoShape` | Route lines as PostGIS geometry |
| `RouteStop`, `TripDuration`, `TripTime` | Stop order and timing helpers |
| `TransitSystem`, `FeedPublisher` | Which GTFS feeds to fetch, and from where |
| `FeedMessage`, `VehiclePosition`, `TripUpdate`, `StopTimeUpdate`, `Alert` | GTFS Realtime records |

If links between rows are broken after an import, run `python manage.py update_foreign_keys`.
