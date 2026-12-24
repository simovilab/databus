---
icon: lucide/network
---

# System overview

This page lists every service, what it does and how the services talk.

One Django project in `backend/` runs as several processes. Each process has one job.

![Each bus sends its position over MQTT, through the NanoMQ broker, to the realtime engine, which keeps live state in Redis; the schedule engine turns it into GTFS feeds for riders' apps, while dispatchers use the orchestrator API and records live in PostgreSQL.](../assets/media/diagrams/system-light.svg#only-light)
![Each bus sends its position over MQTT, through the NanoMQ broker, to the realtime engine, which keeps live state in Redis; the schedule engine turns it into GTFS feeds for riders' apps, while dispatchers use the orchestrator API and records live in PostgreSQL.](../assets/media/diagrams/system-dark.svg#only-dark)

## Services

| Service | Runs | Job |
| --- | --- | --- |
| `orchestrator` | Django on Daphne, port 8000 | REST API, admin, WebSocket, feed downloads |
| `realtime-engine` | Celery worker, queue `realtime_engine` | Reads telemetry, locates vehicles, changes run state |
| `schedule-engine` | Celery worker, queue `schedule_engine` | Builds the GTFS and GTFS Realtime files |
| `scheduler` | Celery Beat | Starts the periodic tasks |
| `state` | Redis 7 | Live state of runs and vehicles |
| `database` | PostgreSQL with PostGIS | GTFS Schedule, vehicles, operators, run history |
| `telemetry-broker` | NanoMQ | MQTT broker for vehicles |
| `message-broker` | RabbitMQ | Celery queues and run lifecycle events |
| `user-interface` | Nuxt | Web interface |
| `task-monitoring` | Flower | Celery dashboard |
| `analytics-engine` | Prefect server | Batch analytics, outside the live path |
| `docs` | nginx, production only | Serves this site |

## Where state lives

Redis holds the present. PostgreSQL holds the record.

| Question | Look in |
| --- | --- |
| What state is a run in now? | Redis, `run:<id>` |
| Where is a vehicle now? | Redis, `vehicle:<id>:position` |
| How long has a run been silent? | Redis, `runs:last_seen:<id>` |
| What happened to a run? | PostgreSQL, or `GET /api/runs/<id>/history/` |
| What did the schedule say? | PostgreSQL |

All keys are listed in [Redis keys](../data-model/redis-keys.md).

## Who writes what

| Data | Written by |
| --- | --- |
| Telemetry in Redis | `realtime-engine` |
| Run state in Redis and the database | The run lifecycle service. It runs inside `orchestrator` for API requests and inside `realtime-engine` for detected events |
| GTFS Realtime files | `schedule-engine` |

## Messages

| Kind | From | To | Transport |
| --- | --- | --- | --- |
| Telemetry | Vehicles | `realtime-engine` | MQTT, [`transit/vehicle/<id>/...`](../interfaces/mqtt-telemetry.md) |
| Commands (create, confirm, cancel a run) | Operators and dispatchers | `orchestrator` | [REST](../interfaces/rest-api.md) |
| Tasks | `scheduler`, `realtime-engine` | The two workers | Celery over RabbitMQ |
| [Run lifecycle events](../interfaces/amqp-events.md) | Lifecycle service | External subscribers | RabbitMQ topic exchange `databus.events` |

## Periodic tasks

The schedule is in code (`app.conf.beat_schedule` in `backend/databus/celery.py`), not in the Django admin. To change it, edit that file and restart `scheduler`.

| Task | Every | Worker | What it does |
| --- | --- | --- | --- |
| `build_vehicle_positions` | 15 s | `schedule-engine` | Writes the VehiclePositions feed |
| `build_trip_updates` | 15 s | `schedule-engine` | Writes the TripUpdates feed, notifies the WebSocket |
| `scan_stale_runs` | 30 s | `realtime-engine` | Flags runs with no signal |
| `fetch_positions` | 10 s | `realtime-engine` | Polls HTTP telemetry sources |
| `fetch_schedule` | Hourly, at minute 30 | `schedule-engine` | Imports the publisher's GTFS Schedule if it changed |
| `build_schedule` | Daily | `schedule-engine` | Exports `gtfs.zip` |

A `build_alerts` task also exists. It is a placeholder, writes nothing and is not scheduled.
