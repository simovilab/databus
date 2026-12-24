---
icon: lucide/send
---

# Run events (AMQP)

Databús publishes each run state change to RabbitMQ, so other services can react without polling.

| Setting | Value |
| --- | --- |
| Broker | `message-broker` (RabbitMQ) |
| Exchange | `databus.events` |
| Type | `topic`, durable |
| Routing key | `runs.lifecycle.<event>` |

Bind your queue with `runs.lifecycle.#` for all events, or name one, such as `runs.lifecycle.run_completed`.

## Message

```json
{
  "event": "run_confirmed_by_operator",
  "version": 1,
  "occurred_at": "2026-03-01T08:00:00+00:00",
  "producer": "databus",
  "run_id": "<uuid>",
  "from_state": "Initialized",
  "to_state": "Confirmed",
  "data": { "vehicle_id": "…", "trip_id": "…", "route_id": "…" }
}
```

| Field | Notes |
| --- | --- |
| `event` | A [lifecycle event](../runs/lifecycle-states.md#commands-and-detected-events), lowercase |
| `version` | Envelope version, now `1`. Check it |
| `occurred_at` | Publish time, UTC, ISO 8601 |
| `from_state`, `to_state` | [State names](../runs/lifecycle-states.md#state-names), such as `In Progress` |
| `data` | `vehicle_id`, `trip_id`, `route_id` when known. Missing fields are left out |

Every successful transition publishes one message. `run_requested` does not, because creating a record is not a transition.

## Delivery is best effort

Publishing retries twice, then logs the error and drops the message. A broker outage never blocks a run. If you cannot miss an event, compare with [`GET /api/runs/<id>/history/`](rest-api.md#history).

The publisher is `backend/messages/publisher.py`.
