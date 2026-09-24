"""Unit tests for ``target_state_for_event``.

Used by ``realtime_engine.tasks.run_lifecycle_event`` to recognize an
idempotent event re-fire (the run already reached the event's target state
via a race-winning duplicate detection) versus a genuinely invalid
transition. Pure function over the ``TRANSITIONS`` table — no Redis/DB.
"""

import pytest

from runs.domain.lifecycle.actions import RunLifecycleActions
from runs.domain.lifecycle.events import RunLifecycleEvents
from runs.domain.lifecycle.states import RunLifecycleStates
from runs.domain.lifecycle.transitions import TRANSITIONS, target_state_for_event


@pytest.mark.parametrize(
    "event,expected",
    [
        (RunLifecycleEvents.VALIDATE_RUN, RunLifecycleStates.VALIDATED),
        (RunLifecycleEvents.INITIALIZE_RUN, RunLifecycleStates.INITIALIZED),
        (
            RunLifecycleEvents.RUN_CONFIRMED_BY_OPERATOR,
            RunLifecycleStates.CONFIRMED,
        ),
        (RunLifecycleEvents.RUN_TRACKING_STARTED, RunLifecycleStates.TRACKING),
        (RunLifecycleEvents.RUN_STARTED, RunLifecycleStates.IN_PROGRESS),
        (RunLifecycleEvents.RUN_COMPLETED, RunLifecycleStates.COMPLETED),
        (RunLifecycleEvents.RUN_TRACKING_RESTORED, RunLifecycleStates.IN_PROGRESS),
        (RunLifecycleEvents.RUN_TRACKING_LOST, RunLifecycleStates.NO_SIGNAL),
        (RunLifecycleEvents.RUN_TRACKING_EXPIRED, RunLifecycleStates.CANCELLED),
        (RunLifecycleEvents.RUN_INTERRUPTED, RunLifecycleStates.INTERRUPTED),
        (RunLifecycleEvents.RUN_SHORT_TURNED, RunLifecycleStates.SHORT_TURNED),
        # Appears from three different from_states but always lands CANCELLED
        # — still unambiguous.
        (RunLifecycleEvents.RUN_REJECTED, RunLifecycleStates.CANCELLED),
        (RunLifecycleEvents.CANCEL_RUN, RunLifecycleStates.CANCELLED),
    ],
)
def test_target_state_for_event_unambiguous(event, expected):
    assert target_state_for_event(event) == expected


def test_target_state_for_event_returns_none_when_event_has_no_transitions():
    # RUN_REQUESTED never appears in TRANSITIONS — REQUESTED is the model's
    # own default, not reached via a transition.
    assert target_state_for_event(RunLifecycleEvents.RUN_REQUESTED) is None


@pytest.mark.parametrize(
    "from_state,event",
    [
        (RunLifecycleStates.IN_PROGRESS, RunLifecycleEvents.RUN_COMPLETED),
        (RunLifecycleStates.IN_PROGRESS, RunLifecycleEvents.RUN_INTERRUPTED),
        (RunLifecycleStates.IN_PROGRESS, RunLifecycleEvents.RUN_SHORT_TURNED),
        (RunLifecycleStates.NO_SIGNAL, RunLifecycleEvents.RUN_TRACKING_EXPIRED),
    ],
)
def test_terminal_transitions_tear_down_system_state(from_state, event):
    """Every terminal transition must delete the run's Redis hash and
    run-scoped projection keys (remove_from_system_state), ordered before
    release_resources, so terminal runs don't leak Redis state forever."""
    matches = [
        t for t in TRANSITIONS if t.from_state == from_state and t.event == event
    ]
    assert len(matches) == 1
    actions = matches[0].actions
    assert RunLifecycleActions.remove_from_system_state in actions
    assert RunLifecycleActions.release_resources in actions
    assert actions.index(RunLifecycleActions.remove_from_system_state) < actions.index(
        RunLifecycleActions.release_resources
    )
