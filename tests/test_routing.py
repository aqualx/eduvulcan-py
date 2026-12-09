"""Tests for secure tenant host resolution."""

import aiohttp
import pytest

from conftest import MockHttpSession
from eduvulcan.auth.routing import fetch_routing_rules, resolve_tenant_host
from eduvulcan.crypto import generate_keypair
from eduvulcan.http import HebeHttpClient


def test_resolve_tenant_host_rejects_http_override():
    with pytest.raises(ValueError, match="absolute HTTPS URL"):
        resolve_tenant_host("example", overrides={"example": "http://tenant.example"})


@pytest.mark.asyncio
async def test_fetch_routing_rules_ignores_non_https_urls():
    session = MockHttpSession()
    session.add(
        "GET",
        "https://komponenty.vulcan.net.pl/UonetPlusMobile/RoutingRules.txt",
        body=(
            "insecure,http://tenant.example\n"
            "secure,https://tenant.example/api\n"
            "invalid,httpswhatever://tenant.example\n"
        ),
    )

    assert await fetch_routing_rules(session) == {  # type: ignore[arg-type]
        "secure": "https://tenant.example/api"
    }


@pytest.mark.asyncio
async def test_signed_http_client_rejects_http_url_before_request():
    session = MockHttpSession()
    client = HebeHttpClient(session=session)  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="absolute HTTPS URL"):
        await client.post(generate_keypair(), "http://tenant.example/api/mobile/register/jwt", {})

    assert session.requests == []


@pytest.mark.asyncio
async def test_signed_http_client_rejects_redirects():
    url = "https://tenant.example/api/mobile/register/jwt"
    session = MockHttpSession()
    session.add("POST", url, status=307, body="")
    client = HebeHttpClient(session=session)  # type: ignore[arg-type]

    with pytest.raises(aiohttp.ClientError, match="Refusing redirect"):
        await client.post(generate_keypair(), url, {"Tokens": ["secret"]})

    assert session.requests == [("POST", url)]


@pytest.mark.asyncio
async def test_fetch_routing_rules_logs_warning_on_non_200(caplog):
    session = MockHttpSession()
    session.add(
        "GET",
        "https://komponenty.vulcan.net.pl/UonetPlusMobile/RoutingRules.txt",
        status=503,
        body="Service Unavailable",
    )

    with caplog.at_level("WARNING"):
        result = await fetch_routing_rules(session)  # type: ignore[arg-type]

    assert result == {}
    assert "HTTP 503" in caplog.text


@pytest.mark.asyncio
async def test_fetch_routing_rules_logs_warning_on_client_error(caplog):
    class FailingSession:
        def get(self, url: str, **kwargs: object):
            raise aiohttp.ClientError("network down")

    with caplog.at_level("WARNING"):
        result = await fetch_routing_rules(FailingSession())  # type: ignore[arg-type]

    assert result == {}
    assert "network down" in caplog.text
