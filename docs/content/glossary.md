---
icon: lucide/book-open
---

# Glossary

The words these docs use, with one meaning each.

## GTFS in one minute

GTFS (General Transit Feed Specification) is the open standard for transit data.

- **GTFS Schedule** is what an agency plans: routes, trips, stops and times, in a ZIP of CSV files.
- **GTFS Realtime** is what is happening now, in Protocol Buffers. Databús publishes **VehiclePositions** (where vehicles are) and **TripUpdates** (when they will reach stops).

## Transit terms

| Term | Meaning |
| --- | --- |
| **Route** | A line riders know, such as a campus loop |
| **Trip** | One planned journey along a route: its stops and times |
| **Run** | One real execution of a trip, by a vehicle and an operator, on a date |
| **Shape** | The path a trip follows on the map |
| **Stop status** | Where a vehicle is relative to a stop: `INCOMING_AT`, `STOPPED_AT` or `IN_TRANSIT_TO` |
| **Operator** | The person driving or dispatching a run |

## System terms

| Term | Meaning |
| --- | --- |
| **Telemetry** | Position and occupancy sent by a vehicle |
| **Command** | A person or app asks for a state change |
| **Detected event** | Databús decides a state change from telemetry |
| **Detector** | A function that decides whether an event happened |
| **Lifecycle** | The [states a run goes through](runs/lifecycle-states.md) |
| **Map matching** | Placing a GPS position on the trip's shape to find the stop status |
| **Feed** | A published GTFS file |
| **Bootstep** | A Celery start-up hook. The MQTT consumer runs as one inside `realtime-engine` |
