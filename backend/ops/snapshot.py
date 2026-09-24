"""Assembles the full GET /api/ops/snapshot response.

Cached for ~2s (Django's default cache) so many open dashboard tabs
polling every `poll_interval_s` don't multiply load on Postgres/Redis.
"""

from datetime import datetime, timezone as dt_timezone
from typing import Any

from django.core.cache import cache

from ops.collectors.feeds import collect_feeds
from ops.collectors.gtfs_coverage import collect_gtfs_coverage
from ops.collectors.gtfs_schedule import collect_gtfs_schedule
from ops.collectors.redis_inventory import collect_redis_inventory
from ops.collectors.runs import collect_runs
from ops.collectors.services import collect_services
from ops.collectors.tasks import collect_tasks
from ops.collectors.transitions import collect_transitions
from ops.collectors.vehicles import collect_vehicles
from ops.redis_client import get_redis
from ops.warnings import build_warnings

CACHE_KEY = "ops:snapshot:v1"
CACHE_TTL_S = 2
POLL_INTERVAL_S = 3


def build_snapshot() -> dict[str, Any]:
    """Collect every ops.snapshot section fresh (no cache) and attach warnings."""
    redis_client = get_redis()

    services = collect_services()
    feeds = collect_feeds()
    runs_section = collect_runs(redis_client)
    run_items = runs_section.get("items", []) if runs_section.get("ok") else []
    vehicles = collect_vehicles(redis_client, run_items)
    recent_transitions = collect_transitions(redis_client)
    tasks = collect_tasks()
    redis_inventory = collect_redis_inventory(redis_client)
    gtfs = {
        "schedule": collect_gtfs_schedule(),
        "coverage": collect_gtfs_coverage(),
    }

    snapshot = {
        "generated_at": datetime.now(dt_timezone.utc)
        .isoformat()
        .replace("+00:00", "Z"),
        "poll_interval_s": POLL_INTERVAL_S,
        "services": services,
        "feeds": feeds,
        "runs": runs_section,
        "vehicles": vehicles,
        "recent_transitions": recent_transitions,
        "tasks": tasks,
        "redis_inventory": redis_inventory,
        "gtfs": gtfs,
    }
    snapshot["warnings"] = build_warnings(snapshot)
    return snapshot


def get_cached_snapshot() -> dict[str, Any]:
    """Return the cached snapshot, building and caching a fresh one on a miss."""
    cached = cache.get(CACHE_KEY)
    if cached is not None:
        return cached
    snapshot = build_snapshot()
    cache.set(CACHE_KEY, snapshot, CACHE_TTL_S)
    return snapshot
