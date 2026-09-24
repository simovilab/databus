"""Tests for the `ops:mqtt:recent` verdict recording added to mqtt.py.

Covers every real fate a message can have (`_record_mqtt_event` call sites in
`_on_message`/`_handle_telemetry`), plus the "never break ingestion" and
"capped list" contracts. No real Redis — `r.pipeline()` is a MagicMock whose
`lpush` calls are inspected directly.
"""

import json
from unittest.mock import MagicMock, patch

import realtime_engine.mqtt as mqtt_module
from ops.redis_client import MQTT_RECENT_CAP, MQTT_RECENT_KEY
from realtime_engine.mqtt import _handle_telemetry, _on_message

VEHICLE_ID = "v-42"
RUN_ID = "run-99"

_VALID_POSITION = {
    "latitude": 51.5074,
    "longitude": -0.1278,
    "speed": 8.5,
    "timestamp": 1700000000,
}


def _fake_redis_with_pipeline(
    run_id: str | None = RUN_ID,
) -> tuple[MagicMock, MagicMock]:
    """A MagicMock redis client whose .pipeline() returns an inspectable mock."""
    r = MagicMock()
    r.get.return_value = run_id
    pipe = MagicMock()
    r.pipeline.return_value = pipe
    return r, pipe


def _recorded_event(pipe: MagicMock) -> dict:
    """Decode the JSON record from the last `pipe.lpush(MQTT_RECENT_KEY, ...)` call."""
    call = next(c for c in pipe.lpush.call_args_list if c.args[0] == MQTT_RECENT_KEY)
    return json.loads(call.args[1])


def _encode(data: dict) -> bytes:
    return json.dumps(data).encode()


def test_accepted_position_is_recorded(monkeypatch):
    fake_r, pipe = _fake_redis_with_pipeline()
    monkeypatch.setattr(mqtt_module, "r", fake_r)
    with patch("realtime_engine.tasks.process_position_update") as mock_task:
        mock_task.delay = MagicMock()
        _handle_telemetry(VEHICLE_ID, "position", _encode(_VALID_POSITION), topic="t")

    event = _recorded_event(pipe)
    assert event["verdict"] == "accepted"
    assert event["kind"] == "position"
    assert event["run_id"] == RUN_ID
    assert event["payload_summary"]["latitude"] == 51.5074
    pipe.execute.assert_called_once()


def test_no_current_run_records_dropped_no_current_run(monkeypatch):
    fake_r, pipe = _fake_redis_with_pipeline(run_id=None)
    monkeypatch.setattr(mqtt_module, "r", fake_r)
    _handle_telemetry(VEHICLE_ID, "position", _encode(_VALID_POSITION))

    event = _recorded_event(pipe)
    assert event["verdict"] == "dropped_no_current_run"
    assert event["run_id"] is None


def test_invalid_position_payload_records_dropped_invalid_payload(monkeypatch):
    fake_r, pipe = _fake_redis_with_pipeline()
    monkeypatch.setattr(mqtt_module, "r", fake_r)
    _handle_telemetry(VEHICLE_ID, "position", _encode({"speed": 1.0}))

    event = _recorded_event(pipe)
    assert event["verdict"] == "dropped_invalid_payload"
    assert "position" in event["reason"]


def test_invalid_occupancy_payload_records_dropped_invalid_payload(monkeypatch):
    fake_r, pipe = _fake_redis_with_pipeline()
    monkeypatch.setattr(mqtt_module, "r", fake_r)
    # occupancy_status is required post-classification; force validate_for_write
    # to fail by giving it a non-numeric percentage AND patching classify_status
    # is unnecessary — an unrelated junk key alone won't fail validation, so
    # patch validate_for_write directly to simulate a genuinely malformed payload.
    with patch(
        "realtime_engine.mqtt.occupancy.validate_for_write", side_effect=ValueError
    ):
        _handle_telemetry(VEHICLE_ID, "occupancy", _encode({"occupancy_count": 1}))

    event = _recorded_event(pipe)
    assert event["verdict"] == "dropped_invalid_payload"
    assert "occupancy" in event["reason"]


def test_non_json_payload_records_dropped_invalid_payload(monkeypatch):
    fake_r, pipe = _fake_redis_with_pipeline()
    monkeypatch.setattr(mqtt_module, "r", fake_r)
    _handle_telemetry(VEHICLE_ID, "position", b"not json")

    event = _recorded_event(pipe)
    assert event["verdict"] == "dropped_invalid_payload"
    assert "non-JSON" in event["reason"]


def test_unknown_leaf_records_dropped_unknown_leaf(monkeypatch):
    fake_r, pipe = _fake_redis_with_pipeline()
    monkeypatch.setattr(mqtt_module, "r", fake_r)
    _handle_telemetry(VEHICLE_ID, "progression", _encode({"foo": "bar"}))

    event = _recorded_event(pipe)
    assert event["verdict"] == "dropped_unknown_leaf"
    assert event["kind"] == "unknown"


def test_bad_topic_records_dropped_bad_topic(monkeypatch):
    fake_r, pipe = _fake_redis_with_pipeline()
    monkeypatch.setattr(mqtt_module, "r", fake_r)
    msg = MagicMock()
    msg.topic = "not/a/valid/topic/shape/at/all"
    _on_message(MagicMock(), None, msg)

    event = _recorded_event(pipe)
    assert event["verdict"] == "dropped_bad_topic"
    assert event["kind"] == "unknown"


def test_unhandled_exception_records_error_verdict(monkeypatch):
    fake_r, pipe = _fake_redis_with_pipeline()
    monkeypatch.setattr(mqtt_module, "r", fake_r)
    msg = MagicMock()
    msg.topic = "transit/vehicle/v-42/position"
    msg.payload = _encode(_VALID_POSITION)

    with patch(
        "realtime_engine.mqtt._handle_telemetry", side_effect=RuntimeError("boom")
    ):
        _on_message(MagicMock(), None, msg)

    event = _recorded_event(pipe)
    assert event["verdict"] == "error"


def test_recent_list_is_ltrimmed_to_cap(monkeypatch):
    fake_r, pipe = _fake_redis_with_pipeline()
    monkeypatch.setattr(mqtt_module, "r", fake_r)
    _handle_telemetry(VEHICLE_ID, "position", _encode({}))

    pipe.ltrim.assert_called_once_with(MQTT_RECENT_KEY, 0, MQTT_RECENT_CAP - 1)


def test_redis_pipeline_failure_does_not_propagate(monkeypatch):
    """Recording failure must never break telemetry handling itself."""
    fake_r = MagicMock()
    fake_r.get.return_value = None
    fake_r.pipeline.side_effect = ConnectionError("redis down")
    monkeypatch.setattr(mqtt_module, "r", fake_r)

    # Must not raise.
    _handle_telemetry(VEHICLE_ID, "position", _encode(_VALID_POSITION))
