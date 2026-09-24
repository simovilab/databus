"""ops.collectors.tasks tests using a fake Redis client — no DB, no real Redis."""

import json

from ops.collectors.tasks import collect_tasks
from ops.tests.fakes import FakeRedis


def _patch_beat_intervals(monkeypatch, intervals):
    monkeypatch.setattr("ops.collectors.tasks.BEAT_TASK_INTERVALS", intervals)


class TestCollectTasks:
    def test_never_run_task_reports_nulls(self, monkeypatch):
        r = FakeRedis()
        monkeypatch.setattr("ops.collectors.tasks.get_redis", lambda: r)
        _patch_beat_intervals(
            monkeypatch, {"realtime_engine.tasks.fetch_positions": 10.0}
        )

        result = collect_tasks(now_epoch=1_000_000)

        assert result["ok"] is True
        assert result["position_poll"] is None
        assert result["tracking_since_age_s"] is None
        item = result["items"][0]
        assert item["name"] == "realtime_engine.tasks.fetch_positions"
        assert item["interval_s"] == 10.0
        assert item["last_started_age_s"] is None
        assert item["last_status"] is None
        assert item["last_error"] is None

    def test_reads_tracking_since_age(self, monkeypatch):
        r = FakeRedis()
        r.set("ops:task:_tracking_since", 999_940)
        monkeypatch.setattr("ops.collectors.tasks.get_redis", lambda: r)
        _patch_beat_intervals(monkeypatch, {})

        result = collect_tasks(now_epoch=1_000_000)

        assert result["tracking_since_age_s"] == 60.0

    def test_reads_recorded_heartbeat(self, monkeypatch):
        r = FakeRedis()
        r.hset(
            "ops:task:realtime_engine.tasks.scan_stale_runs",
            mapping={
                "last_started_at": 999_970,
                "last_finished_at": 999_971,
                "duration_ms": 42,
                "last_status": "ok",
            },
        )
        monkeypatch.setattr("ops.collectors.tasks.get_redis", lambda: r)
        _patch_beat_intervals(
            monkeypatch, {"realtime_engine.tasks.scan_stale_runs": 30.0}
        )

        result = collect_tasks(now_epoch=1_000_000)

        item = result["items"][0]
        assert item["last_started_age_s"] == 30.0
        assert item["last_finished_age_s"] == 29.0
        assert item["duration_ms"] == 42
        assert item["last_status"] == "ok"
        assert item["last_error"] is None

    def test_reads_position_poll_summary(self, monkeypatch):
        r = FakeRedis()
        r.hset(
            "ops:poll:positions",
            mapping={
                "sensors_active": 3,
                "sensors_in_service": 2,
                "readings_received": 2,
                "readings_published": 2,
                "failure_count": 0,
                "failures_json": json.dumps([]),
                "duration_ms": 120,
                "at": 999_995,
            },
        )
        monkeypatch.setattr("ops.collectors.tasks.get_redis", lambda: r)
        _patch_beat_intervals(monkeypatch, {})

        result = collect_tasks(now_epoch=1_000_000)

        poll = result["position_poll"]
        assert poll["sensors_active"] == 3
        assert poll["sensors_in_service"] == 2
        assert poll["failure_count"] == 0
        assert poll["age_s"] == 5.0

    def test_redis_failure_is_isolated(self, monkeypatch):
        def _boom():
            raise ConnectionError("redis down")

        monkeypatch.setattr("ops.collectors.tasks.get_redis", _boom)

        result = collect_tasks()

        assert result["ok"] is False
        assert "error" in result
