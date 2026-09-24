"""Tests for E3.2: `redis.present_keys` / `redis.hash` on each run item.

Uses FakeRedis (no real Redis connection) plus a real Run in the test DB,
since collect_runs reads Postgres directly.
"""

from datetime import date

import pytest
from django.utils import timezone

from ops.collectors.runs import collect_runs
from ops.tests.fakes import FakeRedis
from runs.domain.lifecycle import RunLifecycleStates
from runs.domain.telemetry import keys
from runs.models import Run


@pytest.mark.django_db
def test_present_keys_reports_which_run_scoped_keys_exist():
    run = Run.objects.create(
        trip_id="trip-1",
        route_id="route-1",
        direction_id=0,
        start_date=date.today(),
        run_lifecycle_state=RunLifecycleStates.TRACKING,
    )
    r = FakeRedis()
    r.hset(keys.run_key(str(run.id)), mapping={"run_lifecycle_state": "Tracking"})
    r.hset(keys.trip_key(str(run.id)), mapping={"trip_id": "trip-1"})

    section = collect_runs(r)

    assert section["ok"] is True
    item = next(i for i in section["items"] if i["id"] == str(run.id))
    present = item["redis"]["present_keys"]
    assert present["hash"] is True
    assert present["trip"] is True
    assert present["vehicle_stop_status"] is False
    assert present["congestion_level"] is False
    assert present["stop_time_updates"] is False
    assert present["last_seen"] is False


@pytest.mark.django_db
def test_hash_is_included_for_non_ended_run_and_omitted_for_ended_run():
    active_run = Run.objects.create(
        trip_id="trip-active",
        route_id="route-1",
        direction_id=0,
        start_date=date.today(),
        run_lifecycle_state=RunLifecycleStates.TRACKING,
    )
    ended_run = Run.objects.create(
        trip_id="trip-ended",
        route_id="route-1",
        direction_id=0,
        start_date=date.today(),
        run_lifecycle_state=RunLifecycleStates.COMPLETED,
        # Recently-ended runs are only included by collect_runs when they
        # have a reference timestamp within the window; give it one so it
        # shows up in items for this test.
        last_event_at=timezone.now(),
    )
    r = FakeRedis()
    r.hset(
        keys.run_key(str(active_run.id)),
        mapping={"run_lifecycle_state": "Tracking", "trip_id": "trip-active"},
    )
    # An ended run's hash key shouldn't normally exist (lifecycle tears it
    # down), but even if a stale one lingered, it must not be fetched.
    r.hset(keys.run_key(str(ended_run.id)), mapping={"stale": "yes"})

    section = collect_runs(r)

    active_item = next(i for i in section["items"] if i["id"] == str(active_run.id))
    ended_item = next(i for i in section["items"] if i["id"] == str(ended_run.id))
    assert active_item["redis"]["hash"] == {
        "run_lifecycle_state": "Tracking",
        "trip_id": "trip-active",
    }
    assert ended_item["redis"]["hash"] is None
