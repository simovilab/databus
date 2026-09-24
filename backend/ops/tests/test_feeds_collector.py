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
            mapping={
                "last_built_at": 999_985,
                "header_timestamp": 999_985,
                "entities": 2,
            },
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

    def test_last_error_fields_present_when_recorded(self, monkeypatch):
        r = FakeRedis()
        r.hset(
            "ops:feed:vehicle_positions",
            mapping={
                "last_built_at": 999_990,
                "header_timestamp": 999_990,
                "entities": 3,
                "last_error": "ValueError: bad data",
                "last_error_at": 999_980,
            },
        )
        monkeypatch.setattr("ops.collectors.feeds.get_redis", lambda: r)

        result = collect_feeds(now_epoch=1_000_000)

        vp = result["vehicle_positions"]
        assert vp["last_error"] == "ValueError: bad data"
        assert vp["last_error_age_s"] == 20.0

    def test_last_error_fields_null_when_absent(self, monkeypatch):
        r = FakeRedis()
        r.hset(
            "ops:feed:vehicle_positions",
            mapping={
                "last_built_at": 999_990,
                "header_timestamp": 999_990,
                "entities": 3,
            },
        )
        monkeypatch.setattr("ops.collectors.feeds.get_redis", lambda: r)

        result = collect_feeds(now_epoch=1_000_000)

        vp = result["vehicle_positions"]
        assert vp["last_error"] is None
        assert vp["last_error_age_s"] is None

    def test_missing_hashes_return_null_not_sentinels(self, monkeypatch, settings):
        settings.VEHICLE_POSITION_MAX_AGE_SECONDS = 120
        r = FakeRedis()
        monkeypatch.setattr("ops.collectors.feeds.get_redis", lambda: r)

        result = collect_feeds(now_epoch=1_000_000)

        assert result["ok"] is True
        # A never-built feed reports null, not a fabricated sentinel age or
        # zero counts. max_age_s always comes from settings, so it stays a
        # number even when the feed has never built.
        vp = result["vehicle_positions"]
        assert vp["last_built_age_s"] is None
        assert vp["entities"] is None
        assert vp["stale_excluded"] is None
        assert vp["max_age_s"] == 120
        assert vp["last_error"] is None
        assert vp["last_error_age_s"] is None
        assert vp["header_timestamp"] is None

        tu = result["trip_updates"]
        assert tu["last_built_age_s"] is None
        assert tu["entities"] is None

    def test_validation_present_when_recorded(self, monkeypatch):
        r = FakeRedis()
        r.hset(
            "ops:feed:vehicle_positions",
            mapping={
                "last_built_at": 999_990,
                "header_timestamp": 999_990,
                "entities": 3,
                "validation_at": 999_990,
                "validation": (
                    '{"TRIP_ID_UNKNOWN": '
                    '{"count": 2, "severity": "error", "rule": "E003", '
                    '"examples": ["v1", "v2"]}}'
                ),
            },
        )
        monkeypatch.setattr("ops.collectors.feeds.get_redis", lambda: r)

        result = collect_feeds(now_epoch=1_000_000)

        vp = result["vehicle_positions"]
        assert vp["validation"] == {
            "TRIP_ID_UNKNOWN": {
                "count": 2,
                "severity": "error",
                "rule": "E003",
                "examples": ["v1", "v2"],
            }
        }

    def test_validation_null_when_never_run(self, monkeypatch):
        r = FakeRedis()
        r.hset(
            "ops:feed:vehicle_positions",
            mapping={
                "last_built_at": 999_990,
                "header_timestamp": 999_990,
                "entities": 3,
            },
        )
        monkeypatch.setattr("ops.collectors.feeds.get_redis", lambda: r)

        result = collect_feeds(now_epoch=1_000_000)

        assert result["vehicle_positions"]["validation"] is None

    def test_validation_null_when_malformed_json(self, monkeypatch):
        r = FakeRedis()
        r.hset(
            "ops:feed:vehicle_positions",
            mapping={
                "last_built_at": 999_990,
                "header_timestamp": 999_990,
                "entities": 3,
                "validation": "{not json",
            },
        )
        monkeypatch.setattr("ops.collectors.feeds.get_redis", lambda: r)

        result = collect_feeds(now_epoch=1_000_000)

        assert result["vehicle_positions"]["validation"] is None

    def test_redis_failure_is_isolated(self, monkeypatch):
        def _boom():
            raise ConnectionError("redis down")

        monkeypatch.setattr("ops.collectors.feeds.get_redis", _boom)

        result = collect_feeds()

        assert result["ok"] is False
        assert "error" in result
