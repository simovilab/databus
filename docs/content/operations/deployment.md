---
icon: lucide/rocket
---

# Deployment

Production runs on one host with Docker Compose (`compose.prod.yml`), behind Traefik for TLS.

!!! note "Keep it private"
    Put `orchestrator` behind your proxy or on a private network.

## Requirements

- Docker Engine 24 or newer, with Compose v2
- Traefik on the Docker network `traefik_proxy`, with an `mqtt` entry point on port 8883
- Ports 80, 443 and 8883 open
- DNS records for your domains
- Network access to GitHub. Backend containers clone `gtfs-io`, `gtfs-django` and `gtfs-eta` when they start

## Deploy

```bash
cp .env.example .env
# set SECRET_KEY, DB_PASSWORD, REDIS_PASSWORD, RABBITMQ_USER, RABBITMQ_PASS,
# ALLOWED_HOSTS and the *_DOMAIN variables
# put production overrides, such as DEBUG=False, in .env.prod
./scripts/prod.sh
```

`prod.sh` needs both files. It creates `traefik_proxy` if it is missing, builds the images and starts the stack. See [Configuration](configuration.md).

## What is exposed

![Traefik receives HTTPS and MQTT over TLS and forwards it to the web interface, orchestrator and telemetry broker; workers, Redis and PostgreSQL stay on the internal network.](../assets/media/diagrams/deployment-light.svg#only-light)
![Traefik receives HTTPS and MQTT over TLS and forwards it to the web interface, orchestrator and telemetry broker; workers, Redis and PostgreSQL stay on the internal network.](../assets/media/diagrams/deployment-dark.svg#only-dark)

| Service | Domain variable | Protocol | Port |
| --- | --- | --- | --- |
| `orchestrator` | `ORCHESTRATOR_DOMAIN` | HTTPS | 8000 |
| `user-interface` | `UI_DOMAIN` | HTTPS | 3000 |
| `telemetry-broker` | `MQTT_DOMAIN` | MQTT over TLS, 8883 | 1883 |
| `message-broker` | `RABBITMQ_DOMAIN` | HTTPS | 15672 |
| `analytics-engine` | `ANALYTICS_DOMAIN` | HTTPS | 4200 |
| `task-monitoring` | `FLOWER_DOMAIN` | HTTPS | 5555 |
| `docs` | `DOCS_DOMAIN` | HTTPS | 80 |

`database`, `state`, `realtime-engine`, `schedule-engine` and `scheduler` stay on the internal network. No service publishes a port on the host.

## Data

| Volume | Holds |
| --- | --- |
| `database_data` | PostgreSQL |
| `state_data` | Redis journal (append-only file) |
| `message_broker_data` | RabbitMQ messages |
| `feed_files` | Feed files |
| `static_files` | Django static files |
| `backend_venv` | Python environment shared by the backend services |

Back up `database_data`.

## Update

```bash
git pull
./scripts/prod.sh
```

`orchestrator` applies migrations each time it starts.

## This site

The `docs` service serves `docs/site/` with nginx. Build it on the host, then restart the service:

```bash
cd docs && zensical build
cd .. && docker compose -f compose.prod.yml restart docs
```
