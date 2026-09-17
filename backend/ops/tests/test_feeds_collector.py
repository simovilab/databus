"""ops.collectors.feeds tests using a fake Redis client — no DB, no real Redis."""

from ops.collectors.feeds import collect_feeds
from ops.tests.fakes import FakeRedis


class TestCollectFeeds:
    def test_reads_both_feed_hashes(self, monkeypatch):
        r = FakeRedis()
        r.hset(
            "ops:feed:vehicle_positions",
            mapping={
                "last_built_at": 999_990,
                "header_timestamp": 999_990,
                "entities": 3,
                "stale_excluded": 1,
                "max_age_s": 120,
            },
        )
        r.hset(
            "ops:feed:trip_updates",
            mapping={"last_built_at": 999_985, "header_timestamp": 999_985, "entities": 2},
        )
        monkeypatch.setattr("ops.collectors.feeds.get_redis", lambda: r)

        result = collect_feeds(now_epoch=1_000_000)

        assert result["ok"] is True
        vp = result["vehicle_positions"]
        assert vp["last_built_age_s"] == 10.0
        assert vp["header_timestamp"] == 999_990
        assert vp["entities"] == 3
        assert vp["stale_excluded"] == 1
        assert vp["max_age_s"] == 120

        tu = result["trip_updates"]
        assert tu["last_built_age_s"] == 15.0
        assert tu["entities"] == 2

    def test_missing_hashes_return_never_built_sentinels_not_null(self, monkeypatch, settings):
        settings.VEHICLE_POSITION_MAX_AGE_SECONDS = 120
        r = FakeRedis()
        monkeypatch.setattr("ops.collectors.feeds.get_redis", lambda: r)

        result = collect_feeds(now_epoch=1_000_000)

        assert result["ok"] is True
        # The frontend contract requires these as plain numbers, never null.
        vp = result["vehicle_positions"]
        assert vp["last_built_age_s"] == 999_999.0
        assert vp["entities"] == 0
        assert vp["stale_excluded"] == 0
        assert vp["max_age_s"] == 120
        assert vp["header_timestamp"] is None  # the one field allowed to be null

        tu = result["trip_updates"]
        assert tu["last_built_age_s"] == 999_999.0
        assert tu["entities"] == 0

    def test_redis_failure_is_isolated(self, monkeypatch):
        def _boom():
            raise ConnectionError("redis down")

        monkeypatch.setattr("ops.collectors.feeds.get_redis", _boom)

        result = collect_feeds()

        assert result["ok"] is False
        assert "error" in result
