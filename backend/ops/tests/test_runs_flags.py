"""Pure-logic tests for ops.collectors.runs — no DB required.

compute_state_age_s, format_run_start_time, compute_flags and is_ended take
plain values / pre-fetched facts, so they're exercised directly without
touching Postgres or Redis.
"""

import uuid
from datetime import datetime, timedelta, timezone as dt_timezone

from ops.collectors.runs import (
    compute_flags,
    compute_state_age_s,
    format_run_start_time,
    is_ended,
    uuid7_created_at,
)

_NOW = datetime(2026, 1, 1, 12, 0, 0, tzinfo=dt_timezone.utc)


class TestIsEnded:
    def test_terminal_states_are_ended(self):
        for state in ("Completed", "Cancelled", "Interrupted", "Short Turned"):
            assert is_ended(state) is True

    def test_non_terminal_states_are_not_ended(self):
        for state in ("Requested", "Tracking", "In Progress", "No Signal", None):
            assert is_ended(state) is False


class TestUuid7CreatedAt:
    def test_extracts_creation_time_from_uuid7(self):
        created = datetime(2026, 1, 1, 11, 0, 0, tzinfo=dt_timezone.utc)
        run_id = uuid.uuid7()
        # uuid7() stamps "now"; instead build one with a known timestamp the
        # same way uuid.uuid7 does: top 48 bits are unix_ts_ms.
        ms = int(created.timestamp() * 1000)
        run_id = uuid.UUID(int=(ms << 80) | (run_id.int & ((1 << 80) - 1)))
        result = uuid7_created_at(run_id)
        assert result == created

    def test_returns_none_for_non_uuid7(self):
        assert uuid7_created_at(uuid.uuid4()) is None

    def test_returns_none_for_non_uuid(self):
        assert uuid7_created_at(None) is None


class TestComputeStateAgeS:
    def test_uses_last_event_at_when_present(self):
        last_event_at = _NOW - timedelta(seconds=30)
        age = compute_state_age_s(last_event_at, None, _NOW)
        assert age == 30.0

    def test_falls_back_to_latest_transition(self):
        latest_transition_at = _NOW - timedelta(seconds=45)
        age = compute_state_age_s(None, latest_transition_at, _NOW)
        assert age == 45.0

    def test_prefers_last_event_at_over_transition(self):
        last_event_at = _NOW - timedelta(seconds=10)
        latest_transition_at = _NOW - timedelta(seconds=999)
        age = compute_state_age_s(last_event_at, latest_transition_at, _NOW)
        assert age == 10.0

    def test_returns_none_when_neither_exists_and_no_run_id(self):
        assert compute_state_age_s(None, None, _NOW) is None

    def test_falls_back_to_uuid7_creation_time_when_never_processed(self):
        created = _NOW - timedelta(seconds=5400)
        ms = int(created.timestamp() * 1000)
        run_id = uuid.UUID(int=(ms << 80) | (uuid.uuid7().int & ((1 << 80) - 1)))
        age = compute_state_age_s(None, None, _NOW, run_id=run_id)
        assert age == 5400.0

    def test_ignores_uuid7_fallback_when_last_event_at_present(self):
        created = _NOW - timedelta(seconds=5400)
        ms = int(created.timestamp() * 1000)
        run_id = uuid.UUID(int=(ms << 80) | (uuid.uuid7().int & ((1 << 80) - 1)))
        last_event_at = _NOW - timedelta(seconds=30)
        age = compute_state_age_s(last_event_at, None, _NOW, run_id=run_id)
        assert age == 30.0


class TestFormatRunStartTime:
    def test_formats_normal_duration(self):
        from datetime import timedelta as td

        assert format_run_start_time(td(hours=7, minutes=15)) == "07:15:00"

    def test_allows_hours_over_24(self):
        from datetime import timedelta as td

        assert format_run_start_time(td(hours=25, minutes=10)) == "25:10:00"

    def test_none_returns_none(self):
        assert format_run_start_time(None) is None


class TestComputeFlags:
    def _flags(self, **overrides):
        kwargs = dict(
            state="Tracking",
            ended=False,
            state_age_s=10.0,
            stuck_threshold_s=900,
            vehicle_ping_age_s=5.0,
            vehicle_ping_missing=False,
            vehicle_position_max_age_s=120,
        )
        kwargs.update(overrides)
        return compute_flags(**kwargs)

    def test_no_flags_for_healthy_run(self):
        assert self._flags() == []

    def test_stuck_when_state_age_exceeds_threshold_and_not_ended(self):
        flags = self._flags(state_age_s=1000.0, stuck_threshold_s=900)
        assert "STUCK" in flags

    def test_stuck_applies_to_every_transitional_state(self):
        for state in ("Requested", "Validated", "Initialized", "Confirmed", "Tracking"):
            flags = self._flags(state=state, state_age_s=1000.0, stuck_threshold_s=900)
            assert "STUCK" in flags, state

    def test_stuck_does_not_apply_to_in_progress_or_no_signal(self):
        # A trip is normally In Progress for its whole duration; its health
        # is covered by SILENT_VEHICLE (ping age), not the state-age STUCK
        # threshold, which would false-positive on every healthy long trip.
        for state in ("In Progress", "No Signal"):
            flags = self._flags(state=state, state_age_s=1000.0, stuck_threshold_s=900)
            assert "STUCK" not in flags, state

    def test_not_stuck_when_ended(self):
        flags = self._flags(ended=True, state_age_s=1000.0, stuck_threshold_s=900)
        assert "STUCK" not in flags

    def test_not_stuck_when_state_age_is_none(self):
        flags = self._flags(state_age_s=None, stuck_threshold_s=900)
        assert "STUCK" not in flags

    def test_silent_vehicle_when_ping_missing_in_active_state(self):
        flags = self._flags(
            state="Tracking", vehicle_ping_missing=True, vehicle_ping_age_s=None
        )
        assert "SILENT_VEHICLE" in flags

    def test_silent_vehicle_when_ping_stale_in_active_state(self):
        flags = self._flags(
            state="No Signal",
            vehicle_ping_missing=False,
            vehicle_ping_age_s=500.0,
            vehicle_position_max_age_s=120,
        )
        assert "SILENT_VEHICLE" in flags

    def test_no_silent_vehicle_flag_outside_active_states(self):
        flags = self._flags(
            state="Requested", vehicle_ping_missing=True, vehicle_ping_age_s=None
        )
        assert "SILENT_VEHICLE" not in flags

    def test_no_silent_vehicle_flag_when_fresh(self):
        flags = self._flags(
            state="In Progress",
            vehicle_ping_missing=False,
            vehicle_ping_age_s=5.0,
            vehicle_position_max_age_s=120,
        )
        assert "SILENT_VEHICLE" not in flags

    def test_claim_mismatch_when_vehicle_claim_not_ok(self):
        flags = self._flags(vehicle_claim_ok=False, operator_claim_ok=True)
        assert "CLAIM_MISMATCH" in flags

    def test_claim_mismatch_when_operator_claim_not_ok(self):
        flags = self._flags(vehicle_claim_ok=True, operator_claim_ok=False)
        assert "CLAIM_MISMATCH" in flags

    def test_no_claim_mismatch_when_both_claims_ok(self):
        flags = self._flags(vehicle_claim_ok=True, operator_claim_ok=True)
        assert "CLAIM_MISMATCH" not in flags

    def test_no_claim_mismatch_when_claims_not_applicable(self):
        # None means "not applicable" (run not in a claim-holding state).
        flags = self._flags(vehicle_claim_ok=None, operator_claim_ok=None)
        assert "CLAIM_MISMATCH" not in flags
