"""Unit tests for the run lifecycle guard-rejection ops instrumentation.

RunLifecycleService._record_guard_rejections is pure Redis instrumentation
(see ops app / runs.services.lifecycle) — tested here with a mocked Redis
client so no real Redis connection or database is required.
"""

from unittest.mock import MagicMock, patch

from runs.services.lifecycle import RunLifecycleService


class TestRecordGuardRejections:
    def test_increments_only_failing_guards(self):
        mock_pipe = MagicMock()
        mock_redis_instance = MagicMock()
        mock_redis_instance.pipeline.return_value = mock_pipe

        with patch("redis.Redis", return_value=mock_redis_instance):
            RunLifecycleService._record_guard_rejections(
                {"is_gtfs_valid": False, "is_trip_available": True, "is_vehicle_available": False}
            )

        called_fields = [call.args[1] for call in mock_pipe.hincrby.call_args_list]
        assert set(called_fields) == {"is_gtfs_valid", "is_vehicle_available"}
        mock_pipe.expire.assert_called_once()
        mock_pipe.execute.assert_called_once()

    def test_no_op_when_all_guards_pass(self):
        with patch("redis.Redis") as mock_redis_cls:
            RunLifecycleService._record_guard_rejections({"is_gtfs_valid": True})
        mock_redis_cls.assert_not_called()

    def test_redis_failure_is_swallowed_not_raised(self):
        with patch("redis.Redis", side_effect=ConnectionError("no redis")):
            # Must not raise: instrumentation can never break the lifecycle.
            RunLifecycleService._record_guard_rejections({"is_gtfs_valid": False})

    def test_bucket_key_uses_current_minute(self):
        mock_pipe = MagicMock()
        mock_redis_instance = MagicMock()
        mock_redis_instance.pipeline.return_value = mock_pipe

        with (
            patch("redis.Redis", return_value=mock_redis_instance) as mock_redis_cls,
            patch("runs.services.lifecycle.now") as mock_now,
        ):
            from datetime import datetime, timezone

            mock_now.return_value = datetime(2026, 1, 1, 12, 34, tzinfo=timezone.utc)
            RunLifecycleService._record_guard_rejections({"is_gtfs_valid": False})

        mock_redis_cls.assert_called_once_with(host="state", port=6379, db=0)
        called_key = mock_pipe.hincrby.call_args_list[0].args[0]
        assert called_key == "ops:guard_rejections:202601011234"
