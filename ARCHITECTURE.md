# Architecture

The shape of Databús on one page. Details are in the [documentation](docs/content/architecture/overview.md).

## System

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/content/assets/media/diagrams/system-dark.svg">
  <img alt="Each bus sends its position over MQTT, through the NanoMQ broker, to the realtime engine, which keeps live state in Redis; the schedule engine turns it into GTFS feeds for riders' apps, while dispatchers use the orchestrator API and records live in PostgreSQL." src="docs/content/assets/media/diagrams/system-light.svg">
</picture>

Input arrives as vehicle telemetry (MQTT) and requests (REST). Workers turn it into live state in Redis. Feeds are built from that state. PostgreSQL keeps the durable record. Analytics runs outside the live path.

## Responsibilities

| Service | Owns |
| --- | --- |
| `orchestrator` (Django) | The API, the admin and the web socket. Schedule, fleet and run records |
| `realtime-engine` (Celery) | Telemetry, map matching, predictions and event detection |
| `schedule-engine` (Celery) | GTFS and GTFS Realtime files |
| `scheduler` (Celery Beat) | Periodic tasks |
| `state` (Redis) | Live state |
| `database` (PostgreSQL, PostGIS) | Durable data and run history |
| `telemetry-broker` (NanoMQ) | Vehicle messages |
| `message-broker` (RabbitMQ) | Tasks and run events |
| `analytics-engine` (Prefect) | Batch work |

## Principles

1. **One writer per concern.** Run state changes only through the lifecycle service.
2. **Redis is the authority for the present.** The database is not used to coordinate services.
3. **Telemetry is untrusted.** It is validated and interpreted before it changes anything.
4. **Commands and detected events are different.** Both go through the same state machine.
5. **Keep facts, not raw signals.** State changes are recorded. Raw telemetry is transient.

## Messages

| Kind | Path | Spec |
| --- | --- | --- |
| Telemetry | Vehicle to `realtime-engine`, over MQTT | [MQTT telemetry](docs/content/interfaces/mqtt-telemetry.md) |
| Commands | Client to `orchestrator`, over REST | [REST API](docs/content/interfaces/rest-api.md) |
| Run events | Databús to subscribers, over AMQP | [AMQP events](docs/content/interfaces/amqp-events.md) |

## Change

Update this page when a change breaks a responsibility or a principle above.
