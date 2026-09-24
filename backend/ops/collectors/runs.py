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

# Transitional (pre-service) states: a run isn't expected to sit in one of
# these for long. Used by the STUCK flag. In Progress and No Signal are
# excluded — a trip is normally In Progress for its whole duration, and
# telemetry health there is already covered by SILENT_VEHICLE.
STUCK_APPLICABLE_STATES = {
    RunLifecycleStates.REQUESTED.value,
    RunLifecycleStates.VALIDATED.value,
    RunLifecycleStates.INITIALIZED.value,
    RunLifecycleStates.CONFIRMED.value,
    RunLifecycleStates.TRACKING.value,
}

# States in which RunLifecycleActions.update_system_state has claimed
# vehicle:{id}:current_run / operator:{id}:current_run (written on
# VALIDATED -> INITIALIZED, released by release_resources on any transition
# out to a terminal state). Used by the CLAIM_MISMATCH flag: outside these
# states the claim keys aren't expected to point at this run, so the check
# is not applicable.
CLAIM_HOLDING_STATES = {
    RunLifecycleStates.INITIALIZED.value,
    RunLifecycleStates.CONFIRMED.value,
    RunLifecycleStates.TRACKING.value,
    RunLifecycleStates.IN_PROGRESS.value,
    RunLifecycleStates.NO_SIGNAL.value,
}

# The run-scoped Redis keys surfaced per run item as `redis.present_keys`
# (see `_run_redis_key`). Names match `runs/domain/telemetry/keys.py`'s
# helpers; "hash" is `run_key` (the bare `run:<id>` record) and "last_seen"
# is `last_seen_key` (`runs:last_seen:<id>`).
RUN_KEY_NAMES = [
    "hash",
    "trip",
    "vehicle_stop_status",
    "congestion_level",
    "stop_time_updates",
    "last_seen",
]


def _run_redis_key(run_id_str: str, name: str) -> str:
    """Return the Redis key for one of RUN_KEY_NAMES relative to a run id."""
    if name == "hash":
        return keys.run_key(run_id_str)
    if name == "trip":
        return keys.trip_key(run_id_str)
    if name == "vehicle_stop_status":
        return keys.stop_status_key(run_id_str)
    if name == "congestion_level":
        return keys.congestion_key(run_id_str)
    if name == "stop_time_updates":
        return keys.stop_time_updates_key(run_id_str)
    if name == "last_seen":
        return keys.last_seen_key(run_id_str)
    raise ValueError(f"unknown run redis key name: {name}")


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
    vehicle_claim_ok: bool | None = None,
    operator_claim_ok: bool | None = None,
) -> list[str]:
    """Pure flag computation for one run, given pre-fetched telemetry facts.

    `vehicle_claim_ok` / `operator_claim_ok` are None when the run isn't in a
    claim-holding state (see CLAIM_HOLDING_STATES) — "not applicable", never
    treated as a mismatch.
    """
    flags: list[str] = []
    if (
        not ended
        and state in STUCK_APPLICABLE_STATES
        and state_age_s is not None
        and state_age_s > stuck_threshold_s
    ):
        flags.append("STUCK")
    if state in TELEMETRY_ACTIVE_STATES:
        if vehicle_ping_missing or (
            vehicle_ping_age_s is not None
            and vehicle_ping_age_s > vehicle_position_max_age_s
        ):
            flags.append("SILENT_VEHICLE")
    if vehicle_claim_ok is False or operator_claim_ok is False:
        flags.append("CLAIM_MISMATCH")
    return flags


def compute_claim_ok(
    current_run_by_id: dict[str, str | None], ids: list, run_id_str: str
) -> bool:
    """Whether every id's `current_run` claim key points back at this run.

    Vacantly true when `ids` is empty (nothing to mismatch). `ids` are
    vehicle or operator ids; `current_run_by_id` maps their str id to the
    value read from their `current_run` Redis key (None if absent).
    """
    return all(current_run_by_id.get(str(i)) == run_id_str for i in ids)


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
    vehicle_claim_ok: bool | None,
    operator_claim_ok: bool | None,
    redis_present_keys: dict[str, bool],
    redis_hash: dict[str, str] | None,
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
        vehicle_claim_ok=vehicle_claim_ok,
        operator_claim_ok=operator_claim_ok,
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
            # None ("not applicable") when the run isn't in a
            # claim-holding state (see CLAIM_HOLDING_STATES); otherwise
            # whether every one of the run's vehicles/operators has its
            # `current_run` claim key pointing back at this run.
            "vehicle_claim_ok": vehicle_claim_ok,
            "operator_claim_ok": operator_claim_ok,
            # Which run-scoped keys exist right now, batched via one EXISTS
            # pipeline for every included run (see collect_runs).
            "present_keys": redis_present_keys,
            # The `run:<id>` hash, flattened, for non-ended runs only —
            # None for ended runs (lifecycle tears this key down) and never
            # fetched for them to avoid a wasted HGETALL.
            "hash": redis_hash,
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
        for terminal_run in terminal_runs:
            reference = terminal_run.last_event_at or terminal_run.latest_transition_at
            if reference is not None and reference >= cutoff:
                recently_ended.append(terminal_run)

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

        # Batch the claim-key reads: one mget for every vehicle and one for
        # every operator across all included runs, instead of a round-trip
        # per run.
        all_vehicle_ids: set[str] = set()
        all_operator_ids: set[str] = set()
        for claim_run in included_runs:
            all_vehicle_ids.update(str(v.id) for v in claim_run.vehicle.all())
            all_operator_ids.update(str(o.id) for o in claim_run.operator.all())

        vehicle_current_run: dict[str, str | None] = {}
        if all_vehicle_ids:
            vehicle_id_list = sorted(all_vehicle_ids)
            try:
                values = redis_client.mget(
                    [keys.current_run_key(vid) for vid in vehicle_id_list]
                )
            except Exception:  # noqa: BLE001
                values = [None] * len(vehicle_id_list)
            vehicle_current_run = dict(zip(vehicle_id_list, values, strict=True))

        operator_current_run: dict[str, str | None] = {}
        if all_operator_ids:
            operator_id_list = sorted(all_operator_ids)
            try:
                values = redis_client.mget(
                    [keys.operator_current_run_key(oid) for oid in operator_id_list]
                )
            except Exception:  # noqa: BLE001
                values = [None] * len(operator_id_list)
            operator_current_run = dict(zip(operator_id_list, values, strict=True))

        # E3.2: batch EXISTS for every run-scoped key of every included run
        # in one pipeline (not N runs x len(RUN_KEY_NAMES) round trips), and
        # HGETALL the `run:<id>` hash for non-ended runs only.
        present_keys_by_run: dict[str, dict[str, bool]] = {}
        if included_runs:
            plan: list[tuple[str, str]] = [
                (str(claim_run.id), name)
                for claim_run in included_runs
                for name in RUN_KEY_NAMES
            ]
            try:
                exists_pipe = redis_client.pipeline()
                for run_id_str, name in plan:
                    exists_pipe.exists(_run_redis_key(run_id_str, name))
                exists_results = exists_pipe.execute()
            except Exception:  # noqa: BLE001
                exists_results = [False] * len(plan)
            for (run_id_str, name), result in zip(plan, exists_results, strict=True):
                present_keys_by_run.setdefault(run_id_str, {})[name] = bool(result)

        non_ended_runs = [
            claim_run
            for claim_run in included_runs
            if not is_ended(claim_run.run_lifecycle_state)
        ]
        run_hash_by_id: dict[str, dict[str, str]] = {}
        if non_ended_runs:
            try:
                hash_pipe = redis_client.pipeline()
                for claim_run in non_ended_runs:
                    hash_pipe.hgetall(keys.run_key(str(claim_run.id)))
                hash_results = hash_pipe.execute()
            except Exception:  # noqa: BLE001
                hash_results = [{}] * len(non_ended_runs)
            for claim_run, hash_value in zip(non_ended_runs, hash_results, strict=True):
                run_hash_by_id[str(claim_run.id)] = dict(hash_value or {})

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

            if run.run_lifecycle_state in CLAIM_HOLDING_STATES:
                vehicle_claim_ok = compute_claim_ok(
                    vehicle_current_run,
                    [v.id for v in run.vehicle.all()],
                    run_id_str,
                )
                operator_claim_ok = compute_claim_ok(
                    operator_current_run,
                    [o.id for o in run.operator.all()],
                    run_id_str,
                )
            else:
                vehicle_claim_ok = None
                operator_claim_ok = None

            item = _run_to_item(
                run,
                now=now,
                latest_transition_at=latest_transition_at,
                stuck_threshold_s=stuck_threshold_s,
                vehicle_ping_age_s=vehicle_ping_age_s,
                vehicle_ping_missing=vehicle_ping_missing,
                vehicle_position_max_age_s=vehicle_position_max_age_s,
                redis_in_set=redis_in_set,
                vehicle_claim_ok=vehicle_claim_ok,
                operator_claim_ok=operator_claim_ok,
                redis_present_keys=present_keys_by_run.get(run_id_str, {}),
                redis_hash=run_hash_by_id.get(run_id_str),
            )
            items.append(item)
            # run_lifecycle_state is nullable on the model (Run.run_lifecycle_state);
            # in practice every persisted run has one (default REQUESTED), but a
            # None here would corrupt counts_by_state's keys, so skip it.
            if run.run_lifecycle_state is not None:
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
