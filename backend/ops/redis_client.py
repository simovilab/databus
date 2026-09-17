"""Shared Redis client for the ops app.

Reuses schedule_engine.tasks.get_redis, the same lazily-initialized,
decode_responses=True client schedule-engine uses to build the GTFS-RT
feeds from Redis state. Collectors read the exact same keys schedule-engine
reads, so they must use the exact same client construction.
"""

from schedule_engine.tasks import get_redis

__all__ = ["get_redis"]
