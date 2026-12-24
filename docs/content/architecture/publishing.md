---
icon: lucide/rss
---

# Feeds and live updates

This page explains how Databús builds its feeds and tells the web interface about them.

`schedule-engine` reads Redis and writes files to `backend/feed/files/`. `orchestrator` serves them.

![Every 15 seconds the schedule engine reads live state from Redis and writes feed files, and the orchestrator serves them to apps.](../assets/media/diagrams/publishing-light.svg#only-light)
![Every 15 seconds the schedule engine reads live state from Redis and writes feed files, and the orchestrator serves them to apps.](../assets/media/diagrams/publishing-dark.svg#only-dark)

| File | Built every | Source |
| --- | --- | --- |
| `vehicle_positions.pb` and `.json` | 15 s | Redis |
| `trip_updates.pb` and `.json` | 15 s | Redis |
| `gtfs.zip` | Day | Database |

The download addresses and field tables are in [GTFS feeds](../interfaces/gtfs-rt-feeds.md).

## What goes into a feed

Both realtime feeds contain one entity per run in `runs:in_progress`.

- A vehicle is left out of VehiclePositions when its last position is older than `VEHICLE_POSITION_MAX_AGE_SECONDS` (default 120, `0` turns the filter off).
- A run with no prediction has an empty `stop_time_update` list.

After each build, Databús validates the feed. The result appears in the ops snapshot (`GET /api/ops/snapshot`). A validation failure never stops the build.

## GTFS Schedule

`fetch_schedule` checks each active publisher's GTFS file every hour and imports it when it changed. `build_schedule` exports the current schedule to `gtfs.zip` once a day. To do both by hand:

```bash
docker compose -f compose.dev.yml exec orchestrator uv run python manage.py bootstrap_schedule
docker compose -f compose.dev.yml exec orchestrator uv run python manage.py export_gtfs
```

## Live updates

After each TripUpdates build, `schedule-engine` sends a message to every client of `ws://<host>/ws/status/`:

```json
{ "message": { "last_update": "2026-03-01 08:30:15", "runs": 4 } }
```

The message is a signal to fetch new data. It carries no positions or predictions. Django Channels delivers it through Redis. If delivery fails, the feed files are still written.
