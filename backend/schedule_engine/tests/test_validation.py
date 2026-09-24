"""Tests for schedule_engine.validation — G2 GTFS-Realtime validation.

Check functions (``check_header``, ``check_vehicle_position_entity``,
``check_trip_update_entity``) are pure and tested directly against
hand-built ``ScheduleIds``, no database needed. ``get_schedule_ids`` and the
``validate_*_feed`` wrappers touch Postgres and are marked ``django_db``.
"""

import pytest

from datetime import date

from feed.models import Agency, Calendar, Feed, Route, Stop, Trip
from schedule_engine import validation as validation_module
from schedule_engine.validation import (
    ScheduleIds,
    check_header,
    check_trip_update_entity,
    check_vehicle_position_entity,
    get_schedule_ids,
    validate_trip_updates_feed,
    validate_vehicle_positions_feed,
)

NOW = 1_700_000_000


def _make_feed_with_trip(
    *, feed_id="f1", trip_id="t1", route_id="r1", service_id="svc", stop_id="s1"
) -> Feed:
    """Create a current Feed with one Agency/Route/Calendar/Stop/Trip.

    Mirrors ops/tests/test_gtfs_coverage_collector.py's fixture shape: the
    schedule models' ``save()`` overrides resolve ``linked_*`` FKs eagerly,
    so Agency/Route/Calendar must exist before the Trip that references them.
    """
    feed = Feed.objects.create(feed_id=feed_id, is_current=True)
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
    Calendar.objects.create(
        feed=feed,
        service_id=service_id,
        monday=True,
        tuesday=True,
        wednesday=True,
        thursday=True,
        friday=True,
        saturday=True,
        sunday=True,
        start_date=date(2026, 1, 1),
        end_date=date(2026, 12, 31),
    )
    Stop.objects.create(
        feed=feed, stop_id=stop_id, stop_name="S1", stop_lat=9.9, stop_lon=-84.1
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
    return feed


SCHEDULE_IDS = ScheduleIds(
    trip_route={"t1": "r1"},
    route_ids=frozenset({"r1", "r2"}),
    stop_ids=frozenset({"s1"}),
)


@pytest.fixture(autouse=True)
def _reset_schedule_ids_cache():
    validation_module.reset_schedule_ids_cache()
    yield
    validation_module.reset_schedule_ids_cache()


def _codes(issues):
    return {issue.code for issue in issues}


class TestCheckHeader:
    def test_pass_valid_header(self):
        issues = check_header(
            {"gtfs_realtime_version": "2.0", "timestamp": NOW}, now=NOW
        )
        assert issues == []

    def test_missing_version(self):
        issues = check_header({"timestamp": NOW}, now=NOW)
        assert _codes(issues) == {"HEADER_VERSION_MISSING"}
        assert issues[0].severity == "error"
        assert issues[0].rule == "E038"

    def test_timestamp_in_future(self):
        issues = check_header(
            {"gtfs_realtime_version": "2.0", "timestamp": NOW + 120}, now=NOW
        )
        assert _codes(issues) == {"HEADER_TIMESTAMP_FUTURE"}
        assert issues[0].rule == "E050"


class TestCheckVehiclePositionEntity:
    def _entity(self, **overrides):
        base = {
            "id": "v1",
            "vehicle": {
                "trip": {
                    "trip_id": "t1",
                    "route_id": "r1",
                    "start_date": "20260923",
                    "start_time": "08:00:00",
                    "schedule_relationship": "SCHEDULED",
                },
                "stop_id": "s1",
                "timestamp": NOW,
                "position": {"latitude": 9.9, "longitude": -84.1},
            },
        }
        base["vehicle"].update(overrides)
        return base

    def test_pass_valid_entity(self):
        issues = check_vehicle_position_entity(
            self._entity(),
            SCHEDULE_IDS,
            header_timestamp=NOW,
            now=NOW,
            max_age_s=120,
        )
        assert issues == []

    def test_trip_id_unknown(self):
        entity = self._entity(trip={"trip_id": "ghost", "route_id": "r1"})
        issues = check_vehicle_position_entity(
            entity, SCHEDULE_IDS, header_timestamp=NOW, now=NOW, max_age_s=120
        )
        assert "TRIP_ID_UNKNOWN" in _codes(issues)

    def test_route_id_mismatch(self):
        entity = self._entity(
            trip={
                "trip_id": "t1",
                "route_id": "r2",
                "start_date": "20260923",
                "start_time": "08:00:00",
            }
        )
        issues = check_vehicle_position_entity(
            entity, SCHEDULE_IDS, header_timestamp=NOW, now=NOW, max_age_s=120
        )
        assert "ROUTE_ID_MISMATCH" in _codes(issues)

    def test_route_id_unknown(self):
        entity = self._entity(
            trip={
                "route_id": "rX",
                "start_date": "20260923",
                "start_time": "08:00:00",
            }
        )
        issues = check_vehicle_position_entity(
            entity, SCHEDULE_IDS, header_timestamp=NOW, now=NOW, max_age_s=120
        )
        assert "ROUTE_ID_UNKNOWN" in _codes(issues)

    def test_stop_id_unknown(self):
        entity = self._entity(stop_id="sX")
        issues = check_vehicle_position_entity(
            entity, SCHEDULE_IDS, header_timestamp=NOW, now=NOW, max_age_s=120
        )
        assert "STOP_ID_UNKNOWN" in _codes(issues)

    def test_trip_start_missing(self):
        entity = self._entity(trip={"trip_id": "t1", "route_id": "r1"})
        issues = check_vehicle_position_entity(
            entity, SCHEDULE_IDS, header_timestamp=NOW, now=NOW, max_age_s=120
        )
        found = [i for i in issues if i.code == "TRIP_START_MISSING"]
        assert found and found[0].severity == "warn" and found[0].rule == "E006"

    def test_timestamp_in_future(self):
        entity = self._entity(timestamp=NOW + 120)
        issues = check_vehicle_position_entity(
            entity, SCHEDULE_IDS, header_timestamp=NOW, now=NOW, max_age_s=120
        )
        assert "VP_TIMESTAMP_FUTURE" in _codes(issues)

    def test_position_stale_relative_to_header(self):
        entity = self._entity(timestamp=NOW - 500)
        issues = check_vehicle_position_entity(
            entity, SCHEDULE_IDS, header_timestamp=NOW, now=NOW, max_age_s=120
        )
        found = [i for i in issues if i.code == "VP_POSITION_STALE"]
        assert found and found[0].rule is None

    def test_position_out_of_range(self):
        entity = self._entity(position={"latitude": 95.0, "longitude": -84.1})
        issues = check_vehicle_position_entity(
            entity, SCHEDULE_IDS, header_timestamp=NOW, now=NOW, max_age_s=120
        )
        assert "VP_POSITION_INVALID" in _codes(issues)

    def test_position_null_island(self):
        entity = self._entity(position={"latitude": 0, "longitude": 0})
        issues = check_vehicle_position_entity(
            entity, SCHEDULE_IDS, header_timestamp=NOW, now=NOW, max_age_s=120
        )
        assert "VP_POSITION_INVALID" in _codes(issues)


class TestCheckTripUpdateEntity:
    def _entity(self, stop_time_update):
        return {
            "id": "v1",
            "trip_update": {
                "trip": {
                    "trip_id": "t1",
                    "route_id": "r1",
                    "start_date": "20260923",
                    "start_time": "08:00:00",
                },
                "stop_time_update": stop_time_update,
            },
        }

    def test_pass_valid_stop_time_updates(self):
        entity = self._entity(
            [
                {
                    "stop_sequence": 1,
                    "stop_id": "s1",
                    "arrival": {"time": 100},
                    "departure": {"time": 110},
                },
                {
                    "stop_sequence": 2,
                    "stop_id": "s1",
                    "arrival": {"time": 200},
                    "departure": {"time": 210},
                },
            ]
        )
        issues = check_trip_update_entity(entity, SCHEDULE_IDS)
        assert issues == []

    def test_stop_sequence_not_increasing(self):
        entity = self._entity(
            [
                {"stop_sequence": 2, "stop_id": "s1"},
                {"stop_sequence": 1, "stop_id": "s1"},
            ]
        )
        issues = check_trip_update_entity(entity, SCHEDULE_IDS)
        assert "TU_STOP_SEQUENCE_NOT_INCREASING" in _codes(issues)

    def test_stop_time_not_increasing(self):
        entity = self._entity(
            [
                {"stop_sequence": 1, "stop_id": "s1", "arrival": {"time": 200}},
                {"stop_sequence": 2, "stop_id": "s1", "arrival": {"time": 100}},
            ]
        )
        issues = check_trip_update_entity(entity, SCHEDULE_IDS)
        assert "TU_STOP_TIME_NOT_INCREASING" in _codes(issues)

    def test_departure_before_arrival(self):
        entity = self._entity(
            [
                {
                    "stop_sequence": 1,
                    "stop_id": "s1",
                    "arrival": {"time": 200},
                    "departure": {"time": 100},
                }
            ]
        )
        issues = check_trip_update_entity(entity, SCHEDULE_IDS)
        assert "TU_DEPARTURE_BEFORE_ARRIVAL" in _codes(issues)

    def test_stop_id_unknown(self):
        entity = self._entity([{"stop_sequence": 1, "stop_id": "sX"}])
        issues = check_trip_update_entity(entity, SCHEDULE_IDS)
        assert "STOP_ID_UNKNOWN" in _codes(issues)


@pytest.mark.django_db
class TestGetScheduleIds:
    def test_no_current_feed_returns_empty(self):
        ids = get_schedule_ids()
        assert ids == ScheduleIds()

    def test_loads_current_feed_ids(self):
        _make_feed_with_trip()
        ids = get_schedule_ids()
        assert ids.trip_route == {"t1": "r1"}
        assert ids.route_ids == frozenset({"r1"})
        assert ids.stop_ids == frozenset({"s1"})

    def test_cached_until_force_refresh(self):
        assert get_schedule_ids() == ScheduleIds()
        _make_feed_with_trip()
        # Still cached from the first (empty) call.
        assert get_schedule_ids() == ScheduleIds()
        assert get_schedule_ids(force_refresh=True).trip_route == {"t1": "r1"}


@pytest.mark.django_db
class TestValidateFeedWrappers:
    def test_validate_vehicle_positions_feed_summarizes_and_caps_examples(self):
        _make_feed_with_trip()
        feed_message = {
            "header": {"gtfs_realtime_version": "2.0", "timestamp": NOW},
            "entity": [
                {
                    "id": f"v{i}",
                    "vehicle": {
                        "trip": {"trip_id": "ghost", "route_id": "r1"},
                        "timestamp": NOW,
                        "position": {"latitude": 9.9, "longitude": -84.1},
                    },
                }
                for i in range(5)
            ],
        }
        summary = validate_vehicle_positions_feed(feed_message, max_age_s=120, now=NOW)
        assert summary["TRIP_ID_UNKNOWN"]["count"] == 5
        assert len(summary["TRIP_ID_UNKNOWN"]["examples"]) == 3
        assert summary["TRIP_ID_UNKNOWN"]["severity"] == "error"
        assert summary["TRIP_ID_UNKNOWN"]["rule"] == "E003"

    def test_validate_trip_updates_feed_no_issues_on_empty_feed(self):
        feed_message = {
            "header": {"gtfs_realtime_version": "2.0", "timestamp": NOW},
            "entity": [],
        }
        assert validate_trip_updates_feed(feed_message, now=NOW) == {}
