"""Collector for ops.snapshot's `services` section.

Each sub-check (database, redis, broker, celery, mqtt) is isolated in its
own try/except so a single failing dependency (e.g. Redis down, RabbitMQ
unreachable) never breaks the others or the rest of the snapshot.
"""

import json
import logging
import time
from typing import Any, cast

from django.conf import settings
from django.db import connection

from databus.celery import app as celery_app
from ops.redis_client import (
    MQTT_LAST_MESSAGE_AT_KEY,
    MQTT_RECENT_CAP,
    MQTT_RECENT_KEY,
    get_redis,
)

logger = logging.getLogger(__name__)

# Celery queues actually used by @shared_task(queue=...) declarations in this
# codebase (realtime_engine/tasks.py, schedule_engine/tasks.py). There is no
# CELERY_TASK_ROUTES configuration to read these from, and Beat's schedule is
# stored in the DB (django_celery_beat), not in settings.
KNOWN_QUEUE_NAMES = ["realtime_engine", "schedule_engine"]


def _fail(exc: Exception, label: str) -> dict[str, Any]:
    logger.exception("ops.collectors.services: %s check failed", label)
    return {"ok": False, "error": str(exc)[:200]}


def collect_database() -> dict[str, Any]:
    """Check Postgres liveness with a trivial `SELECT 1` and report latency."""
    try:
        start = time.monotonic()
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        latency_ms = round((time.monotonic() - start) * 1000, 1)
        return {"ok": True, "latency_ms": latency_ms}
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        return _fail(exc, "database")


def collect_redis() -> dict[str, Any]:
    """Check Redis liveness and report latency, memory usage, and key count."""
    try:
        r = get_redis()
        start = time.monotonic()
        r.ping()
        latency_ms = round((time.monotonic() - start) * 1000, 1)
        info = cast("dict[str, Any]", r.info())
        used_memory_mb = round(info.get("used_memory", 0) / (1024 * 1024), 1)
        keys = r.dbsize()
        return {
            "ok": True,
            "latency_ms": latency_ms,
            "used_memory_mb": used_memory_mb,
            "keys": keys,
        }
    except Exception as exc:  # noqa: BLE001
        return _fail(exc, "redis")


def collect_broker() -> dict[str, Any]:
    """Report depth/consumer counts for each known RabbitMQ queue."""
    try:
        from kombu import Connection

        queues = []
        with Connection(settings.CELERY_BROKER_URL) as conn:
            channel = conn.channel()
            for name in KNOWN_QUEUE_NAMES:
                try:
                    _, message_count, consumer_count = channel.queue_declare(
                        queue=name, passive=True
                    )
                except Exception:  # noqa: BLE001 - missing queue, skip it
                    message_count, consumer_count = 0, 0
                queues.append(
                    {
                        "name": name,
                        "depth": message_count,
                        "consumers": consumer_count,
                    }
                )
        return {"ok": True, "queues": queues}
    except Exception as exc:  # noqa: BLE001
        return _fail(exc, "broker")


def collect_celery() -> dict[str, Any]:
    """Report active Celery workers and their queues via `control.inspect`."""
    try:
        inspector = celery_app.control.inspect(timeout=1.0)
        active_queues = inspector.active_queues() or {}
        active_tasks = inspector.active() or {}
        workers = []
        for worker_name, queue_infos in active_queues.items():
            workers.append(
                {
                    "name": worker_name,
                    "active": len(active_tasks.get(worker_name, []) or []),
                    "queues": [q.get("name") for q in (queue_infos or [])],
                }
            )
        return {"ok": True, "workers": workers}
    except Exception as exc:  # noqa: BLE001
        return _fail(exc, "celery")


def _mqtt_recent_entries(
    r: Any, now_epoch: float
) -> tuple[list[dict[str, Any]], dict[str, int]]:
    """Read+decode `ops:mqtt:recent`, newest first, with server-computed ages.

    A malformed entry (should never happen — we control the writer) is
    skipped rather than failing the whole `mqtt` section.
    """
    raw_entries = cast("list[str]", r.lrange(MQTT_RECENT_KEY, 0, MQTT_RECENT_CAP - 1))
    recent: list[dict[str, Any]] = []
    verdict_counts: dict[str, int] = {}
    for raw in raw_entries:
        try:
            entry = json.loads(raw)
        except json.JSONDecodeError, ValueError:
            continue
        verdict = entry.get("verdict", "error")
        verdict_counts[verdict] = verdict_counts.get(verdict, 0) + 1
        at = entry.get("at")
        age_s = None if at is None else round(max(now_epoch - float(at), 0.0), 1)
        recent.append(
            {
                "age_s": age_s,
                "topic": entry.get("topic"),
                "vehicle_id": entry.get("vehicle_id"),
                "kind": entry.get("kind"),
                "verdict": verdict,
                "reason": entry.get("reason"),
                "run_id": entry.get("run_id"),
                "payload_summary": entry.get("payload_summary"),
            }
        )
    return recent, verdict_counts


def collect_mqtt(now_epoch: float | None = None) -> dict[str, Any]:
    """Report last-message age plus recent messages and verdict counts.

    `last_message_age_s` is per `MQTT_LAST_MESSAGE_AT_KEY`; `recent`/
    `verdict_counts` come from the capped `ops:mqtt:recent` list the
    consumer writes on every message (accepted or dropped).
    """
    try:
        r = get_redis()
        if now_epoch is None:
            now_epoch = time.time()
        last = cast("str | None", r.get(MQTT_LAST_MESSAGE_AT_KEY))
        age_s = None if last is None else round(max(now_epoch - float(last), 0.0), 1)
        recent, verdict_counts = _mqtt_recent_entries(r, now_epoch)
        return {
            "ok": True,
            "last_message_age_s": age_s,
            "recent": recent,
            "verdict_counts": verdict_counts,
        }
    except Exception as exc:  # noqa: BLE001
        return _fail(exc, "mqtt")


def collect_services() -> dict[str, Any]:
    """Assemble the `services` section.

    `services.ok` reflects whether this assembly step itself completed (it
    always does, barring a bug, since every sub-check below is already
    isolated in its own try/except) — NOT whether every sub-check
    succeeded. Each of database/redis/broker/celery/mqtt carries its own
    `ok`/`error` for that. This matches the frontend contract, which
    models `services` as ok:true-with-subsections vs. ok:false-with-error,
    the same shape every other top-level section uses.
    """
    return {
        "ok": True,
        "database": collect_database(),
        "redis": collect_redis(),
        "broker": collect_broker(),
        "celery": collect_celery(),
        "mqtt": collect_mqtt(),
    }
