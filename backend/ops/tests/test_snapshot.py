"""ops.snapshot tests — all collectors and Redis are mocked/faked.

Verifies the top-level response shape matches the frontend contract exactly
and that one collector raising doesn't take down the others, without
touching Postgres or a real Redis server.
"""

from unittest.mock import patch

from django.core.cache import cache

from ops import snapshot as snapshot_module
from ops.tests.fakes import FakeRedis

CONTRACT_TOP_LEVEL_KEYS = {
    "generated_at",
    "poll_interval_s",
    "warnings",
    "services",
    "feeds",
    "runs",
    "vehicles",
    "recent_transitions",
    "tasks",
    "redis_inventory",
    "gtfs",
}


def _patched_collectors(**overrides):
    defaults = dict(
        collect_services=lambda: {
            "ok": True,
            "database": {"ok": True, "latency_ms": 1.0},
        },
        collect_feeds=lambda **kw: {
            "ok": True,
            "vehicle_positions": {},
            "trip_updates": {},
        },
        collect_runs=lambda redis_client: {
            "ok": True,
            "stuck_threshold_s": 900,
            "recently_ended_window_s": 1800,
            "counts_by_state": {},
            "items": [],
        },
        collect_vehicles=lambda redis_client, run_items: {"ok": True, "items": []},
        collect_transitions=lambda redis_client: {
            "ok": True,
            "items": [],
            "rejected_by_guard": {},
        },
        collect_tasks=lambda **kw: {"ok": True, "items": [], "position_poll": None},
        collect_redis_inventory=lambda redis_client: {
            "ok": True,
            "computed_age_s": 0.0,
            "truncated": False,
            "total_keys": 0,
            "orphan_total": 0,
            "orphan_examples": [],
            "families": [],
        },
        collect_gtfs_schedule=lambda **kw: {
            "ok": True,
            "computed_age_s": 0.0,
            "feed_id": None,
            "feed_version": None,
            "retrieved_at": None,
            "validity_start": None,
            "validity_end": None,
            "days_until_expiry": None,
            "service_active_today": False,
            "trips_scheduled_today": 0,
            "counts": {"routes": 0, "stops": 0, "trips": 0},
        },
        collect_gtfs_coverage=lambda **kw: {
            "ok": True,
            "computed_age_s": 0.0,
            "scheduled_now": 0,
            "tracked_now": 0,
            "coverage_pct": None,
            "untracked_trips": [],
            "run_trip_issues": [],
        },
    )
    defaults.update(overrides)
    return defaults


class TestBuildSnapshotShape:
    def test_top_level_keys_match_contract_exactly(self):
        patches = _patched_collectors()
        with (
            patch("ops.snapshot.get_redis", return_value=FakeRedis()),
            patch("ops.snapshot.collect_services", patches["collect_services"]),
            patch("ops.snapshot.collect_feeds", patches["collect_feeds"]),
            patch("ops.snapshot.collect_runs", patches["collect_runs"]),
            patch("ops.snapshot.collect_vehicles", patches["collect_vehicles"]),
            patch("ops.snapshot.collect_transitions", patches["collect_transitions"]),
            patch("ops.snapshot.collect_tasks", patches["collect_tasks"]),
            patch(
                "ops.snapshot.collect_redis_inventory",
                patches["collect_redis_inventory"],
            ),
            patch(
                "ops.snapshot.collect_gtfs_schedule",
                patches["collect_gtfs_schedule"],
            ),
            patch(
                "ops.snapshot.collect_gtfs_coverage",
                patches["collect_gtfs_coverage"],
            ),
        ):
            result = snapshot_module.build_snapshot()

        assert set(result.keys()) == CONTRACT_TOP_LEVEL_KEYS
        assert result["poll_interval_s"] == 3
        assert result["generated_at"].endswith("Z")

    def test_one_failing_collector_does_not_break_others(self):
        patches = _patched_collectors(
            collect_runs=lambda redis_client: {"ok": False, "error": "db down"}
        )
        with (
            patch("ops.snapshot.get_redis", return_value=FakeRedis()),
            patch("ops.snapshot.collect_services", patches["collect_services"]),
            patch("ops.snapshot.collect_feeds", patches["collect_feeds"]),
            patch("ops.snapshot.collect_runs", patches["collect_runs"]),
            patch("ops.snapshot.collect_vehicles", patches["collect_vehicles"]),
            patch("ops.snapshot.collect_transitions", patches["collect_transitions"]),
            patch("ops.snapshot.collect_tasks", patches["collect_tasks"]),
            patch(
                "ops.snapshot.collect_redis_inventory",
                patches["collect_redis_inventory"],
            ),
            patch(
                "ops.snapshot.collect_gtfs_schedule",
                patches["collect_gtfs_schedule"],
            ),
            patch(
                "ops.snapshot.collect_gtfs_coverage",
                patches["collect_gtfs_coverage"],
            ),
        ):
            result = snapshot_module.build_snapshot()

        assert result["runs"]["ok"] is False
        assert result["runs"]["error"] == "db down"
        # Other sections remained healthy.
        assert result["services"]["ok"] is True
        assert result["feeds"]["ok"] is True
        assert result["vehicles"]["ok"] is True
        assert result["recent_transitions"]["ok"] is True
        assert result["redis_inventory"]["ok"] is True
        # A SECTION_DOWN warning was derived for the failing section.
        assert any(
            w["code"] == "SECTION_DOWN" and w["ref"] == "runs"
            for w in result["warnings"]
        )


class TestGetCachedSnapshot:
    def setup_method(self):
        cache.delete(snapshot_module.CACHE_KEY)

    def teardown_method(self):
        cache.delete(snapshot_module.CACHE_KEY)

    def test_second_call_within_ttl_is_served_from_cache(self):
        patches = _patched_collectors()
        call_count = {"n": 0}

        def counting_collect_services():
            call_count["n"] += 1
            return patches["collect_services"]()

        with (
            patch("ops.snapshot.get_redis", return_value=FakeRedis()),
            patch("ops.snapshot.collect_services", counting_collect_services),
            patch("ops.snapshot.collect_feeds", patches["collect_feeds"]),
            patch("ops.snapshot.collect_runs", patches["collect_runs"]),
            patch("ops.snapshot.collect_vehicles", patches["collect_vehicles"]),
            patch("ops.snapshot.collect_transitions", patches["collect_transitions"]),
            patch("ops.snapshot.collect_tasks", patches["collect_tasks"]),
            patch(
                "ops.snapshot.collect_redis_inventory",
                patches["collect_redis_inventory"],
            ),
            patch(
                "ops.snapshot.collect_gtfs_schedule",
                patches["collect_gtfs_schedule"],
            ),
            patch(
                "ops.snapshot.collect_gtfs_coverage",
                patches["collect_gtfs_coverage"],
            ),
        ):
            first = snapshot_module.get_cached_snapshot()
            second = snapshot_module.get_cached_snapshot()

        assert call_count["n"] == 1
        assert first == second
