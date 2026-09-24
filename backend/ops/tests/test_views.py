"""Integration tests for GET /api/ops/snapshot.

No Postgres or Redis is actually reachable in this environment: every
collector's real ORM/Redis call fails and is caught by its own
try/except, so the endpoint still returns 200 with every section
ok: false. That's enough to exercise routing + auth + the full
assembly/caching pipeline without a database.
"""

from django.core.cache import cache
from django.test import Client

from ops import snapshot as snapshot_module

CONTRACT_TOP_LEVEL_KEYS = {
    "generated_at",
    "poll_interval_s",
    "warnings",
    "services",
    "feeds",
    "runs",
    "vehicles",
    "recent_transitions",
    "tasks",
    "redis_inventory",
    "gtfs",
}


def _client():
    return Client()


class TestSnapshotAuth:
    def setup_method(self):
        cache.delete(snapshot_module.CACHE_KEY)

    def test_debug_true_allows_anonymous(self, settings):
        settings.DEBUG = True
        response = _client().get("/api/ops/snapshot")
        assert response.status_code == 200

    def test_debug_false_denies_anonymous_with_403_json(self, settings):
        settings.DEBUG = False
        response = _client().get("/api/ops/snapshot")
        assert response.status_code == 403
        assert response["Content-Type"].startswith("application/json")
        assert "detail" in response.json()


class TestSnapshotShape:
    def setup_method(self):
        cache.delete(snapshot_module.CACHE_KEY)

    def test_response_matches_contract_key_set(self, settings):
        settings.DEBUG = True
        response = _client().get("/api/ops/snapshot")
        assert response.status_code == 200
        body = response.json()
        assert set(body.keys()) == CONTRACT_TOP_LEVEL_KEYS
        # Every section carries at least `ok`.
        for section_name in (
            "services",
            "feeds",
            "runs",
            "vehicles",
            "recent_transitions",
            "tasks",
            "redis_inventory",
        ):
            assert "ok" in body[section_name]
        for gtfs_sub_name in ("schedule", "coverage"):
            assert "ok" in body["gtfs"][gtfs_sub_name]
