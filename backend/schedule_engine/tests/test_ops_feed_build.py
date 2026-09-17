"""Unit tests for the ops-monitoring feed-build instrumentation in tasks.py.

``_record_ops_feed_build`` writes the ``ops:feed:*`` hash read by
``ops.collectors.feeds``; it must never break a feed build.
"""

from unittest.mock import MagicMock

from schedule_engine.tasks import _record_ops_feed_build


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
