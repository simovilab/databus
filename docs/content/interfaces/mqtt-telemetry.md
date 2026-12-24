---
icon: lucide/radio
---

# MQTT telemetry

This page is the contract for devices that send vehicle data to Databús.

| Environment | Broker |
| --- | --- |
| Development | `localhost:1883` (plain MQTT). Inside Compose: `telemetry-broker:1883` |
| Production | Your `MQTT_DOMAIN`, port 8883 (TLS) |

## Topics

```text
transit/vehicle/<vehicle_id>/position
transit/vehicle/<vehicle_id>/occupancy
```

`<vehicle_id>` is the ID of a vehicle registered in Databús. Send JSON with QoS 0.

Databús ignores a message when the vehicle has no active run. Create a [run](rest-api.md#create-a-run) first. All other topics, including `progression`, are ignored: the server computes progress itself.

## position

```json
{
  "latitude": 9.9341,
  "longitude": -84.0875,
  "bearing": 45.0,
  "speed": 8.3,
  "odometer": 12350.5,
  "timestamp": 1718800000
}
```

| Field | Type | Required | Unit |
| --- | --- | --- | --- |
| `latitude` | float | Yes | WGS-84 degrees |
| `longitude` | float | Yes | WGS-84 degrees |
| `bearing` | float | No | Degrees clockwise from north |
| `speed` | float | No | Metres per second |
| `odometer` | float | No | Metres |
| `timestamp` | integer | No | Unix seconds of the GPS fix |

One invalid field rejects the whole message. Send `speed`: without it a run cannot start.

## occupancy

```json
{ "occupancy_percentage": 65, "occupancy_count": 32 }
```

| Field | Type | Required |
| --- | --- | --- |
| `occupancy_percentage` | integer, 0 to 100 | No |
| `occupancy_count` | integer | No |

Do not send `occupancy_status`. The server replaces it with a value computed from the percentage.

## Try it

```bash
mosquitto_pub -h localhost -p 1883 -q 0 \
  -t transit/vehicle/V1/position \
  -m '{"latitude":9.9341,"longitude":-84.0875,"speed":8.3}'
```

## HTTP polling ingestion path

For trackers that offer only an HTTP and JSON endpoint, Databús polls them every 10 seconds and republishes the positions to the `position` topic. It works for positions only.

Set up a **Sensor** (in the admin) with:

| Setting | Value |
| --- | --- |
| `status` | `ACTIVE` |
| `provides_position` | true |
| `source_type` | `http` or `both` |
| `source_http_url` | The endpoint to poll |
| `source_json_mapping` | Where to find each value in the response |

The mapping has these parts:

| Key | Meaning |
| --- | --- |
| `paths.lat`, `paths.lon` | Required |
| `paths.speed`, `paths.odometer`, `paths.bearing`, `paths.timestamp`, `paths.vehicle_id` | Optional |
| `units.speed: "kmh"`, `units.odometer: "km"` | Converted to m/s and metres |
| `timestamp` | Format and time zone of the time field |

How a poll works:

- Only sensors whose vehicle has a run are called. Sensors that share one URL are called once.
- One response may hold many vehicles. Only those with a run are kept.
- Without `paths.vehicle_id`, the reading belongs to the sensor's vehicle.
- Each request times out after 5 seconds, and the whole poll after 25 seconds. A failing source does not stop the others.
