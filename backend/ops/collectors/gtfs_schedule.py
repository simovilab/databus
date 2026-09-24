"""Collector for ops.snapshot's `gtfs.schedule` section.

Answers "is the GTFS Schedule data riders see correct and complete?": which
feed is current, how long its validity window has left, whether any service
is scheduled today, and basic entity counts. Backed by Postgres (`feed`
app), so results are cached for CACHE_TTL_S via Django's cache per
round2_context.md's "Cost rule" — `computed_age_s` is recomputed on every
call (even a cache hit) so the UI can show real freshness within the cache
window.

Validity window prefers `FeedInfo.feed_start_date`/`feed_end_date` (GTFS's
own `feed_info.txt`, optional); when a current feed has no FeedInfo row, it
falls back to the min/max of `Calendar.start_date`/`end_date` for that feed.
"""

import logging
import time
from datetime import date
from typing import Any

from django.core.cache import cache
from django.db.models import Max, Min
from django.utils import timezone

from feed.models import Calendar, CalendarDate, Feed, FeedInfo, Route, Stop, Trip

logger = logging.getLogger(__name__)

CACHE_KEY = "ops:gtfs_schedule:v1"
CACHE_TTL_S = 60

_WEEKDAY_FIELDS = (
    "monday",
    "tuesday",
    "wednesday",
    "thursday",
    "friday",
    "saturday",
    "sunday",
)


def service_ids_active_on(feed: Feed, on_date: date) -> set[str]:
    """Return the set of `service_id`s active for `feed` on `on_date`.

    Calendar weekday membership within the calendar's own start/end date
    range, with `calendar_dates` exceptions applied on top (exception_type
    1 = service added for this date, 2 = service removed for this date).
    """
    weekday_field = _WEEKDAY_FIELDS[on_date.weekday()]
    active = set(
        Calendar.objects.filter(
            feed=feed,
            start_date__lte=on_date,
            end_date__gte=on_date,
            **{weekday_field: True},
        ).values_list("service_id", flat=True)
    )
    for exception in CalendarDate.objects.filter(feed=feed, date=on_date):
        if exception.exception_type == 1:
            active.add(exception.service_id)
        elif exception.exception_type == 2:
            active.discard(exception.service_id)
    return active


def _validity_window(feed: Feed) -> tuple[date | None, date | None, str]:
    """Return (start, end, source) for `feed`'s validity window.

    `source` is "feed_info" when taken from FeedInfo, "calendar" when
    derived from Calendar's min/max dates, or "none" when neither exists.
    """
    info = FeedInfo.objects.filter(feed=feed).first()
    if info is not None and info.feed_start_date and info.feed_end_date:
        return info.feed_start_date, info.feed_end_date, "feed_info"
    agg = Calendar.objects.filter(feed=feed).aggregate(
        start=Min("start_date"), end=Max("end_date")
    )
    if agg["start"] and agg["end"]:
        return agg["start"], agg["end"], "calendar"
    return None, None, "none"


def _build_schedule(now: date) -> dict[str, Any]:
    feed = Feed.objects.filter(is_current=True).order_by("-retrieved_at").first()
    if feed is None:
        return {
            "computed_at": time.time(),
            "feed_id": None,
            "feed_version": None,
            "retrieved_at": None,
            "validity_start": None,
            "validity_end": None,
            "days_until_expiry": None,
            "service_active_today": False,
            "trips_scheduled_today": 0,
            "counts": {"routes": 0, "stops": 0, "trips": 0},
        }

    info = FeedInfo.objects.filter(feed=feed).first()
    validity_start, validity_end, _source = _validity_window(feed)
    days_until_expiry = (validity_end - now).days if validity_end else None

    active_service_ids = service_ids_active_on(feed, now)
    trips_scheduled_today = (
        Trip.objects.filter(feed=feed, service_id__in=active_service_ids).count()
        if active_service_ids
        else 0
    )

    return {
        "computed_at": time.time(),
        "feed_id": feed.feed_id,
        "feed_version": info.feed_version if info else None,
        "retrieved_at": feed.retrieved_at.isoformat() if feed.retrieved_at else None,
        "validity_start": validity_start.isoformat() if validity_start else None,
        "validity_end": validity_end.isoformat() if validity_end else None,
        "days_until_expiry": days_until_expiry,
        "service_active_today": bool(active_service_ids),
        "trips_scheduled_today": trips_scheduled_today,
        "counts": {
            "routes": Route.objects.filter(feed=feed).count(),
            "stops": Stop.objects.filter(feed=feed).count(),
            "trips": Trip.objects.filter(feed=feed).count(),
        },
    }


def collect_gtfs_schedule(now: date | None = None) -> dict[str, Any]:
    """Assemble the `gtfs.schedule` section, cached for CACHE_TTL_S."""
    try:
        if now is None:
            now = timezone.localdate()
        cached = cache.get(CACHE_KEY)
        if cached is None or cached.get("_as_of") != now.isoformat():
            cached = _build_schedule(now)
            cached["_as_of"] = now.isoformat()
            cache.set(CACHE_KEY, cached, CACHE_TTL_S)
        computed_age_s = round(max(time.time() - cached["computed_at"], 0.0), 1)
        return {
            "ok": True,
            "computed_age_s": computed_age_s,
            "feed_id": cached["feed_id"],
            "feed_version": cached["feed_version"],
            "retrieved_at": cached["retrieved_at"],
            "validity_start": cached["validity_start"],
            "validity_end": cached["validity_end"],
            "days_until_expiry": cached["days_until_expiry"],
            "service_active_today": cached["service_active_today"],
            "trips_scheduled_today": cached["trips_scheduled_today"],
            "counts": cached["counts"],
        }
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        logger.exception("ops.collectors.gtfs_schedule: failed")
        return {"ok": False, "error": str(exc)[:200]}
