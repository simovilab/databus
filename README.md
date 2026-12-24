# Databús

Databús is a GTFS Schedule and Realtime backend for transit agencies, built by the [SIMOVI Lab](https://simovilab.org) at the University of Costa Rica. It takes positions from vehicles over MQTT, follows each trip, and publishes live GTFS Realtime feeds.

<img width="250" alt="databus" src="https://github.com/user-attachments/assets/b2ad45ac-83e5-44cf-a93e-898868763530" />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/public/media/diagrams/system-dark.svg">
  <img alt="Each bus sends its position over MQTT, through the NanoMQ broker, to the realtime engine, which keeps live state in Redis; the schedule engine turns it into GTFS feeds for riders' apps, while dispatchers use the orchestrator API and records live in PostgreSQL." src="docs/public/media/diagrams/system-light.svg">
</picture>

## Run it

You need Git and Docker with Compose v2.

```bash
git clone https://github.com/simovilab/databus.git
cd databus
cp .env.example .env   # set SECRET_KEY
./scripts/dev.sh
```

Then open the web interface at <http://localhost:13000>, the API at <http://localhost:8000/api/> and the feeds at <http://localhost:8000/feed/>.

## Documentation

The site is at <https://databus.simovilab.org/>. Its sources are in [docs/content](docs/content).

| To | Read |
| --- | --- |
| Understand the system | [System overview](docs/content/2.architecture/1.overview.md) or [ARCHITECTURE.md](ARCHITECTURE.md) |
| Develop | [Local development](docs/content/5.operations/1.development.md) and [HOWTO.md](HOWTO.md) |
| Deploy | [Deployment](docs/content/5.operations/2.deployment.md) |
| Use the data | [GTFS feeds](docs/content/4.interfaces/4.gtfs-rt-feeds.md) and [REST API](docs/content/4.interfaces/1.rest-api.md) |
| See the state machines | [MODEL.md](MODEL.md) |

## Project

- [Roadmap](https://github.com/simovilab/context/blob/main/roadmap.md)
- [Contributing](https://github.com/simovilab/.github/blob/main/CONTRIBUTING.md)
- Contact: simovi@ucr.ac.cr, [simovi.org](https://simovi.org)
- License: Apache 2.0
