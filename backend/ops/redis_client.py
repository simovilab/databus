"""Shared Redis client for the ops app.

Reuses schedule_engine.tasks.get_redis, the same lazily-initialized,
decode_responses=True client schedule-engine uses to build the GTFS-RT
feeds from Redis state. Collectors read the exact same keys schedule-engine
reads, so they must use the exact same client construction.
"""

from schedule_engine.tasks import get_redis

# Written by realtime_engine.mqtt on every received message, read by
# ops.collectors.services.collect_mqtt. Shared here so the two apps never
# drift on the key string.
MQTT_LAST_MESSAGE_AT_KEY = "ops:mqtt:last_message_at"

# Capped list (LPUSH + LTRIM) of the most recent MQTT messages the consumer
# saw and what it did with each, written by realtime_engine.mqtt, read by
# ops.collectors.services.collect_mqtt. Newest first.
MQTT_RECENT_KEY = "ops:mqtt:recent"
MQTT_RECENT_CAP = 50

# Written by ops.task_heartbeats' Celery signal handlers, one hash per
# beat-scheduled task name, read by ops.collectors.tasks.
TASK_HEARTBEAT_KEY_PREFIX = "ops:task:"

# Written by realtime_engine.tasks.fetch_positions at the end of every poll,
# read by ops.collectors.tasks.
POSITION_POLL_KEY = "ops:poll:positions"

# Set once (SET NX) when heartbeat tracking starts for a worker process,
# read by ops.collectors.tasks. Lets ops.warnings tell "never run since
# tracking began" apart from "genuinely overdue" for infrequent tasks
# (e.g. the once-daily build-schedule) right after a deploy/restart.
TASK_TRACKING_SINCE_KEY = "ops:task:_tracking_since"


def task_heartbeat_key(task_name: str) -> str:
    """Return the `ops:task:<task_name>` hash key for a beat-scheduled task."""
    return f"{TASK_HEARTBEAT_KEY_PREFIX}{task_name}"


__all__ = [
    "get_redis",
    "MQTT_LAST_MESSAGE_AT_KEY",
    "MQTT_RECENT_KEY",
    "MQTT_RECENT_CAP",
    "TASK_HEARTBEAT_KEY_PREFIX",
    "POSITION_POLL_KEY",
    "TASK_TRACKING_SINCE_KEY",
    "task_heartbeat_key",
]
