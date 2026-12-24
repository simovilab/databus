---
icon: lucide/scan-search
---

# Detection

Detection turns telemetry, and the lack of it, into run lifecycle events.

![Telemetry moves a run from Confirmed to Tracking, In Progress and Completed, and from No Signal back to In Progress. A scan every 30 seconds marks a run silent for 60 seconds as No Signal and cancels it after 10 minutes.](../assets/media/diagrams/detection-light.svg#only-light)
![Telemetry moves a run from Confirmed to Tracking, In Progress and Completed, and from No Signal back to In Progress. A scan every 30 seconds marks a run silent for 60 seconds as No Signal and cancels it after 10 minutes.](../assets/media/diagrams/detection-dark.svg#only-dark)

## Detectors

| Detector | Run state | Fires when | Event |
| --- | --- | --- | --- |
| Tracking started | Confirmed | Any message arrives | `run_tracking_started` |
| Started | Tracking | Position speed > 0.5 m/s | `run_started` |
| Tracking restored | No Signal | Any message arrives | `run_tracking_restored` |
| Completed | In Progress | Server stop status is `STOPPED_AT` | `run_completed` |
| Tracking lost | In Progress | Silent 60 to 600 s | `run_tracking_lost` |
| Tracking expired | No Signal | Silent more than 600 s | `run_tracking_expired` |

One telemetry message fires at most one lifecycle event. The first matching detector wins.

The "Completed" detector fires at any stop. The `is_at_terminal_stop` guard then accepts only the last one.

Interrupting and short-turning are never detected. Someone must send the command.

## Silent runs

`scan_stale_runs` runs every 30 seconds. For each run in `runs:tracking` it compares now with `runs:last_seen:<run_id>`. A run with no last-seen time is skipped.

Both limits are in `backend/runs/domain/detection/thresholds.py`. The detectors and the guards share them. Because of the scan interval, a silent run is flagged up to 30 s late.

## How it is built

Code is in `backend/runs/domain/detection/`.

- `plan_telemetry_events` and `plan_scan_events` are pure functions. Test them without Redis.
- `detect_from_telemetry` and `detect_from_scan` read Redis and queue a `run_lifecycle_event` task.
- `registry.py` lists the detectors. Add a new one there.

Two events can race, for example two position messages that both trigger `run_started`. The second one finds the run already in the target state. It logs a warning and changes nothing.
