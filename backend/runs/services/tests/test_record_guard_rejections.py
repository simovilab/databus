"""Unit tests for the run lifecycle guard-rejection ops instrumentation.

RunLifecycleService._record_guard_rejections is pure Redis instrumentation
(see ops app / runs.services.lifecycle) — tested here with a mocked Redis
client so no real Redis connection or database is required.
"""

from unittest.mock import MagicMock, patch

import pytest

from runs.domain.lifecycle import RunLifecycleEvents, RunLifecycleStates, Transition
from runs.services.exceptions import RunLifecycleError
from runs.services.lifecycle import RunLifecycleService


def _guard_pass(run, transition, payload):
    return True


def _guard_fail(run, transition, payload):
    return False


def _guard_raises(run, transition, payload):
    raise RunLifecycleError("nope")


def _transition(guards):
    return Transition(
        from_state=RunLifecycleStates.TRACKING,
        event=RunLifecycleEvents.RUN_STARTED,
        to_state=RunLifecycleStates.IN_PROGRESS,
        guards=guards,
        actions=[],
    )


class TestCheckGuardsRecordsRejections:
    def test_failing_guard_is_recorded(self):
        service = RunLifecycleService()
        with patch.object(RunLifecycleService, "_record_guard_rejections") as record:
            is_valid, guards = service._check_guards(
                MagicMock(), _transition([_guard_pass, _guard_fail]), {}
            )
        assert is_valid is False
        record.assert_called_once_with(guards)

    def test_rejection_is_recorded_before_guard_error_is_raised(self):
        service = RunLifecycleService()
        with patch.object(RunLifecycleService, "_record_guard_rejections") as record:
            with pytest.raises(RunLifecycleError):
                service._check_guards(MagicMock(), _transition([_guard_raises]), {})
        record.assert_called_once_with({"_guard_raises": False})

    def test_nothing_recorded_when_all_guards_pass(self):
        service = RunLifecycleService()
        with patch.object(RunLifecycleService, "_record_guard_rejections") as record:
            is_valid, _ = service._check_guards(
                MagicMock(), _transition([_guard_pass]), {}
            )
        assert is_valid is True
        record.assert_not_called()


class TestRecordGuardRejections:
    def test_increments_only_failing_guards(self):
        mock_pipe = MagicMock()
        mock_redis_instance = MagicMock()
        mock_redis_instance.pipeline.return_value = mock_pipe

        with patch(
            "runs.services.lifecycle.get_redis", return_value=mock_redis_instance
        ):
            RunLifecycleService._record_guard_rejections(
                {"is_gtfs_valid": False, "is_trip_available": True, "is_vehicle_available": False}
            )

        called_fields = [call.args[1] for call in mock_pipe.hincrby.call_args_list]
        assert set(called_fields) == {"is_gtfs_valid", "is_vehicle_available"}
        mock_pipe.expire.assert_called_once()
        mock_pipe.execute.assert_called_once()

    def test_no_op_when_all_guards_pass(self):
        with patch("runs.services.lifecycle.get_redis") as mock_get_redis:
            RunLifecycleService._record_guard_rejections({"is_gtfs_valid": True})
        mock_get_redis.assert_not_called()

    def test_redis_failure_is_swallowed_not_raised(self):
        with patch(
            "runs.services.lifecycle.get_redis",
            side_effect=ConnectionError("no redis"),
        ):
            # Must not raise: instrumentation can never break the lifecycle.
            RunLifecycleService._record_guard_rejections({"is_gtfs_valid": False})

    def test_bucket_key_uses_current_minute(self):
        mock_pipe = MagicMock()
        mock_redis_instance = MagicMock()
        mock_redis_instance.pipeline.return_value = mock_pipe

        with (
            patch(
                "runs.services.lifecycle.get_redis", return_value=mock_redis_instance
            ) as mock_get_redis,
            patch("runs.services.lifecycle.now") as mock_now,
        ):
            from datetime import datetime, timezone

            mock_now.return_value = datetime(2026, 1, 1, 12, 34, tzinfo=timezone.utc)
            RunLifecycleService._record_guard_rejections({"is_gtfs_valid": False})

        mock_get_redis.assert_called_once_with()
        called_key = mock_pipe.hincrby.call_args_list[0].args[0]
        assert called_key == "ops:guard_rejections:202601011234"

    def test_uses_shared_ops_redis_client_not_ad_hoc_connection(self):
        """The instrumentation must reuse the project's configured Redis
        client (ops.redis_client.get_redis / schedule_engine.tasks.get_redis)
        instead of constructing its own redis.Redis(host="state", ...),
        which ignored REDIS_HOST/REDIS_PORT settings."""
        import runs.services.lifecycle as lifecycle_module

        assert lifecycle_module.get_redis.__module__ == "schedule_engine.tasks"
