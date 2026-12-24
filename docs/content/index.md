---
icon: lucide/map-pin
hide:
  - navigation
---

# Databús

Databús is a GTFS Schedule and Realtime backend for transit agencies. It takes positions from vehicles, follows each trip, and publishes live [GTFS](glossary.md#gtfs-in-one-minute) feeds that trip planners can read.

New to Databús? [Watch and share](watch.md) has short videos, infographics and a slide deck.

![Each bus sends its position over MQTT, through the NanoMQ broker, to the realtime engine, which keeps live state in Redis; the schedule engine turns it into GTFS feeds for riders' apps, while dispatchers use the orchestrator API and records live in PostgreSQL.](assets/media/diagrams/system-light.svg#only-light)
![Each bus sends its position over MQTT, through the NanoMQ broker, to the realtime engine, which keeps live state in Redis; the schedule engine turns it into GTFS feeds for riders' apps, while dispatchers use the orchestrator API and records live in PostgreSQL.](assets/media/diagrams/system-dark.svg#only-dark)

## How it works in four steps

1. A dispatcher or app creates a **run**: a trip, a vehicle and an operator.
2. The vehicle sends its **position** over MQTT every few seconds.
3. Databús matches the position to the route, updates the run and predicts arrivals.
4. Every 15 seconds it writes **VehiclePositions** and **TripUpdates** feeds.

## Find what you need

<div class="grid cards" markdown>

-   **Understand the system**

    ---

    [System overview](architecture/overview.md), [from GPS to feed](architecture/data-flow.md), [run lifecycle](runs/lifecycle-states.md).

-   **Use the data**

    ---

    [GTFS feeds](interfaces/gtfs-rt-feeds.md), [REST API](interfaces/rest-api.md), [AMQP events](interfaces/amqp-events.md).

-   **Connect a vehicle**

    ---

    [MQTT telemetry](interfaces/mqtt-telemetry.md), [create a run](interfaces/rest-api.md#create-a-run).

-   **Run Databús**

    ---

    [Local development](operations/development.md), [deployment](operations/deployment.md), [troubleshooting](operations/troubleshooting.md).

</div>

Databús is developed by the [SIMOVI Lab](https://simovilab.org) at the University of Costa Rica. The [source code](https://github.com/simovilab/databus) is on GitHub. It is still under active development.
