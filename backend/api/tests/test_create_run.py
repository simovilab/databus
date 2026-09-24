"""POST /api/create-run/ stores the GTFS-RT TripDescriptor start_date/start_time on the Run."""

from datetime import time, timedelta
from unittest.mock import patch

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from feed.models import Feed, StopTime
from operations.models import Operator, Vehicle
from runs.models import Run


@pytest.fixture
def run_payload(current_feed: Feed) -> dict:
    Vehicle.objects.create(id="bus-1", license_plate="SJB-001")
    user = get_user_model().objects.create_user(username="driver-1", password="x")
    Operator.objects.create(id="op-1", user=user)
    # bulk_create skips StopTime.save()'s Trip/Stop resolution.
    StopTime.objects.bulk_create(
        [
            StopTime(
                feed=current_feed,
                trip_id="trip-1",
                stop_id=f"stop-{seq}",
                stop_sequence=seq,
                departure_time=dep,
                arrival_time=dep,
                pickup_type=0,
                drop_off_type=0,
            )
            for seq, dep in ((1, time(19, 10)), (2, time(19, 25)))
        ]
    )
    return {
        "vehicle_id": "bus-1",
        "operator_id": "op-1",
        "route_id": "route-1",
        "trip_id": "trip-1",
        "direction_id": 0,
        "shape_id": "shape-1",
        "schedule_relationship": "SCHEDULED",
    }


@pytest.mark.django_db
def test_create_run_sets_trip_start(api_client, run_payload: dict) -> None:
    # The lifecycle transitions touch Redis/GTFS guards; this test only covers
    # what CreateRunViewSet persists on the Run row.
    with patch("api.views.RunLifecycleService.process_event"):
        resp = api_client.post("/api/create-run/", run_payload, format="json")

    assert resp.status_code == 200, resp.data
    run = Run.objects.get(id=resp.data["run_id"])
    assert run.start_time == timedelta(hours=19, minutes=10)
    assert run.start_date == timezone.localdate()


@pytest.mark.django_db
def test_create_run_does_not_leak_trip_start_into_event_payload(
    api_client, run_payload: dict
) -> None:
    with patch("api.views.RunLifecycleService.process_event") as process_event:
        api_client.post("/api/create-run/", run_payload, format="json")

    for call in process_event.call_args_list:
        payload = call.args[1]
        assert "start_date" not in payload
        assert "start_time" not in payload
