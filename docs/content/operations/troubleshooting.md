---
icon: lucide/wrench
---

# Troubleshooting

Find your symptom, then follow the checks in order. Commands assume the development stack. In production, use `compose.prod.yml`.

## Where to look

| Tool | Shows |
| --- | --- |
| `docker compose -f compose.dev.yml logs -f <service>` | Service logs |
| [Flower](http://localhost:5555) | Workers, tasks and tracebacks |
| [RabbitMQ console](http://localhost:15672) | Queue depth of `realtime_engine` and `schedule_engine` |
| `GET /api/ops/snapshot` | Services, feeds, runs, vehicles and warnings. Staff login, or `DEBUG` |

## No data for a vehicle

The key `vehicle:<id>:position` is missing or old.

1. **Is the consumer on?** Look for `Starting MQTT consumer bootstep` in `realtime-engine` logs. `bootstep disabled` means `MQTT_CONSUMER_ENABLED` is not `true`.
2. **Does the vehicle have a run?** Messages from a vehicle without one are dropped, and logged only at debug level as `No active run for vehicle`. [Create a run](../interfaces/rest-api.md#create-a-run).
3. **Is the topic right?** It is `transit/vehicle/<id>/position`. See [MQTT telemetry](../interfaces/mqtt-telemetry.md).
4. **Is the payload valid?** Look for `Invalid position payload`.
5. **Is the broker up?** Check `telemetry-broker` logs.

## Every message is processed twice

More than one worker has `MQTT_CONSUMER_ENABLED=true`. Only `realtime-engine` should.

```bash
docker compose -f compose.dev.yml config | grep -B2 MQTT_CONSUMER
```

## Feeds are empty or old

1. **Is beat sending tasks?** `scheduler` logs should show `build-vehicle-positions-every-15s`.
2. **Is the worker running?** Check `schedule-engine` logs.
3. **Are there active runs?** With none, an empty feed is correct.
4. **Are positions recent?** VehiclePositions drops positions older than [120 seconds](configuration.md#feeds-and-predictions).
5. **Is there GTFS data?** Run `bootstrap_schedule`. It needs the publishers: `loaddata publishers.json`.

## No stop predictions

1. Check that `MODEL_REGISTRY_DIR` is set for `realtime-engine`.
2. Look for `stop-status production failed`. It usually means the GTFS data is missing.

## A run does not move

A run that stops sending moves to `No Signal` after 60 seconds and to `Cancelled` after 10 minutes. If it does not, check that `scheduler` and `realtime-engine` are running.

A run that never started tracking does not time out. Cancel it with [`/api/runs/<id>/update/`](../interfaces/rest-api.md#change-a-runs-state).

## Look inside Redis

```bash
docker compose -f compose.dev.yml exec state redis-cli
> SMEMBERS runs:in_progress
> GET vehicle:<id>:current_run
> HGETALL run:<id>
```

Or summarize it from your machine with `python scripts/inspect_redis.py` (needs the `redis` package):

| Option | Shows |
| --- | --- |
| `--vehicles --show-age` | Vehicles and the age of their data |
| `--runs` | Runs in progress |
| `--all-keys` | Every key |
| `--watch 5` | Refresh every 5 seconds |

See [Redis keys](../data-model/redis-keys.md).

## Read a feed file

See [read a feed](../interfaces/gtfs-rt-feeds.md#read-a-feed). The files are also in `backend/feed/files/`.

## Clean up test data

!!! warning "These scripts delete data"
    Preview with `--dry-run`. Never run them against production.

Delete runs from the database and Redis:

```bash
docker compose -f compose.dev.yml exec orchestrator uv run scripts/cleanup_runs.py --dry-run
```

| Option | Effect |
| --- | --- |
| none | All runs |
| `--run <id>`, `--vehicle <id>` | One run, or one vehicle's runs |
| `--db-only`, `--redis-only` | One store |
| `--telemetry` | Telemetry history too |
| `--yes` | Skip the confirmation |

Delete only old telemetry from Redis, without touching runs:

```bash
python scripts/cleanup_redis.py --dry-run    # --max-age 300, --force-all, --continuous 60
```
