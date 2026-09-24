"""
MQTT telemetry consumer — runs as a Celery bootstep inside the realtime-engine
worker process.

The bootstep is registered for every worker that loads ``databus.celery`` but
only activates when ``MQTT_CONSUMER_ENABLED`` is truthy. Compose sets this only
on the realtime-engine service, so other workers (schedule-engine, beat) skip
it and don't double-subscribe to the broker.

Topic pattern: ``transit/vehicle/<vehicle_id>/{position,occupancy}``.

Topic routing:
- ``position`` and ``occupancy`` are edge-sensed and written to
  ``vehicle:<id>:position`` / ``vehicle:<id>:occupancy`` via the telemetry
  contract (``runs.domain.telemetry``).
- ``progression`` is decommissioned server-side; we no longer subscribe even
  though the simulator may still publish it.
- ``occupancy_status`` is a server policy decision: the edge-sent value is
  discarded and recomputed with ``occupancy.classify_status`` at write time.
"""

import json
import logging
import os
import socket
import time
from typing import Any, cast

import paho.mqtt.client as mqtt
from celery import bootsteps
from django.utils.timezone import now

from databus.redis_client import create_redis_client
from ops.redis_client import MQTT_LAST_MESSAGE_AT_KEY, MQTT_RECENT_CAP, MQTT_RECENT_KEY
from runs.domain.telemetry import keys, occupancy, position

logger = logging.getLogger(__name__)

MQTT_HOST = os.getenv("MQTT_HOST", "telemetry-broker")
MQTT_PORT = int(os.getenv("MQTT_PORT", "1883"))
MQTT_CONSUMER_ENABLED = os.getenv("MQTT_CONSUMER_ENABLED", "false").lower() in (
    "1",
    "true",
    "yes",
)

r = create_redis_client()


def _vehicle_id_from_topic(topic: str) -> str | None:
    """Extract vehicle_id from transit/vehicle/<id>/<leaf>."""
    parts = topic.split("/")
    if len(parts) == 4 and parts[0] == "transit" and parts[1] == "vehicle":
        return parts[2]
    return None


def _leaf_from_topic(topic: str) -> str | None:
    """Extract the leaf segment (e.g. 'position') from transit/vehicle/<id>/<leaf>."""
    parts = topic.split("/")
    return parts[-1] if len(parts) == 4 else None


def _get(key: str) -> str | None:
    """Read a Redis string value, narrowing away redis-py's shared Awaitable stub.

    `r` here is always the synchronous, `decode_responses=True` client, but
    redis-py's `CoreCommands` mixin types every command `Awaitable[X] | X`
    since it's shared with the async client — this cast narrows to the sync
    branch that's actually returned.
    """
    return cast("str | None", r.get(key))


def _kind_for_leaf(leaf: str) -> str:
    """Map a topic leaf to the closed `kind` set the ops UI shows."""
    return leaf if leaf in ("position", "occupancy") else "unknown"


def _position_payload_summary(data: dict) -> dict[str, Any]:
    """Bounded, non-sensitive summary of a position payload for `ops:mqtt:recent`."""
    fields = (position.LATITUDE, position.LONGITUDE, position.SPEED, position.TIMESTAMP)
    return {field: data[field] for field in fields if field in data}


def _occupancy_payload_summary(occ_payload: dict) -> dict[str, Any]:
    """Bounded summary of an occupancy payload — only the server-computed status."""
    return {occupancy.OCCUPANCY_STATUS: occ_payload.get(occupancy.OCCUPANCY_STATUS)}


def _record_mqtt_event(
    *,
    topic: str | None,
    vehicle_id: str | None,
    kind: str,
    verdict: str,
    reason: str,
    run_id: str | None = None,
    payload_summary: dict[str, Any] | None = None,
) -> None:
    """Record one message's fate to the capped `ops:mqtt:recent` list.

    Hot path: one pipelined round trip (liveness SET + LPUSH + LTRIM). Never
    let a Redis failure break message handling — catch, log, move on, same
    contract as the liveness SET it replaces/absorbs.
    """
    at = time.time()
    record = {
        "at": at,
        "topic": topic,
        "vehicle_id": vehicle_id,
        "kind": kind,
        "verdict": verdict,
        "reason": reason,
        "run_id": run_id,
        "payload_summary": payload_summary,
    }
    try:
        pipe = r.pipeline()
        pipe.set(MQTT_LAST_MESSAGE_AT_KEY, at)
        pipe.lpush(MQTT_RECENT_KEY, json.dumps(record))
        pipe.ltrim(MQTT_RECENT_KEY, 0, MQTT_RECENT_CAP - 1)
        pipe.execute()
    except Exception:  # noqa: BLE001 - recording must never break ingestion
        logger.warning("Failed to record MQTT event", exc_info=True)


def _handle_telemetry(
    vehicle_id: str, leaf: str, payload_bytes: bytes, topic: str | None = None
) -> None:
    kind = _kind_for_leaf(leaf)
    try:
        data = json.loads(payload_bytes)
    except json.JSONDecodeError, ValueError:
        logger.warning("Non-JSON payload on vehicle %s/%s — ignored", vehicle_id, leaf)
        _record_mqtt_event(
            topic=topic,
            vehicle_id=vehicle_id,
            kind=kind,
            verdict="dropped_invalid_payload",
            reason="non-JSON payload",
        )
        return

    run_id = _get(keys.current_run_key(vehicle_id))
    if not run_id:
        logger.debug("No active run for vehicle %s — dropping %s", vehicle_id, leaf)
        _record_mqtt_event(
            topic=topic,
            vehicle_id=vehicle_id,
            kind=kind,
            verdict="dropped_no_current_run",
            reason="no active run for vehicle",
        )
        return

    if leaf == "position":
        try:
            mapping = position.validate_for_write(data)
        except ValueError:
            logger.warning(
                "Invalid position payload for vehicle %s — dropped: %r",
                vehicle_id,
                data,
            )
            _record_mqtt_event(
                topic=topic,
                vehicle_id=vehicle_id,
                kind=kind,
                verdict="dropped_invalid_payload",
                reason="invalid position payload",
                run_id=run_id,
            )
            return
        r.hset(keys.position_key(vehicle_id), mapping=mapping)
        # Heavy work (map-matching, projection, detection) runs off the network
        # thread. Enqueue after the HSET so the task always reads at least the
        # value we just wrote.
        from realtime_engine.tasks import process_position_update

        process_position_update.delay(run_id, vehicle_id)
        payload_summary = _position_payload_summary(data)

    elif leaf == "occupancy":
        # occupancy_status is server policy — discard any edge-sent value and
        # recompute it from the raw percentage.
        raw_pct = data.get("occupancy_percentage")
        try:
            pct = int(raw_pct) if raw_pct is not None else None
        except ValueError, TypeError:
            pct = None

        occ_payload = {k: v for k, v in data.items() if k != occupancy.OCCUPANCY_STATUS}
        occ_payload[occupancy.OCCUPANCY_STATUS] = occupancy.classify_status(pct)

        try:
            mapping = occupancy.validate_for_write(occ_payload)
        except ValueError:
            logger.warning(
                "Invalid occupancy payload for vehicle %s — dropped: %r",
                vehicle_id,
                data,
            )
            _record_mqtt_event(
                topic=topic,
                vehicle_id=vehicle_id,
                kind=kind,
                verdict="dropped_invalid_payload",
                reason="invalid occupancy payload",
                run_id=run_id,
            )
            return
        r.hset(keys.occupancy_key(vehicle_id), mapping=mapping)
        payload_summary = _occupancy_payload_summary(occ_payload)

    else:
        # Unknown leaf (e.g. legacy 'progression' still published by simulator).
        # Drop silently at debug level — a bad payload must not crash ingestion.
        logger.debug(
            "Unknown telemetry leaf '%s' for vehicle %s — dropped",
            leaf,
            vehicle_id,
        )
        _record_mqtt_event(
            topic=topic,
            vehicle_id=vehicle_id,
            kind=kind,
            verdict="dropped_unknown_leaf",
            reason=f"unknown telemetry leaf '{leaf}'",
            run_id=run_id,
        )
        return

    # last_seen is kept synchronous so staleness detection is never delayed by
    # queue latency (even with a slow worker draining the realtime_engine queue).
    r.set(keys.last_seen_key(run_id), now().isoformat())

    # Position detection (RunStartedDetector, RunTrackingStartedDetector, …) now
    # runs inside process_position_update off the network thread.  Occupancy
    # detection is cheap and still fires inline — RunTrackingStartedDetector and
    # RunTrackingRestoredDetector both match any leaf, so occupancy must still
    # reach detect_from_telemetry for correct lifecycle transitions.
    if leaf == "occupancy":
        from runs.domain.detection.dispatch import detect_from_telemetry

        detect_from_telemetry(run_id, vehicle_id, leaf, data)

    _record_mqtt_event(
        topic=topic,
        vehicle_id=vehicle_id,
        kind=kind,
        verdict="accepted",
        reason="",
        run_id=run_id,
        payload_summary=payload_summary,
    )


def _on_connect(
    client: mqtt.Client, userdata: Any, flags: dict[str, Any], rc: mqtt.MQTTErrorCode
) -> None:
    """Subscribe to the vehicle telemetry topics once the broker connection is up."""
    if rc == 0:
        logger.info("MQTT connected: %s:%s", MQTT_HOST, MQTT_PORT)
        client.subscribe("transit/vehicle/+/position", qos=0)
        client.subscribe("transit/vehicle/+/occupancy", qos=0)
        # 'progression' is intentionally NOT subscribed — decommissioned.
    else:
        logger.error("MQTT connection refused: rc=%d", rc)


def _on_message(client: mqtt.Client, userdata: Any, msg: mqtt.MQTTMessage) -> None:
    """Route an incoming MQTT message to `_handle_telemetry`, logging any failure."""
    topic = msg.topic
    vehicle_id = _vehicle_id_from_topic(topic)
    leaf = _leaf_from_topic(topic)
    if not vehicle_id or not leaf:
        _record_mqtt_event(
            topic=topic,
            vehicle_id=vehicle_id,
            kind="unknown",
            verdict="dropped_bad_topic",
            reason="topic did not match transit/vehicle/<id>/<leaf>",
        )
        return
    try:
        _handle_telemetry(vehicle_id, leaf, msg.payload, topic=topic)
    except Exception:
        logger.exception("Telemetry handling failed for %s/%s", vehicle_id, leaf)
        _record_mqtt_event(
            topic=topic,
            vehicle_id=vehicle_id,
            kind=_kind_for_leaf(leaf),
            verdict="error",
            reason="unhandled exception during telemetry handling",
        )


def build_client() -> mqtt.Client:
    """Build a paho MQTT client wired to the telemetry callbacks, unconnected."""
    # Unique per process: a fixed client_id makes a second consumer (e.g. another
    # worker that also has MQTT_CONSUMER_ENABLED) collide on the broker and trigger
    # an endless reconnect war. Single-consumer gating is still the real guarantee;
    # this only keeps an accidental duplicate from being catastrophic.
    client_id = f"databus-mqtt-consumer-{socket.gethostname()}-{os.getpid()}"
    client = mqtt.Client(client_id=client_id, clean_session=True)
    client.on_connect = _on_connect
    client.on_message = _on_message
    client.reconnect_delay_set(min_delay=1, max_delay=30)
    return client


class MQTTConsumerStep(bootsteps.StartStopStep):
    """Celery worker bootstep that runs the MQTT subscriber in-process.

    paho's `loop_start()` spawns its own background thread and handles
    reconnects internally, so the bootstep only orchestrates lifecycle:
    start on worker boot, stop on worker shutdown.
    """

    requires = {"celery.worker.components:Pool"}

    def __init__(self, worker: Any, **kwargs: Any) -> None:
        """Initialize the bootstep with no MQTT client connected yet."""
        super().__init__(worker, **kwargs)
        self.client: mqtt.Client | None = None

    def start(self, worker: Any) -> None:
        """Connect and start the MQTT client's background loop, if enabled."""
        if not MQTT_CONSUMER_ENABLED:
            logger.info(
                "MQTT consumer bootstep disabled (MQTT_CONSUMER_ENABLED=%s)",
                os.getenv("MQTT_CONSUMER_ENABLED", "<unset>"),
            )
            return
        logger.info("Starting MQTT consumer bootstep (%s:%s)", MQTT_HOST, MQTT_PORT)
        client = build_client()
        try:
            client.connect_async(MQTT_HOST, MQTT_PORT, keepalive=60)
            client.loop_start()
            self.client = client
        except Exception:
            logger.exception("MQTT consumer failed to start")
            self.client = None

    def stop(self, worker: Any) -> None:
        """Stop the MQTT client's background loop and disconnect, if running."""
        if self.client is None:
            return
        logger.info("Stopping MQTT consumer bootstep")
        try:
            self.client.loop_stop()
            self.client.disconnect()
        except Exception:
            logger.exception("MQTT consumer shutdown failed")
        finally:
            self.client = None
