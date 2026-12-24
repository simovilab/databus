---
icon: lucide/webhook
---

# REST API

The REST API of `orchestrator` manages runs, fleet records and schedule data. All paths start with `/api/`.

- Interactive docs: `/api/docs/`
- OpenAPI schema (from `backend/api/realtime.yml`): `/api/docs/schema/`
- Base address: `http://localhost:8000` in development, your `ORCHESTRATOR_DOMAIN` in production

## Log in

`POST /api/login/` with `username` and `password` returns a token.

```json
{ "token": "…", "operator_id": "…", "first_name": "…", "last_name": "…" }
```

Send it as `Authorization: Token <token>`. Bad credentials return 400.

## Runs

| Method and path | Purpose |
| --- | --- |
| `POST /api/create-run/` | Create and initialize a run |
| `GET /api/runs/<id>/state/` | Current state |
| `POST /api/runs/<id>/update/` | Send a lifecycle event |
| `GET /api/runs/<id>/history/` | Every transition attempted, in order |
| `/api/run/` | Run records |

### Create a run

All fields are required.

| Field | Type | Notes |
| --- | --- | --- |
| `vehicle_id` | string | Must exist |
| `operator_id` | string | Must exist |
| `route_id` | string | GTFS |
| `trip_id` | string | GTFS |
| `shape_id` | string | GTFS |
| `direction_id` | integer | 0 or more |
| `schedule_relationship` | string | `SCHEDULED`, `ADDED`, `UNSCHEDULED`, `CANCELED`, `DUPLICATED` or `DELETED` |

The server sets `start_date` and `start_time` from the schedule.

```bash
curl -X POST http://localhost:8000/api/create-run/ \
  -H "Content-Type: application/json" \
  -d '{"vehicle_id":"V1","operator_id":"O1","route_id":"R1","trip_id":"T1",
       "shape_id":"S1","direction_id":0,"schedule_relationship":"SCHEDULED"}'
```

```json
{ "status": "success", "run_id": "<uuid>", "run_lifecycle_state": "Initialized" }
```

| Code | `step` | Meaning |
| --- | --- | --- |
| 400 | `serialization` | Missing or invalid field |
| 400 | `operational_validation` | Unknown vehicle or operator |
| 422 | `gtfs_validation` | Trip does not match the schedule, or something is already in a run |
| 500 | `registration`, `initialization` | The server failed to save the run |

Errors come back as `{"status": "error", "step": "…", "errors": {…}}`.

### Change a run's state

| Field | Required | Notes |
| --- | --- | --- |
| `event` | Yes | A lowercase [event name](../runs/lifecycle-states.md#commands-and-detected-events) |
| `details` | No | Extra data. Some events need `actor_role` |

```bash
curl -X POST http://localhost:8000/api/runs/<run_id>/update/ \
  -H "Content-Type: application/json" \
  -d '{"event":"cancel_run","details":{"actor_role":"dispatcher"}}'
```

| Code | Meaning |
| --- | --- |
| 200 | New state in `run_lifecycle_state` |
| 400 | Unknown event |
| 404 | No such run |
| 422 | The current state or a guard does not allow it |

### History

```json
{
  "run_id": "<uuid>",
  "transitions": [
    { "event": "validate_run", "from_state": "Requested", "to_state": "Validated",
      "timestamp": "2026-03-01T08:00:00+00:00", "guards": {}, "actions": {} }
  ]
}
```

Failed attempts are included. Creating a record is not a transition, so the first entry is `validate_run`.

## Fleet

Full create, read, update and delete.

| Path | Record | Filters |
| --- | --- | --- |
| `/api/company/` | Company | |
| `/api/operator/` | Operator | |
| `/api/vehicle/` | Vehicle | `company` |
| `/api/data-provider/` | Data provider | |
| `/api/equipment/` | Equipment | |
| `/api/equipment-log/` | Equipment log | `equipment`, `data_provider`, `vehicle` |

## Telemetry records

| Path | Record |
| --- | --- |
| `/api/position/` | Position |
| `/api/stop-status/` | Stop status |
| `/api/occupancy/` | Occupancy |
| `/api/congestion/` | Congestion level |

## GTFS Schedule

These endpoints also accept writes.

| Path | Filters |
| --- | --- |
| `/api/agency/` | `agency_id`, `agency_name` |
| `/api/stops/` | `stop_id`, `stop_code`, `stop_name`, `stop_lat`, `stop_lon`, `stop_url` |
| `/api/geo-stops/` | `stop_id`, `location_type`, `zone_id`, `parent_station`, `wheelchair_boarding` |
| `/api/routes/` | `route_type`, `route_id` |
| `/api/trips/` | `shape_id`, `direction_id`, `trip_id`, `route_id`, `service_id` |
| `/api/stop-times/` | `trip_id`, `stop_id` |
| `/api/shapes/`, `/api/geo-shapes/` | `shape_id` |
| `/api/calendars/`, `/api/calendar-dates/` | `service_id` |
| `/api/fare-attributes/` | `fare_id` |
| `/api/fare-rules/` | `route_id`, `origin_id`, `destination_id` |
| `/api/feed-info/` | `feed_publisher_name` |

## Lookups

Used to register a run: pick a route, then a shape, then a trip.

| Path | Returns |
| --- | --- |
| `/api/service-today/?date=YYYY-MM-DD` | Active `service_id` values. `date` defaults to today |
| `/api/which-shapes/?route_id=` | Shapes of a route: `shape_id`, `shape_name`, `shape_desc`, `shape_from`, `shape_to` |
| `/api/find-trips/?route_id=&service_id=&shape_id=` | Trips: `trip_id`, `trip_time`, `direction_id`, `trip_headsign`, `run_lifecycle_state` (`UNKNOWN` if no run today). All three parameters are required |

## Ops snapshot

`GET /api/ops/snapshot` returns the health of services, feeds, runs, vehicles, tasks and Redis keys, with warnings. It is read-only. It needs a staff session, or `DEBUG=True`.

## Other paths

| Path | Purpose |
| --- | --- |
| `/admin/` | Django admin |
| `/feed/` | [GTFS downloads](gtfs-rt-feeds.md) |
| `ws://<host>/ws/status/` | [Live updates](../architecture/publishing.md#live-updates) |
