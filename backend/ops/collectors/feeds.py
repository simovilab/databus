"""Collector for ops.snapshot's `feeds` section.

Reads the `ops:feed:vehicle_positions` / `ops:feed:trip_updates` Redis
hashes written by schedule_engine.tasks.build_vehicle_positions() /
build_trip_updates() (see the instrumentation added at the end of each
task). Isolated in its own try/except per the ops app convention.

The frontend contract (frontend/app/types/ops.ts) now allows
last_built_age_s/header_timestamp/entities/stale_excluded to be null: a
feed that hasn't built yet (no `ops:feed:*` hash written since the ops
instrumentation was deployed) reports null for all of those rather than a
fabricated sentinel age or zero counts. `max_age_s` is always populated
since it comes from Django settings, not feed-build data.

`last_error` / `last_error_age_s` surface the most recent build failure
(short exception type + message, cleared on the next successful build);
both are null when the last build succeeded or no failure was ever
recorded.

`validation` surfaces schedule_engine.validation's per-build GTFS-RT
validation summary (written by tasks.py's `_record_ops_feed_validation`),
parsed from its compact JSON form: `{code: {count, severity, rule,
examples}}`. Null when validation has never run for this feed (pre-G2 hash,
or a validation run that itself failed — see `validation_error`).
"""

import json
import logging
import time
from typing import Any, cast

from django.conf import settings

from ops.redis_client import get_redis

logger = logging.getLogger(__name__)

_VP_KEY = "ops:feed:vehicle_positions"
_TU_KEY = "ops:feed:trip_updates"


def _age_s(last_built_at: str | None, now_epoch: float) -> float | None:
    if not last_built_at:
        return None
    return round(max(now_epoch - float(last_built_at), 0.0), 1)


def _int_or_default(value: str | None, default: int = 0) -> int:
    if value is None or value == "":
        return default
    return int(float(value))


def _int_or_none(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    return int(float(value))


def _validation_or_none(raw: str | None) -> dict[str, Any] | None:
    """Parse the `validation` hash field's compact JSON, tolerating corruption."""
    if not raw:
        return None
    try:
        return cast("dict[str, Any]", json.loads(raw))
    except ValueError, TypeError:
        logger.warning("ops.collectors.feeds: malformed validation JSON, dropping")
        return None


def collect_feeds(now_epoch: float | None = None) -> dict[str, Any]:
    """Assemble the `feeds` section from the `ops:feed:*` Redis hashes."""
    try:
        r = get_redis()
        if now_epoch is None:
            now_epoch = time.time()

        vp = cast("dict[str, str]", r.hgetall(_VP_KEY)) or {}
        tu = cast("dict[str, str]", r.hgetall(_TU_KEY)) or {}

        vp_built = bool(vp.get("last_built_at"))
        tu_built = bool(tu.get("last_built_at"))

        vehicle_positions = {
            "last_built_age_s": _age_s(vp.get("last_built_at"), now_epoch),
            "header_timestamp": _int_or_none(vp.get("header_timestamp")),
            "entities": _int_or_default(vp.get("entities")) if vp_built else None,
            "stale_excluded": (
                _int_or_default(vp.get("stale_excluded")) if vp_built else None
            ),
            # A config value, not feed-build data, so always populated.
            "max_age_s": settings.VEHICLE_POSITION_MAX_AGE_SECONDS,
            "last_error": vp.get("last_error") or None,
            "last_error_age_s": _age_s(vp.get("last_error_at"), now_epoch),
            "validation": _validation_or_none(vp.get("validation")),
        }
        trip_updates = {
            "last_built_age_s": _age_s(tu.get("last_built_at"), now_epoch),
            "header_timestamp": _int_or_none(tu.get("header_timestamp")),
            "entities": _int_or_default(tu.get("entities")) if tu_built else None,
            "last_error": tu.get("last_error") or None,
            "last_error_age_s": _age_s(tu.get("last_error_at"), now_epoch),
            "validation": _validation_or_none(tu.get("validation")),
        }
        return {
            "ok": True,
            "vehicle_positions": vehicle_positions,
            "trip_updates": trip_updates,
        }
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        logger.exception("ops.collectors.feeds: failed")
        return {"ok": False, "error": str(exc)[:200]}
