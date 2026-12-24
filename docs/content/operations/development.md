---
icon: lucide/terminal
---

# Local development

Run the whole stack on your machine with Docker.

## Requirements

- Git
- Docker Engine 24 or newer, with Compose v2
- `curl`

## Start

```bash
git clone https://github.com/simovilab/databus.git
cd databus
cp .env.example .env   # set SECRET_KEY
./scripts/dev.sh
```

`dev.sh` builds the images, starts the services and waits for `orchestrator` to answer. On first start the backend containers also clone `gtfs-io`, `gtfs-django` and `gtfs-eta` from GitHub and install the Python packages.

`orchestrator` then runs the migrations and loads the GTFS data. With `DEBUG=True` it also creates a development superuser and a demo fleet.

| URL | What |
| --- | --- |
| <http://localhost:13000> | Web interface (`USER_INTERFACE_PORT`) |
| <http://localhost:8000/admin> | Django admin |
| <http://localhost:8000/api/> | [REST API](../interfaces/rest-api.md) |
| <http://localhost:8000/api/docs/> | API reference (ReDoc) |
| <http://localhost:8000/feed/> | [Feed status](../interfaces/gtfs-rt-feeds.md) |
| <http://localhost:15672> | RabbitMQ console (credentials in `.env`) |
| <http://localhost:4200> | Prefect |
| <http://localhost:5555> | Flower |

## Daily commands

```bash
docker compose -f compose.dev.yml logs -f orchestrator    # or realtime-engine
docker compose -f compose.dev.yml down
```

Run Django commands in `orchestrator`:

```bash
docker compose -f compose.dev.yml exec orchestrator uv run python manage.py <command>
```

| Command | Does |
| --- | --- |
| `createsuperuser` | Adds an admin user |
| `shell` | Opens a Django shell |
| `makemigrations`, `migrate` | Changes the database schema. `migrate` also runs at start |
| `loaddata publishers.json` | Loads the GTFS publishers |
| `loaddata demo_fleet.json` | Loads the demo fleet |
| `bootstrap_schedule` | Imports the GTFS Schedule, if not imported yet |
| `export_gtfs` | Writes `feed.zip` |
| `update_foreign_keys` | Repairs links after a GTFS import |

## Test and lint

```bash
make lint        # ruff, on your machine
make typecheck   # mypy, in a container
make test        # pytest, in a container
```

`ruff` requires a docstring on every module, class and function.

## Try a full run

Check out the `simulator` repository next to `databus`, then:

```bash
./scripts/dev.sh
cd ../simulator && docker compose up simulator web
```

Open <http://localhost:8080> for the simulator's map. Within about 30 seconds runs reach `In Progress` and appear in the feeds. Stop the simulator and they move to `No Signal` after 60 seconds, then `Cancelled` after 10 minutes.

## Without Docker

You need Python 3.14, `uv`, PostgreSQL with PostGIS, Redis, RabbitMQ and NanoMQ.

1. In `.env`, set `DB_HOST`, `REDIS_HOST`, `RABBITMQ_HOST` and `MQTT_HOST` to `localhost`.
2. Clone `gtfs-io`, `gtfs-django` and `gtfs-eta` into `backend/`.
3. On macOS, run `brew install gdal geos` and set `GDAL_LIBRARY_PATH` and `GEOS_LIBRARY_PATH`.
4. In `backend/`, run `uv sync` and `uv run python manage.py migrate`.
5. Start each process in its own terminal:

```bash
uv run python manage.py runserver
MQTT_CONSUMER_ENABLED=true uv run celery -A databus worker -Q realtime_engine
uv run celery -A databus worker -Q schedule_engine
uv run celery -A databus beat
```
