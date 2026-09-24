"""Pure tests for ops.warnings.build_warnings — no DB, no Redis."""

from ops.warnings import build_warnings


def _base_snapshot(**overrides):
    snapshot = {
        "services": {
            "ok": True,
            "celery": {
                "ok": True,
                "workers": [{"name": "w1", "active": 0, "queues": []}],
            },
            "mqtt": {"ok": True, "last_message_age_s": 1.0},
        },
        "feeds": {
            "ok": True,
            "vehicle_positions": {"last_built_age_s": 2.0},
            "trip_updates": {"last_built_age_s": 2.0},
        },
        "runs": {"ok": True, "items": []},
        "vehicles": {"ok": True},
        "recent_transitions": {"ok": True},
    }
    snapshot.update(overrides)
    return snapshot


class TestSectionDownWarnings:
    def test_failing_section_produces_section_down_warning(self):
        snapshot = _base_snapshot(runs={"ok": False, "error": "db down"})
        warnings = build_warnings(snapshot)
        codes = [w["code"] for w in warnings]
        assert "SECTION_DOWN" in codes
        section_down = next(w for w in warnings if w["code"] == "SECTION_DOWN")
        assert section_down["ref"] == "runs"
        assert section_down["level"] == "error"

    def test_all_sections_ok_produces_no_section_down_warnings(self):
        warnings = build_warnings(_base_snapshot())
        assert all(w["code"] != "SECTION_DOWN" for w in warnings)


class TestNoCeleryWorkersWarning:
    def test_no_workers_triggers_warning(self):
        snapshot = _base_snapshot()
        snapshot["services"]["celery"]["workers"] = []
        warnings = build_warnings(snapshot)
        assert any(w["code"] == "NO_CELERY_WORKERS" for w in warnings)

    def test_workers_present_no_warning(self):
        warnings = build_warnings(_base_snapshot())
        assert all(w["code"] != "NO_CELERY_WORKERS" for w in warnings)


class TestMqttSilentWarning:
    def test_never_received_triggers_warning(self):
        snapshot = _base_snapshot()
        snapshot["services"]["mqtt"]["last_message_age_s"] = None
        warnings = build_warnings(snapshot)
        assert any(w["code"] == "MQTT_SILENT" for w in warnings)


class TestMqttAllDroppedWarning:
    def _recent(self, verdict: str, reason: str, count: int) -> list[dict]:
        return [{"verdict": verdict, "reason": reason} for _ in range(count)]

    def test_ten_non_accepted_triggers_warning_with_dominant_reason(self):
        snapshot = _base_snapshot()
        snapshot["services"]["mqtt"]["recent"] = self._recent(
            "dropped_no_current_run", "no active run for vehicle", 10
        )
        warnings = build_warnings(snapshot)
        dropped = [w for w in warnings if w["code"] == "MQTT_ALL_DROPPED"]
        assert len(dropped) == 1
        assert "no active run for vehicle" in dropped[0]["msg"]
        assert dropped[0]["level"] == "warn"

    def test_one_accepted_among_last_ten_suppresses_warning(self):
        snapshot = _base_snapshot()
        recent = self._recent("dropped_no_current_run", "no active run for vehicle", 9)
        recent.append({"verdict": "accepted", "reason": ""})
        snapshot["services"]["mqtt"]["recent"] = recent
        warnings = build_warnings(snapshot)
        assert all(w["code"] != "MQTT_ALL_DROPPED" for w in warnings)

    def test_fewer_than_ten_entries_suppresses_warning(self):
        snapshot = _base_snapshot()
        snapshot["services"]["mqtt"]["recent"] = self._recent(
            "dropped_no_current_run", "no active run for vehicle", 9
        )
        warnings = build_warnings(snapshot)
        assert all(w["code"] != "MQTT_ALL_DROPPED" for w in warnings)


class TestQueueNoConsumerWarning:
    def test_queue_with_no_consumers_triggers_warning(self):
        snapshot = _base_snapshot()
        snapshot["services"]["broker"] = {
            "ok": True,
            "queues": [
                {"name": "realtime_engine", "depth": 3, "consumers": 0},
                {"name": "schedule_engine", "depth": 0, "consumers": 1},
            ],
        }
        warnings = build_warnings(snapshot)
        queue_warnings = [w for w in warnings if w["code"] == "QUEUE_NO_CONSUMER"]
        assert len(queue_warnings) == 1
        assert queue_warnings[0]["ref"] == "services.broker"
        assert queue_warnings[0]["level"] == "error"
        assert "realtime_engine" in queue_warnings[0]["msg"]

    def test_all_queues_have_consumers_no_warning(self):
        snapshot = _base_snapshot()
        snapshot["services"]["broker"] = {
            "ok": True,
            "queues": [
                {"name": "realtime_engine", "depth": 0, "consumers": 1},
                {"name": "schedule_engine", "depth": 0, "consumers": 2},
            ],
        }
        warnings = build_warnings(snapshot)
        assert all(w["code"] != "QUEUE_NO_CONSUMER" for w in warnings)

    def test_no_broker_section_no_crash(self):
        snapshot = _base_snapshot()
        warnings = build_warnings(snapshot)
        assert all(w["code"] != "QUEUE_NO_CONSUMER" for w in warnings)


class TestFeedStaleWarning:
    def test_stale_feed_triggers_warning(self):
        snapshot = _base_snapshot()
        snapshot["feeds"]["vehicle_positions"]["last_built_age_s"] = 100.0
        warnings = build_warnings(snapshot)
        assert any(
            w["code"] == "FEED_STALE" and w["ref"] == "feeds.vehicle_positions"
            for w in warnings
        )

    def test_fresh_feed_no_warning(self):
        warnings = build_warnings(_base_snapshot())
        assert all(w["code"] != "FEED_STALE" for w in warnings)

    def test_stale_feed_with_error_includes_error_text_in_message(self):
        snapshot = _base_snapshot()
        snapshot["feeds"]["vehicle_positions"]["last_built_age_s"] = 100.0
        snapshot["feeds"]["vehicle_positions"]["last_error"] = "ValueError: bad data"
        warnings = build_warnings(snapshot)
        stale = next(w for w in warnings if w["code"] == "FEED_STALE")
        assert "ValueError: bad data" in stale["msg"]

    def test_stale_feed_without_error_omits_error_text(self):
        snapshot = _base_snapshot()
        snapshot["feeds"]["vehicle_positions"]["last_built_age_s"] = 100.0
        warnings = build_warnings(snapshot)
        stale = next(w for w in warnings if w["code"] == "FEED_STALE")
        assert "Last error" not in stale["msg"]


class TestFeedNeverBuiltWarning:
    def test_null_age_triggers_never_built_warning_not_stale(self):
        snapshot = _base_snapshot()
        snapshot["feeds"]["vehicle_positions"]["last_built_age_s"] = None
        warnings = build_warnings(snapshot)
        assert any(
            w["code"] == "FEED_NEVER_BUILT" and w["ref"] == "feeds.vehicle_positions"
            for w in warnings
        )
        assert all(w["code"] != "FEED_STALE" for w in warnings)
        never_built = next(w for w in warnings if w["code"] == "FEED_NEVER_BUILT")
        assert never_built["level"] == "warn"

    def test_built_feed_no_never_built_warning(self):
        warnings = build_warnings(_base_snapshot())
        assert all(w["code"] != "FEED_NEVER_BUILT" for w in warnings)


class TestGtfsRtValidationWarnings:
    def test_error_codes_produce_gtfs_rt_errors_warning(self):
        snapshot = _base_snapshot()
        snapshot["feeds"]["vehicle_positions"]["validation"] = {
            "TRIP_ID_UNKNOWN": {
                "count": 3,
                "severity": "error",
                "rule": "E003",
                "examples": ["v1"],
            }
        }
        warnings = build_warnings(snapshot)
        found = next(w for w in warnings if w["code"] == "GTFS_RT_ERRORS")
        assert found["level"] == "error"
        assert found["ref"] == "feeds.vehicle_positions"
        assert "TRIP_ID_UNKNOWN x3" in found["msg"]

    def test_warn_codes_produce_gtfs_rt_warnings_warning(self):
        snapshot = _base_snapshot()
        snapshot["feeds"]["trip_updates"]["validation"] = {
            "TRIP_START_MISSING": {
                "count": 5,
                "severity": "warn",
                "rule": "E006",
                "examples": ["v1"],
            }
        }
        warnings = build_warnings(snapshot)
        found = next(w for w in warnings if w["code"] == "GTFS_RT_WARNINGS")
        assert found["level"] == "warn"
        assert found["ref"] == "feeds.trip_updates"
        assert "TRIP_START_MISSING x5" in found["msg"]

    def test_no_validation_no_warning(self):
        warnings = build_warnings(_base_snapshot())
        assert all(
            w["code"] not in ("GTFS_RT_ERRORS", "GTFS_RT_WARNINGS") for w in warnings
        )

    def test_null_validation_no_warning(self):
        snapshot = _base_snapshot()
        snapshot["feeds"]["vehicle_positions"]["validation"] = None
        warnings = build_warnings(snapshot)
        assert all(
            w["code"] not in ("GTFS_RT_ERRORS", "GTFS_RT_WARNINGS") for w in warnings
        )


class TestRunFlagWarnings:
    def test_stuck_run_produces_warning(self):
        snapshot = _base_snapshot()
        snapshot["runs"]["items"] = [{"id": "run-1", "flags": ["STUCK"]}]
        warnings = build_warnings(snapshot)
        assert any(w["code"] == "RUN_STUCK" and w["ref"] == "run-1" for w in warnings)

    def test_multiple_flags_each_produce_a_warning(self):
        snapshot = _base_snapshot()
        snapshot["runs"]["items"] = [
            {"id": "run-1", "flags": ["STUCK", "SILENT_VEHICLE"]}
        ]
        warnings = build_warnings(snapshot)
        codes = {w["code"] for w in warnings if w["ref"] == "run-1"}
        assert codes == {"RUN_STUCK", "SILENT_VEHICLE"}


class TestTaskOverdueWarnings:
    def _snapshot_with_tasks(
        self, items, position_poll=None, tracking_since_age_s=None
    ):
        snapshot = _base_snapshot()
        snapshot["services"]["celery"]["workers"] = [
            {
                "name": "w1",
                "active": 0,
                "queues": ["realtime_engine", "schedule_engine"],
            }
        ]
        snapshot["tasks"] = {
            "ok": True,
            "items": items,
            "position_poll": position_poll,
            "tracking_since_age_s": tracking_since_age_s,
        }
        return snapshot

    def test_fresh_task_produces_no_warning(self):
        snapshot = self._snapshot_with_tasks(
            [
                {
                    "name": "realtime_engine.tasks.scan_stale_runs",
                    "interval_s": 30.0,
                    "last_started_age_s": 5.0,
                }
            ]
        )
        warnings = build_warnings(snapshot)
        assert all(
            w["code"] not in ("TASK_OVERDUE", "SCHEDULER_DOWN") for w in warnings
        )

    def test_one_overdue_task_produces_task_overdue(self):
        snapshot = self._snapshot_with_tasks(
            [
                {
                    "name": "realtime_engine.tasks.scan_stale_runs",
                    "interval_s": 30.0,
                    "last_started_age_s": 500.0,
                },
                {
                    "name": "realtime_engine.tasks.fetch_positions",
                    "interval_s": 10.0,
                    "last_started_age_s": 5.0,
                },
            ]
        )
        warnings = build_warnings(snapshot)
        overdue = [w for w in warnings if w["code"] == "TASK_OVERDUE"]
        assert len(overdue) == 1
        assert overdue[0]["ref"] == "realtime_engine.tasks.scan_stale_runs"
        assert overdue[0]["level"] == "error"
        assert all(w["code"] != "SCHEDULER_DOWN" for w in warnings)

    def test_never_run_task_not_overdue_before_tracking_threshold(self):
        # A task that has never run right after a worker/deploy restart
        # (tracking just started) is not yet overdue — it simply hasn't
        # had its first tick. Regression test for the false TASK_OVERDUE
        # bug on infrequent tasks (e.g. the once-daily build-schedule).
        snapshot = self._snapshot_with_tasks(
            [
                {
                    "name": "realtime_engine.tasks.scan_stale_runs",
                    "interval_s": 30.0,
                    "last_started_age_s": None,
                }
            ],
            tracking_since_age_s=10.0,
        )
        warnings = build_warnings(snapshot)
        assert all(
            w["code"] not in ("TASK_OVERDUE", "SCHEDULER_DOWN") for w in warnings
        )

    def test_never_run_task_without_tracking_marker_not_overdue(self):
        # tracking_since_age_s missing entirely (e.g. older Redis state) —
        # fail safe rather than false-alarm.
        snapshot = self._snapshot_with_tasks(
            [
                {
                    "name": "realtime_engine.tasks.scan_stale_runs",
                    "interval_s": 30.0,
                    "last_started_age_s": None,
                }
            ]
        )
        warnings = build_warnings(snapshot)
        assert all(
            w["code"] not in ("TASK_OVERDUE", "SCHEDULER_DOWN") for w in warnings
        )

    def test_never_run_task_overdue_once_tracking_exceeds_threshold(self):
        snapshot = self._snapshot_with_tasks(
            [
                {
                    "name": "realtime_engine.tasks.scan_stale_runs",
                    "interval_s": 30.0,
                    "last_started_age_s": None,
                }
            ],
            tracking_since_age_s=1000.0,
        )
        warnings = build_warnings(snapshot)
        assert any(w["code"] == "SCHEDULER_DOWN" for w in warnings)

    def test_infrequent_overdue_task_alone_does_not_trigger_scheduler_down(self):
        # Bug 2: with bug 1 fixed, an overdue infrequent task (interval
        # above FREQUENT_TASK_MAX_INTERVAL_S) must still surface as its own
        # TASK_OVERDUE and must NOT be conflated into SCHEDULER_DOWN while
        # frequent tasks are healthy.
        snapshot = self._snapshot_with_tasks(
            [
                {
                    "name": "schedule_engine.tasks.build_schedule",
                    "interval_s": 86400.0,
                    "last_started_age_s": 999_999.0,
                },
                {
                    "name": "realtime_engine.tasks.fetch_positions",
                    "interval_s": 10.0,
                    "last_started_age_s": 5.0,
                },
            ]
        )
        warnings = build_warnings(snapshot)
        overdue = [w for w in warnings if w["code"] == "TASK_OVERDUE"]
        assert len(overdue) == 1
        assert overdue[0]["ref"] == "schedule_engine.tasks.build_schedule"
        assert all(w["code"] != "SCHEDULER_DOWN" for w in warnings)

    def test_scheduler_down_when_all_frequent_tasks_overdue_suppresses_their_warning(
        self,
    ):
        snapshot = self._snapshot_with_tasks(
            [
                {
                    "name": "realtime_engine.tasks.fetch_positions",
                    "interval_s": 10.0,
                    "last_started_age_s": 500.0,
                },
                {
                    "name": "realtime_engine.tasks.scan_stale_runs",
                    "interval_s": 30.0,
                    "last_started_age_s": 500.0,
                },
                {
                    "name": "schedule_engine.tasks.build_schedule",
                    "interval_s": 86400.0,
                    "last_started_age_s": None,
                },
            ],
            tracking_since_age_s=10.0,
        )
        warnings = build_warnings(snapshot)
        assert sum(1 for w in warnings if w["code"] == "SCHEDULER_DOWN") == 1
        assert all(w["code"] != "TASK_OVERDUE" for w in warnings)

    def test_all_tasks_overdue_produces_one_scheduler_down_not_per_task(self):
        snapshot = self._snapshot_with_tasks(
            [
                {
                    "name": "realtime_engine.tasks.scan_stale_runs",
                    "interval_s": 30.0,
                    "last_started_age_s": 500.0,
                },
                {
                    "name": "realtime_engine.tasks.fetch_positions",
                    "interval_s": 10.0,
                    "last_started_age_s": 500.0,
                },
            ]
        )
        warnings = build_warnings(snapshot)
        assert sum(1 for w in warnings if w["code"] == "SCHEDULER_DOWN") == 1
        assert all(w["code"] != "TASK_OVERDUE" for w in warnings)

    def test_overdue_task_suppressed_when_its_worker_is_down(self):
        snapshot = self._snapshot_with_tasks(
            [
                {
                    "name": "schedule_engine.tasks.build_vehicle_positions",
                    "interval_s": 15.0,
                    "last_started_age_s": 500.0,
                }
            ]
        )
        snapshot["services"]["celery"]["workers"] = [
            {"name": "w1", "active": 0, "queues": ["realtime_engine"]}
        ]
        warnings = build_warnings(snapshot)
        assert all(
            w["code"] not in ("TASK_OVERDUE", "SCHEDULER_DOWN") for w in warnings
        )


class TestPollAllFailedWarning:
    def test_all_sensors_failed_produces_warning(self):
        snapshot = self._make_snapshot(sensors_in_service=2, failure_count=2)
        warnings = build_warnings(snapshot)
        assert any(w["code"] == "POLL_ALL_FAILED" for w in warnings)

    def test_partial_failure_produces_no_warning(self):
        snapshot = self._make_snapshot(sensors_in_service=2, failure_count=1)
        warnings = build_warnings(snapshot)
        assert all(w["code"] != "POLL_ALL_FAILED" for w in warnings)

    def test_no_sensors_in_service_produces_no_warning(self):
        snapshot = self._make_snapshot(sensors_in_service=0, failure_count=0)
        warnings = build_warnings(snapshot)
        assert all(w["code"] != "POLL_ALL_FAILED" for w in warnings)

    @staticmethod
    def _make_snapshot(sensors_in_service, failure_count):
        snapshot = _base_snapshot()
        snapshot["services"]["celery"]["workers"] = [
            {
                "name": "w1",
                "active": 0,
                "queues": ["realtime_engine", "schedule_engine"],
            }
        ]
        snapshot["tasks"] = {
            "ok": True,
            "items": [],
            "position_poll": {
                "sensors_in_service": sensors_in_service,
                "failure_count": failure_count,
            },
        }
        return snapshot


class TestRedisOrphansWarning:
    def test_orphans_present_produces_warning_naming_top_family(self):
        snapshot = _base_snapshot(
            redis_inventory={
                "ok": True,
                "orphan_total": 3,
                "families": [
                    {"name": "run_hash", "count": 5, "orphan_count": 1},
                    {"name": "runs_last_seen", "count": 5, "orphan_count": 2},
                ],
            }
        )
        warnings = build_warnings(snapshot)
        warning = next(w for w in warnings if w["code"] == "REDIS_ORPHANS")
        assert "3" in warning["msg"]
        assert "runs_last_seen" in warning["msg"]

    def test_no_orphans_produces_no_warning(self):
        snapshot = _base_snapshot(
            redis_inventory={"ok": True, "orphan_total": 0, "families": []}
        )
        warnings = build_warnings(snapshot)
        assert all(w["code"] != "REDIS_ORPHANS" for w in warnings)

    def test_failing_section_is_not_double_counted_as_no_orphans(self):
        snapshot = _base_snapshot(redis_inventory={"ok": False, "error": "redis down"})
        warnings = build_warnings(snapshot)
        assert any(
            w["code"] == "SECTION_DOWN" and w["ref"] == "redis_inventory"
            for w in warnings
        )
        assert all(w["code"] != "REDIS_ORPHANS" for w in warnings)


def _gtfs_schedule(**overrides):
    schedule = {
        "ok": True,
        "feed_id": "f1",
        "days_until_expiry": 30,
        "validity_end": "2026-12-31",
        "service_active_today": True,
    }
    schedule.update(overrides)
    return schedule


class TestGtfsScheduleWarnings:
    def test_no_current_feed_produces_error(self):
        snapshot = _base_snapshot(
            gtfs={"schedule": _gtfs_schedule(feed_id=None), "coverage": {"ok": True}}
        )
        warnings = build_warnings(snapshot)
        assert any(w["code"] == "GTFS_NO_CURRENT_FEED" for w in warnings)

    def test_expired_feed_produces_error(self):
        snapshot = _base_snapshot(
            gtfs={
                "schedule": _gtfs_schedule(days_until_expiry=-2),
                "coverage": {"ok": True},
            }
        )
        warnings = build_warnings(snapshot)
        warning = next(w for w in warnings if w["code"] == "GTFS_EXPIRED")
        assert warning["level"] == "error"

    def test_expiring_soon_produces_warning(self):
        snapshot = _base_snapshot(
            gtfs={
                "schedule": _gtfs_schedule(days_until_expiry=5),
                "coverage": {"ok": True},
            }
        )
        warnings = build_warnings(snapshot)
        warning = next(w for w in warnings if w["code"] == "GTFS_EXPIRING")
        assert warning["level"] == "warn"

    def test_far_from_expiry_produces_no_expiry_warning(self):
        snapshot = _base_snapshot(
            gtfs={"schedule": _gtfs_schedule(), "coverage": {"ok": True}}
        )
        warnings = build_warnings(snapshot)
        assert all(w["code"] not in ("GTFS_EXPIRED", "GTFS_EXPIRING") for w in warnings)

    def test_no_service_today_produces_warning(self):
        snapshot = _base_snapshot(
            gtfs={
                "schedule": _gtfs_schedule(service_active_today=False),
                "coverage": {"ok": True},
            }
        )
        warnings = build_warnings(snapshot)
        assert any(w["code"] == "GTFS_NO_SERVICE_TODAY" for w in warnings)

    def test_failing_gtfs_section_produces_section_down(self):
        snapshot = _base_snapshot(
            gtfs={
                "schedule": {"ok": False, "error": "db down"},
                "coverage": {"ok": True},
            }
        )
        warnings = build_warnings(snapshot)
        assert any(
            w["code"] == "SECTION_DOWN" and w["ref"] == "gtfs.schedule"
            for w in warnings
        )


class TestRunTripNotInScheduleWarning:
    def test_run_trip_issue_produces_error_per_run(self):
        snapshot = _base_snapshot(
            gtfs={
                "schedule": _gtfs_schedule(),
                "coverage": {
                    "ok": True,
                    "run_trip_issues": [
                        {
                            "run_id": "run-1",
                            "trip_id": "bad-trip",
                            "issue": "trip_not_in_schedule",
                        }
                    ],
                },
            }
        )
        warnings = build_warnings(snapshot)
        warning = next(w for w in warnings if w["code"] == "RUN_TRIP_NOT_IN_SCHEDULE")
        assert warning["level"] == "error"
        assert warning["ref"] == "run-1"

    def test_no_issues_produces_no_warning(self):
        snapshot = _base_snapshot(
            gtfs={
                "schedule": _gtfs_schedule(),
                "coverage": {"ok": True, "run_trip_issues": []},
            }
        )
        warnings = build_warnings(snapshot)
        assert all(w["code"] != "RUN_TRIP_NOT_IN_SCHEDULE" for w in warnings)
