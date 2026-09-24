"""Pure warning derivation for the ops snapshot.

Takes the already-assembled section dicts and produces the top-level
`warnings` list. Kept dependency-free so it can be unit tested directly.
"""

from typing import Any

# A feed is considered stale once its age exceeds this multiple of the
# scheduler's 15s build interval (see databus/celery.py beat_schedule /
# ARCHITECTURE.md "Triggers `schedule-engine` every 15 seconds").
FEED_BUILD_INTERVAL_S = 15
FEED_STALE_MULTIPLIER = 3

# A beat task is overdue once its last start exceeds this multiple of its
# own interval, with a 60s floor so a fast task (e.g. fetch-positions at
# 10s) doesn't flap on a single missed tick.
TASK_OVERDUE_MULTIPLIER = 3
TASK_OVERDUE_MIN_S = 60


def _task_queue_name(task_name: str) -> str | None:
    """Map a beat-scheduled task's dotted name to the Celery queue it runs on."""
    if task_name.startswith("realtime_engine."):
        return "realtime_engine"
    if task_name.startswith("schedule_engine."):
        return "schedule_engine"
    return None


def build_warnings(snapshot: dict[str, Any]) -> list[dict[str, str]]:
    """Derive the top-level `warnings` list from an assembled ops snapshot."""
    warnings: list[dict[str, str]] = []

    for section_name in (
        "services",
        "feeds",
        "runs",
        "vehicles",
        "recent_transitions",
        "tasks",
    ):
        section = snapshot.get(section_name) or {}
        if not section.get("ok", True):
            warnings.append(
                {
                    "level": "error",
                    "code": "SECTION_DOWN",
                    "ref": section_name,
                    "msg": f"{section_name} section is unavailable: "
                    f"{section.get('error', 'unknown error')}",
                }
            )

    services = snapshot.get("services") or {}
    if services.get("ok"):
        for sub_name in ("database", "redis", "broker", "celery", "mqtt"):
            sub = services.get(sub_name) or {}
            if not sub.get("ok", True):
                warnings.append(
                    {
                        "level": "error",
                        "code": "SECTION_DOWN",
                        "ref": f"services.{sub_name}",
                        "msg": f"services.{sub_name} is unavailable: "
                        f"{sub.get('error', 'unknown error')}",
                    }
                )
        celery = services.get("celery") or {}
        if celery.get("ok") and not celery.get("workers"):
            warnings.append(
                {
                    "level": "warn",
                    "code": "NO_CELERY_WORKERS",
                    "ref": "services.celery",
                    "msg": "No Celery workers are currently active.",
                }
            )
        broker = services.get("broker") or {}
        if broker.get("ok"):
            for queue in broker.get("queues") or []:
                if queue.get("consumers") == 0:
                    warnings.append(
                        {
                            "level": "error",
                            "code": "QUEUE_NO_CONSUMER",
                            "ref": "services.broker",
                            "msg": f"Queue '{queue.get('name')}' has no consumers.",
                        }
                    )
        mqtt = services.get("mqtt") or {}
        if mqtt.get("ok") and mqtt.get("last_message_age_s") is None:
            warnings.append(
                {
                    "level": "warn",
                    "code": "MQTT_SILENT",
                    "ref": "services.mqtt",
                    "msg": "No MQTT message has ever been recorded.",
                }
            )

    feeds = snapshot.get("feeds") or {}
    if feeds.get("ok"):
        threshold = FEED_BUILD_INTERVAL_S * FEED_STALE_MULTIPLIER
        for feed_name in ("vehicle_positions", "trip_updates"):
            feed = feeds.get(feed_name) or {}
            age = feed.get("last_built_age_s")
            if age is None:
                warnings.append(
                    {
                        "level": "warn",
                        "code": "FEED_NEVER_BUILT",
                        "ref": f"feeds.{feed_name}",
                        "msg": f"{feed_name} has never been built.",
                    }
                )
            elif age > threshold:
                msg = (
                    f"{feed_name} has not been rebuilt in {age:.0f}s "
                    f"(expected every {FEED_BUILD_INTERVAL_S}s)."
                )
                last_error = feed.get("last_error")
                if last_error:
                    msg += f" Last error: {last_error}"
                warnings.append(
                    {
                        "level": "warn",
                        "code": "FEED_STALE",
                        "ref": f"feeds.{feed_name}",
                        "msg": msg,
                    }
                )

    runs_section = snapshot.get("runs") or {}
    if runs_section.get("ok"):
        for item in runs_section.get("items", []):
            for flag in item.get("flags", []):
                code = {
                    "STUCK": "RUN_STUCK",
                    "SILENT_VEHICLE": "SILENT_VEHICLE",
                    "CLAIM_MISMATCH": "CLAIM_MISMATCH",
                }.get(flag, flag)
                warnings.append(
                    {
                        "level": "warn",
                        "code": code,
                        "ref": item.get("id"),
                        "msg": f"Run {item.get('id')} flagged {flag}.",
                    }
                )

    tasks_section = snapshot.get("tasks") or {}
    if tasks_section.get("ok"):
        items = tasks_section.get("items", [])
        active_queue_names: set[str] = set()
        services_for_tasks = snapshot.get("services") or {}
        if services_for_tasks.get("ok"):
            celery = services_for_tasks.get("celery") or {}
            if celery.get("ok"):
                for worker in celery.get("workers") or []:
                    active_queue_names.update(worker.get("queues") or [])

        overdue_items = []
        for item in items:
            queue = _task_queue_name(item.get("name", ""))
            # Only judge a task overdue while its own worker is confirmed up;
            # a down worker is already a QUEUE_NO_CONSUMER/NO_CELERY_WORKERS
            # warning, not a scheduler problem.
            if queue is not None and queue not in active_queue_names:
                continue
            interval = item.get("interval_s") or 0
            threshold = max(interval * TASK_OVERDUE_MULTIPLIER, TASK_OVERDUE_MIN_S)
            age = item.get("last_started_age_s")
            if age is None or age > threshold:
                overdue_items.append(item)

        if items and len(overdue_items) == len(items):
            # Every beat task overdue at once is Celery beat itself being
            # down, not N independent task problems — one consolidated
            # warning instead of N per-task ones.
            warnings.append(
                {
                    "level": "error",
                    "code": "SCHEDULER_DOWN",
                    "ref": "tasks",
                    "msg": "All beat-scheduled tasks are overdue; "
                    "Celery beat (the scheduler) is likely down.",
                }
            )
        else:
            for item in overdue_items:
                age = item.get("last_started_age_s")
                age_desc = (
                    "never run" if age is None else f"last started {age:.0f}s ago"
                )
                warnings.append(
                    {
                        "level": "error",
                        "code": "TASK_OVERDUE",
                        "ref": item.get("name"),
                        "msg": f"{item.get('name')} is overdue: {age_desc} "
                        f"(expected every {item.get('interval_s'):.0f}s).",
                    }
                )

        position_poll = tasks_section.get("position_poll")
        if position_poll and position_poll.get("sensors_in_service", 0) > 0:
            if position_poll.get("failure_count", 0) >= position_poll.get(
                "sensors_in_service", 0
            ):
                warnings.append(
                    {
                        "level": "error",
                        "code": "POLL_ALL_FAILED",
                        "ref": "tasks.position_poll",
                        "msg": f"All {position_poll.get('sensors_in_service')} "
                        "in-service position sensor(s) failed on the last poll.",
                    }
                )

    return warnings
