"""Tests for runs.services.trip_start: GTFS-RT TripDescriptor start_date/start_time."""

from datetime import UTC, date, datetime, time, timedelta

import pytest

from feed.models import Feed, StopTime
from runs.services.trip_start import resolve_trip_start, service_date, trip_start_time


def _stop_time(feed: Feed, seq: int, dep: time | None, arr: time | None = None) -> None:
    # bulk_create skips StopTime.save(), which resolves linked Trip/Stop rows
    # this module never reads.
    StopTime.objects.bulk_create(
        [
            StopTime(
                feed=feed,
                trip_id="trip-1",
                stop_id=f"stop-{seq}",
                stop_sequence=seq,
                departure_time=dep,
                arrival_time=arr,
                pickup_type=0,
                drop_off_type=0,
            )
        ]
    )


@pytest.fixture
def feed(db) -> Feed:
    return Feed.objects.create(feed_id="feed-1", is_current=True)


def test_start_time_is_first_departure_by_stop_sequence(feed: Feed) -> None:
    _stop_time(feed, 2, time(19, 25))
    _stop_time(feed, 1, time(19, 10, 30))
    _stop_time(feed, 3, time(19, 40))
    assert trip_start_time("trip-1") == timedelta(hours=19, minutes=10, seconds=30)


def test_start_time_falls_back_to_arrival(feed: Feed) -> None:
    _stop_time(feed, 1, None, arr=time(6, 21))
    assert trip_start_time("trip-1") == timedelta(hours=6, minutes=21)


def test_start_time_ignores_non_current_feed(feed: Feed) -> None:
    old = Feed.objects.create(feed_id="feed-old", is_current=False)
    _stop_time(old, 1, time(5, 0))
    assert trip_start_time("trip-1") is None


def test_start_time_none_without_current_feed(db) -> None:
    assert trip_start_time("trip-1") is None


def test_service_date_uses_local_time_zone(settings) -> None:
    settings.TIME_ZONE = "America/Costa_Rica"  # UTC-6
    # 03:00 UTC on the 25th is still 21:00 on the 24th in Costa Rica.
    assert service_date(datetime(2026, 9, 25, 3, 0, tzinfo=UTC)) == date(2026, 9, 24)


def test_resolve_trip_start_both_fields(feed: Feed, settings) -> None:
    settings.TIME_ZONE = "America/Costa_Rica"
    _stop_time(feed, 1, time(19, 10))
    now = datetime(2026, 9, 24, 18, 0, tzinfo=UTC)
    assert resolve_trip_start("trip-1", now) == {
        "start_date": date(2026, 9, 24),
        "start_time": timedelta(hours=19, minutes=10),
    }


def test_resolve_trip_start_omits_unknown_start_time(db) -> None:
    fields = resolve_trip_start("missing-trip")
    assert set(fields) == {"start_date"}
