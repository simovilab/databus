"""Collector for ops.snapshot's `runs` section.

Pure helpers (age/flag/format computation) are kept free of Django ORM and
Redis calls so they can be unit tested without a database. Only
`collect_runs` touches Postgres and Redis.
"""

import logging
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from django.conf import settings
from django.db.models import Max
from django.utils import timezone

from runs.domain.lifecycle import RunLifecycleStates
from runs.domain.telemetry import keys
from schedule_engine.builders import format_trip_start_date, format_trip_start_time

logger = logging.getLogger(__name__)

TERMINAL_STATES = {
    RunLifecycleStates.COMPLETED.value,
    RunLifecycleStates.CANCELLED.value,
    RunLifecycleStates.INTERRUPTED.value,
    RunLifecycleStates.SHORT_TURNED.value,
}

# States in which a run should be actively tracked by telemetry; used by the
# SILENT_VEHICLE flag.
TELEMETRY_ACTIVE_STATES = {
    RunLifecycleStates.TRACKING.value,
    RunLifecycleStates.IN_PROGRESS.value,
    RunLifecycleStates.NO_SIGNAL.value,
}


def is_ended(state: str | None) -> bool:
    """Return whether `state` is one of the run lifecycle's terminal states."""
    return state in TERMINAL_STATES


def uuid7_created_at(value: uuid.UUID | None) -> datetime | None:
    """Extract the creation timestamp encoded in a UUIDv7's leading 48 bits.

    Run ids are UUIDv7 (`runs/models.py`, `default=uuid.uuid7`), which embeds
    a millisecond-resolution Unix timestamp in its top 48 bits. Returns None
    if `value` isn't a version-7 UUID.
    """
    if not isinstance(value, uuid.UUID) or value.version != 7:
        return None
    unix_ts_ms = value.int >> 80
    return datetime.fromtimestamp(unix_ts_ms / 1000, tz=UTC)


def compute_state_age_s(
    last_event_at: datetime | None,
    latest_transition_at: datetime | None,
    now: datetime,
    run_id: uuid.UUID | None = None,
) -> float | None:
    """Age (seconds) of a run's current state.

    Prefers Run.last_event_at; falls back to the latest
    RunLifecycleTransition.timestamp for the run; falls back further to the
    run's own creation time decoded from its UUIDv7 `run_id` (for runs that
    have never been processed: no event and no transition yet); returns None
    if none of those are available.
    """
    reference = last_event_at or latest_transition_at or uuid7_created_at(run_id)
    if reference is None:
        return None
    return round((now - reference).total_seconds(), 1)


def format_run_start_time(raw_start_time) -> str | None:
    """Convert Run.start_time (a DurationField) into GTFS-RT HH:MM:SS.

    Allows hours >= 24, matching format_trip_start_time's semantics for
    trips that begin after midnight of the service day.
    """
    if raw_start_time is None:
        return None
    total_seconds = int(raw_start_time.total_seconds())
    if total_seconds < 0:
        return None
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    candidate = f"{hours:02d}:{minutes:02d}:{seconds:02d}"
    return format_trip_start_time(candidate)


def compute_flags(
    *,
    state: str | None,
    ended: bool,
    state_age_s: float | None,
    stuck_threshold_s: int,
    vehicle_ping_age_s: float | None,
    vehicle_ping_missing: bool,
    vehicle_position_max_age_s: int,
) -> list[str]:
    """Pure flag computation for one run, given pre-fetched telemetry facts.

    CLAIM_MISMATCH is intentionally never produced here: this codebase has
    no `vehicle:{id}:current_run` / `operator:{id}:current_run` Redis keys
    to check against (see ops app report). Once those claim keys exist,
    add the check here.
    """
    flags: list[str] = []
    if not ended and state_age_s is not None and state_age_s > stuck_threshold_s:
        flags.append("STUCK")
    if state in TELEMETRY_ACTIVE_STATES:
        if vehicle_ping_missing or (
            vehicle_ping_age_s is not None
            and vehicle_ping_age_s > vehicle_position_max_age_s
        ):
            flags.append("SILENT_VEHICLE")
    return flags


def _run_to_item(
    run,
    *,
    now: datetime,
    latest_transition_at: datetime | None,
    stuck_threshold_s: int,
    vehicle_ping_age_s: float | None,
    vehicle_ping_missing: bool,
    vehicle_position_max_age_s: int,
    redis_in_set: str | None,
) -> dict[str, Any]:
    ended = is_ended(run.run_lifecycle_state)
    state_age_s = compute_state_age_s(
        run.last_event_at, latest_transition_at, now, run_id=run.id
    )
    flags = compute_flags(
        state=run.run_lifecycle_state,
        ended=ended,
        state_age_s=state_age_s,
        stuck_threshold_s=stuck_threshold_s,
        vehicle_ping_age_s=vehicle_ping_age_s,
        vehicle_ping_missing=vehicle_ping_missing,
        vehicle_position_max_age_s=vehicle_position_max_age_s,
    )
    return {
        "id": str(run.id),
        "state": run.run_lifecycle_state,
        # None only if the run has no last_event_at, no transition, and an
        # undecodable id (see compute_state_age_s); the frontend contract
        # (frontend/app/types/ops.ts runItemSchema) allows this as
        # .nullable(). compute_flags() never fires STUCK when this is None.
        "state_age_s": state_age_s,
        "ended": ended,
        "route_id": run.route_id,
        "trip_id": run.trip_id,
        "direction_id": run.direction_id,
        "start_date": format_trip_start_date(run.start_date),
        "start_time": format_run_start_time(run.start_time),
        "vehicle_ids": [v.id for v in run.vehicle.all()],
        "operator_ids": [o.id for o in run.operator.all()],
        "redis": {
            "in_set": redis_in_set,
            # No `vehicle:{id}:current_run` / `operator:{id}:current_run`
            # claim keys exist anywhere in this codebase yet (see ops app
            # report), so this can't be faithfully computed. The contract
            # requires a plain bool (not null) here, so this defaults to
            # True ("assumed fine, unimplemented") rather than guessing a
            # mismatch. CLAIM_MISMATCH is never produced as a result (see
            # compute_flags) until those claim keys exist.
            "vehicle_claim_ok": True,
            "operator_claim_ok": True,
        },
        "flags": flags,
    }


def collect_runs(redis_client) -> dict[str, Any]:
    """Assemble the ops.snapshot `runs` section from Postgres and Redis."""
    try:
        from runs.models import Run, RunLifecycleTransition

        now = timezone.now()
        stuck_threshold_s = settings.OPS_STUCK_THRESHOLD_S
        recently_ended_window_s = settings.OPS_RECENTLY_ENDED_WINDOW_S
        vehicle_position_max_age_s = settings.VEHICLE_POSITION_MAX_AGE_SECONDS

        non_terminal = [
            s.value for s in RunLifecycleStates if s.value not in TERMINAL_STATES
        ]

        active_runs = list(
            Run.objects.filter(run_lifecycle_state__in=non_terminal).prefetch_related(
                "vehicle", "operator"
            )
        )
        terminal_runs = list(
            Run.objects.filter(run_lifecycle_state__in=TERMINAL_STATES)
            .annotate(latest_transition_at=Max("runlifecycletransition__timestamp"))
            .prefetch_related("vehicle", "operator")
        )

        cutoff = now - timedelta(seconds=recently_ended_window_s)
        recently_ended = []
        for run in terminal_runs:
            reference = run.last_event_at or run.latest_transition_at
            if reference is not None and reference >= cutoff:
                recently_ended.append(run)

        try:
            in_progress_set = redis_client.smembers("runs:in_progress") or set()
        except Exception:  # noqa: BLE001
            in_progress_set = set()
        try:
            tracking_set = redis_client.smembers("runs:tracking") or set()
        except Exception:  # noqa: BLE001
            tracking_set = set()

        items = []
        counts_by_state = {s.value: 0 for s in RunLifecycleStates}
        included_runs = active_runs + recently_ended
        for run in included_runs:
            latest_transition_at = getattr(run, "latest_transition_at", None)
            if latest_transition_at is None and run.last_event_at is None:
                latest = (
                    RunLifecycleTransition.objects.filter(run=run)
                    .order_by("-timestamp")
                    .first()
                )
                latest_transition_at = latest.timestamp if latest else None

            run_id_str = str(run.id)
            redis_in_set = None
            if run_id_str in in_progress_set:
                redis_in_set = "runs:in_progress"
            elif run_id_str in tracking_set:
                redis_in_set = "runs:tracking"

            vehicle_ping_age_s = None
            vehicle_ping_missing = True
            first_vehicle = run.vehicle.all()[:1]
            if first_vehicle:
                vehicle_id = first_vehicle[0].id
                try:
                    position = redis_client.hgetall(keys.position_key(vehicle_id))
                except Exception:  # noqa: BLE001
                    position = None
                timestamp = position.get("timestamp") if position else None
                if timestamp:
                    vehicle_ping_missing = False
                    vehicle_ping_age_s = round(
                        max(now.timestamp() - float(timestamp), 0.0), 1
                    )

            item = _run_to_item(
                run,
                now=now,
                latest_transition_at=latest_transition_at,
                stuck_threshold_s=stuck_threshold_s,
                vehicle_ping_age_s=vehicle_ping_age_s,
                vehicle_ping_missing=vehicle_ping_missing,
                vehicle_position_max_age_s=vehicle_position_max_age_s,
                redis_in_set=redis_in_set,
            )
            items.append(item)
            counts_by_state[run.run_lifecycle_state] = (
                counts_by_state.get(run.run_lifecycle_state, 0) + 1
            )

        return {
            "ok": True,
            "stuck_threshold_s": stuck_threshold_s,
            "recently_ended_window_s": recently_ended_window_s,
            "counts_by_state": counts_by_state,
            "items": items,
        }
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        logger.exception("ops.collectors.runs: failed")
        return {"ok": False, "error": str(exc)[:200]}
