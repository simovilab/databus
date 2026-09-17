"""Collector for ops.snapshot's `feeds` section.

Reads the `ops:feed:vehicle_positions` / `ops:feed:trip_updates` Redis
hashes written by schedule_engine.tasks.build_vehicle_positions() /
build_trip_updates() (see the instrumentation added at the end of each
task). Isolated in its own try/except per the ops app convention.

The frontend contract (frontend/app/types/ops.ts) requires
last_built_age_s/entities/stale_excluded/max_age_s as plain numbers, never
null, so a feed that hasn't built yet reports a large sentinel age (clearly
stale, never mistaken for "just built") and zero counts instead of null.
`header_timestamp` is the one field the frontend allows to be null/absent.
"""

import logging
import time
from typing import Any

from django.conf import settings

from ops.redis_client import get_redis

logger = logging.getLogger(__name__)

_VP_KEY = "ops:feed:vehicle_positions"
_TU_KEY = "ops:feed:trip_updates"

# Reported when a feed has no `ops:feed:*` hash yet (schedule-engine hasn't
# built it since the ops instrumentation was deployed). Comfortably above
# any FEED_STALE threshold so it is never mistaken for a healthy feed.
_NEVER_BUILT_AGE_S = 999_999.0


def _age_s(last_built_at: str | None, now_epoch: float) -> float:
    if not last_built_at:
        return _NEVER_BUILT_AGE_S
    return round(max(now_epoch - float(last_built_at), 0.0), 1)


def _int_or_default(value: str | None, default: int = 0) -> int:
    if value is None or value == "":
        return default
    return int(float(value))


def _int_or_none(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    return int(float(value))


def collect_feeds(now_epoch: float | None = None) -> dict[str, Any]:
    try:
        r = get_redis()
        if now_epoch is None:
            now_epoch = time.time()

        vp = r.hgetall(_VP_KEY) or {}
        tu = r.hgetall(_TU_KEY) or {}

        vehicle_positions = {
            "last_built_age_s": _age_s(vp.get("last_built_at"), now_epoch),
            "header_timestamp": _int_or_none(vp.get("header_timestamp")),
            "entities": _int_or_default(vp.get("entities")),
            "stale_excluded": _int_or_default(vp.get("stale_excluded")),
            # A config value, not feed-build data, so always populated.
            "max_age_s": settings.VEHICLE_POSITION_MAX_AGE_SECONDS,
        }
        trip_updates = {
            "last_built_age_s": _age_s(tu.get("last_built_at"), now_epoch),
            "header_timestamp": _int_or_none(tu.get("header_timestamp")),
            "entities": _int_or_default(tu.get("entities")),
        }
        return {
            "ok": True,
            "vehicle_positions": vehicle_positions,
            "trip_updates": trip_updates,
        }
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        logger.exception("ops.collectors.feeds: failed")
        return {"ok": False, "error": str(exc)[:200]}
