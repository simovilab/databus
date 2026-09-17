"""ops.collectors.transitions tests using a fake Redis client — no DB, no real Redis."""

from datetime import datetime, timedelta, timezone as dt_timezone

from ops.collectors.transitions import (
    guard_rejection_bucket_key,
    sum_guard_rejections,
)
from ops.tests.fakes import FakeRedis

_NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=dt_timezone.utc)


class TestGuardRejectionBucketKey:
    def test_formats_minute_bucket(self):
        assert guard_rejection_bucket_key(_NOW) == "ops:guard_rejections:202601011200"


class TestSumGuardRejections:
    def test_sums_across_last_15_minute_buckets(self):
        r = FakeRedis()
        r.hset(guard_rejection_bucket_key(_NOW), mapping={"is_gtfs_valid": 3})
        r.hset(
            guard_rejection_bucket_key(_NOW - timedelta(minutes=5)),
            mapping={"is_gtfs_valid": 2, "is_vehicle_available": 1},
        )
        totals = sum_guard_rejections(r, now=_NOW)
        assert totals == {"is_gtfs_valid": 5, "is_vehicle_available": 1}

    def test_ignores_buckets_older_than_15_minutes(self):
        r = FakeRedis()
        r.hset(
            guard_rejection_bucket_key(_NOW - timedelta(minutes=30)),
            mapping={"is_gtfs_valid": 99},
        )
        totals = sum_guard_rejections(r, now=_NOW)
        assert totals == {}

    def test_empty_when_no_buckets_exist(self):
        r = FakeRedis()
        assert sum_guard_rejections(r, now=_NOW) == {}

    def test_malformed_value_is_skipped_not_raised(self):
        r = FakeRedis()
        r.hset(guard_rejection_bucket_key(_NOW), mapping={"bad_guard": "not-a-number"})
        totals = sum_guard_rejections(r, now=_NOW)
        assert totals == {}
