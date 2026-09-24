"""Celery signal handlers that record per-task heartbeats for the ops `tasks` section.

Blind spot this closes: if Celery beat (the `scheduler` container) dies,
nothing is scheduled but the workers and queue consumers still look
healthy, so the dashboard stayed all green. Every beat-scheduled task now
writes `ops:task:<task_name>` on start/finish/failure; `ops.collectors.tasks`
reads those hashes and `ops.warnings` turns a stale one into TASK_OVERDUE
(or SCHEDULER_DOWN when every beat task is stale at once).

One generic mechanism (Celery signals) instead of editing each task body,
per the round-2 instrumentation pattern. Never allowed to break the task it
instruments: every handler is wrapped in try/except and only logs a warning
on failure.
"""

import logging
import time
from typing import Any

from celery.signals import task_failure, task_postrun, task_prerun, worker_ready

from databus.celery import app as celery_app
from ops.redis_client import TASK_TRACKING_SINCE_KEY, get_redis, task_heartbeat_key

logger = logging.getLogger(__name__)


def _beat_task_intervals() -> dict[str, float]:
    """Return {task_name: interval_s} for every beat_schedule entry on a fixed interval.

    The one crontab-scheduled entry (fetch-schedule-hourly-at-30) has no
    fixed interval to compare an age against, so it's excluded; every
    timedelta-scheduled entry, including the once-daily build-schedule, is
    included.
    """
    intervals: dict[str, float] = {}
    for entry in celery_app.conf.beat_schedule.values():
        schedule = entry["schedule"]
        seconds = getattr(schedule, "total_seconds", None)
        if seconds is None:
            continue
        intervals[entry["task"]] = seconds()
    return intervals


# Computed once at import time from the single source of truth
# (databus.celery.app.conf.beat_schedule) — never hardcoded twice.
BEAT_TASK_INTERVALS: dict[str, float] = _beat_task_intervals()

# task_id -> monotonic start time, used to compute duration_ms at postrun.
# Bounded in practice: entries are always popped at postrun, and only
# beat-scheduled task ids are ever inserted.
_task_start_monotonic: dict[str, float] = {}


@worker_ready.connect
def _on_worker_ready(**kwargs: Any) -> None:
    """Mark when heartbeat tracking started, once, the first time any worker comes up.

    `SET NX` so a later worker restart doesn't reset the marker: a never-run
    infrequent task (e.g. the once-daily build-schedule) should only be
    judged overdue once tracking itself has run longer than that task's own
    threshold, not every time a worker restarts.
    """
    try:
        get_redis().set(TASK_TRACKING_SINCE_KEY, time.time(), nx=True)
    except Exception:  # noqa: BLE001 - heartbeat recording must never break startup
        logger.warning("Failed to record task-tracking-since marker", exc_info=True)


@task_prerun.connect
def _on_task_prerun(sender=None, task_id=None, **kwargs: Any) -> None:
    name = getattr(sender, "name", None)
    if name not in BEAT_TASK_INTERVALS:
        return
    _task_start_monotonic[task_id] = time.monotonic()
    try:
        get_redis().hset(
            task_heartbeat_key(name), mapping={"last_started_at": time.time()}
        )
    except Exception:  # noqa: BLE001 - heartbeat recording must never break the task
        logger.warning(
            "Failed to record task-start heartbeat for %s", name, exc_info=True
        )


@task_postrun.connect
def _on_task_postrun(sender=None, task_id=None, state=None, **kwargs: Any) -> None:
    name = getattr(sender, "name", None)
    if name not in BEAT_TASK_INTERVALS:
        return
    start = _task_start_monotonic.pop(task_id, None)
    duration_ms = (
        round((time.monotonic() - start) * 1000) if start is not None else None
    )
    status = "ok" if state == "SUCCESS" else "error"
    try:
        r = get_redis()
        mapping: dict[str, Any] = {
            "last_finished_at": time.time(),
            "last_status": status,
        }
        if duration_ms is not None:
            mapping["duration_ms"] = duration_ms
        r.hset(task_heartbeat_key(name), mapping=mapping)
        if status == "ok":
            # Clear any error left behind by a previous failed run.
            r.hdel(task_heartbeat_key(name), "last_error")
    except Exception:  # noqa: BLE001 - heartbeat recording must never break the task
        logger.warning(
            "Failed to record task-finish heartbeat for %s", name, exc_info=True
        )


@task_failure.connect
def _on_task_failure(sender=None, exception=None, **kwargs: Any) -> None:
    name = getattr(sender, "name", None)
    if name not in BEAT_TASK_INTERVALS:
        return
    message = (
        f"{type(exception).__name__}: {exception}"[:200]
        if exception
        else "unknown error"
    )
    try:
        get_redis().hset(task_heartbeat_key(name), mapping={"last_error": message})
    except Exception:  # noqa: BLE001 - heartbeat recording must never break the task
        logger.warning(
            "Failed to record task-failure heartbeat for %s", name, exc_info=True
        )
