"""Django-free tests for the GTFS-RT start-field and stale-ping fixes.

Covers ``format_trip_start_date`` / ``format_trip_start_time`` (TripDescriptor
start fields), ``is_position_stale`` and the stale-vehicle exclusion in
``assemble_vehicle_positions_feed``. Every feed goes through a real protobuf
``ParseDict`` + ``SerializeToString`` round trip.
"""

from datetime import date, datetime

from google.protobuf import json_format
from google.transit import gtfs_realtime_pb2 as gtfs_rt

from runs.domain.telemetry import keys
from schedule_engine.builders import (
    assemble_vehicle_positions_feed,
    build_trip_updates_feed,
    build_vehicle_positions_feed,
    format_trip_start_date,
    format_trip_start_time,
    is_position_stale,
)
from schedule_engine.tests.test_builders import FakeRedis

NOW = 1_700_000_000


def _seed(runs: dict[str, dict]) -> FakeRedis:
    """Seed one in-progress run per entry: {run_id: {vehicle, ts, trip...}}."""
    data: dict = {"runs:in_progress": set(runs)}
    for run_id, spec in runs.items():
        vehicle_id = spec["vehicle"]
        trip_fields = {
            k: v
            for k, v in spec.items()
            if k in ("start_date", "start_time") and v is not None
        }
        data[keys.run_key(run_id)] = {"vehicle": vehicle_id}
        data[keys.trip_key(run_id)] = {
            "trip_id": f"trip-{run_id}",
            "route_id": "route-1",
            **trip_fields,
        }
        position = {"latitude": "9.93", "longitude": "-84.08"}
        if spec.get("ts") is not None:
            position["timestamp"] = str(spec["ts"])
        data[keys.position_key(vehicle_id)] = position
    return FakeRedis(data)


def _round_trip(feed: dict) -> gtfs_rt.FeedMessage:
    msg = json_format.ParseDict(feed, gtfs_rt.FeedMessage())
    msg.SerializeToString()
    return msg


class TestFormatTripStartDate:
    def test_iso_date_string_is_compacted(self):
        assert format_trip_start_date("2024-08-29") == "20240829"

    def test_already_compact_string_is_returned_as_is(self):
        assert format_trip_start_date("20240829") == "20240829"

    def test_date_and_datetime_objects_are_formatted(self):
        assert format_trip_start_date(date(2024, 8, 29)) == "20240829"
        assert format_trip_start_date(datetime(2024, 8, 29, 7, 15)) == "20240829"

    def test_missing_or_unparseable_returns_none(self):
        assert format_trip_start_date(None) is None
        assert format_trip_start_date("") is None
        assert format_trip_start_date("29/08/2024") is None


class TestFormatTripStartTime:
    def test_normal_time_is_returned_as_is(self):
        assert format_trip_start_time("07:15:00") == "07:15:00"

    def test_past_midnight_time_is_not_wrapped(self):
        assert format_trip_start_time("25:10:00") == "25:10:00"

    def test_missing_or_malformed_returns_none(self):
        assert format_trip_start_time(None) is None
        assert format_trip_start_time("07:15") is None
        assert format_trip_start_time("07:60:00") is None


class TestIsPositionStale:
    def test_fresh_ping_is_kept(self):
        assert not is_position_stale(NOW - 30, now=NOW, max_age_seconds=120)

    def test_stale_ping_is_dropped(self):
        assert is_position_stale(NOW - 121, now=NOW, max_age_seconds=120)

    def test_exact_boundary_is_kept(self):
        assert not is_position_stale(NOW - 120, now=NOW, max_age_seconds=120)

    def test_missing_timestamp_is_dropped(self):
        assert is_position_stale(None, now=NOW, max_age_seconds=120)

    def test_zero_disables_filtering_entirely(self):
        assert not is_position_stale(NOW - 10_000, now=NOW, max_age_seconds=0)
        assert not is_position_stale(None, now=NOW, max_age_seconds=0)


class TestStartFieldsInFeeds:
    def test_iso_start_date_is_compacted_in_both_feeds(self):
        r = _seed({"r1": {"vehicle": "v1", "ts": NOW, "start_date": "2024-08-29",
                          "start_time": "25:10:00"}})
        vp = _round_trip(build_vehicle_positions_feed(r, now=NOW))
        tu = _round_trip(build_trip_updates_feed(r))
        for trip in (vp.entity[0].vehicle.trip, tu.entity[0].trip_update.trip):
            assert trip.start_date == "20240829"
            assert trip.start_time == "25:10:00"

    def test_invalid_start_fields_are_left_unset(self):
        r = _seed({"r1": {"vehicle": "v1", "ts": NOW, "start_date": "bad",
                          "start_time": "7h15"}})
        trip = _round_trip(build_trip_updates_feed(r)).entity[0].trip_update.trip
        assert not trip.HasField("start_date")
        assert not trip.HasField("start_time")


class TestStaleVehicleExclusion:
    def test_stale_and_timestampless_vehicles_are_excluded_and_counted(self):
        r = _seed({
            "fresh": {"vehicle": "v-fresh", "ts": NOW - 10},
            "stale": {"vehicle": "v-stale", "ts": NOW - 500},
            "no-ts": {"vehicle": "v-nots", "ts": None},
        })
        feed, excluded = assemble_vehicle_positions_feed(
            r, max_age_seconds=120, now=NOW
        )
        assert [e["id"] for e in feed["entity"]] == ["v-fresh"]
        assert excluded == 2
        _round_trip(feed)

    def test_zero_max_age_keeps_old_pings(self):
        r = _seed({"old": {"vehicle": "v-old", "ts": NOW - 10_000}})
        feed, excluded = assemble_vehicle_positions_feed(r, max_age_seconds=0, now=NOW)
        assert len(feed["entity"]) == 1
        assert excluded == 0
