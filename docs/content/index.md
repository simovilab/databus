---
title: "Databús"
description: "Databús is a GTFS Schedule and Realtime backend for transit agencies. It takes positions from vehicles, follows each trip, and publishes live GTFS feeds that trip planners can read."
navigation:
  title: Home
---

::landing-hero
---
title: A GTFS Schedule and Realtime backend for transit agencies.
links:
  - { label: System overview, to: /architecture/overview }
  - { label: Watch and share, to: /watch }
---
It takes positions from vehicles, follows each trip, and publishes live [GTFS](/interfaces/glossary#gtfs-in-one-minute) feeds that trip planners can read.
::

::landing-section
## How it works in four steps

::diagram{id="system" alt="Each bus sends its position over MQTT, through the NanoMQ broker, to the realtime engine, which keeps live state in Redis; the schedule engine turns it into GTFS feeds for riders' apps, while dispatchers use the orchestrator API and records live in PostgreSQL."}
::

1. A dispatcher or app creates a **run**: a trip, a vehicle and an operator.
2. The vehicle sends its **position** over MQTT every few seconds.
3. Databús matches the position to the route, updates the run and predicts arrivals.
4. Every {{ feed_seconds }} seconds it writes **VehiclePositions** and **TripUpdates** feeds.
::

::landing-section
## Find what you need

::entry-cards
---
cards:
  - { title: Understand the system, to: /architecture/overview, text: "System overview, from GPS to feed, run lifecycle." }
  - { title: Use the data, to: /interfaces/gtfs-rt-feeds, text: "GTFS feeds, REST API, AMQP events." }
  - { title: Connect a vehicle, to: /interfaces/mqtt-telemetry, text: "MQTT telemetry, create a run." }
  - { title: Run Databús, to: /operations/development, text: "Local development, deployment, troubleshooting." }
---
::

| You also want to | Go to |
|---|---|
| Follow one position, step by step | [From GPS to feed](/architecture/data-flow) |
| Know what each run state means | [Run lifecycle](/runs/lifecycle-states) |
| Create or change a run | [REST API](/interfaces/rest-api) |
| Put it in production | [Deployment](/operations/deployment) |
::

::landing-section
## Databús in 90 seconds

::media-video{id="databus-in-90-seconds" title="Databús in 90 seconds"}
::

Databús is developed by the [SIMOVI Lab](https://simovilab.org) at the University of Costa Rica. The [source code](https://github.com/simovilab/databus) is on GitHub. It is still under active development.
::
