"""Collector for ops.snapshot's `gtfs.coverage` section.

Answers "of the trips that should be running right now, how many actually
have a bus on them?". Backed by Postgres (`feed`/`runs` apps) and Redis, so
results are cached for CACHE_TTL_S via Django's cache per round2_context.md's
"Cost rule" — `computed_age_s` is recomputed on every call (even a cache
hit) so the UI can show real freshness within the cache window.

"Scheduled now" = a trip whose service is active today (or was active
yesterday and the trip's stop_times run past midnight into today, GTFS's
hour>=24 post-midnight convention) and whose first departure..last arrival
window contains the current time.

"Tracked" = the trip's `trip:<trip_id>:current_run` Redis key exists. That
key is set on run begin and deleted on run end (runs/domain/lifecycle/
actions.py), so its mere presence already means "a non-ended run claims
this trip" — no separate Postgres lookup needed for that half.

`run_trip_issues` is the opposite direction: non-ended runs (Postgres)
whose `trip_id` doesn't resolve against the current feed's schedule at all,
or resolves but isn't scheduled today.
"""

import logging
import time
from datetime import date, timedelta
from typing import Any, cast

from django.core.cache import cache
from django.db.models import Max, Min
from django.utils import timezone

from feed.models import Feed, StopTime, Trip
from ops.collectors.gtfs_schedule import service_ids_active_on
from ops.collectors.runs import TERMINAL_STATES
from ops.redis_client import get_redis
from runs.models import Run

logger = logging.getLogger(__name__)

CACHE_KEY = "ops:gtfs_coverage:v1"
CACHE_TTL_S = 30
UNTRACKED_EXAMPLES_LIMIT = 20
SECONDS_PER_DAY = 86_400


def _trip_current_run_key(trip_id: str) -> str:
    """Redis string key for a trip's active run claim.

    Not in runs/domain/telemetry/keys.py (which only covers vehicle/
    operator scope) — written directly as this literal by
    runs/domain/lifecycle/actions.py, matching ops/collectors/
    redis_inventory.py's existing "pattern over the same template, not a
    second copy of the literal" treatment of `trip:<id>:current_run`.
    """
    return f"trip:{trip_id}:current_run"


def _in_service_trips(feed: Feed, now_dt) -> list[dict[str, Any]]:
    """Trips scheduled to be running at `now_dt`, today or from yesterday."""
    today: date = now_dt.date()
    yesterday = today - timedelta(days=1)
    now_s = now_dt.hour * 3600 + now_dt.minute * 60 + now_dt.second

    active_today = service_ids_active_on(feed, today)
    active_yesterday = service_ids_active_on(feed, yesterday)
    candidate_service_ids = active_today | active_yesterday
    if not candidate_service_ids:
        return []

    trips = list(
        Trip.objects.filter(feed=feed, service_id__in=candidate_service_ids).values(
            "trip_id", "route_id", "service_id"
        )
    )
    if not trips:
        return []

    # Keyed on the plain trip_id column, not linked_trip: the bulk importer
    # bypasses StopTime.save() (feed/models.py), so linked_trip is NULL on
    # real imported data while trip_id is always populated.
    windows = {
        row["trip_id"]: (row["first_dep"], row["last_arr"])
        for row in StopTime.objects.filter(
            feed=feed, trip_id__in=[t["trip_id"] for t in trips]
        )
        .values("trip_id")
        .annotate(first_dep=Min("departure_time"), last_arr=Max("arrival_time"))
    }

    in_service: list[dict[str, Any]] = []
    for trip in trips:
        window = windows.get(trip["trip_id"])
        if window is None or window[0] is None or window[1] is None:
            continue
        first_dep, last_arr = window
        first_dep_s = first_dep.hour * 3600 + first_dep.minute * 60 + first_dep.second
        last_arr_s = last_arr.hour * 3600 + last_arr.minute * 60 + last_arr.second

        running_today = (
            trip["service_id"] in active_today and first_dep_s <= now_s <= last_arr_s
        )
        # Post-midnight continuation of yesterday's service day: "now"
        # expressed relative to yesterday's midnight.
        running_from_yesterday = (
            trip["service_id"] in active_yesterday
            and first_dep_s <= (now_s + SECONDS_PER_DAY) <= last_arr_s
        )
        if running_today or running_from_yesterday:
            in_service.append(
                {
                    "trip_id": trip["trip_id"],
                    "route_id": trip["route_id"],
                    "scheduled_start": str(first_dep),
                    "scheduled_end": str(last_arr),
                }
            )
    return in_service


def _run_trip_issues(feed: Feed | None, active_today: set[str]) -> list[dict[str, Any]]:
    active_runs = list(
        Run.objects.exclude(run_lifecycle_state__in=TERMINAL_STATES)
        .exclude(trip_id__isnull=True)
        .exclude(trip_id="")
        .values("id", "trip_id")
    )
    if not active_runs:
        return []

    trip_service_by_id: dict[str, str] = {}
    if feed is not None:
        trip_service_by_id = dict(
            Trip.objects.filter(
                feed=feed, trip_id__in=[r["trip_id"] for r in active_runs]
            ).values_list("trip_id", "service_id")
        )

    issues: list[dict[str, Any]] = []
    for run in active_runs:
        trip_id = cast("str", run["trip_id"])
        service_id = trip_service_by_id.get(trip_id)
        if service_id is None:
            issue = "trip_not_in_schedule"
        elif service_id not in active_today:
            issue = "trip_not_scheduled_today"
        else:
            continue
        issues.append({"run_id": str(run["id"]), "trip_id": trip_id, "issue": issue})
    return issues


def _build_coverage(now_dt) -> dict[str, Any]:
    feed = Feed.objects.filter(is_current=True).order_by("-retrieved_at").first()
    if feed is None:
        return {
            "computed_at": time.time(),
            "scheduled_now": 0,
            "tracked_now": 0,
            "coverage_pct": None,
            "untracked_trips": [],
            "run_trip_issues": _run_trip_issues(None, set()),
        }

    in_service = _in_service_trips(feed, now_dt)
    scheduled_now = len(in_service)

    tracked_now = 0
    untracked: list[dict[str, Any]] = []
    if in_service:
        redis_client = get_redis()
        keys = [_trip_current_run_key(t["trip_id"]) for t in in_service]
        claims = cast("list[str | None]", redis_client.mget(keys))
        for trip, claim in zip(in_service, claims, strict=True):
            if claim:
                tracked_now += 1
            elif len(untracked) < UNTRACKED_EXAMPLES_LIMIT:
                untracked.append(trip)

    coverage_pct = (
        round(100.0 * tracked_now / scheduled_now, 1) if scheduled_now else None
    )

    active_today = service_ids_active_on(feed, now_dt.date())
    return {
        "computed_at": time.time(),
        "scheduled_now": scheduled_now,
        "tracked_now": tracked_now,
        "coverage_pct": coverage_pct,
        "untracked_trips": untracked,
        "run_trip_issues": _run_trip_issues(feed, active_today),
    }


def collect_gtfs_coverage(now_dt: Any | None = None) -> dict[str, Any]:
    """Assemble the `gtfs.coverage` section, cached for CACHE_TTL_S."""
    try:
        if now_dt is None:
            now_dt = timezone.localtime(timezone.now())
        cached = cache.get(CACHE_KEY)
        if cached is None:
            cached = _build_coverage(now_dt)
            cache.set(CACHE_KEY, cached, CACHE_TTL_S)
        computed_age_s = round(max(time.time() - cached["computed_at"], 0.0), 1)
        return {
            "ok": True,
            "computed_age_s": computed_age_s,
            "scheduled_now": cached["scheduled_now"],
            "tracked_now": cached["tracked_now"],
            "coverage_pct": cached["coverage_pct"],
            "untracked_trips": cached["untracked_trips"],
            "run_trip_issues": cached["run_trip_issues"],
        }
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        logger.exception("ops.collectors.gtfs_coverage: failed")
        return {"ok": False, "error": str(exc)[:200]}
