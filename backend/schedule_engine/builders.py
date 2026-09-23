"""Pure GTFS-RT feed assembly helpers — no Django, no Channels, no Celery.

This module is the Django-free half of the schedule_engine feed pipeline.
It reads per-entity Redis hashes (written by the MQTT consumer and lifecycle
actions) via the telemetry contract ``from_redis`` helpers and assembles
GTFS-RT FeedMessage dicts.

The Celery tasks in ``tasks.py`` call these helpers for the assembly step,
then handle the I/O (file writes, channel-layer broadcast).

Import graph (one-directional):
    tasks.py → builders.py → runs.domain.telemetry.* + keys
    builders.py must NOT import tasks.py, Django, Channels, or Celery.
"""

import re
from datetime import date, datetime
from typing import Protocol

from runs.domain.telemetry import (
    congestion_level,
    keys,
    occupancy,
    position,
    stop_time_updates,
    trip,
    vehicle_stop_status,
)


class RedisLike(Protocol):
    """Structural type for the Redis client surface these builders call.

    Declared with plain (non-``Awaitable``) return types on purpose: redis-py's
    stubs type every command ``Awaitable[X] | X`` since the mixin is shared
    with the async client, but callers here always pass the synchronous,
    ``decode_responses=True`` client. Typing the parameter against this
    narrower structural protocol — rather than ``redis.Redis`` directly —
    resolves calls like ``r.hgetall(...)`` to the plain ``X`` branch without
    per-call casts, and lets tests pass a dict-backed fake instead of a real
    client. Real callers narrow at the boundary (see ``tasks.py``), mirroring
    the cast-helper idiom in ``runs/domain/progression/producer.py``.
    """

    def hgetall(self, key: str) -> dict[str, str]:
        """Return the hash stored at ``key`` as a string-keyed, string-valued dict."""
        ...

    def smembers(self, key: str) -> set[str]:
        """Return the members of the set stored at ``key``."""
        ...

    def get(self, key: str) -> str | None:
        """Return the string value stored at ``key``, or ``None`` if absent."""
        ...


# ---------------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------------


def get_current_timestamp() -> int:
    """Return the current time as a Unix epoch integer."""
    return int(datetime.now().timestamp())


def get_entity_id(vehicle_id: str) -> str:
    """Return the GTFS-RT entity id for a given vehicle id."""
    return vehicle_id


# GTFS-RT start_time is HH:MM:SS; the hour may exceed 24 for trips that
# begin after midnight of the service day (e.g. "25:10:00"). It is used
# as-is, never wrapped/normalized to a real clock time.
_START_TIME_RE = re.compile(r"^\d{1,3}:[0-5]\d:[0-5]\d$")


def format_trip_start_date(raw_start_date: object) -> str | None:
    """Convert a run's start_date into GTFS-RT's YYYYMMDD format.

    Accepts an ISO ("YYYY-MM-DD") date, GTFS-RT's own compact form
    ("YYYYMMDD"), or a date/datetime object. Returns None when the value
    is missing or cannot be parsed, so the caller can leave the field
    unset instead of publishing an invented value.
    """
    if not raw_start_date:
        return None
    if isinstance(raw_start_date, date):  # includes datetime
        return raw_start_date.strftime("%Y%m%d")
    for fmt in ("%Y-%m-%d", "%Y%m%d"):
        try:
            return datetime.strptime(str(raw_start_date), fmt).strftime("%Y%m%d")
        except ValueError:
            continue
    return None


def format_trip_start_time(raw_start_time: object) -> str | None:
    """Validate a run's start_time as GTFS-RT's HH:MM:SS.

    GTFS allows hours >= 24 for trips starting after midnight of the
    service day, so a valid value is returned unchanged (never wrapped).
    Returns None when the value is missing or malformed.
    """
    if not raw_start_time or not _START_TIME_RE.match(str(raw_start_time)):
        return None
    return str(raw_start_time)


def normalize_trip_descriptor(trip_hash: dict) -> dict:
    """Return a copy of ``trip_hash`` with GTFS-RT-valid start fields.

    ``start_date`` is compacted to YYYYMMDD and ``start_time`` validated as
    HH:MM:SS; either is dropped (left unset in the feed) when it cannot be
    made valid, instead of publishing a value ParseDict or consumers reject.
    ``schedule_relationship`` defaults to SCHEDULED when absent.
    """
    normalized = {
        k: v for k, v in trip_hash.items() if k not in ("start_date", "start_time")
    }
    start_date = format_trip_start_date(trip_hash.get("start_date"))
    if start_date:
        normalized["start_date"] = start_date
    start_time = format_trip_start_time(trip_hash.get("start_time"))
    if start_time:
        normalized["start_time"] = start_time
    normalized.setdefault("schedule_relationship", "SCHEDULED")
    return normalized


def is_position_stale(
    position_timestamp: int | None, *, now: int, max_age_seconds: int
) -> bool:
    """Decide whether a vehicle's latest position ping is too old to publish.

    Compares against the vehicle's own telemetry timestamp (when the ping was
    taken), not when it was stored. ``max_age_seconds <= 0`` disables
    staleness filtering entirely. When enabled, a missing timestamp is
    treated as stale, since staleness can't be established either way.
    """
    if max_age_seconds <= 0:
        return False
    if not position_timestamp:
        return True
    return now - int(position_timestamp) > max_age_seconds


# ---------------------------------------------------------------------------
# Single-entity assemblers
# ---------------------------------------------------------------------------


def build_vehicle_position_entity(r: RedisLike, run_id: str) -> dict | None:
    """Assemble one GTFS-RT VehiclePosition entity dict from Redis.

    Reads the per-entity hashes (written by the MQTT consumer and lifecycle
    actions) via the telemetry contract ``from_redis`` helpers. Returns ``None``
    when all of the sensor/status hashes are empty (preserves the existing skip
    semantics).

    Parameters
    ----------
    r:
        A Redis client (or any fake with ``hgetall(key) -> dict``).
    run_id:
        The run identifier; used to look up ``run:<id>`` and all
        ``run:<id>:*`` hashes.

    Returns
    -------
    dict | None
        A GTFS-RT entity dict ready for ``json_format.ParseDict`` into
        ``gtfs_realtime_pb2.FeedMessage``, or ``None`` to skip this run.
    """
    run = r.hgetall(keys.run_key(run_id))
    if not run:
        return None
    vehicle_id = run.get("vehicle", "")
    if not vehicle_id:
        return None

    # Read per-entity hashes
    position_raw = r.hgetall(keys.position_key(vehicle_id))
    occupancy_raw = r.hgetall(keys.occupancy_key(vehicle_id))
    stop_status_raw = r.hgetall(keys.stop_status_key(run_id))
    meta = r.hgetall(keys.metadata_key(vehicle_id))

    # Skip when no live sensor/status data is present at all
    if not position_raw and not occupancy_raw and not stop_status_raw:
        return None

    entity: dict = {"id": vehicle_id, "vehicle": {}}
    v = entity["vehicle"]

    # --- trip descriptor ------------------------------------------------
    trip_hash = trip.from_redis(r.hgetall(keys.trip_key(run_id)))
    if not trip_hash:
        # Fall back to the flat run hash (carries the same trip fields)
        trip_hash = trip.from_redis(run)
    v["trip"] = normalize_trip_descriptor(trip_hash)

    # --- vehicle descriptor (from metadata raw hash) --------------------
    v["vehicle"] = {
        "id": meta.get("id", vehicle_id),
        "label": meta.get("label", vehicle_id),
    }
    if meta.get("license_plate"):
        v["vehicle"]["license_plate"] = meta["license_plate"]
    # wheelchair_accessible is NOT a field on GTFS-RT VehicleDescriptor
    # (gtfs-realtime-bindings 2.0.0) — emitting it makes ParseDict raise.
    # It is still written to Redis metadata for other consumers; just not
    # copied into this feed. Matches build_trip_update_entity below.

    # --- position + timestamp lift (CRITICAL: timestamp at VP level) ----
    pos = position.from_redis(position_raw)
    ts = pos.pop("timestamp", None)
    if pos:  # has at minimum latitude + longitude
        v["position"] = pos
    v["timestamp"] = ts if ts is not None else get_current_timestamp()

    # --- stop status (current_stop_sequence / stop_id / current_status) -
    v.update(vehicle_stop_status.from_redis(stop_status_raw))

    # --- occupancy: emit ONLY occupancy_status + occupancy_percentage ---
    # occupancy_count is NOT a field on the GTFS-RT VehiclePosition message;
    # emitting it would make ParseDict raise an unknown-field error.
    occ = occupancy.from_redis(occupancy_raw)
    if "occupancy_status" in occ:
        v["occupancy_status"] = occ["occupancy_status"]
    if "occupancy_percentage" in occ:
        v["occupancy_percentage"] = occ["occupancy_percentage"]

    # --- congestion level (deferred; present only when hash is set) -----
    cong = congestion_level.from_redis(r.hgetall(keys.congestion_key(run_id)))
    if "congestion_level" in cong:
        v["congestion_level"] = cong["congestion_level"]

    return entity


def build_trip_update_entity(r: RedisLike, run_id: str) -> dict | None:
    """Assemble one GTFS-RT TripUpdate entity dict from Redis.

    Returns ``None`` when neither position nor stop-status data are present
    (mirrors the current skip semantics that checked ``not position and not
    progression``).

    Parameters
    ----------
    r:
        A Redis client (or any fake with ``hgetall`` / ``smembers``).
    run_id:
        The run identifier.

    Returns
    -------
    dict | None
        A GTFS-RT entity dict, or ``None`` to skip this run.
    """
    run = r.hgetall(keys.run_key(run_id))
    if not run:
        return None
    vehicle_id = run.get("vehicle", "")
    if not vehicle_id:
        return None

    # Read per-entity hashes
    position_raw = r.hgetall(keys.position_key(vehicle_id))
    stop_status_raw = r.hgetall(keys.stop_status_key(run_id))
    meta = r.hgetall(keys.metadata_key(vehicle_id))

    # Mirror current skip semantics: skip when neither position nor stop status
    if not position_raw and not stop_status_raw:
        return None

    entity: dict = {"id": get_entity_id(vehicle_id), "trip_update": {}}
    tu = entity["trip_update"]

    # --- timestamp (lifted from position hash, same as VP) --------------
    pos = position.from_redis(position_raw)
    ts = pos.pop("timestamp", None)
    tu["timestamp"] = ts if ts is not None else get_current_timestamp()

    # --- trip descriptor ------------------------------------------------
    trip_hash = trip.from_redis(r.hgetall(keys.trip_key(run_id)))
    if not trip_hash:
        trip_hash = trip.from_redis(run)
    tu["trip"] = normalize_trip_descriptor(trip_hash)

    # --- vehicle descriptor (no wheelchair_accessible here — it is not a
    #     field on GTFS-RT VehicleDescriptor; see build_vehicle_position_entity
    #     above) -------------------------------------------------------------
    tu["vehicle"] = {
        "id": meta.get("id", vehicle_id),
        "label": meta.get("label", vehicle_id),
    }
    if meta.get("license_plate"):
        tu["vehicle"]["license_plate"] = meta["license_plate"]

    # --- stop time updates ----------------------------------------------
    # Read the pre-computed projection written by the stop-times producer.
    # Missing/empty projection → empty list → honest skip (no stop_time_update
    # entries in the feed).
    raw = r.get(keys.stop_time_updates_key(run_id))
    entries = stop_time_updates.from_redis(raw)

    # Defensive sort + dedup: the producer already guarantees ordering and
    # uniqueness, but belt-and-suspenders here ensures a corrupt projection
    # never produces an invalid GTFS-RT feed.
    seen_seqs: set[int] = set()
    deduped_entries: list[dict] = []
    for entry in sorted(entries, key=lambda e: e["stop_sequence"]):
        seq = entry["stop_sequence"]
        if seq not in seen_seqs:
            seen_seqs.add(seq)
            deduped_entries.append(entry)

    tu["stop_time_update"] = []
    for u in deduped_entries:
        tu["stop_time_update"].append(
            {
                "stop_sequence": u["stop_sequence"],
                "stop_id": u["stop_id"],
                "arrival": {
                    "time": u["arrival_time"],
                    "uncertainty": u["uncertainty"],
                },
                "departure": {
                    "time": u["departure_time"],
                    "uncertainty": u["uncertainty"],
                },
            }
        )

    return entity


# ---------------------------------------------------------------------------
# Full FeedMessage assemblers
# ---------------------------------------------------------------------------


def assemble_vehicle_positions_feed(
    r: RedisLike, *, max_age_seconds: int = 0, now: int | None = None
) -> tuple[dict, int]:
    """Build a VehiclePositions FeedMessage dict and count stale exclusions.

    Iterates ``runs:in_progress``, assembles one entity per run via
    :func:`build_vehicle_position_entity`, skips ``None`` results, and leaves
    out vehicles whose latest position ping is missing or older than
    ``max_age_seconds`` (see :func:`is_position_stale`).

    Returns
    -------
    tuple[dict, int]
        The FeedMessage dict (ready for ``json_format.ParseDict``) and the
        number of vehicles excluded as stale.
    """
    current = now if now is not None else get_current_timestamp()
    feed: dict = {
        "header": {
            "gtfs_realtime_version": "2.0",
            "incrementality": "FULL_DATASET",
            "timestamp": current,
        },
        "entity": [],
    }
    stale_excluded = 0

    for run_id in r.smembers("runs:in_progress"):
        entity = build_vehicle_position_entity(r, run_id)
        if entity is None:
            continue
        # The entity's timestamp falls back to "now" when the ping has none,
        # so staleness is judged on the raw position hash instead.
        raw_ts = position.from_redis(r.hgetall(keys.position_key(entity["id"]))).get(
            "timestamp"
        )
        if is_position_stale(raw_ts, now=current, max_age_seconds=max_age_seconds):
            stale_excluded += 1
            continue
        feed["entity"].append(entity)

    return feed, stale_excluded


def build_vehicle_positions_feed(
    r: RedisLike, *, max_age_seconds: int = 0, now: int | None = None
) -> dict:
    """Build a complete GTFS-RT VehiclePositions FeedMessage dict.

    See :func:`assemble_vehicle_positions_feed`; this drops the stale count.
    """
    feed, _ = assemble_vehicle_positions_feed(
        r, max_age_seconds=max_age_seconds, now=now
    )
    return feed


def build_trip_updates_feed(r: RedisLike) -> dict:
    """Build a complete GTFS-RT TripUpdates FeedMessage dict.

    Iterates ``runs:in_progress``, assembles one entity per run via
    :func:`build_trip_update_entity`, and skips ``None`` results.

    Parameters
    ----------
    r:
        A Redis client (or fake) supporting ``smembers`` and ``hgetall``.

    Returns
    -------
    dict
        A FeedMessage dict with ``header`` and ``entity`` list.
    """
    feed: dict = {
        "header": {
            "gtfs_realtime_version": "2.0",
            "incrementality": "FULL_DATASET",
            "timestamp": get_current_timestamp(),
        },
        "entity": [],
    }

    for run_id in r.smembers("runs:in_progress"):
        entity = build_trip_update_entity(r, run_id)
        if entity is not None:
            feed["entity"].append(entity)

    return feed
