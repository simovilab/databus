"""Unit tests for remove_from_system_state's per-run Redis key cleanup.

Same import-light pattern as ``test_actions_trip.py``: stub ``runs.models``
before importing ``actions.py`` and drive it with a fake Redis pipeline that
records ``delete``/``srem`` calls.

Regression: ``runs:last_seen:<run_id>`` (and the other run-scoped projection
keys written elsewhere in the lifecycle — trip, vehicle_stop_status,
congestion_level, stop_time_updates) were never deleted on run teardown,
leaking one key per completed run forever (observed: 16 leaked
``runs:last_seen:*`` keys, all TTL -1).
"""

import sys
import types
from types import SimpleNamespace

import pytest

from runs.domain.telemetry import keys


@pytest.fixture
def actions_module(monkeypatch):
    """Import actions.py with runs.models stubbed and a recording fake Redis."""
    fake_models = types.ModuleType("runs.models")
    fake_models.Run = type("Run", (), {})
    monkeypatch.setitem(sys.modules, "runs.models", fake_models)

    import importlib

    actions = importlib.import_module("runs.domain.lifecycle.actions")
    actions = importlib.reload(actions)

    monkeypatch.setattr(actions, "r", _FakeRedis())
    return actions


class _FakePipe:
    def __init__(self):
        self.delete_calls = []  # list[key, ...] — one entry per .delete() call
        self.srem_calls = []  # list[(key, member)]

    def delete(self, *keys_):
        self.delete_calls.append(keys_)

    def srem(self, key, member):
        self.srem_calls.append((key, member))

    def execute(self):
        return []


class _FakeRedis:
    def __init__(self):
        self.pipe = _FakePipe()

    def pipeline(self):
        return self.pipe


def _make_run(run_id="run-123"):
    return SimpleNamespace(id=run_id)


def _transition():
    return SimpleNamespace(to_state=SimpleNamespace(value="COMPLETED"))


def _all_deleted_keys(pipe):
    return {k for call in pipe.delete_calls for k in call}


def test_deletes_run_hash_and_all_run_scoped_projection_keys(actions_module):
    actions = actions_module
    run = _make_run("run-123")

    actions.RunLifecycleActions.remove_from_system_state(run, _transition(), {})

    deleted = _all_deleted_keys(actions.r.pipe)
    assert deleted == {
        "run:run-123",
        keys.last_seen_key("run-123"),
        keys.trip_key("run-123"),
        keys.stop_status_key("run-123"),
        keys.congestion_key("run-123"),
        keys.stop_time_updates_key("run-123"),
    }


def test_removes_run_from_tracking_and_in_progress_sets(actions_module):
    actions = actions_module
    run = _make_run("run-123")

    actions.RunLifecycleActions.remove_from_system_state(run, _transition(), {})

    assert ("runs:tracking", "run-123") in actions.r.pipe.srem_calls
    assert ("runs:in_progress", "run-123") in actions.r.pipe.srem_calls
