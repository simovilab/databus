"""Drive Run FSM transitions: find candidates, check guards, execute actions, and persist the outcome."""

from typing import Any, cast
from django.utils.timezone import now
from messages.publisher import publish_event
from runs.domain.lifecycle import RunLifecycleEvents
from runs.domain.lifecycle import RunLifecycleStates
from runs.domain.lifecycle import Transition
from runs.services.registry import TransitionRegistry
from runs.services.exceptions import RunLifecycleError
from runs.models import Run, RunLifecycleTransition


class RunLifecycleService:
    """Execute run lifecycle events against the table-driven FSM, auditing every attempt."""

    def __init__(self) -> None:
        """Initialize the transition registry used to look up candidate transitions."""
        self.registry: TransitionRegistry = TransitionRegistry()

    def process_event(
        self, event: RunLifecycleEvents, payload: dict[str, Any]
    ) -> tuple[RunLifecycleStates, dict[str, bool], dict[str, bool]]:
        """Apply `event` to the run's current state, or raise RunLifecycleError if no transition succeeds."""
        run = self._load_run(payload)
        candidates = self.registry.find(run.run_lifecycle_state, event)
        attempts: list[dict[str, Any]] = []
        for transition in candidates:
            is_valid, guards = self._check_guards(run, transition, payload)
            actions: dict[str, bool] = {}
            if is_valid:
                to_state, actions = self._apply_transition(run, transition, payload)
                self._persist_run_lifecycle_transition(run, transition, guards, actions)
                return to_state, guards, actions
            self._persist_run_lifecycle_transition(run, transition, guards, actions)
            attempts.append(
                {
                    "event_name": transition.event.value,
                    "from_state": transition.from_state.value,
                    "to_state": transition.to_state.value,
                    "guards": guards,
                    "actions": actions,
                }
            )
        raise RunLifecycleError(
            {
                "detail": f"No valid transition for event '{event}' from state '{run.run_lifecycle_state}'.",
                "attempts": attempts,
                "current_state": run.run_lifecycle_state,
            }
        )

    def _load_run(self, payload: dict[str, Any]) -> Run:
        """Look up the Run named by payload["run_id"], failing fast if it's absent."""
        run_id = payload.get("run_id")
        if not run_id:
            # Without this, a payload missing run_id falls through to
            # Run.objects.get(id=None), which never matches and surfaces as a
            # confusing Run.DoesNotExist. Raise the app's own lifecycle error
            # instead so existing RunLifecycleError handlers (API views,
            # realtime_engine.tasks.run_lifecycle_event) already catch it.
            raise RunLifecycleError({"detail": "lifecycle event payload missing run_id"})
        # payload is dict[str, Any], so .get() is typed as Any | None; cast is a
        # static-only narrowing — run_id is confirmed truthy by the check above.
        return Run.objects.get(id=cast(str, run_id))

    def _check_guards(
        self, run: Run, transition: Transition, payload: dict[str, Any]
    ) -> tuple[bool, dict[str, bool]]:
        guards = {}
        is_valid = True
        first_guard_error: RunLifecycleError | None = None
        for guard in transition.guards:
            try:
                passed = guard(run, transition, payload)
            except RunLifecycleError as exc:
                passed = False
                if first_guard_error is None:
                    first_guard_error = exc
            is_valid = is_valid and passed
            guards[guard.__name__] = passed
        if not is_valid:
            self._record_guard_rejections(guards)
        if not is_valid and first_guard_error is not None:
            raise first_guard_error
        return is_valid, guards

    @staticmethod
    def _record_guard_rejections(guards: dict[str, bool]) -> None:
        """Bump a per-minute ops-monitoring counter for each failing guard.

        Read by ops.collectors.transitions.sum_guard_rejections. This is
        pure instrumentation: any failure here (e.g. Redis unreachable) is
        swallowed so it can never affect the lifecycle transition outcome.
        """
        failing = [name for name, passed in guards.items() if not passed]
        if not failing:
            return
        try:
            import redis as redis_lib

            bucket_key = f"ops:guard_rejections:{now().strftime('%Y%m%d%H%M')}"
            r = redis_lib.Redis(host="state", port=6379, db=0)
            pipe = r.pipeline()
            for guard_name in failing:
                pipe.hincrby(bucket_key, guard_name, 1)
            pipe.expire(bucket_key, 960)
            pipe.execute()
        except Exception:  # noqa: BLE001 - instrumentation must never break lifecycle
            import logging

            logging.getLogger(__name__).exception(
                "Failed to record guard-rejection ops metrics"
            )

    def _execute_actions(
        self, run: Run, transition: Transition, payload: dict[str, Any]
    ) -> dict[str, bool]:
        actions = {}
        for action in transition.actions:
            actions[action.__name__] = action(run, transition, payload)
        return actions

    def _apply_transition(
        self, run: Run, transition: Transition, payload: dict[str, Any]
    ) -> tuple[RunLifecycleStates, dict[str, bool]]:
        try:
            actions = self._execute_actions(run, transition, payload)
        except RunLifecycleError as exc:
            raise RunLifecycleError({"detail": str(exc)}) from exc
        self._update_run_lifecycle_state(run, transition, payload)
        self._publish_run_lifecycle_transition(run, transition, payload)
        return transition.to_state, actions

    def _update_run_lifecycle_state(
        self, run: Run, transition: Transition, payload: dict[str, Any]
    ) -> None:
        run.run_lifecycle_state = transition.to_state
        run.last_event_at = now()
        run.save()

    def _publish_run_lifecycle_transition(
        self, run: Run, transition: "Transition", payload: dict[str, Any]
    ) -> None:
        """Publish the completed transition as a run lifecycle domain event (fire-and-forget)."""
        data: dict[str, Any] = {}
        vehicle_id = payload.get("vehicle_id") or run.vehicle.values_list(
            "id", flat=True
        ).first()
        if vehicle_id:
            data["vehicle_id"] = str(vehicle_id)
        if run.trip_id:
            data["trip_id"] = run.trip_id
        if run.route_id:
            data["route_id"] = run.route_id
        publish_event(
            event=transition.event.value,
            run_id=run.id,
            from_state=transition.from_state.value,
            to_state=transition.to_state.value,
            data=data,
        )

    def _persist_run_lifecycle_transition(
        self,
        run: Run,
        transition: "Transition",
        guards: dict[str, bool],
        actions: dict[str, bool],
    ) -> None:
        """Append an immutable audit record to RunLifecycleEvent."""
        RunLifecycleTransition.objects.create(  # type: ignore[attr-defined]
            run=run,
            event_name=transition.event.value,
            from_state=transition.from_state.value,
            to_state=transition.to_state.value,
            guards=guards,
            actions=actions,
            timestamp=now(),
        )
        return None
