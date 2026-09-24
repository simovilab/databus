"""Collector for ops.snapshot's `redis_inventory` section.

Groups every Redis key into a family by pattern and flags run-scoped
"orphans" — keys for a run that's no longer tracked anywhere. A bounded
SCAN (count=500, hard cap SCAN_HARD_CAP keys visited) keeps this safe on a
large keyspace; results are cached for CACHE_TTL_S via Django's cache since
a SCAN is far more expensive than the few O(1) reads the rest of the
snapshot does (see round2_context.md's "Cost rule"). `computed_age_s` is
recomputed on every call (even a cache hit) so the UI can show real
freshness within the cache window.

Family patterns mirror the key templates in
`runs/domain/telemetry/keys.py`, plus `runs:tracking` / `runs:in_progress`
(read directly, not via keys.py) and the `<scope>:<id>:current_run` claim
keys (`vehicle`/`operator`/`trip`, written by
`runs/domain/lifecycle/actions.py`). Listed once here per keys.py's own
"no other module should hardcode these key strings" — these are patterns
over those same templates, not a second copy of the literals.

Every `ops:*` key (see `ops/redis_client.py`) is its own family and is
never treated as unknown or orphaned.
"""

import logging
import re
import time
from typing import Any

from django.core.cache import cache

from ops.redis_client import get_redis

logger = logging.getLogger(__name__)

CACHE_KEY = "ops:redis_inventory:v1"
CACHE_TTL_S = 30
SCAN_COUNT = 500
SCAN_HARD_CAP = 20_000
ORPHAN_EXAMPLES_LIMIT = 10
FAMILY_SAMPLES_LIMIT = 3

_RUN_SUFFIX_FAMILIES: list[tuple[str, re.Pattern[str]]] = [
    ("run_trip", re.compile(r"^run:(?P<id>[^:]+):trip$")),
    ("run_vehicle_stop_status", re.compile(r"^run:(?P<id>[^:]+):vehicle_stop_status$")),
    ("run_congestion_level", re.compile(r"^run:(?P<id>[^:]+):congestion_level$")),
    ("run_stop_time_updates", re.compile(r"^run:(?P<id>[^:]+):stop_time_updates$")),
    ("run_hash", re.compile(r"^run:(?P<id>[^:]+)$")),
    ("runs_last_seen", re.compile(r"^runs:last_seen:(?P<id>[^:]+)$")),
]

_VEHICLE_SUFFIX_FAMILIES: list[tuple[str, re.Pattern[str]]] = [
    ("vehicle_position", re.compile(r"^vehicle:(?P<id>[^:]+):position$")),
    ("vehicle_occupancy", re.compile(r"^vehicle:(?P<id>[^:]+):occupancy$")),
    ("vehicle_metadata", re.compile(r"^vehicle:(?P<id>[^:]+):metadata$")),
]

# scope:<id>:current_run claim keys. Their VALUE (a run id), not the key
# itself, is what's checked for orphan-ness (see _find_current_run_orphans).
_CURRENT_RUN_RE = re.compile(r"^(?P<scope>vehicle|operator|trip):[^:]+:current_run$")


def classify_key(key: str) -> tuple[str, str | None]:
    """Return (family_name, run_id) for one Redis key.

    `run_id` is the run this key belongs to when the family is directly
    orphan-checkable by key name alone (run_hash, run_trip, ...,
    runs_last_seen); None otherwise, including for `*_current_run` keys
    (those need their stored value, not their name, checked separately).
    """
    if key in ("runs:tracking", "runs:in_progress"):
        return key, None
    if key.startswith("ops:"):
        return "ops", None
    current_run_match = _CURRENT_RUN_RE.match(key)
    if current_run_match:
        return f"{current_run_match.group('scope')}_current_run", None
    for name, pattern in _RUN_SUFFIX_FAMILIES:
        match = pattern.match(key)
        if match:
            return name, match.group("id")
    for name, pattern in _VEHICLE_SUFFIX_FAMILIES:
        match = pattern.match(key)
        if match:
            return name, None
    return "unknown", None


def _scan_all_keys(redis_client: Any) -> tuple[list[str], bool]:
    """Bounded SCAN of the whole keyspace. Returns (keys, truncated)."""
    keys: list[str] = []
    cursor = 0
    while True:
        cursor, batch = redis_client.scan(cursor=cursor, count=SCAN_COUNT)
        keys.extend(batch)
        if len(keys) >= SCAN_HARD_CAP:
            return keys[:SCAN_HARD_CAP], True
        if cursor == 0:
            return keys, False


def _find_current_run_orphans(
    redis_client: Any, current_run_keys: list[str], known_run_ids: set[str]
) -> set[str]:
    """Of the given `*_current_run` keys, which point at an unknown run id."""
    if not current_run_keys:
        return set()
    try:
        values = redis_client.mget(current_run_keys)
    except Exception:  # noqa: BLE001 - best-effort; treat as no orphans found
        logger.exception("ops.collectors.redis_inventory: mget failed")
        return set()
    return {
        key
        for key, value in zip(current_run_keys, values, strict=True)
        if value is not None and value not in known_run_ids
    }


def _known_run_ids(redis_client: Any) -> set[str]:
    """Every run id considered "live": in Redis's tracking sets, or a
    non-terminal Run row in Postgres.
    """
    from ops.collectors.runs import TERMINAL_STATES
    from runs.models import Run

    non_terminal_ids = {
        str(run_id)
        for run_id in Run.objects.exclude(
            run_lifecycle_state__in=TERMINAL_STATES
        ).values_list("id", flat=True)
    }
    try:
        tracking_set = set(redis_client.smembers("runs:tracking") or set())
    except Exception:  # noqa: BLE001
        tracking_set = set()
    try:
        in_progress_set = set(redis_client.smembers("runs:in_progress") or set())
    except Exception:  # noqa: BLE001
        in_progress_set = set()
    return non_terminal_ids | tracking_set | in_progress_set


def _build_inventory(redis_client: Any) -> dict[str, Any]:
    known_run_ids = _known_run_ids(redis_client)
    all_keys, truncated = _scan_all_keys(redis_client)

    families: dict[str, dict[str, Any]] = {}
    current_run_keys: list[str] = []
    for key in all_keys:
        family, run_id = classify_key(key)
        bucket = families.setdefault(family, {"count": 0, "samples": [], "orphans": []})
        bucket["count"] += 1
        if len(bucket["samples"]) < FAMILY_SAMPLES_LIMIT:
            bucket["samples"].append(key)
        if family.endswith("_current_run"):
            current_run_keys.append(key)
        elif run_id is not None and run_id not in known_run_ids:
            bucket["orphans"].append(key)

    for key in _find_current_run_orphans(redis_client, current_run_keys, known_run_ids):
        family, _ = classify_key(key)
        families[family]["orphans"].append(key)

    orphan_total = 0
    orphan_examples: list[str] = []
    family_list: list[dict[str, Any]] = []
    for name in sorted(families):
        bucket = families[name]
        orphan_total += len(bucket["orphans"])
        orphan_examples.extend(bucket["orphans"])
        family_list.append(
            {
                "name": name,
                "count": bucket["count"],
                "orphan_count": len(bucket["orphans"]),
                "samples": bucket["samples"],
            }
        )

    return {
        "computed_at": time.time(),
        "truncated": truncated,
        "total_keys": len(all_keys),
        "orphan_total": orphan_total,
        "orphan_examples": orphan_examples[:ORPHAN_EXAMPLES_LIMIT],
        "families": family_list,
    }


def collect_redis_inventory(redis_client: Any | None = None) -> dict[str, Any]:
    """Assemble the `redis_inventory` section, cached for CACHE_TTL_S."""
    try:
        r = redis_client if redis_client is not None else get_redis()
        cached = cache.get(CACHE_KEY)
        if cached is None:
            cached = _build_inventory(r)
            cache.set(CACHE_KEY, cached, CACHE_TTL_S)
        computed_age_s = round(max(time.time() - cached["computed_at"], 0.0), 1)
        return {
            "ok": True,
            "computed_age_s": computed_age_s,
            "truncated": cached["truncated"],
            "total_keys": cached["total_keys"],
            "orphan_total": cached["orphan_total"],
            "orphan_examples": cached["orphan_examples"],
            "families": cached["families"],
        }
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        logger.exception("ops.collectors.redis_inventory: failed")
        return {"ok": False, "error": str(exc)[:200]}
