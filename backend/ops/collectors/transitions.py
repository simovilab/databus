"""Collector for ops.snapshot's `recent_transitions` section.

`rejected_by_guard` sums the per-minute Redis hash buckets
(`ops:guard_rejections:<YYYYMMDDHHMM>`) written by
runs.services.lifecycle.RunLifecycleService._check_guards (see the
instrumentation added there) over the last 15 minutes.
"""

import logging
from collections import Counter
from datetime import timedelta
from typing import Any

from django.utils import timezone

logger = logging.getLogger(__name__)

RECENT_WINDOW_MINUTES = 15
RECENT_TRANSITIONS_LIMIT = 50


def guard_rejection_bucket_key(moment) -> str:
    """Redis key for the per-minute guard-rejection hash bucket covering `moment`."""
    return f"ops:guard_rejections:{moment.strftime('%Y%m%d%H%M')}"


def sum_guard_rejections(redis_client, now=None) -> dict[str, int]:
    """Pure-ish aggregation over Redis hash buckets; safe to call with a fake client."""
    if now is None:
        now = timezone.now()
    totals: Counter[str] = Counter()
    for minutes_ago in range(RECENT_WINDOW_MINUTES):
        moment = now - timedelta(minutes=minutes_ago)
        key = guard_rejection_bucket_key(moment)
        try:
            bucket = redis_client.hgetall(key) or {}
        except Exception:  # noqa: BLE001
            bucket = {}
        for guard_name, count in bucket.items():
            try:
                totals[guard_name] += int(count)
            except (TypeError, ValueError):
                continue
    return dict(totals)


def collect_transitions(redis_client) -> dict[str, Any]:
    """Build ops.snapshot's `recent_transitions` section: last 15 minutes of
    RunLifecycleTransition rows plus guard-rejection counts."""
    try:
        from runs.models import RunLifecycleTransition

        now = timezone.now()
        cutoff = now - timedelta(minutes=RECENT_WINDOW_MINUTES)

        rows = (
            RunLifecycleTransition.objects.filter(timestamp__gte=cutoff)
            .order_by("-timestamp")[:RECENT_TRANSITIONS_LIMIT]
        )
        items = [
            {
                "run_id": str(row.run_id),
                "event": row.event_name,
                "from": row.from_state,
                "to": row.to_state,
                "age_s": round((now - row.timestamp).total_seconds(), 1),
            }
            for row in rows
        ]
        rejected_by_guard = sum_guard_rejections(redis_client, now=now)

        return {
            "ok": True,
            "items": items,
            "rejected_by_guard": rejected_by_guard,
        }
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        logger.exception("ops.collectors.transitions: failed")
        return {"ok": False, "error": str(exc)[:200]}
