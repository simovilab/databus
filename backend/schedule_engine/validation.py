"""Deterministic, lightweight validation of a just-built GTFS-RT feed dict.

Called by ``tasks.py`` right after ``build_vehicle_positions``/
``build_trip_updates`` assemble the FeedMessage dict — no re-reading of the
written files. Checks are pure functions over that dict plus the current
GTFS Schedule's id sets (``get_schedule_ids``), so they're unit-testable
without Django/Redis.

Each check produces a stable ``code``. Where a check matches a rule from the
MobilityData GTFS-Realtime validator
(https://github.com/MobilityData/gtfs-realtime-validator/blob/master/RULES.md),
that rule id is recorded as ``rule`` (e.g. ``"E003"``); ``None`` when no rule
matches. Severity is ``"error"``/``"warn"``, matching ``ops.warnings``'
``level`` values (not ``"warning"``).

Schedule ids are cached in-process for ``SCHEDULE_IDS_TTL_S`` (~5 min) since
GTFS Schedule data changes at most once a day but this validation runs on
every feed build (every ~15s) — see round2_context.md's "Cost rule".

Never allowed to break or meaningfully slow a feed build: callers in
``tasks.py`` wrap the call to these functions in their own try/except and
record ``validation_error`` instead of propagating.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any

# MobilityData E050 "timestamp is in the future": flagged once a timestamp
# exceeds now + this many seconds (MAX_IN_FUTURE_SECONDS in the reference
# validator).
MAX_TIMESTAMP_FUTURE_S = 60

# At most this many example entity ids are kept per validation code.
EXAMPLES_LIMIT = 3

SCHEDULE_IDS_TTL_S = 300


# ---------------------------------------------------------------------------
# Current-feed schedule ids (Postgres-backed, cached in-process)
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ScheduleIds:
    """Plain-id lookups against the current GTFS feed, for O(1) validation checks.

    Keyed on the plain ``trip_id``/``route_id``/``stop_id`` columns, never the
    ``linked_*`` FKs — those are NULL on real imported data (the bulk importer
    bypasses model ``save()``; see ``ops/collectors/gtfs_coverage.py``).
    """

    trip_route: dict[str, str] = field(default_factory=dict)
    route_ids: frozenset[str] = field(default_factory=frozenset)
    stop_ids: frozenset[str] = field(default_factory=frozenset)


_schedule_ids_cache: tuple[float, ScheduleIds] | None = None


def _load_schedule_ids() -> ScheduleIds:
    """Query the current feed's trip/route/stop ids (one query each)."""
    from feed.models import Feed, Route, Stop, Trip

    current_feed = (
        Feed.objects.filter(is_current=True).order_by("-retrieved_at").first()
    )
    if current_feed is None:
        return ScheduleIds()

    trip_route = dict(
        Trip.objects.filter(feed=current_feed).values_list("trip_id", "route_id")
    )
    route_ids = frozenset(
        Route.objects.filter(feed=current_feed).values_list("route_id", flat=True)
    )
    stop_ids = frozenset(
        Stop.objects.filter(feed=current_feed).values_list("stop_id", flat=True)
    )
    return ScheduleIds(trip_route=trip_route, route_ids=route_ids, stop_ids=stop_ids)


def get_schedule_ids(*, force_refresh: bool = False) -> ScheduleIds:
    """Return current-feed schedule ids, refreshing at most every ~5 minutes."""
    global _schedule_ids_cache
    now = time.monotonic()
    if (
        not force_refresh
        and _schedule_ids_cache is not None
        and now - _schedule_ids_cache[0] < SCHEDULE_IDS_TTL_S
    ):
        return _schedule_ids_cache[1]
    ids = _load_schedule_ids()
    _schedule_ids_cache = (now, ids)
    return ids


def reset_schedule_ids_cache() -> None:
    """Clear the in-process schedule-ids cache. For tests only."""
    global _schedule_ids_cache
    _schedule_ids_cache = None


# ---------------------------------------------------------------------------
# Issues
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Issue:
    """One validation finding against a single feed entity (or ``"header"``)."""

    code: str
    severity: str  # "error" | "warn"
    rule: str | None
    entity_id: str


def _summarize(issues: list[Issue]) -> dict[str, dict[str, Any]]:
    """Collapse a flat issue list into ``{code: {count, severity, rule, examples}}``."""
    summary: dict[str, dict[str, Any]] = {}
    for issue in issues:
        entry = summary.setdefault(
            issue.code,
            {
                "count": 0,
                "severity": issue.severity,
                "rule": issue.rule,
                "examples": [],
            },
        )
        entry["count"] += 1
        if (
            len(entry["examples"]) < EXAMPLES_LIMIT
            and issue.entity_id not in entry["examples"]
        ):
            entry["examples"].append(issue.entity_id)
    return summary


# ---------------------------------------------------------------------------
# Header checks (shared by both feeds)
# ---------------------------------------------------------------------------


def check_header(header: dict, *, now: int) -> list[Issue]:
    """Validate the FeedMessage ``header``: version present, timestamp not in the future."""
    issues: list[Issue] = []
    if not header.get("gtfs_realtime_version"):
        issues.append(Issue("HEADER_VERSION_MISSING", "error", "E038", "header"))
    timestamp = header.get("timestamp")
    if timestamp is not None and int(timestamp) > now + MAX_TIMESTAMP_FUTURE_S:
        issues.append(Issue("HEADER_TIMESTAMP_FUTURE", "error", "E050", "header"))
    return issues


def _check_trip_descriptor(
    trip: dict, schedule_ids: ScheduleIds, entity_id: str
) -> list[Issue]:
    """Shared trip/route-descriptor checks for one VP or TU entity."""
    issues: list[Issue] = []
    trip_id = trip.get("trip_id")
    route_id = trip.get("route_id")

    if trip_id and schedule_ids.trip_route:
        if trip_id not in schedule_ids.trip_route:
            issues.append(Issue("TRIP_ID_UNKNOWN", "error", "E003", entity_id))
        elif route_id and route_id != schedule_ids.trip_route[trip_id]:
            issues.append(Issue("ROUTE_ID_MISMATCH", "error", "E035", entity_id))

    if route_id and schedule_ids.route_ids and route_id not in schedule_ids.route_ids:
        issues.append(Issue("ROUTE_ID_UNKNOWN", "error", "E004", entity_id))

    # start_date/start_time are recommended by the GTFS-RT spec for scheduled
    # trips, but this is a databus-specific check, not a MobilityData validator
    # rule: E006 only applies to frequency-based (exact_times=0) trips, and
    # this feed has no frequencies.txt at all. create-run derives both fields
    # (runs.services.trip_start), so this now only fires for runs created
    # before that, or trips with no stop times in the current feed.
    if trip.get("schedule_relationship") != "UNSCHEDULED" and (
        not trip.get("start_date") or not trip.get("start_time")
    ):
        issues.append(Issue("TRIP_START_MISSING", "warn", None, entity_id))

    return issues


def _check_stop_id(
    stop_id: str | None, schedule_ids: ScheduleIds, entity_id: str
) -> list[Issue]:
    if stop_id and schedule_ids.stop_ids and stop_id not in schedule_ids.stop_ids:
        return [Issue("STOP_ID_UNKNOWN", "error", "E011", entity_id)]
    return []


# ---------------------------------------------------------------------------
# VehiclePositions
# ---------------------------------------------------------------------------


def check_vehicle_position_entity(
    entity: dict,
    schedule_ids: ScheduleIds,
    *,
    header_timestamp: int | None,
    now: int,
    max_age_s: int,
) -> list[Issue]:
    """Validate one VehiclePosition FeedEntity: trip/route/stop ids, timestamp, position."""
    entity_id = entity.get("id", "")
    vehicle = entity.get("vehicle") or {}
    trip = vehicle.get("trip") or {}

    issues = _check_trip_descriptor(trip, schedule_ids, entity_id)
    issues += _check_stop_id(vehicle.get("stop_id"), schedule_ids, entity_id)

    timestamp = vehicle.get("timestamp")
    if timestamp is not None:
        timestamp = int(timestamp)
        if timestamp > now + MAX_TIMESTAMP_FUTURE_S:
            issues.append(Issue("VP_TIMESTAMP_FUTURE", "error", "E050", entity_id))
        elif (
            header_timestamp is not None
            and max_age_s > 0
            and (int(header_timestamp) - timestamp) > max_age_s
        ):
            issues.append(Issue("VP_POSITION_STALE", "warn", None, entity_id))

    position = vehicle.get("position") or {}
    latitude = position.get("latitude")
    longitude = position.get("longitude")
    if latitude is not None and longitude is not None:
        out_of_range = not (-90 <= latitude <= 90) or not (-180 <= longitude <= 180)
        null_island = latitude == 0 and longitude == 0
        if out_of_range or null_island:
            issues.append(Issue("VP_POSITION_INVALID", "error", "E026", entity_id))

    return issues


def validate_vehicle_positions_feed(
    feed_message: dict, *, max_age_s: int = 0, now: int | None = None
) -> dict[str, dict[str, Any]]:
    """Validate a just-built VehiclePositions FeedMessage dict. O(entities)."""
    now = now if now is not None else int(time.time())
    schedule_ids = get_schedule_ids()
    header = feed_message.get("header") or {}
    header_timestamp = header.get("timestamp")

    issues = list(check_header(header, now=now))
    for entity in feed_message.get("entity") or []:
        issues.extend(
            check_vehicle_position_entity(
                entity,
                schedule_ids,
                header_timestamp=header_timestamp,
                now=now,
                max_age_s=max_age_s,
            )
        )
    return _summarize(issues)


# ---------------------------------------------------------------------------
# TripUpdates
# ---------------------------------------------------------------------------


def check_trip_update_entity(entity: dict, schedule_ids: ScheduleIds) -> list[Issue]:
    """Validate one TripUpdate FeedEntity: trip/route/stop ids and stop_time_update ordering."""
    entity_id = entity.get("id", "")
    trip_update = entity.get("trip_update") or {}
    trip = trip_update.get("trip") or {}

    issues = _check_trip_descriptor(trip, schedule_ids, entity_id)

    prev_sequence: int | None = None
    prev_time: int | None = None
    for stop_time_update in trip_update.get("stop_time_update") or []:
        issues += _check_stop_id(
            stop_time_update.get("stop_id"), schedule_ids, entity_id
        )

        sequence = stop_time_update.get("stop_sequence")
        if sequence is not None:
            if prev_sequence is not None and sequence <= prev_sequence:
                issues.append(
                    Issue("TU_STOP_SEQUENCE_NOT_INCREASING", "error", "E002", entity_id)
                )
            prev_sequence = sequence

        arrival_time = (stop_time_update.get("arrival") or {}).get("time")
        departure_time = (stop_time_update.get("departure") or {}).get("time")

        if (
            arrival_time is not None
            and departure_time is not None
            and departure_time < arrival_time
        ):
            issues.append(
                Issue("TU_DEPARTURE_BEFORE_ARRIVAL", "error", "E025", entity_id)
            )

        entry_first_time = arrival_time if arrival_time is not None else departure_time
        entry_last_time = departure_time if departure_time is not None else arrival_time
        if (
            prev_time is not None
            and entry_first_time is not None
            and entry_first_time < prev_time
        ):
            issues.append(
                Issue("TU_STOP_TIME_NOT_INCREASING", "error", "E022", entity_id)
            )
        if entry_last_time is not None:
            prev_time = entry_last_time

    return issues


def validate_trip_updates_feed(
    feed_message: dict, *, now: int | None = None
) -> dict[str, dict[str, Any]]:
    """Validate a just-built TripUpdates FeedMessage dict. O(entities)."""
    now = now if now is not None else int(time.time())
    schedule_ids = get_schedule_ids()
    header = feed_message.get("header") or {}

    issues = list(check_header(header, now=now))
    for entity in feed_message.get("entity") or []:
        issues.extend(check_trip_update_entity(entity, schedule_ids))
    return _summarize(issues)
