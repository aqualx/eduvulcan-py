"""Tests for /api/ap parsing, JWT expiry checks, and automatic token refresh."""

import base64
import json
import time

import pytest
from conftest import MockHttpSession

from eduvulcan import EduVulcanClient, MemoryStorage, ReauthRequiredError
from eduvulcan.auth.ap import get_tenant_from_token, is_jwt_expired, parse_ap_input
from eduvulcan.constants import AP_URL


def _make_jwt(payload: dict) -> str:
    header = base64.urlsafe_b64encode(b'{"alg":"HS256"}').rstrip(b"=").decode("ascii")
    body = base64.urlsafe_b64encode(json.dumps(payload).encode("utf-8")).rstrip(b"=").decode("ascii")
    return f"{header}.{body}.sig"


def test_parse_ap_input_html_and_json():
    token = _make_jwt({"tenant": "example", "exp": int(time.time()) + 3600})
    raw_json = json.dumps({"Success": True, "Tokens": [token], "AccessToken": "acc-1"})

    html_doc = f"<html><body><input id='ap' value='{raw_json}'/></body></html>"
    parsed_html = parse_ap_input(html_doc)
    parsed_json = parse_ap_input(raw_json)

    assert parsed_html.success is True
    assert parsed_html.tokens == [token]
    assert parsed_html.access_token == "acc-1"
    assert parsed_json == parsed_html
    assert get_tenant_from_token(token) == "example"
    assert not is_jwt_expired(token, margin_seconds=60)


@pytest.mark.asyncio
async def test_auto_refresh_updates_expired_tokens():
    expired_jwt = _make_jwt({"tenant": "example", "exp": int(time.time()) - 10})
    fresh_jwt = _make_jwt({"tenant": "example", "exp": int(time.time()) + 7200})

    storage = MemoryStorage()
    mock_http = MockHttpSession()
    mock_http.add(
        "GET",
        "https://komponenty.vulcan.net.pl/UonetPlusMobile/RoutingRules.txt",
        status=200,
        body="example,https://tenant.example\n",
    )
    mock_http.add(
        "POST",
        "https://tenant.example/example/api/mobile/register/jwt",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": {}},
    )
    mock_http.add(
        "GET",
        "https://tenant.example/example/api/mobile/register/hebe?mode=2",
        payload={
            "Status": {"Code": 0, "Message": "OK"},
            "Envelope": [
                {
                    "Pupil": {"Id": 101, "FirstName": "Example", "Surname": "Student"},
                    "Unit": {"Id": 1, "Symbol": "001", "DisplayName": "Example School"},
                    "ConstituentUnit": {"Id": 2},
                    "ClassDisplay": "5A",
                    "Periods": [{"Id": 55, "Level": 5, "Number": 1, "Current": True, "Last": True}],
                }
            ],
        },
    )
    mock_http.add(
        "GET",
        AP_URL,
        payload={"Success": True, "Tokens": [fresh_jwt], "AccessToken": "acc-2"},
    )

    async with EduVulcanClient(storage=storage, http_session=mock_http) as client:  # type: ignore[arg-type]
        students = await client.bootstrap(
            json.dumps({"Success": True, "Tokens": [expired_jwt], "AccessToken": "acc-1"})
        )
        assert len(students) == 1
        assert students[0].pupil_id == 101

        # Calling ensure_valid_tokens triggers automatic refresh because expired_jwt is expired
        session = await client.ensure_valid_tokens()
        assert session.ap.tokens == [fresh_jwt]
        assert session.ap.access_token == "acc-2"


@pytest.mark.asyncio
async def test_refresh_401_raises_reauth_required():
    expired_jwt = _make_jwt({"tenant": "example", "exp": int(time.time()) - 10})
    storage = MemoryStorage()
    mock_http = MockHttpSession()
    mock_http.add(
        "GET",
        "https://komponenty.vulcan.net.pl/UonetPlusMobile/RoutingRules.txt",
        status=200,
        body="example,https://tenant.example\n",
    )
    mock_http.add(
        "POST",
        "https://tenant.example/example/api/mobile/register/jwt",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": {}},
    )
    mock_http.add(
        "GET",
        "https://tenant.example/example/api/mobile/register/hebe?mode=2",
        payload={"Status": {"Code": 0, "Message": "OK"}, "Envelope": []},
    )
    mock_http.add("GET", AP_URL, status=401, body="Unauthorized")

    async with EduVulcanClient(storage=storage, http_session=mock_http) as client:  # type: ignore[arg-type]
        await client.bootstrap(
            json.dumps({"Success": True, "Tokens": [expired_jwt], "AccessToken": "bad-token"})
        )
        with pytest.raises(ReauthRequiredError):
            await client.ensure_valid_tokens()
