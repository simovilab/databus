"""Unit tests for the ops-monitoring feed-build instrumentation in tasks.py.

``_record_ops_feed_build`` writes the ``ops:feed:*`` hash read by
``ops.collectors.feeds``; it must never break a feed build.
"""

from unittest.mock import MagicMock, patch

import pytest

from schedule_engine.tasks import (
    _record_ops_feed_build,
    _record_ops_feed_build_error,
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
