"""ops.collectors.vehicles tests using a fake Redis client — no DB, no real Redis."""

from datetime import datetime, timezone as dt_timezone
from unittest.mock import patch

from ops.collectors.vehicles import collect_vehicles
from ops.tests.fakes import FakeRedis

_NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=dt_timezone.utc)


class TestCollectVehicles:
    def test_vehicle_from_redis_with_fresh_position(self, settings):
        settings.VEHICLE_POSITION_MAX_AGE_SECONDS = 120
        r = FakeRedis()
        r.hset("vehicle:v1:metadata", mapping={"id": "v1"})
        r.hset(
            "vehicle:v1:position",
            mapping={
                "timestamp": int(_NOW.timestamp()) - 10,
                "latitude": "9.9",
                "longitude": "-84.1",
                "speed": "5",
                "bearing": "90",
            },
        )
        r.set("vehicle:v1:current_run", "run-9")
        r.hset(
            "run:run-9:vehicle_stop_status",
            mapping={"current_status": "IN_TRANSIT_TO", "stop_id": "S1"},
        )
        r.hset(
            "vehicle:v1:occupancy", mapping={"occupancy_status": "MANY_SEATS_AVAILABLE"}
        )

        with patch("ops.collectors.vehicles.timezone") as mock_tz:
            mock_tz.now.return_value = _NOW
            result = collect_vehicles(r, run_items=[])

        assert result["ok"] is True
        assert len(result["items"]) == 1
        item = result["items"][0]
        assert item["id"] == "v1"
        assert item["last_ping_age_s"] == 10.0
        assert item["stale"] is False
        assert item["position"] == {
            "lat": 9.9,
            "lon": -84.1,
            "speed": 5.0,
            "bearing": 90.0,
        }
        assert item["progression"]["stop_id"] == "S1"
        assert item["occupancy"] == "MANY_SEATS_AVAILABLE"
        assert item["current_run_id"] == "run-9"

    def test_vehicle_with_no_redis_telemetry_from_run_binding(self):
        r = FakeRedis()
        run_items = [{"id": "run-1", "vehicle_ids": ["v2"]}]

        result = collect_vehicles(r, run_items=run_items)

        assert result["ok"] is True
        item = result["items"][0]
        assert item["id"] == "v2"
        # No vehicle:v2:current_run claim key in Redis, so current_run_id is
        # None even though the run list binds v2 to run-1 (the binding is
        # only used to make v2 appear in the vehicle set).
        assert item["current_run_id"] is None
        assert item["position"] is None
        assert item["last_ping_age_s"] is None
        assert item["stale"] is True  # missing timestamp -> treated as stale

    def test_current_run_id_comes_from_redis_not_run_list(self):
        # Ground-truth bug: a vehicle listed against a stale/cancelled run in
        # the run list must NOT be shown as linked to it once Redis says the
        # vehicle's actual claim points elsewhere (or nowhere).
        r = FakeRedis()
        r.set("vehicle:v3:current_run", "run-current")
        run_items = [{"id": "run-stale", "vehicle_ids": ["v3"]}]

        result = collect_vehicles(r, run_items=run_items)

        item = result["items"][0]
        assert item["id"] == "v3"
        assert item["current_run_id"] == "run-current"

    def test_current_run_id_none_when_no_redis_claim_key(self):
        r = FakeRedis()
        run_items = [{"id": "run-cancelled", "vehicle_ids": ["v4"]}]

        result = collect_vehicles(r, run_items=run_items)

        item = result["items"][0]
        assert item["id"] == "v4"
        assert item["current_run_id"] is None

    def test_unexpected_failure_is_isolated(self):
        # run_items=None breaks the `for run in run_items` loop outside any
        # inner per-key try/except, exercising collect_vehicles' outer
        # section-isolation try/except.
        result = collect_vehicles(FakeRedis(), run_items=None)

        assert result["ok"] is False
        assert "error" in result
