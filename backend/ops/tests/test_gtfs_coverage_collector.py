"""Tests for ops.collectors.gtfs_coverage — G1.2.

Real (test) Postgres for `feed`/`runs` models, FakeRedis (no real Redis
connection) for the `trip:<id>:current_run` claim keys.
"""

from datetime import date, datetime, timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone

from feed.models import Agency, Calendar, Feed, Route, Stop, StopTime, Trip
from ops.collectors import gtfs_coverage as gtfs_coverage_module
from ops.collectors.gtfs_coverage import collect_gtfs_coverage
from ops.tests.fakes import FakeRedis
from runs.domain.lifecycle import RunLifecycleStates
from runs.models import Run

TODAY = date(2026, 9, 23)  # a Wednesday
NOW = timezone.make_aware(datetime(2026, 9, 23, 8, 15, 0))


@pytest.fixture(autouse=True)
def _clear_coverage_cache():
    cache.delete(gtfs_coverage_module.CACHE_KEY)
    yield
    cache.delete(gtfs_coverage_module.CACHE_KEY)


def _make_feed_with_trip(trip_id, service_id, start, end, route_id="r1"):
    feed = Feed.objects.filter(is_current=True).first()
    if feed is None:
        feed = Feed.objects.create(feed_id="current", is_current=True)
        Agency.objects.create(
            feed=feed,
            agency_id="SIMOVI",
            agency_name="SIMOVI",
            agency_url="https://simovi.org/",
            agency_timezone="America/Costa_Rica",
        )
        Route.objects.create(
            feed=feed,
            route_id=route_id,
            agency_id="SIMOVI",
            route_short_name="1",
            route_long_name="Test",
            route_type=3,
        )
        Stop.objects.create(
            feed=feed, stop_id="s1", stop_name="S1", stop_lat=9.9, stop_lon=-84.1
        )
        Stop.objects.create(
            feed=feed, stop_id="s2", stop_name="S2", stop_lat=9.91, stop_lon=-84.11
        )
    if not Calendar.objects.filter(feed=feed, service_id=service_id).exists():
        Calendar.objects.create(
            feed=feed,
            service_id=service_id,
            monday=service_id != "weekend",
            tuesday=service_id != "weekend",
            wednesday=service_id != "weekend",
            thursday=service_id != "weekend",
            friday=service_id != "weekend",
            saturday=service_id == "weekend",
            sunday=service_id == "weekend",
            start_date=TODAY - timedelta(days=30),
            end_date=TODAY + timedelta(days=30),
        )
    Trip.objects.create(
        feed=feed,
        trip_id=trip_id,
        route_id=route_id,
        service_id=service_id,
        direction_id=0,
        wheelchair_accessible=0,
        bikes_allowed=0,
    )
    StopTime.objects.create(
        feed=feed,
        trip_id=trip_id,
        stop_id="s1",
        stop_sequence=0,
        arrival_time=start,
        departure_time=start,
        pickup_type=0,
        drop_off_type=0,
    )
    StopTime.objects.create(
        feed=feed,
        trip_id=trip_id,
        stop_id="s2",
        stop_sequence=1,
        arrival_time=end,
        departure_time=end,
        pickup_type=0,
        drop_off_type=0,
    )
    return feed


@pytest.mark.django_db
class TestCollectGtfsCoverage:
    def test_no_current_feed_is_empty(self):
        result = collect_gtfs_coverage(now_dt=NOW)
        assert result["ok"] is True
        assert result["scheduled_now"] == 0
        assert result["coverage_pct"] is None

    def test_tracked_and_untracked_in_service_trips(self, monkeypatch):
        _make_feed_with_trip("t1", "weekday", "08:00:00", "08:30:00")
        _make_feed_with_trip("t2", "weekday", "08:00:00", "09:00:00")
        # Not currently in service (starts later today).
        _make_feed_with_trip("t3", "weekday", "10:00:00", "10:30:00")

        redis_client = FakeRedis()
        redis_client.set("trip:t1:current_run", "run-1")
        monkeypatch.setattr(gtfs_coverage_module, "get_redis", lambda: redis_client)

        result = collect_gtfs_coverage(now_dt=NOW)
        assert result["ok"] is True
        assert result["scheduled_now"] == 2  # t1, t2 — not t3
        assert result["tracked_now"] == 1
        assert result["coverage_pct"] == 50.0
        untracked_ids = {t["trip_id"] for t in result["untracked_trips"]}
        assert untracked_ids == {"t2"}

    def test_scheduled_now_counts_trip_with_unpopulated_linked_trip_fk(self):
        """Real imported data: linked_trip is NULL (bulk importer bypasses
        StopTime.save()), only the plain trip_id column is populated. A
        trip in its window must still count as scheduled_now (G1-fix)."""
        _make_feed_with_trip("t1", "weekday", "08:00:00", "08:30:00")
        # Simulate the bulk importer: null out linked_trip like real data,
        # bypassing StopTime.save() (which would normally re-populate it).
        StopTime.objects.filter(trip_id="t1").update(linked_trip=None)

        result = collect_gtfs_coverage(now_dt=NOW)
        assert result["ok"] is True
        assert result["scheduled_now"] == 1

    def test_run_trip_issues_for_unknown_and_unscheduled_trip(self):
        _make_feed_with_trip("t1", "weekday", "08:00:00", "08:30:00")
        _make_feed_with_trip("t5", "weekend", "08:00:00", "08:30:00")

        Run.objects.create(
            trip_id="does-not-exist",
            run_lifecycle_state=RunLifecycleStates.TRACKING.value,
        )
        Run.objects.create(
            trip_id="t5", run_lifecycle_state=RunLifecycleStates.TRACKING.value
        )
        # Ended run with a bad trip_id must NOT be reported.
        Run.objects.create(
            trip_id="also-does-not-exist",
            run_lifecycle_state=RunLifecycleStates.COMPLETED.value,
        )

        result = collect_gtfs_coverage(now_dt=NOW)
        issues_by_trip = {i["trip_id"]: i["issue"] for i in result["run_trip_issues"]}
        assert issues_by_trip["does-not-exist"] == "trip_not_in_schedule"
        assert issues_by_trip["t5"] == "trip_not_scheduled_today"
        assert "also-does-not-exist" not in issues_by_trip
