"""Unit tests for the ops-monitoring feed-build instrumentation in tasks.py.

``_record_ops_feed_build`` writes the ``ops:feed:*`` hash read by
``ops.collectors.feeds``; it must never break a feed build.
"""

from unittest.mock import MagicMock, patch

import pytest
from django.conf import settings

from schedule_engine.tasks import (
    _record_ops_feed_build,
    _record_ops_feed_build_error,
    _record_ops_feed_validation,
    _record_ops_feed_validation_error,
    build_trip_updates,
    build_vehicle_positions,
)


class TestRecordOpsFeedBuild:
    def test_writes_expected_hash_fields(self):
        r = MagicMock()
        _record_ops_feed_build(
            r,
            "ops:feed:vehicle_positions",
            header_timestamp=1700000000,
            entities=3,
            stale_excluded=1,
            max_age_s=120,
        )
        r.hset.assert_called_once()
        args, kwargs = r.hset.call_args
        assert args[0] == "ops:feed:vehicle_positions"
        mapping = kwargs["mapping"]
        assert mapping["header_timestamp"] == 1700000000
        assert mapping["entities"] == 3
        assert mapping["stale_excluded"] == 1
        assert mapping["max_age_s"] == 120
        assert "last_built_at" in mapping

    def test_omits_none_extra_fields(self):
        r = MagicMock()
        _record_ops_feed_build(
            r, "ops:feed:trip_updates", header_timestamp=1700000000, entities=2
        )
        mapping = r.hset.call_args.kwargs["mapping"]
        assert "stale_excluded" not in mapping
        assert "max_age_s" not in mapping

    def test_redis_failure_is_swallowed_not_raised(self):
        r = MagicMock()
        r.hset.side_effect = ConnectionError("redis down")
        # Must not raise.
        _record_ops_feed_build(
            r, "ops:feed:vehicle_positions", header_timestamp=1, entities=0
        )

    def test_success_clears_any_previously_recorded_error(self):
        r = MagicMock()
        _record_ops_feed_build(
            r, "ops:feed:vehicle_positions", header_timestamp=1, entities=0
        )
        r.hdel.assert_called_once_with(
            "ops:feed:vehicle_positions", "last_error", "last_error_at"
        )


class TestRecordOpsFeedBuildError:
    def test_writes_short_error_and_timestamp(self):
        r = MagicMock()
        _record_ops_feed_build_error(
            r, "ops:feed:vehicle_positions", ValueError("bad data")
        )
        r.hset.assert_called_once()
        args, kwargs = r.hset.call_args
        assert args[0] == "ops:feed:vehicle_positions"
        mapping = kwargs["mapping"]
        assert mapping["last_error"] == "ValueError: bad data"
        assert "last_error_at" in mapping

    def test_error_message_truncated_to_200_chars(self):
        r = MagicMock()
        _record_ops_feed_build_error(
            r, "ops:feed:vehicle_positions", ValueError("x" * 500)
        )
        mapping = r.hset.call_args.kwargs["mapping"]
        assert len(mapping["last_error"]) <= 200

    def test_redis_failure_is_swallowed_not_raised(self):
        r = MagicMock()
        r.hset.side_effect = ConnectionError("redis down")
        # Must not raise.
        _record_ops_feed_build_error(
            r, "ops:feed:vehicle_positions", ValueError("bad data")
        )


class TestBuildVehiclePositionsRecordsFailure:
    def test_raises_and_records_error_when_assembly_fails(self):
        r = MagicMock()
        with (
            patch("schedule_engine.tasks.get_redis", return_value=r),
            patch(
                "schedule_engine.tasks.assemble_vehicle_positions_feed",
                side_effect=ValueError("bad state"),
            ),
        ):
            with pytest.raises(ValueError, match="bad state"):
                build_vehicle_positions()

        r.hset.assert_called_once()
        args, kwargs = r.hset.call_args
        assert args[0] == "ops:feed:vehicle_positions"
        assert kwargs["mapping"]["last_error"] == "ValueError: bad state"


class TestBuildTripUpdatesRecordsFailure:
    def test_raises_and_records_error_when_build_fails(self):
        r = MagicMock()
        with (
            patch("schedule_engine.tasks.get_redis", return_value=r),
            patch(
                "schedule_engine.tasks.build_trip_updates_feed",
                side_effect=RuntimeError("boom"),
            ),
        ):
            with pytest.raises(RuntimeError, match="boom"):
                build_trip_updates()

        r.hset.assert_called_once()
        args, kwargs = r.hset.call_args
        assert args[0] == "ops:feed:trip_updates"
        assert kwargs["mapping"]["last_error"] == "RuntimeError: boom"


class TestRecordOpsFeedValidation:
    def test_writes_validation_at_and_json_summary(self):
        r = MagicMock()
        summary = {"TRIP_ID_UNKNOWN": {"count": 1, "severity": "error", "rule": "E003"}}
        _record_ops_feed_validation(r, "ops:feed:vehicle_positions", summary)
        r.hset.assert_called_once()
        args, kwargs = r.hset.call_args
        assert args[0] == "ops:feed:vehicle_positions"
        mapping = kwargs["mapping"]
        assert "validation_at" in mapping
        assert (
            mapping["validation"]
            == '{"TRIP_ID_UNKNOWN": {"count": 1, "severity": "error", "rule": "E003"}}'
        )

    def test_success_clears_any_previously_recorded_validation_error(self):
        r = MagicMock()
        _record_ops_feed_validation(r, "ops:feed:vehicle_positions", {})
        r.hdel.assert_called_once_with("ops:feed:vehicle_positions", "validation_error")

    def test_redis_failure_is_swallowed_not_raised(self):
        r = MagicMock()
        r.hset.side_effect = ConnectionError("redis down")
        _record_ops_feed_validation(r, "ops:feed:vehicle_positions", {})


class TestRecordOpsFeedValidationError:
    def test_writes_short_error_and_timestamp(self):
        r = MagicMock()
        _record_ops_feed_validation_error(
            r, "ops:feed:vehicle_positions", ValueError("validator broke")
        )
        mapping = r.hset.call_args.kwargs["mapping"]
        assert mapping["validation_error"] == "ValueError: validator broke"
        assert "validation_at" in mapping

    def test_redis_failure_is_swallowed_not_raised(self):
        r = MagicMock()
        r.hset.side_effect = ConnectionError("redis down")
        _record_ops_feed_validation_error(
            r, "ops:feed:vehicle_positions", ValueError("x")
        )


class TestBuildVehiclePositionsValidationNeverBreaksBuild:
    def test_validation_exception_is_recorded_and_build_still_succeeds(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(settings, "BASE_DIR", tmp_path)
        r = MagicMock()
        feed_message = {
            "header": {"gtfs_realtime_version": "2.0", "timestamp": 1700000000},
            "entity": [],
        }
        with (
            patch("schedule_engine.tasks.get_redis", return_value=r),
            patch(
                "schedule_engine.tasks.assemble_vehicle_positions_feed",
                return_value=(feed_message, 0),
            ),
            patch(
                "schedule_engine.tasks.validate_vehicle_positions_feed",
                side_effect=RuntimeError("validator broke"),
            ),
        ):
            result = build_vehicle_positions()

        assert "VehiclePositions built" in result
        validation_error_calls = [
            call
            for call in r.hset.call_args_list
            if "validation_error" in call.kwargs.get("mapping", {})
        ]
        assert len(validation_error_calls) == 1
        assert (
            validation_error_calls[0].kwargs["mapping"]["validation_error"]
            == "RuntimeError: validator broke"
        )


class TestBuildTripUpdatesValidationNeverBreaksBuild:
    def test_validation_exception_is_recorded_and_build_still_succeeds(
        self, tmp_path, monkeypatch
    ):
        monkeypatch.setattr(settings, "BASE_DIR", tmp_path)
        r = MagicMock()
        r.smembers.return_value = set()
        feed_message = {
            "header": {"gtfs_realtime_version": "2.0", "timestamp": 1700000000},
            "entity": [],
        }
        with (
            patch("schedule_engine.tasks.get_redis", return_value=r),
            patch(
                "schedule_engine.tasks.build_trip_updates_feed",
                return_value=feed_message,
            ),
            patch(
                "schedule_engine.tasks.validate_trip_updates_feed",
                side_effect=RuntimeError("validator broke"),
            ),
            patch("schedule_engine.tasks.get_channel_layer", return_value=None),
        ):
            result = build_trip_updates()

        assert "TripUpdates built" in result
        validation_error_calls = [
            call
            for call in r.hset.call_args_list
            if "validation_error" in call.kwargs.get("mapping", {})
        ]
        assert len(validation_error_calls) == 1
