"""Celery tasks that build and publish the GTFS-RT/Schedule feed artifacts.

Reads Redis state (written by ``realtime_engine`` only) via ``builders.py``
and serializes the result to JSON + protobuf under ``feed/files/``. Also
publishes the daily GTFS Schedule zip via ``feed.schedule.exporter``.
"""

import json
import os
from datetime import datetime
from typing import TYPE_CHECKING, cast

import redis
from asgiref.sync import async_to_sync
from celery import shared_task
from channels.layers import get_channel_layer
from django.conf import settings
from google.protobuf import json_format
from google.transit import gtfs_realtime_pb2 as gtfs_rt

from databus.redis_client import create_redis_client
from .builders import (
    assemble_vehicle_positions_feed,
    build_trip_updates_feed,
    get_current_timestamp,
)
from .validation import validate_trip_updates_feed, validate_vehicle_positions_feed

if TYPE_CHECKING:
    from .builders import RedisLike


_redis: redis.Redis | None = None


def get_redis() -> redis.Redis:
    """Return the module-level Redis client, lazily creating it on first use."""
    global _redis
    if _redis is None:
        _redis = create_redis_client(db=int(os.environ.get("REDIS_DB", "0")))
    return _redis


def get_feed_version() -> str:
    """Return the static schedule_engine GTFS-RT feed format version string."""
    return "1.0.0"


def _smembers(r: redis.Redis, key: str) -> set[str]:
    """Read a Redis set as `set[str]`, narrowing away redis-py's shared Awaitable stub."""
    return cast("set[str]", r.smembers(key))


def _record_ops_feed_build(
    r: redis.Redis,
    key: str,
    *,
    header_timestamp: int,
    entities: int,
    **extra_fields: int | None,
) -> None:
    """Write ops-monitoring metadata for a just-built GTFS-RT feed.

    Read by ops.collectors.feeds. Never allowed to break the feed build:
    any Redis error here is swallowed and logged. Also clears any
    `last_error`/`last_error_at` left behind by a previous failed build,
    since this build just succeeded.
    """
    try:
        mapping: dict[str, int] = {
            "last_built_at": get_current_timestamp(),
            "header_timestamp": header_timestamp,
            "entities": entities,
        }
        for field_name, value in extra_fields.items():
            if value is not None:
                mapping[field_name] = value
        r.hset(key, mapping=mapping)
        r.hdel(key, "last_error", "last_error_at")
    except Exception:  # noqa: BLE001 - ops instrumentation must never break the feed
        import logging

        logging.getLogger(__name__).exception(
            "Failed to record ops feed-build metadata for %s", key
        )


def _record_ops_feed_validation(
    r: redis.Redis, key: str, summary: dict[str, dict[str, object]]
) -> None:
    """Write GTFS-RT validation results for a just-built feed onto its `ops:feed:*` hash.

    Read by ops.collectors.feeds as the `validation` field. Never allowed to
    break the feed build: any Redis error here is swallowed and logged.
    Also clears any `validation_error` left behind by a previous failed
    validation run, since this run just succeeded.
    """
    try:
        r.hset(
            key,
            mapping={
                "validation_at": get_current_timestamp(),
                "validation": json.dumps(summary),
            },
        )
        r.hdel(key, "validation_error")
    except Exception:  # noqa: BLE001 - ops instrumentation must never break the feed
        import logging

        logging.getLogger(__name__).exception(
            "Failed to record ops feed-validation metadata for %s", key
        )


def _record_ops_feed_validation_error(r: redis.Redis, key: str, exc: Exception) -> None:
    """Write validation-run failure metadata for a feed build's validation step.

    Read by ops.collectors.feeds (`validation_error`). Validation errors are
    recorded but never re-raised: a broken validator must not fail the feed
    build it's checking. Any Redis error here is swallowed and logged too.
    """
    try:
        message = f"{type(exc).__name__}: {exc}"[:200]
        r.hset(
            key,
            mapping={
                "validation_error": message,
                "validation_at": get_current_timestamp(),
            },
        )
    except Exception:  # noqa: BLE001 - ops instrumentation must never break the feed
        import logging

        logging.getLogger(__name__).exception(
            "Failed to record ops feed-validation error metadata for %s", key
        )


def _record_ops_feed_build_error(r: redis.Redis, key: str, exc: Exception) -> None:
    """Write ops-monitoring failure metadata for a feed build that raised.

    Read by ops.collectors.feeds (`last_error`/`last_error_age_s`) and
    surfaced in the FEED_STALE warning message. Never allowed to break the
    re-raise that follows it: any Redis error here is swallowed and logged.
    """
    try:
        message = f"{type(exc).__name__}: {exc}"[:200]
        r.hset(
            key,
            mapping={
                "last_error": message,
                "last_error_at": get_current_timestamp(),
            },
        )
    except Exception:  # noqa: BLE001 - ops instrumentation must never break the feed
        import logging

        logging.getLogger(__name__).exception(
            "Failed to record ops feed-build error metadata for %s", key
        )


@shared_task(queue="schedule_engine")
def build_vehicle_positions() -> str:
    """Build the VehiclePositions GTFS-RT feed and write it as JSON and protobuf."""
    r = get_redis()

    try:
        max_age_s = settings.VEHICLE_POSITION_MAX_AGE_SECONDS
        feed_message, stale_excluded = assemble_vehicle_positions_feed(
            cast("RedisLike", r), max_age_seconds=max_age_s
        )

        output_dir = settings.BASE_DIR / "feed" / "files"
        output_dir.mkdir(parents=True, exist_ok=True)

        feed_message_json = json.dumps(feed_message)
        with open(output_dir / "vehicle_positions.json", "w") as f:
            f.write(feed_message_json)

        feed_dict = json.loads(feed_message_json)
        feed_message_pb = json_format.ParseDict(feed_dict, gtfs_rt.FeedMessage())
        with open(output_dir / "vehicle_positions.pb", "wb") as f:
            f.write(feed_message_pb.SerializeToString())

        _record_ops_feed_build(
            r,
            "ops:feed:vehicle_positions",
            header_timestamp=feed_message["header"]["timestamp"],
            entities=len(feed_message["entity"]),
            stale_excluded=stale_excluded,
            max_age_s=max_age_s,
        )

        try:
            validation_summary = validate_vehicle_positions_feed(
                feed_message, max_age_s=max_age_s
            )
        except Exception as validation_exc:  # noqa: BLE001 - validation must never break the build
            _record_ops_feed_validation_error(
                r, "ops:feed:vehicle_positions", validation_exc
            )
        else:
            _record_ops_feed_validation(
                r, "ops:feed:vehicle_positions", validation_summary
            )

        return f"VehiclePositions built: {len(feed_message['entity'])} entities"
    except Exception as exc:  # noqa: BLE001 - re-raised below, error just recorded first
        _record_ops_feed_build_error(r, "ops:feed:vehicle_positions", exc)
        raise


@shared_task(queue="schedule_engine")
def build_trip_updates() -> str:
    """Build the TripUpdates GTFS-RT feed, write it as JSON/protobuf, and broadcast status."""
    r = get_redis()

    try:
        feed_message = build_trip_updates_feed(cast("RedisLike", r))

        runs_in_progress = _smembers(r, "runs:in_progress")

        output_dir = settings.BASE_DIR / "feed" / "files"
        output_dir.mkdir(parents=True, exist_ok=True)

        feed_message_json = json.dumps(feed_message)
        with open(output_dir / "trip_updates.json", "w") as f:
            f.write(feed_message_json)

        feed_dict = json.loads(feed_message_json)
        feed_message_pb = json_format.ParseDict(feed_dict, gtfs_rt.FeedMessage())
        with open(output_dir / "trip_updates.pb", "wb") as f:
            f.write(feed_message_pb.SerializeToString())

        _record_ops_feed_build(
            r,
            "ops:feed:trip_updates",
            header_timestamp=feed_message["header"]["timestamp"],
            entities=len(feed_message["entity"]),
        )

        try:
            validation_summary = validate_trip_updates_feed(feed_message)
        except Exception as validation_exc:  # noqa: BLE001 - validation must never break the build
            _record_ops_feed_validation_error(
                r, "ops:feed:trip_updates", validation_exc
            )
        else:
            _record_ops_feed_validation(r, "ops:feed:trip_updates", validation_summary)
    except Exception as exc:  # noqa: BLE001 - re-raised below, error just recorded first
        _record_ops_feed_build_error(r, "ops:feed:trip_updates", exc)
        raise

    try:
        channel_layer = get_channel_layer()
        if channel_layer:
            async_to_sync(channel_layer.group_send)(
                "status",
                {
                    "type": "status_message",
                    "message": {
                        "last_update": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        "runs": len(runs_in_progress),
                    },
                },
            )
    except Exception:
        pass

    return f"TripUpdates built: {len(feed_message['entity'])} entities"


@shared_task(queue="schedule_engine")
def build_alerts() -> str:
    """Return a placeholder string; the ServiceAlert feed builder is not yet implemented.

    Deliberately NOT registered in the Celery beat schedule (see periodic_engine /
    Django admin) — this task is a stub, not a working feed producer.
    """
    return "Feed ServiceAlert built"


@shared_task(queue="schedule_engine")
def build_schedule() -> str | None:
    """Export the current GTFS Schedule to a zip and publish it under feed/files/."""
    import logging

    logger = logging.getLogger(__name__)

    from feed.models import Feed
    from feed.schedule.exporter import publish_gtfs_zip

    feed = Feed.objects.filter(is_current=True).first()
    if feed is None:
        logger.warning("build_schedule: no current Feed found, skipping")
        return None

    dest = publish_gtfs_zip(feed)
    return f"GTFS Schedule zip published: {dest} ({dest.stat().st_size} bytes)"


@shared_task(queue="schedule_engine")
def fetch_schedule() -> str:
    """HEAD-check active providers' GTFS Schedule ETags and import any that changed."""
    import logging

    logger = logging.getLogger(__name__)

    from feed.models import TransitSystem, FeedPublisher
    from feed.schedule.importer import import_schedule_if_changed

    transit_systems = list(TransitSystem.objects.filter(is_active=True))
    if not transit_systems:
        logger.warning("fetch_schedule: no active TransitSystem rows found")
        return "fetch_schedule: no active transit systems"

    updated: list[str] = []
    unchanged: list[str] = []
    errored: list[str] = []
    for transit_system in transit_systems:
        providers = list(
            FeedPublisher.objects.filter(is_active=True, transit_system=transit_system)
        )
        if not providers:
            logger.warning(
                "fetch_schedule: no active FeedPublisher rows found for TransitSystem %s",
                transit_system.code,
            )
            return f"fetch_schedule: no active feed providers for TransitSystem {transit_system.code}"
        for provider in providers:
            try:
                if import_schedule_if_changed(provider):
                    updated.append(provider.code)
                else:
                    unchanged.append(provider.code)
            except Exception:
                logger.exception(
                    "fetch_schedule: error importing provider %s", provider.code
                )
                errored.append(provider.code)

    return f"fetch_schedule: updated={updated} unchanged={unchanged} errored={errored}"
