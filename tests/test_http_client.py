"""Tests for EduVulcanClient data endpoints and error handling."""

import base64
import json
import time
from datetime import date

import pytest
from conftest import MockHttpSession

from eduvulcan import (
    EduVulcanClient,
    EndpointNotSupportedError,
    Grade,
    InvalidResponseError,
    MemoryStorage,
    SessionData,
    Student,
    VulcanApiError,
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
async def test_get_grades_and_404_lucky_number():
    storage = MemoryStorage(_seed_session())
    base = "https://tenant.example/example/002"
    mock_http = MockHttpSession()
    mock_http.add(
        "GET",
        f"{base}/api/mobile/grade/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": [{"Id": 1, "Content": "5"}]},
    )
    mock_http.add(
        "GET",
        f"{base}/api/mobile/school/lucky?constituentId=20&day=2026-12-04",
        status=404,
        body="Not Found",
    )

    async with EduVulcanClient(storage=storage, http_session=mock_http) as client:  # type: ignore[arg-type]
        grades = await client.get_grades(42)
        assert len(grades) == 1
        assert isinstance(grades[0], Grade)
        assert grades[0].id == 1
        assert grades[0].content == "5"
        assert grades[0].raw == {"Id": 1, "Content": "5"}

        with pytest.raises(EndpointNotSupportedError):
            await client.get_lucky_number(42, day=date(2026, 12, 4))


@pytest.mark.asyncio
async def test_vulcan_api_error_raised_on_nonzero_status():
    storage = MemoryStorage(_seed_session())
    base = "https://tenant.example/example/002"
    mock_http = MockHttpSession()
    mock_http.add(
        "GET",
        f"{base}/api/mobile/grade/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500",
        payload={"Status": {"Code": 100, "Message": "Profile not found"}, "Envelope": None},
    )

    async with EduVulcanClient(storage=storage, http_session=mock_http) as client:  # type: ignore[arg-type]
        with pytest.raises(VulcanApiError) as exc_info:
            await client.get_grades(42)
        assert exc_info.value.code == 100


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("payload", "body"),
    [
        ([], ""),
        (None, "null"),
        ("unexpected", ""),
        ({"Status": "bad", "Envelope": []}, ""),
    ],
)
async def test_invalid_response_shape_raises_protocol_error(payload, body):
    storage = MemoryStorage(_seed_session())
    base = "https://tenant.example/example/002"
    mock_http = MockHttpSession()
    mock_http.add(
        "GET",
        f"{base}/api/mobile/grade/byPupil?unitId=10&pupilId=42&periodId=77&pageSize=500",
        payload=payload,
        body=body,
    )

    async with EduVulcanClient(storage=storage, http_session=mock_http) as client:  # type: ignore[arg-type]
        with pytest.raises(InvalidResponseError):
            await client.get_grades(42)
