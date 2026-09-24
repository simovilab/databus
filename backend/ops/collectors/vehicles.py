"""Collector for ops.snapshot's `vehicles` section.

Sources vehicle ids from two places: Redis (`vehicle:{id}:metadata` hashes)
and the vehicle ids already resolved by the runs collector (vehicles bound to
a listed run, even if they have no Redis telemetry yet) — the latter is used
only to make sure such vehicles appear in the set.

`vehicle:{id}:current_run` (the same claim key `fetch_positions` and the MQTT
consumer gate on) is the sole source of truth for `current_run_id`: the run
list can include ended/stale runs and the last one wins, which doesn't
reflect which run a vehicle is actually claimed by right now. Stop progress
("progression" in the snapshot contract) is read through that same current
run id.
"""

import logging
from typing import Any

from django.conf import settings
from django.utils import timezone

from runs.domain.telemetry import keys
from schedule_engine.builders import is_position_stale

logger = logging.getLogger(__name__)


def _float_or_none(value) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except TypeError, ValueError:
        return None


def _int_or_none(value) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(float(value))
    except TypeError, ValueError:
        return None


def _position_dict(position: dict) -> dict[str, Any] | None:
    if (
        not position
        or position.get("latitude") is None
        or position.get("longitude") is None
    ):
        return None
    return {
        "lat": _float_or_none(position.get("latitude")),
        "lon": _float_or_none(position.get("longitude")),
        "speed": _float_or_none(position.get("speed")),
        "bearing": _float_or_none(position.get("bearing")),
    }


def _progression_dict(progression: dict) -> dict[str, Any] | None:
    if not progression:
        return None
    return {
        "current_status": progression.get("current_status"),
        "stop_id": progression.get("stop_id"),
        "current_stop_sequence": _int_or_none(progression.get("current_stop_sequence")),
    }


def collect_vehicles(redis_client, run_items: list[dict[str, Any]]) -> dict[str, Any]:
    """Assemble the ops.snapshot `vehicles` section from Redis."""
    try:
        now = timezone.now()
        max_age_s = settings.VEHICLE_POSITION_MAX_AGE_SECONDS

        vehicle_ids: set[str] = set()
        try:
            for key in redis_client.scan_iter(match=keys.metadata_key("*")):
                # key looks like "vehicle:{id}:metadata"
                parts = key.split(":")
                if len(parts) >= 3:
                    vehicle_ids.add(":".join(parts[1:-1]))
        except Exception:  # noqa: BLE001
            pass

        for run in run_items:
            for vehicle_id in run.get("vehicle_ids", []):
                vehicle_ids.add(vehicle_id)

        items = []
        for vehicle_id in sorted(vehicle_ids):
            try:
                position = redis_client.hgetall(keys.position_key(vehicle_id))
            except Exception:  # noqa: BLE001
                position = {}
            try:
                current_run_id = redis_client.get(keys.current_run_key(vehicle_id))
            except Exception:  # noqa: BLE001
                current_run_id = None
            progression = {}
            if current_run_id:
                try:
                    progression = redis_client.hgetall(
                        keys.stop_status_key(current_run_id)
                    )
                except Exception:  # noqa: BLE001
                    progression = {}
            try:
                occupancy = redis_client.hgetall(keys.occupancy_key(vehicle_id))
            except Exception:  # noqa: BLE001
                occupancy = {}

            timestamp = position.get("timestamp") if position else None
            last_ping_age_s = (
                round(max(now.timestamp() - float(timestamp), 0.0), 1)
                if timestamp
                else None
            )

            items.append(
                {
                    "id": vehicle_id,
                    "current_run_id": current_run_id or None,
                    "last_ping_age_s": last_ping_age_s,
                    "stale": is_position_stale(
                        _int_or_none(timestamp),
                        now=int(now.timestamp()),
                        max_age_seconds=max_age_s,
                    ),
                    "position": _position_dict(position),
                    "progression": _progression_dict(progression),
                    "occupancy": (occupancy or {}).get("occupancy_status"),
                }
            )

        return {"ok": True, "items": items}
    except Exception as exc:  # noqa: BLE001 - isolate this section only
        logger.exception("ops.collectors.vehicles: failed")
        return {"ok": False, "error": str(exc)[:200]}
