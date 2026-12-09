"""Parsing and automatic refresh of https://eduvulcan.pl/api/ap payloads and JWTs."""

from __future__ import annotations

import base64
import html
import json
import re
import time
from email.utils import formatdate
from typing import Any

import aiohttp

from eduvulcan.constants import AP_URL, OPERATING_SYSTEM, USER_AGENT, VAPI, VERSION_CODE
from eduvulcan.exceptions import ReauthRequiredError
from eduvulcan.models import ApContent

_AP_INPUT_RE = re.compile(r"""id=['"]ap['"][^>]*value=(['"])([\s\S]*?)\1""")


def decode_jwt_payload(token: str) -> dict[str, Any]:
    """Decode JWT payload without signature verification."""
    parts = token.split(".")
    if len(parts) < 2:
        raise ValueError("Invalid JWT format")
    payload = parts[1].replace("-", "+").replace("_", "/")
    padded = payload + "=" * ((4 - len(payload) % 4) % 4)
    decoded = base64.b64decode(padded).decode("utf-8")
    return dict(json.loads(decoded))


def is_jwt_expired(token: str, margin_seconds: int = 300) -> bool:
    """Return True if JWT is expired or within `margin_seconds` of expiration."""
    payload = decode_jwt_payload(token)
    exp = payload.get("exp")
    if exp is None:
        return False
    return int(exp) <= int(time.time()) + margin_seconds


def get_tenant_from_token(token: str) -> str:
    """Extract the 'tenant' claim from an eduVULCAN JWT."""
    payload = decode_jwt_payload(token)
    tenant = payload.get("tenant")
    if not tenant:
        raise ValueError("JWT payload does not contain 'tenant'.")
    return str(tenant)


def parse_ap_input(raw: str | dict[str, Any]) -> ApContent:
    """Parse /api/ap HTML page, raw JSON string, or dict into ApContent."""
    if isinstance(raw, dict):
        return ApContent.from_dict(raw)

    trimmed = raw.strip()
    match = _AP_INPUT_RE.search(trimmed)
    if match:
        unescaped = html.unescape(match.group(2))
        data = json.loads(unescaped)
    else:
        data = json.loads(trimmed)

    return ApContent.from_dict(data)


async def refresh_ap_if_needed(
    session: aiohttp.ClientSession,
    ap: ApContent,
    margin_seconds: int = 300,
) -> tuple[ApContent, bool]:
    """Refresh /api/ap tokens using Bearer AccessToken if any JWT is expired/expiring.

    Returns (ap_content, was_refreshed).
    """
    if ap.tokens and not any(is_jwt_expired(t, margin_seconds=margin_seconds) for t in ap.tokens):
        return ap, False

    if not ap.access_token:
        raise ReauthRequiredError("Missing AccessToken; user must re-bootstrap from /api/ap.")

    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
        "Authorization": f"Bearer {ap.access_token}",
        "vapi": VAPI,
        "vcanonicalurl": "api%2fap",
        "vdate": formatdate(usegmt=True),
        "vos": OPERATING_SYSTEM,
        "vversioncode": VERSION_CODE,
    }

    async with session.get(AP_URL, headers=headers) as resp:
        if resp.status in (401, 403):
            raise ReauthRequiredError(
                f"AccessToken rejected by /api/ap (HTTP {resp.status}); re-bootstrap required."
            )
        text = await resp.text()
        resp.raise_for_status()

    refreshed = parse_ap_input(text)
    if not refreshed.success:
        raise ReauthRequiredError(
            f"Token refresh failed: {refreshed.error_message or 'unknown error'}"
        )
    return refreshed, True
