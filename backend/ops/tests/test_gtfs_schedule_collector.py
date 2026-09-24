"""Tests for ops.collectors.gtfs_schedule — G1.1.

Uses the real (test) Postgres database since this collector only reads
`feed` app models; no Redis involved.
"""

from datetime import date, timedelta

import pytest
from django.core.cache import cache

from feed.models import (
    Agency,
    Calendar,
    CalendarDate,
    Feed,
    FeedInfo,
    Route,
    Stop,
    Trip,
)
from ops.collectors import gtfs_schedule as gtfs_schedule_module
from ops.collectors.gtfs_schedule import collect_gtfs_schedule, service_ids_active_on

TODAY = date(2026, 9, 23)  # a Wednesday


@pytest.fixture(autouse=True)
def _clear_schedule_cache():
    cache.delete(gtfs_schedule_module.CACHE_KEY)
    yield
    cache.delete(gtfs_schedule_module.CACHE_KEY)


@pytest.mark.django_db
class TestServiceIdsActiveOn:
    def test_weekday_calendar_within_range(self):
        feed = Feed.objects.create(feed_id="f1", is_current=True)
        Calendar.objects.create(
            feed=feed,
            service_id="weekday",
            monday=True,
            tuesday=True,
            wednesday=True,
            thursday=True,
            friday=True,
            saturday=False,
            sunday=False,
            start_date=TODAY - timedelta(days=30),
            end_date=TODAY + timedelta(days=30),
        )
        assert service_ids_active_on(feed, TODAY) == {"weekday"}
        # Sunday: the weekday calendar doesn't apply.
        assert service_ids_active_on(feed, TODAY + timedelta(days=4)) == set()

    def test_calendar_date_exceptions_add_and_remove(self):
        feed = Feed.objects.create(feed_id="f2", is_current=True)
        Calendar.objects.create(
            feed=feed,
            service_id="weekday",
            monday=True,
            tuesday=True,
            wednesday=True,
            thursday=True,
            friday=True,
            saturday=False,
            sunday=False,
            start_date=TODAY - timedelta(days=30),
            end_date=TODAY + timedelta(days=30),
        )
        # A service defined only via calendar_dates (no weekday ever true),
        # like GTFS allows: calendar.txt still needs the row so the model's
        # save() can resolve linked_service.
        Calendar.objects.create(
            feed=feed,
            service_id="holiday",
            monday=False,
            tuesday=False,
            wednesday=False,
            thursday=False,
            friday=False,
            saturday=False,
            sunday=False,
            start_date=TODAY - timedelta(days=30),
            end_date=TODAY + timedelta(days=30),
        )
        # Removed for today.
        CalendarDate.objects.create(
            feed=feed, service_id="weekday", date=TODAY, exception_type=2
        )
        # Added for today (not otherwise scheduled today via weekday flags).
        CalendarDate.objects.create(
            feed=feed, service_id="holiday", date=TODAY, exception_type=1
        )
        assert service_ids_active_on(feed, TODAY) == {"holiday"}

    def test_out_of_validity_range_is_inactive(self):
        feed = Feed.objects.create(feed_id="f3", is_current=True)
        Calendar.objects.create(
            feed=feed,
            service_id="weekday",
            monday=True,
            tuesday=True,
            wednesday=True,
            thursday=True,
            friday=True,
            saturday=False,
            sunday=False,
            start_date=TODAY + timedelta(days=1),
            end_date=TODAY + timedelta(days=30),
        )
        assert service_ids_active_on(feed, TODAY) == set()


@pytest.mark.django_db
class TestCollectGtfsSchedule:
    def test_no_current_feed_reports_all_null(self):
        result = collect_gtfs_schedule(now=TODAY)
        assert result["ok"] is True
        assert result["feed_id"] is None
        assert result["days_until_expiry"] is None
        assert result["service_active_today"] is False
        assert result["trips_scheduled_today"] == 0

    def test_current_feed_with_feed_info_and_active_service(self):
        feed = Feed.objects.create(feed_id="current", is_current=True)
        FeedInfo.objects.create(
            feed=feed,
            feed_publisher_name="SIMOVI",
            feed_publisher_url="https://simovi.org/",
            feed_lang="es",
            feed_start_date=TODAY - timedelta(days=10),
            feed_end_date=TODAY + timedelta(days=10),
            feed_version="v.test",
        )
        Calendar.objects.create(
            feed=feed,
            service_id="weekday",
            monday=True,
            tuesday=True,
            wednesday=True,
            thursday=True,
            friday=True,
            saturday=False,
            sunday=False,
            start_date=TODAY - timedelta(days=30),
            end_date=TODAY + timedelta(days=30),
        )
        Agency.objects.create(
            feed=feed,
            agency_id="SIMOVI",
            agency_name="SIMOVI",
            agency_url="https://simovi.org/",
            agency_timezone="America/Costa_Rica",
        )
        Route.objects.create(
            feed=feed,
            route_id="r1",
            agency_id="SIMOVI",
            route_short_name="1",
            route_long_name="Test",
            route_type=3,
        )
        Stop.objects.create(
            feed=feed, stop_id="s1", stop_name="Stop 1", stop_lat=9.9, stop_lon=-84.1
        )
        Trip.objects.create(
            feed=feed,
            trip_id="t1",
            route_id="r1",
            service_id="weekday",
            direction_id=0,
            wheelchair_accessible=0,
            bikes_allowed=0,
        )

        result = collect_gtfs_schedule(now=TODAY)
        assert result["ok"] is True
        assert result["feed_id"] == "current"
        assert result["feed_version"] == "v.test"
        assert result["validity_start"] == (TODAY - timedelta(days=10)).isoformat()
        assert result["validity_end"] == (TODAY + timedelta(days=10)).isoformat()
        assert result["days_until_expiry"] == 10
        assert result["service_active_today"] is True
        assert result["trips_scheduled_today"] == 1
        assert result["counts"] == {"routes": 1, "stops": 1, "trips": 1}

    def test_falls_back_to_calendar_range_without_feed_info(self):
        feed = Feed.objects.create(feed_id="current2", is_current=True)
        Calendar.objects.create(
            feed=feed,
            service_id="weekday",
            monday=True,
            tuesday=True,
            wednesday=True,
            thursday=True,
            friday=True,
            saturday=False,
            sunday=False,
            start_date=TODAY - timedelta(days=5),
            end_date=TODAY + timedelta(days=5),
        )
        result = collect_gtfs_schedule(now=TODAY)
        assert result["validity_start"] == (TODAY - timedelta(days=5)).isoformat()
        assert result["validity_end"] == (TODAY + timedelta(days=5)).isoformat()
        assert result["days_until_expiry"] == 5
