"""Collector for ops.snapshot's `tasks` section.

Reads the `ops:task:<task_name>` hashes written by ops.task_heartbeats'
Celery signal handlers (one per beat-scheduled task) and the
`ops:poll:positions` hash written by realtime_engine.tasks.fetch_positions.
Isolated in its own try/except per the ops app convention; `null` for any
task that has never run since the instrumentation was deployed.
"""

import json
import logging
import time
from typing import Any, cast

from ops.redis_client import (
    POSITION_POLL_KEY,
    TASK_TRACKING_SINCE_KEY,
    get_redis,
    task_heartbeat_key,
)
from ops.task_heartbeats import BEAT_TASK_INTERVALS

logger = logging.getLogger(__name__)


def _age_s(at: str | None, now_epoch: float) -> float | None:
    if not at:
        return None
    return round(max(now_epoch - float(at), 0.0), 1)


def collect_tasks(now_epoch: float | None = None) -> dict[str, Any]:
    """Assemble the `tasks` section: per-task heartbeats and the position-poll summary."""
    try:
        r = get_redis()
        if now_epoch is None:
            now_epoch = time.time()

        items = []
        for name, interval_s in sorted(BEAT_TASK_INTERVALS.items()):
            h = cast("dict[str, str]", r.hgetall(task_heartbeat_key(name))) or {}
            items.append(
                {
                    "name": name,
                    "interval_s": interval_s,
                    "last_started_age_s": _age_s(h.get("last_started_at"), now_epoch),
                    "last_finished_age_s": _age_s(h.get("last_finished_at"), now_epoch),
                    "duration_ms": (
                        int(h["duration_ms"]) if h.get("duration_ms") else None
                    ),
                    "last_status": h.get("last_status"),
                    "last_error": h.get("last_error") or None,
                }
            )

        poll_hash = cast("dict[str, str]", r.hgetall(POSITION_POLL_KEY)) or {}
        if poll_hash:
            try:
                failures = json.loads(poll_hash.get("failures_json") or "[]")
            except ValueError, TypeError:
                failures = []
            position_poll = {
                "sensors_active": int(poll_hash.get("sensors_active", 0)),
                "sensors_in_service": int(poll_hash.get("sensors_in_service", 0)),
                "readings_received": int(poll_hash.get("readings_received", 0)),
                "readings_published": int(poll_hash.get("readings_published", 0)),
                "failure_count": int(poll_hash.get("failure_count", 0)),
                "failures": failures,
                "duration_ms": int(poll_hash.get("duration_ms", 0)),
                "age_s": _age_s(poll_hash.get("at"), now_epoch),
            }
        else:
            position_poll = None

        tracking_since = cast("str | None", r.get(TASK_TRACKING_SINCE_KEY))
        return {
            "ok": True,
            "items": items,
            "position_poll": position_poll,
            "tracking_since_age_s": _age_s(tracking_since, now_epoch),
        }
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        logger.exception("ops.collectors.tasks: failed")
        return {"ok": False, "error": str(exc)[:200]}
