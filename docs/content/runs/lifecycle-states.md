---
icon: lucide/git-branch
---

# Run lifecycle

A **run** is one vehicle and one operator serving one trip. This page shows its states and what moves it between them.

![A run normally goes from Requested to Validated, Initialized, Confirmed, Tracking, In Progress and Completed. It can be cancelled before it moves; a silent run is No Signal and comes back with a message or is cancelled; a command can interrupt or short turn it.](../assets/media/diagrams/lifecycle-light.svg#only-light)
![A run normally goes from Requested to Validated, Initialized, Confirmed, Tracking, In Progress and Completed. It can be cancelled before it moves; a silent run is No Signal and comes back with a message or is cancelled; a command can interrupt or short turn it.](../assets/media/diagrams/lifecycle-dark.svg#only-dark)

The picture shows the normal path. A silent run moves to `No Signal`, and back when the signal returns. A run can also end as `Interrupted`, `Short Turned` or `Cancelled`. The [transitions table](#transitions) lists every move.

`Completed`, `Interrupted`, `Short Turned` and `Cancelled` are final. They free the vehicle, operator and trip.

## Commands and detected events

An event is either a **command**, which someone sends, or a **detected fact**, which Databús infers from telemetry.

| Event | Kind | Source |
| --- | --- | --- |
| `validate_run`, `initialize_run` | Command | [`POST /api/create-run/`](../interfaces/rest-api.md#create-a-run), automatic |
| `run_confirmed_by_operator` | Command | [`POST /api/runs/<id>/update/`](../interfaces/rest-api.md#change-a-runs-state) |
| `run_rejected`, `cancel_run`, `run_interrupted`, `run_short_turned` | Command | Same endpoint |
| `run_tracking_started` | Detected | Any telemetry while `Confirmed` |
| `run_started` | Detected | Speed over 0.5 m/s while `Tracking` |
| `run_completed` | Detected | Stopped at the last stop while `In Progress` |
| `run_tracking_lost` | Detected | Silent for more than 60 s |
| `run_tracking_restored` | Detected | Telemetry while `No Signal` |
| `run_tracking_expired` | Detected | Silent for more than 600 s |

Commands run at once and return an error if a check fails. Detected events go through the `realtime_engine` queue. See [Detection](detection.md).

## Transitions

A transition happens only if all its guards pass.

| From | Event | To | Guards | Actions |
| --- | --- | --- | --- | --- |
| Requested | `validate_run` | Validated | GTFS valid, trip, vehicle and operator free | |
| Requested | `run_rejected` | Cancelled | | |
| Validated | `initialize_run` | Initialized | run still valid | write Redis state, claim resources |
| Validated | `run_rejected` | Cancelled | | release resources |
| Initialized | `run_confirmed_by_operator` | Confirmed | | |
| Initialized | `run_rejected` | Cancelled | role may cancel | remove state, release |
| Confirmed | `run_tracking_started` | Tracking | vehicle tracked | add to `runs:tracking` |
| Confirmed | `cancel_run` | Cancelled | role may cancel | remove state, release |
| Tracking | `run_started` | In Progress | vehicle moving | add to `runs:in_progress` |
| Tracking | `cancel_run` | Cancelled | role may cancel | remove from sets and state, release |
| In Progress | `run_tracking_lost` | No Signal | silent > 60 s | |
| In Progress | `run_completed` | Completed | at last stop | remove from sets, release |
| In Progress | `run_interrupted` | Interrupted | role may interrupt | remove from sets, release |
| In Progress | `run_short_turned` | Short Turned | role may short-turn, stop on trip and not last | remove from sets, release |
| No Signal | `run_tracking_restored` | In Progress | signal fresh, vehicle tracked | add to sets |
| No Signal | `run_tracking_expired` | Cancelled | silent > 600 s | remove from sets, release |

A `No Signal` run stays in `runs:tracking` and `runs:in_progress`, so it can recover and still appears in the feeds.

## Roles

Some guards read `details.actor_role` from the request.

| Action | Allowed roles |
| --- | --- |
| Cancel or reject, interrupt | `operator`, `dispatcher`, `system` |
| Short-turn | `dispatcher`, `system` |

## State names

The values stored in Redis and returned by the API are `Requested`, `Validated`, `Initialized`, `Confirmed`, `Tracking`, `In Progress`, `No Signal`, `Completed`, `Interrupted`, `Short Turned` and `Cancelled`. Note the spelling of `Cancelled`.

The code is in `backend/runs/domain/lifecycle/`.
