---
icon: lucide/route
---

# From GPS to feed

This page follows one position from the vehicle to the published feed.

![A bus publishes a position over MQTT, the realtime engine saves it in Redis and matches it to the trip's route, and every 15 seconds the schedule engine writes the feed files.](../assets/media/diagrams/position-light.svg#only-light)
![A bus publishes a position over MQTT, the realtime engine saves it in Redis and matches it to the trip's route, and every 15 seconds the schedule engine writes the feed files.](../assets/media/diagrams/position-dark.svg#only-dark)

## 1. Ingest

The MQTT consumer runs inside the `realtime-engine` worker, on its own network thread. It subscribes to two topics with QoS 0:

- `transit/vehicle/+/position`
- `transit/vehicle/+/occupancy`

For each message it:

1. Drops the message if the vehicle has no active run (`vehicle:<id>:current_run`).
2. Validates the payload against the [telemetry contract](../interfaces/mqtt-telemetry.md).
3. Saves it to Redis. For occupancy, the server computes `occupancy_status` from the percentage and ignores any status sent by the device.
4. Saves the time in `runs:last_seen:<run_id>`.

Position messages then queue `process_position_update`. Occupancy messages are handled at once.

!!! warning "Only one consumer"
    Set `MQTT_CONSUMER_ENABLED=true` on the `realtime-engine` worker only. A second subscriber processes every message twice.

### Devices that only offer HTTP

Every 10 seconds `fetch_positions` polls active HTTP sensors whose vehicle has a run. It republishes the readings to the same MQTT topic, so the rest of the path is identical. See [HTTP sources](../interfaces/mqtt-telemetry.md#http-polling-ingestion-path).

## 2. Process

`process_position_update` runs off the network thread. It reads the latest position from Redis, so a backlog skips old points. It has no retries. The next message replaces a failed one.

| Step | What happens |
| --- | --- |
| 1 | Match the position to the route shape and set the stop status |
| 2 | Check whether the run reached its last stop |
| 3 | Predict arrival times for the next stops |
| 4 | Check whether the run started (speed over 0.5 m/s) |

A failed step is logged and the others still run.

## 3. Match to the route

The server projects the GPS point onto the trip's GTFS shape and picks the next stop ahead. The edge device does not report progress. The `progression` topic is not subscribed.

| Status | Rule |
| --- | --- |
| `STOPPED_AT` | Within 20 m of the stop, and speed is 0.5 m/s or less, or unknown |
| `INCOMING_AT` | Within 50 m and still approaching |
| `IN_TRANSIT_TO` | Everything else |

The stop sequence never goes backwards, so GPS noise near a stop cannot undo progress. If matching fails, the status is `IN_TRANSIT_TO` with the previous stop.

The code is in `backend/runs/domain/progression/`. `compute.py` holds the pure algorithm and `producer.py` does the Redis reads and writes.

## 4. Predict arrivals

The [`gtfs-eta`](https://github.com/simovilab/gtfs-eta) package predicts arrival times for the next stops. Databús stores them in `run:<run_id>:stop_time_updates` for 60 seconds.

- `MODEL_REGISTRY_DIR` points to the trained models.
- `ETA_MAX_STOPS` limits the stops per run (default 3).
- `ETA_DEFAULT_UNCERTAINTY_S` sets the uncertainty (default 120).

If there is no model or the estimator fails, Databús writes nothing. The old prediction expires and the feed carries no invented times.

## 5. Publish

See [Feeds and live updates](publishing.md).
