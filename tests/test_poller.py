"""Tests for EduVulcanPoller diffing and event emission."""

import base64
import json
import time
from datetime import date, timedelta

import pytest
from conftest import MockHttpSession

from eduvulcan import (
    EduVulcanClient,
    EduVulcanEvent,
    EduVulcanPoller,
    EventType,
    Grade,
    MemoryStorage,
    ReauthRequiredError,
    SessionData,
    Student,
)
from eduvulcan.crypto import generate_keypair
from eduvulcan.models import ApContent


def _seed_session() -> SessionData:
    header = base64.urlsafe_b64encode(b'{"alg":"HS256"}').rstrip(b"=").decode("ascii")
    body = (
        base64.urlsafe_b64encode(
            json.dumps({"tenant": "example", "exp": int(time.time()) + 3600}).encode("utf-8")
        )
        .rstrip(b"=")
        .decode("ascii")
    )
    token = f"{header}.{body}.sig"
    student = Student.from_hebe(
        "https://tenant.example/example",
        {
            "Pupil": {"Id": 42, "FirstName": "Example", "Surname": "Student"},
            "Unit": {"Id": 10, "Symbol": "002", "DisplayName": "Example School"},
            "ConstituentUnit": {"Id": 20},
            "ClassDisplay": "1B",
            "Periods": [{"Id": 77, "Level": 1, "Number": 1, "Current": True, "Last": True}],
            "MessageBox": {"GlobalKey": "box-uuid"},
        },
    )
    return SessionData(
        keypair=generate_keypair(),
        ap=ApContent(success=True, tokens=[token], access_token="acc"),
        rest_urls=["https://tenant.example/example"],
        students=[student],
        updated_at="2026-12-04T00:00:00Z",
    )


@pytest.mark.asyncio
async def test_poller_emits_grade_added_and_updated_and_disables_404():
    storage = MemoryStorage(_seed_session())
    base = "https://tenant.example/example/002"
    today = date.today()
    end_date = (today + timedelta(days=14)).strftime("%Y-%m-%d")
    att_from = (today - timedelta(days=7)).strftime("%Y-%m-%d")
    today_str = today.strftime("%Y-%m-%d")

    events: list[EduVulcanEvent] = []
    mock_http = MockHttpSession()

    def _queue_common() -> None:
        mock_http.add(
            "GET",
            f"{base}/api/mobile/schedule/changes/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500&dateFrom={today_str}&dateTo={end_date}",
            payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
        )
        mock_http.add(
            "GET",
            f"{base}/api/mobile/homework/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500&dateFrom={today_str}&dateTo={end_date}",
            payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
        )
        mock_http.add(
            "GET",
            f"{base}/api/mobile/exam/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500&dateFrom={today_str}&dateTo={end_date}",
            payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
        )
        mock_http.add(
            "GET",
            f"{base}/api/mobile/lesson/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500&dateFrom={att_from}&dateTo={today_str}",
            payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
        )
        mock_http.add(
            "GET",
            f"{base}/api/mobile/messages/received/byBox?box=box-uuid&pupilId=42&folder=1&lastId=-2147483648&pageSize=500",
            payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
        )

    async with EduVulcanClient(storage=storage, http_session=mock_http) as client:  # type: ignore[arg-type]
        poller = EduVulcanPoller(client, pupil_ids=[42], emit_initial_snapshot=False)
        poller.subscribe_all(events.append)

        # First poll: establishes baseline, disables 404 lucky_number, emits nothing
        mock_http.add(
            "GET",
            f"{base}/api/mobile/grade/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500",
            payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": [{"Id": 1, "Content": "4"}]},
        )
        _queue_common()
        mock_http.add(
            "GET",
            f"{base}/api/mobile/school/lucky?constituentId=20&day={today_str}",
            status=404,
            body="Not Found",
        )
        await poller.poll_once(42)

        assert events == []
        assert (42, "lucky_number") in poller._disabled_resources

        # Second poll: grade 1 updated, grade 2 added; lucky_number not called again
        mock_http.add(
            "GET",
            f"{base}/api/mobile/grade/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500",
            payload={
                "Status": {"Code": 0, "Message": "OK"},
                "Envelope": [{"Id": 1, "Content": "5"}, {"Id": 2, "Content": "6"}],
            },
        )
        _queue_common()
        await poller.poll_once(42)

        assert [e.event_type for e in events] == [EventType.GRADE_UPDATED, EventType.GRADE_ADDED]
        assert isinstance(events[0].previous, Grade)
        assert events[0].previous.id == 1
        assert events[0].previous.content == "4"
        assert isinstance(events[1].data, Grade)
        assert events[1].data.id == 2
        assert events[1].data.content == "6"


@pytest.mark.asyncio
async def test_poller_isolates_resource_failures_and_propagates_reauth(caplog):
    storage = MemoryStorage(_seed_session())
    base = "https://tenant.example/example/002"
    today = date.today()
    end_date = (today + timedelta(days=14)).strftime("%Y-%m-%d")
    att_from = (today - timedelta(days=7)).strftime("%Y-%m-%d")
    today_str = today.strftime("%Y-%m-%d")

    events: list[EduVulcanEvent] = []
    mock_http = MockHttpSession()

    # Grades fails with HTTP 500, but remaining resources should still be polled
    mock_http.add(
        "GET",
        f"{base}/api/mobile/grade/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500",
        status=500,
        body="Internal Server Error",
    )
    mock_http.add(
        "GET",
        f"{base}/api/mobile/schedule/changes/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500&dateFrom={today_str}&dateTo={end_date}",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
    )
    mock_http.add(
        "GET",
        f"{base}/api/mobile/homework/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500&dateFrom={today_str}&dateTo={end_date}",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
    )
    mock_http.add(
        "GET",
        f"{base}/api/mobile/exam/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500&dateFrom={today_str}&dateTo={end_date}",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
    )
    mock_http.add(
        "GET",
        f"{base}/api/mobile/lesson/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500&dateFrom={att_from}&dateTo={today_str}",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
    )
    mock_http.add(
        "GET",
        f"{base}/api/mobile/messages/received/byBox?box=box-uuid&pupilId=42&folder=1&lastId=-2147483648&pageSize=500",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
    )
    mock_http.add(
        "GET",
        f"{base}/api/mobile/school/lucky?constituentId=20&day={today_str}",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": {"Number": 7}},
    )

    async with EduVulcanClient(storage=storage, http_session=mock_http) as client:  # type: ignore[arg-type]
        poller = EduVulcanPoller(client, pupil_ids=[42], emit_initial_snapshot=True)
        poller.subscribe_all(events.append)

        with caplog.at_level("ERROR"):
            await poller.poll_once(42)

        assert (42, "grades") not in poller._last_polled
        assert (42, "lucky_number") in poller._last_polled
        assert [e.event_type for e in events] == [EventType.LUCKY_NUMBER_UPDATED]
        assert "Error polling resource 'grades' for pupil 42" in caplog.text

        # ReauthRequiredError must still propagate out of poll_once()
        mock_http.add(
            "GET",
            f"{base}/api/mobile/grade/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500",
            status=401,
            body="Unauthorized",
        )
        with pytest.raises(ReauthRequiredError):
            await poller.poll_once(42)
