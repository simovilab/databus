"""Resolve a run's GTFS-RT TripDescriptor ``start_date`` / ``start_time``.

GTFS-RT recommends both fields on every scheduled trip descriptor so a
consumer can tell which instance of a (possibly repeating) trip_id a vehicle is
serving. ``CreateRunSerializer`` does not accept them, so they are derived at
run creation:

- ``start_time`` — the trip's first scheduled departure in the current feed
  (lowest ``stop_sequence``; falls back to its arrival time).
- ``start_date`` — the service date, i.e. today's local date in
  ``settings.TIME_ZONE``. ``StopTime.departure_time`` is a ``TimeField`` so
  schedule times never exceed 24:00:00 and there is no after-midnight service
  day rollover to account for.

The run's lifecycle ``INITIALIZE_RUN`` action already projects both onto the
``run:<id>:trip`` hash when set, which is what the feed builders read.
"""

from datetime import date, datetime, timedelta

from django.utils import timezone


def trip_start_time(trip_id: str) -> timedelta | None:
    """Return the trip's first scheduled departure as a duration since midnight.

    Returns ``None`` when there is no current feed, the trip has no stop times,
    or its first stop time carries neither a departure nor an arrival time.
    """
    from feed.models import Feed, StopTime

    feed = Feed.objects.filter(is_current=True).first()
    if feed is None:
        return None
    first = (
        StopTime.objects.filter(feed=feed, trip_id=trip_id)
        .order_by("stop_sequence")
        .only("departure_time", "arrival_time")
        .first()
    )
    if first is None:
        return None
    t = first.departure_time or first.arrival_time
    if t is None:
        return None
    return timedelta(hours=t.hour, minutes=t.minute, seconds=t.second)


def service_date(now: datetime | None = None) -> date:
    """Return today's service date in the project's local time zone."""
    return timezone.localdate(now)


def resolve_trip_start(trip_id: str, now: datetime | None = None) -> dict[str, object]:
    """Return ``Run`` field values for ``start_date`` / ``start_time``.

    ``start_time`` is omitted when it can't be derived, so the ``Run`` column
    stays null rather than holding a made-up value.
    """
    fields: dict[str, object] = {"start_date": service_date(now)}
    start_time = trip_start_time(trip_id)
    if start_time is not None:
        fields["start_time"] = start_time
    return fields
