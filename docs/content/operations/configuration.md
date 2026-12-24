---
icon: lucide/settings
---

# Configuration

Every setting is an environment variable. Copy `.env.example` to `.env` and fill it in.

| File | Used by | Holds |
| --- | --- | --- |
| `.env.example` | Template | Safe defaults and empty secrets |
| `.env` | Development and production | Your values. Never commit it |
| `.env.dev` | `compose.dev.yml` | Development overrides |
| `.env.prod` | `compose.prod.yml` | Production overrides |

"Default" below is the value in the code or, where the code has none, in `.env.example`.

## Django

| Variable | Default | Purpose |
| --- | --- | --- |
| `SECRET_KEY` | none | Required. Django secret key |
| `ALLOWED_HOSTS` | local hosts | Required. Comma-separated host names |
| `CSRF_TRUSTED_ORIGINS` | `https://` plus each allowed host | Origins allowed to send writes |
| `DEBUG` | set in `.env.dev` | `True` in development only |
| `DJANGO_SERVE_STATIC` | off | Serve static and media files from Django |
| `STATIC_URL`, `MEDIA_URL` | `/static/`, `/media/` | URL prefixes |
| `GDAL_LIBRARY_PATH`, `GEOS_LIBRARY_PATH` | none | macOS only, outside Docker |

Generate a secret key with `python -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"`.

## PostgreSQL, Redis and RabbitMQ

Change every password in production.

| Variable | Default | Purpose |
| --- | --- | --- |
| `DB_NAME`, `DB_USER`, `DB_PASSWORD` | `databus`, `postgres`, in `.env.example` | Database credentials |
| `DB_HOST`, `DB_PORT` | `database`, `5432` | Database address |
| `REDIS_HOST`, `REDIS_PORT` | `state`, `6379` | Redis address |
| `REDIS_PASSWORD` | in `.env.example` | Leave empty to connect without a password |
| `RABBITMQ_HOST`, `RABBITMQ_PORT` | `message-broker`, `5672` | RabbitMQ address |
| `RABBITMQ_USER`, `RABBITMQ_PASS` | `guest`, `guest` | RabbitMQ credentials |

## MQTT

| Variable | Default | Purpose |
| --- | --- | --- |
| `MQTT_HOST`, `MQTT_PORT` | `telemetry-broker`, `1883` | Broker address |
| `MQTT_CONSUMER_ENABLED` | `false` | Turns on the MQTT consumer in a Celery worker |

Set `MQTT_CONSUMER_ENABLED=true` on `realtime-engine` only, as the compose files do. A second consumer would process every message twice.

## Feeds and predictions

| Variable | Default | Purpose |
| --- | --- | --- |
| `VEHICLE_POSITION_MAX_AGE_SECONDS` | `120` | Older positions are left out of VehiclePositions. `0` turns this off |
| `MODEL_REGISTRY_DIR` | `eta_models` in `.env.example` | Folder of `gtfs_eta` models. Required by `realtime-engine` |
| `ETA_MAX_STOPS` | `3` (`10` in `.env.dev`) | Upcoming stops to predict |
| `ETA_DEFAULT_UNCERTAINTY_S` | `120` | Uncertainty, in seconds, of each prediction |

## Operations snapshot

| Variable | Default | Purpose |
| --- | --- | --- |
| `OPS_STUCK_THRESHOLD_S` | `900` | When a run that has not started is reported as stuck |
| `OPS_RECENTLY_ENDED_WINDOW_S` | `1800` | How long ended runs are listed |
| `OPS_GTFS_EXPIRY_WARN_DAYS` | `14` | Warn this many days before the GTFS data expires |

## Prefect

| Variable | Default | Purpose |
| --- | --- | --- |
| `PREFECT_SERVER_API_HOST` | `0.0.0.0` | Server bind address |
| `PREFECT_API_URL` | `http://localhost:4200/api` | API address |

## Host ports (development)

| Variable | `.env.example` | Service |
| --- | --- | --- |
| `BACKEND_PORT` | `8000` | `orchestrator` |
| `USER_INTERFACE_PORT` | `13000` | `user-interface` |
| `STATE_PORT` | `6379` | `state` |
| `MQTT_BROKER_PORT` | `1883` | `telemetry-broker` |
| `MESSAGE_BROKER_AMQP_PORT` | `5672` | RabbitMQ, AMQP |
| `MESSAGE_BROKER_MANAGEMENT_PORT` | `15672` | RabbitMQ, web console |
| `MESSAGE_BROKER_PROMETHEUS_PORT` | `15692` | RabbitMQ, metrics |
| `ANALYTICS_PORT` | `4200` | `analytics-engine` |
| `TASK_MONITORING_PORT` | `5555` | `task-monitoring` |

The database has no host port.

## Public domains (production)

| Variable | Example | Service |
| --- | --- | --- |
| `ORCHESTRATOR_DOMAIN` | `api.example.com` | API and admin |
| `UI_DOMAIN` | `databus.example.com` | Web interface |
| `MQTT_DOMAIN` | `mqtt.example.com` | MQTT over TLS, port 8883 |
| `RABBITMQ_DOMAIN` | `rabbitmq.example.com` | RabbitMQ console |
| `ANALYTICS_DOMAIN` | `flows.example.com` | Prefect |
| `FLOWER_DOMAIN` | `tasks.example.com` | Flower |
| `DOCS_DOMAIN` | `docs.example.com` | This site |
| `CERT_RESOLVER` | `letsencrypt` | Traefik certificate resolver |
