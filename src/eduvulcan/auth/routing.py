"""Tenant host resolution for eduVULCAN / Vulcan Hebe API."""

from __future__ import annotations

import logging

import aiohttp

from eduvulcan.constants import HEBE_BASE_URL, ROUTING_RULES_URL, TENANT_HOST_OVERRIDES
from eduvulcan.urls import require_https_url

_LOGGER = logging.getLogger(__name__)


def resolve_tenant_host(
    tenant: str,
    overrides: dict[str, str] | None = None,
    routing_rules: dict[str, str] | None = None,
) -> str:
    """Resolve a JWT tenant name to its communication base URL."""
    key = tenant.lower()
    if overrides and key in overrides:
        host = overrides[key]
    elif key in TENANT_HOST_OVERRIDES:
        host = TENANT_HOST_OVERRIDES[key]
    elif routing_rules and key in routing_rules:
        host = routing_rules[key]
    else:
        _LOGGER.debug(
            "No routing override or rule found for tenant '%s'; falling back to %s",
            key,
            HEBE_BASE_URL,
        )
        host = HEBE_BASE_URL
    return require_https_url(host).rstrip("/")


async def fetch_routing_rules(session: aiohttp.ClientSession) -> dict[str, str]:
    """Fetch official RoutingRules.txt mapping as a fallback for unknown municipal tenants."""
    try:
        async with session.get(ROUTING_RULES_URL, timeout=aiohttp.ClientTimeout(total=10)) as resp:
            if resp.status != 200:
                _LOGGER.warning(
                    "Failed to fetch routing rules from %s: HTTP %s; falling back to default host",
                    ROUTING_RULES_URL,
                    resp.status,
                )
                return {}
            text = await resp.text()
    except (aiohttp.ClientError, TimeoutError) as err:
        _LOGGER.warning(
            "Failed to fetch routing rules from %s: %s; falling back to default host",
            ROUTING_RULES_URL,
            err,
        )
        return {}

    rules: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or "," not in line:
            continue
        tenant, url = line.split(",", 1)
        tenant = tenant.strip().lower()
        url = url.strip().rstrip("/")
        try:
            require_https_url(url)
        except ValueError:
            continue
        if tenant:
            rules[tenant] = url
    return rules
