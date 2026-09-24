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


def build_warnings(snapshot: dict[str, Any]) -> list[dict[str, str]]:
    """Derive the top-level `warnings` list from an assembled ops snapshot."""
    warnings: list[dict[str, str]] = []

    for section_name in (
        "services",
        "feeds",
        "runs",
        "vehicles",
        "recent_transitions",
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

    return warnings
