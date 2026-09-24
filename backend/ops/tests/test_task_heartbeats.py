"""ops.task_heartbeats tests — Celery signal handlers write to a fake Redis client.

Calls the connected signal handlers directly (not via a real Celery task
run) since that's all `task_prerun`/`task_postrun`/`task_failure` receivers
ever get: `sender` (the task object) and a handful of kwargs.
"""

from types import SimpleNamespace

from ops import task_heartbeats
from ops.redis_client import TASK_TRACKING_SINCE_KEY, task_heartbeat_key
from ops.tests.fakes import FakeRedis

TASK_NAME = "realtime_engine.tasks.scan_stale_runs"


def _sender(name=TASK_NAME):
    return SimpleNamespace(name=name)


class TestBeatTaskIntervals:
    def test_derived_from_the_real_beat_schedule(self):
        # Sanity check against the real databus.celery beat_schedule rather
        # than a mock, so a future beat-schedule edit that forgets to update
        # this module's derivation is caught.
        assert (
            "realtime_engine.tasks.fetch_positions"
            in task_heartbeats.BEAT_TASK_INTERVALS
        )
        assert (
            task_heartbeats.BEAT_TASK_INTERVALS["realtime_engine.tasks.fetch_positions"]
            == 10.0
        )
        assert (
            task_heartbeats.BEAT_TASK_INTERVALS["realtime_engine.tasks.scan_stale_runs"]
            == 30.0
        )
        # Crontab-scheduled tasks (no fixed interval to compare an age
        # against) are excluded; fetch-schedule-hourly-at-30 is the only one.
        assert (
            "schedule_engine.tasks.fetch_schedule"
            not in task_heartbeats.BEAT_TASK_INTERVALS
        )


class TestWorkerReady:
    def test_first_worker_ready_sets_tracking_since(self, monkeypatch):
        r = FakeRedis()
        monkeypatch.setattr(task_heartbeats, "get_redis", lambda: r)

        task_heartbeats._on_worker_ready()

        assert r.get(TASK_TRACKING_SINCE_KEY) is not None

    def test_second_worker_ready_does_not_reset_tracking_since(self, monkeypatch):
        r = FakeRedis()
        r.set(TASK_TRACKING_SINCE_KEY, 111)
        monkeypatch.setattr(task_heartbeats, "get_redis", lambda: r)

        task_heartbeats._on_worker_ready()

        assert r.get(TASK_TRACKING_SINCE_KEY) == "111"

    def test_redis_failure_does_not_raise(self, monkeypatch):
        def _boom():
            raise ConnectionError("redis down")

        monkeypatch.setattr(task_heartbeats, "get_redis", _boom)

        # Must not raise.
        task_heartbeats._on_worker_ready()


class TestSignalHandlers:
    def test_prerun_records_start(self, monkeypatch):
        r = FakeRedis()
        monkeypatch.setattr(task_heartbeats, "get_redis", lambda: r)
        monkeypatch.setattr(task_heartbeats, "BEAT_TASK_INTERVALS", {TASK_NAME: 30.0})

        task_heartbeats._on_task_prerun(sender=_sender(), task_id="t1")

        h = r.hgetall(task_heartbeat_key(TASK_NAME))
        assert "last_started_at" in h

    def test_postrun_success_records_finish_and_clears_error(self, monkeypatch):
        r = FakeRedis()
        r.hset(task_heartbeat_key(TASK_NAME), mapping={"last_error": "boom"})
        monkeypatch.setattr(task_heartbeats, "get_redis", lambda: r)
        monkeypatch.setattr(task_heartbeats, "BEAT_TASK_INTERVALS", {TASK_NAME: 30.0})

        task_heartbeats._on_task_prerun(sender=_sender(), task_id="t1")
        task_heartbeats._on_task_postrun(
            sender=_sender(), task_id="t1", state="SUCCESS"
        )

        h = r.hgetall(task_heartbeat_key(TASK_NAME))
        assert h["last_status"] == "ok"
        assert "last_finished_at" in h
        assert "duration_ms" in h
        assert "last_error" not in h

    def test_failure_records_error_and_postrun_keeps_status_error(self, monkeypatch):
        r = FakeRedis()
        monkeypatch.setattr(task_heartbeats, "get_redis", lambda: r)
        monkeypatch.setattr(task_heartbeats, "BEAT_TASK_INTERVALS", {TASK_NAME: 30.0})

        task_heartbeats._on_task_prerun(sender=_sender(), task_id="t1")
        task_heartbeats._on_task_failure(
            sender=_sender(), exception=ValueError("bad state")
        )
        task_heartbeats._on_task_postrun(
            sender=_sender(), task_id="t1", state="FAILURE"
        )

        h = r.hgetall(task_heartbeat_key(TASK_NAME))
        assert h["last_status"] == "error"
        assert h["last_error"] == "ValueError: bad state"

    def test_non_beat_task_is_ignored(self, monkeypatch):
        r = FakeRedis()
        monkeypatch.setattr(task_heartbeats, "get_redis", lambda: r)
        monkeypatch.setattr(task_heartbeats, "BEAT_TASK_INTERVALS", {TASK_NAME: 30.0})

        task_heartbeats._on_task_prerun(
            sender=_sender(name="some.other.task"), task_id="t1"
        )

        assert r.hgetall(task_heartbeat_key("some.other.task")) == {}

    def test_redis_failure_does_not_raise(self, monkeypatch):
        def _boom():
            raise ConnectionError("redis down")

        monkeypatch.setattr(task_heartbeats, "get_redis", _boom)
        monkeypatch.setattr(task_heartbeats, "BEAT_TASK_INTERVALS", {TASK_NAME: 30.0})

        # Must not raise.
        task_heartbeats._on_task_prerun(sender=_sender(), task_id="t1")
        task_heartbeats._on_task_postrun(
            sender=_sender(), task_id="t1", state="SUCCESS"
        )
        task_heartbeats._on_task_failure(sender=_sender(), exception=ValueError("x"))
