"""Pure warning derivation for the ops snapshot.

Takes the already-assembled section dicts and produces the top-level
`warnings` list. Kept dependency-free so it can be unit tested directly.
"""

from typing import Any

from django.conf import settings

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

# A beat task at this interval or below counts as "frequent" for
# SCHEDULER_DOWN purposes: if every frequent task is overdue at once, beat
# itself is almost certainly down. Infrequent tasks (e.g. the once-daily
# build-schedule, interval 86400s) are excluded from that check since a dead
# beat wouldn't make them overdue for hours; they still get their own
# TASK_OVERDUE if genuinely overdue.
FREQUENT_TASK_MAX_INTERVAL_S = 300

# MQTT_ALL_DROPPED fires when the last N recent-message entries are all
# non-accepted — a smaller run than MQTT_RECENT_CAP so it can fire well
# before the whole capped list has cycled.
MQTT_ALL_DROPPED_WINDOW = 10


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
        "redis_inventory",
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
        if mqtt.get("ok"):
            recent = mqtt.get("recent") or []
            last_n = recent[:MQTT_ALL_DROPPED_WINDOW]
            if len(last_n) >= MQTT_ALL_DROPPED_WINDOW and all(
                item.get("verdict") != "accepted" for item in last_n
            ):
                reason_counts: dict[str, int] = {}
                for item in last_n:
                    reason = item.get("reason") or "unknown"
                    reason_counts[reason] = reason_counts.get(reason, 0) + 1
                dominant_reason = max(reason_counts, key=lambda r: reason_counts[r])
                warnings.append(
                    {
                        "level": "warn",
                        "code": "MQTT_ALL_DROPPED",
                        "ref": "services.mqtt",
                        "msg": f"The last {len(last_n)} MQTT messages were all "
                        f"dropped or errored (most common reason: "
                        f"{dominant_reason}).",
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

            validation = feed.get("validation") or {}
            error_codes = {
                code: v
                for code, v in validation.items()
                if v.get("severity") == "error"
            }
            warn_codes = {
                code: v for code, v in validation.items() if v.get("severity") == "warn"
            }
            if error_codes:
                top = sorted(
                    error_codes.items(), key=lambda kv: kv[1]["count"], reverse=True
                )[:3]
                top_msg = ", ".join(f"{code} x{v['count']}" for code, v in top)
                warnings.append(
                    {
                        "level": "error",
                        "code": "GTFS_RT_ERRORS",
                        "ref": f"feeds.{feed_name}",
                        "msg": f"{feed_name} GTFS-RT validation: {top_msg}.",
                    }
                )
            if warn_codes:
                top = sorted(
                    warn_codes.items(), key=lambda kv: kv[1]["count"], reverse=True
                )[:3]
                top_msg = ", ".join(f"{code} x{v['count']}" for code, v in top)
                warnings.append(
                    {
                        "level": "warn",
                        "code": "GTFS_RT_WARNINGS",
                        "ref": f"feeds.{feed_name}",
                        "msg": f"{feed_name} GTFS-RT validation: {top_msg}.",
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
        tracking_since_age_s = tasks_section.get("tracking_since_age_s")
        active_queue_names: set[str] = set()
        services_for_tasks = snapshot.get("services") or {}
        if services_for_tasks.get("ok"):
            celery = services_for_tasks.get("celery") or {}
            if celery.get("ok"):
                for worker in celery.get("workers") or []:
                    active_queue_names.update(worker.get("queues") or [])

        judged_items = []
        overdue_items = []
        for item in items:
            queue = _task_queue_name(item.get("name", ""))
            # Only judge a task overdue while its own worker is confirmed up;
            # a down worker is already a QUEUE_NO_CONSUMER/NO_CELERY_WORKERS
            # warning, not a scheduler problem.
            if queue is not None and queue not in active_queue_names:
                continue
            judged_items.append(item)
            interval = item.get("interval_s") or 0
            threshold = max(interval * TASK_OVERDUE_MULTIPLIER, TASK_OVERDUE_MIN_S)
            age = item.get("last_started_age_s")
            if age is None:
                # Never run since heartbeat tracking began. Only overdue if
                # tracking itself has been running longer than the task's
                # own threshold — otherwise this is a fresh
                # worker/deployment and the task simply hasn't had its
                # first tick yet (e.g. the once-daily build-schedule right
                # after a restart).
                if (
                    tracking_since_age_s is not None
                    and tracking_since_age_s > threshold
                ):
                    overdue_items.append(item)
            elif age > threshold:
                overdue_items.append(item)

        frequent_items = [
            item
            for item in judged_items
            if (item.get("interval_s") or 0) <= FREQUENT_TASK_MAX_INTERVAL_S
        ]
        frequent_overdue = [item for item in overdue_items if item in frequent_items]

        if frequent_items and len(frequent_overdue) == len(frequent_items):
            # Every frequently-scheduled beat task overdue at once is Celery
            # beat itself being down, not N independent task problems — one
            # consolidated warning instead of N per-task ones. Suppress the
            # per-task TASK_OVERDUE for those frequent tasks; an infrequent
            # task that's also overdue still gets its own.
            warnings.append(
                {
                    "level": "error",
                    "code": "SCHEDULER_DOWN",
                    "ref": "tasks",
                    "msg": "All frequently-scheduled beat tasks are "
                    "overdue; Celery beat (the scheduler) is likely down.",
                }
            )
            remaining_overdue = [
                item for item in overdue_items if item not in frequent_items
            ]
        else:
            remaining_overdue = overdue_items

        for item in remaining_overdue:
            age = item.get("last_started_age_s")
            age_desc = "never run" if age is None else f"last started {age:.0f}s ago"
            warnings.append(
                {
                    "level": "error",
                    "code": "TASK_OVERDUE",
                    "ref": item.get("name"),
                    "msg": f"{item.get('name')} is overdue: {age_desc} "
                    f"(expected every {item.get('interval_s'):.0f}s).",
                }
            )

    redis_inventory = snapshot.get("redis_inventory") or {}
    if redis_inventory.get("ok") and redis_inventory.get("orphan_total", 0) > 0:
        families_with_orphans = sorted(
            (
                f
                for f in redis_inventory.get("families", [])
                if f.get("orphan_count", 0) > 0
            ),
            key=lambda f: f["orphan_count"],
            reverse=True,
        )
        top_family = (
            families_with_orphans[0]["name"] if families_with_orphans else "unknown"
        )
        warnings.append(
            {
                "level": "warn",
                "code": "REDIS_ORPHANS",
                "ref": "redis_inventory",
                "msg": f"{redis_inventory.get('orphan_total')} orphaned Redis "
                f"key(s) found (top family: {top_family}).",
            }
        )

    if tasks_section.get("ok"):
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

    gtfs = snapshot.get("gtfs") or {}
    for sub_name in ("schedule", "coverage"):
        sub = gtfs.get(sub_name) or {}
        if not sub.get("ok", True):
            warnings.append(
                {
                    "level": "error",
                    "code": "SECTION_DOWN",
                    "ref": f"gtfs.{sub_name}",
                    "msg": f"gtfs.{sub_name} is unavailable: "
                    f"{sub.get('error', 'unknown error')}",
                }
            )

    schedule = gtfs.get("schedule") or {}
    if schedule.get("ok"):
        if schedule.get("feed_id") is None:
            warnings.append(
                {
                    "level": "error",
                    "code": "GTFS_NO_CURRENT_FEED",
                    "ref": "gtfs.schedule",
                    "msg": "No current GTFS feed is set.",
                }
            )
        else:
            days_until_expiry = schedule.get("days_until_expiry")
            if days_until_expiry is not None:
                if days_until_expiry < 0:
                    warnings.append(
                        {
                            "level": "error",
                            "code": "GTFS_EXPIRED",
                            "ref": "gtfs.schedule",
                            "msg": f"The current GTFS feed expired "
                            f"{-days_until_expiry} day(s) ago "
                            f"(valid through {schedule.get('validity_end')}).",
                        }
                    )
                elif days_until_expiry < settings.OPS_GTFS_EXPIRY_WARN_DAYS:
                    warnings.append(
                        {
                            "level": "warn",
                            "code": "GTFS_EXPIRING",
                            "ref": "gtfs.schedule",
                            "msg": f"The current GTFS feed expires in "
                            f"{days_until_expiry} day(s) "
                            f"(valid through {schedule.get('validity_end')}).",
                        }
                    )
            if not schedule.get("service_active_today"):
                warnings.append(
                    {
                        "level": "warn",
                        "code": "GTFS_NO_SERVICE_TODAY",
                        "ref": "gtfs.schedule",
                        "msg": "No GTFS service is active today.",
                    }
                )

    coverage = gtfs.get("coverage") or {}
    if coverage.get("ok"):
        for issue in coverage.get("run_trip_issues") or []:
            warnings.append(
                {
                    "level": "error",
                    "code": "RUN_TRIP_NOT_IN_SCHEDULE",
                    "ref": issue.get("run_id"),
                    "msg": f"Run {issue.get('run_id')} has trip_id "
                    f"'{issue.get('trip_id')}' ({issue.get('issue')}).",
                }
            )

    return warnings
