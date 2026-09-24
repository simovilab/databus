"""Tests for ops.collectors.redis_inventory — E3.1.

No real Redis connection: uses FakeRedis. Django's cache is cleared around
every test since collect_redis_inventory caches under a module-level key.
"""

from datetime import date

import pytest
from django.core.cache import cache

from ops.collectors import redis_inventory as redis_inventory_module
from ops.collectors.redis_inventory import classify_key, collect_redis_inventory
from ops.tests.fakes import FakeRedis
from runs.domain.lifecycle import RunLifecycleStates
from runs.domain.telemetry import keys
from runs.models import Run


@pytest.fixture(autouse=True)
def _clear_inventory_cache():
    cache.delete(redis_inventory_module.CACHE_KEY)
    yield
    cache.delete(redis_inventory_module.CACHE_KEY)


class TestClassifyKey:
    def test_run_scoped_families(self):
        assert classify_key("run:abc") == ("run_hash", "abc")
        assert classify_key("run:abc:trip") == ("run_trip", "abc")
        assert classify_key("run:abc:vehicle_stop_status") == (
            "run_vehicle_stop_status",
            "abc",
        )
        assert classify_key("run:abc:congestion_level") == (
            "run_congestion_level",
            "abc",
        )
        assert classify_key("run:abc:stop_time_updates") == (
            "run_stop_time_updates",
            "abc",
        )
        assert classify_key("runs:last_seen:abc") == ("runs_last_seen", "abc")

    def test_vehicle_scoped_families(self):
        assert classify_key("vehicle:V-1:position") == ("vehicle_position", None)
        assert classify_key("vehicle:V-1:occupancy") == ("vehicle_occupancy", None)
        assert classify_key("vehicle:V-1:metadata") == ("vehicle_metadata", None)

    def test_current_run_claim_families(self):
        assert classify_key("vehicle:V-1:current_run") == ("vehicle_current_run", None)
        assert classify_key("operator:OP-1:current_run") == (
            "operator_current_run",
            None,
        )
        assert classify_key("trip:T-1:current_run") == ("trip_current_run", None)

    def test_runs_tracking_sets_are_their_own_family(self):
        assert classify_key("runs:tracking") == ("runs:tracking", None)
        assert classify_key("runs:in_progress") == ("runs:in_progress", None)

    def test_ops_keys_are_never_unknown(self):
        assert classify_key("ops:mqtt:recent") == ("ops", None)
        assert classify_key("ops:task:build_schedule") == ("ops", None)
        assert classify_key("ops:snapshot:v1") == ("ops", None)

    def test_unmatched_key_is_unknown(self):
        assert classify_key("something:weird") == ("unknown", None)


@pytest.mark.django_db
class TestCollectRedisInventory:
    def test_reports_family_counts_and_samples(self):
        run = Run.objects.create(
            trip_id="trip-1",
            route_id="route-1",
            direction_id=0,
            start_date=date.today(),
            run_lifecycle_state=RunLifecycleStates.TRACKING,
        )
        r = FakeRedis()
        r.hset(keys.run_key(str(run.id)), mapping={"a": "1"})
        r.set("vehicle:V-1:current_run", str(run.id))
        r.set("mystery:key", "1")

        section = collect_redis_inventory(r)

        assert section["ok"] is True
        assert section["truncated"] is False
        names = {f["name"] for f in section["families"]}
        assert "run_hash" in names
        assert "vehicle_current_run" in names
        assert "unknown" in names
        run_hash_family = next(
            f for f in section["families"] if f["name"] == "run_hash"
        )
        assert run_hash_family["count"] == 1
        assert run_hash_family["samples"] == [keys.run_key(str(run.id))]

    def test_orphaned_run_hash_is_flagged(self):
        r = FakeRedis()
        r.hset("run:gone", mapping={"a": "1"})

        section = collect_redis_inventory(r)

        assert section["orphan_total"] == 1
        assert section["orphan_examples"] == ["run:gone"]
        run_hash_family = next(
            f for f in section["families"] if f["name"] == "run_hash"
        )
        assert run_hash_family["orphan_count"] == 1

    def test_orphaned_current_run_claim_is_flagged_by_value(self):
        r = FakeRedis()
        r.set("vehicle:V-1:current_run", "long-gone-run")

        section = collect_redis_inventory(r)

        assert section["orphan_total"] == 1
        assert "vehicle:V-1:current_run" in section["orphan_examples"]

    def test_current_run_claim_pointing_at_tracked_run_is_not_orphaned(self):
        r = FakeRedis()
        r.sadd("runs:tracking", "run-1")
        r.set("vehicle:V-1:current_run", "run-1")

        section = collect_redis_inventory(r)

        assert section["orphan_total"] == 0

    def test_no_orphans_when_empty(self):
        r = FakeRedis()

        section = collect_redis_inventory(r)

        assert section["ok"] is True
        assert section["orphan_total"] == 0
        assert section["orphan_examples"] == []
        assert section["total_keys"] == 0

    def test_result_is_cached_for_ttl(self):
        r = FakeRedis()
        r.hset("run:1", mapping={"a": "1"})

        first = collect_redis_inventory(r)
        r.hset("run:2", mapping={"a": "1"})
        second = collect_redis_inventory(r)

        assert first["total_keys"] == second["total_keys"] == 1

    def test_failure_is_isolated(self):
        class BrokenRedis:
            def scan(self, cursor=0, match=None, count=None):
                raise RuntimeError("redis down")

        section = collect_redis_inventory(BrokenRedis())

        assert section["ok"] is False
        assert "error" in section
