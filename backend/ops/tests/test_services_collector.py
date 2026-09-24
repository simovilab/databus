"""ops.collectors.services tests — DB/Redis/Celery/broker calls are mocked.

No real Postgres, Redis, or RabbitMQ connection is made.
"""

from unittest.mock import MagicMock, patch

from ops.collectors.services import (
    collect_broker,
    collect_celery,
    collect_database,
    collect_mqtt,
    collect_redis,
    collect_services,
)
from ops.tests.fakes import FakeRedis


class TestCollectDatabase:
    def test_ok_when_query_succeeds(self):
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.__exit__.return_value = False
        with patch("ops.collectors.services.connection") as mock_conn:
            mock_conn.cursor.return_value = cursor
            result = collect_database()
        assert result["ok"] is True
        assert isinstance(result["latency_ms"], float)

    def test_not_ok_when_query_fails(self):
        with patch("ops.collectors.services.connection") as mock_conn:
            mock_conn.cursor.side_effect = Exception("db down")
            result = collect_database()
        assert result["ok"] is False
        assert "error" in result


class TestCollectRedis:
    def test_ok_with_stats(self):
        r = FakeRedis()
        r.set("x", "1")
        with patch("ops.collectors.services.get_redis", return_value=r):
            result = collect_redis()
        assert result["ok"] is True
        assert result["used_memory_mb"] == 10.0
        assert result["keys"] >= 1

    def test_not_ok_when_unreachable(self):
        with patch(
            "ops.collectors.services.get_redis",
            side_effect=ConnectionError("no redis"),
        ):
            result = collect_redis()
        assert result["ok"] is False
        assert "error" in result


class TestCollectBroker:
    def test_ok_with_queue_stats(self):
        mock_channel = MagicMock()
        mock_channel.queue_declare.return_value = (None, 5, 2)
        mock_conn = MagicMock()
        mock_conn.__enter__.return_value = mock_conn
        mock_conn.__exit__.return_value = False
        mock_conn.channel.return_value = mock_channel

        with patch("kombu.Connection", return_value=mock_conn):
            result = collect_broker()

        assert result["ok"] is True
        assert len(result["queues"]) == 2
        assert result["queues"][0]["depth"] == 5
        assert result["queues"][0]["consumers"] == 2

    def test_not_ok_when_broker_unreachable(self):
        with patch("kombu.Connection", side_effect=ConnectionError("no broker")):
            result = collect_broker()
        assert result["ok"] is False
        assert "error" in result


class TestCollectCelery:
    def test_ok_with_no_workers(self):
        mock_inspect = MagicMock()
        mock_inspect.active_queues.return_value = {}
        mock_inspect.active.return_value = {}
        with patch("ops.collectors.services.celery_app") as mock_app:
            mock_app.control.inspect.return_value = mock_inspect
            result = collect_celery()
        assert result["ok"] is True
        assert result["workers"] == []

    def test_ok_with_active_worker(self):
        mock_inspect = MagicMock()
        mock_inspect.active_queues.return_value = {
            "worker1": [{"name": "realtime_engine"}]
        }
        mock_inspect.active.return_value = {"worker1": [{"id": "task-1"}]}
        with patch("ops.collectors.services.celery_app") as mock_app:
            mock_app.control.inspect.return_value = mock_inspect
            result = collect_celery()
        assert result["ok"] is True
        assert result["workers"] == [
            {"name": "worker1", "active": 1, "queues": ["realtime_engine"]}
        ]

    def test_not_ok_when_inspect_raises(self):
        with patch("ops.collectors.services.celery_app") as mock_app:
            mock_app.control.inspect.side_effect = Exception("broker unreachable")
            result = collect_celery()
        assert result["ok"] is False
        assert "error" in result


class TestCollectMqtt:
    def test_ok_with_no_message_yet(self):
        r = FakeRedis()
        with patch("ops.collectors.services.get_redis", return_value=r):
            result = collect_mqtt()
        assert result["ok"] is True
        assert result["last_message_age_s"] is None
        assert result["recent"] == []
        assert result["verdict_counts"] == {}

    def test_ok_with_recent_message(self):
        r = FakeRedis()
        r.set("ops:mqtt:last_message_at", 999_990)
        with patch("ops.collectors.services.get_redis", return_value=r):
            result = collect_mqtt(now_epoch=1_000_000)
        assert result["ok"] is True
        assert result["last_message_age_s"] == 10.0

    def test_not_ok_when_redis_unreachable(self):
        with patch(
            "ops.collectors.services.get_redis",
            side_effect=ConnectionError("no redis"),
        ):
            result = collect_mqtt()
        assert result["ok"] is False

    def test_recent_and_verdict_counts_decoded_newest_first(self):
        import json

        r = FakeRedis()
        r.lpush(
            "ops:mqtt:recent",
            json.dumps(
                {
                    "at": 999_990,
                    "topic": "transit/vehicle/v1/position",
                    "vehicle_id": "v1",
                    "kind": "position",
                    "verdict": "accepted",
                    "reason": "",
                    "run_id": "run-1",
                    "payload_summary": {"latitude": 1.0},
                }
            ),
        )
        r.lpush(
            "ops:mqtt:recent",
            json.dumps(
                {
                    "at": 999_995,
                    "topic": "transit/vehicle/v2/position",
                    "vehicle_id": "v2",
                    "kind": "position",
                    "verdict": "dropped_no_current_run",
                    "reason": "no active run for vehicle",
                    "run_id": None,
                    "payload_summary": None,
                }
            ),
        )
        with patch("ops.collectors.services.get_redis", return_value=r):
            result = collect_mqtt(now_epoch=1_000_000)

        assert [item["vehicle_id"] for item in result["recent"]] == ["v2", "v1"]
        assert result["recent"][0]["age_s"] == 5.0
        assert result["recent"][1]["age_s"] == 10.0
        assert result["verdict_counts"] == {
            "dropped_no_current_run": 1,
            "accepted": 1,
        }

    def test_malformed_entry_is_skipped(self):
        r = FakeRedis()
        r.lpush("ops:mqtt:recent", "not json")
        with patch("ops.collectors.services.get_redis", return_value=r):
            result = collect_mqtt(now_epoch=1_000_000)
        assert result["ok"] is True
        assert result["recent"] == []


class TestCollectServicesIsolation:
    def test_redis_failure_does_not_affect_database_section(self):
        cursor = MagicMock()
        cursor.__enter__.return_value = cursor
        cursor.__exit__.return_value = False
        with (
            patch("ops.collectors.services.connection") as mock_conn,
            patch(
                "ops.collectors.services.get_redis",
                side_effect=ConnectionError("redis down"),
            ),
            patch("kombu.Connection", side_effect=ConnectionError("no broker")),
            patch("ops.collectors.services.celery_app") as mock_app,
        ):
            mock_conn.cursor.return_value = cursor
            mock_app.control.inspect.side_effect = Exception("no broker")

            result = collect_services()

        # services.ok reflects the assembly step, not its sub-checks (see
        # collect_services docstring) — matches the frontend contract.
        assert result["ok"] is True
        assert result["database"]["ok"] is True
        assert result["redis"]["ok"] is False
        assert result["broker"]["ok"] is False
        assert result["celery"]["ok"] is False
        assert result["mqtt"]["ok"] is False
