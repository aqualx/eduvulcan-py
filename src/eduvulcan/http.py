"""Async HTTP client for Vulcan Hebe mobile API."""

from __future__ import annotations

import json
import time
import uuid
from datetime import datetime
from email.utils import formatdate
from typing import Any

import aiohttp

from eduvulcan.constants import (
    APP_NAME,
    APP_VERSION,
    DEVICE_MODEL,
    OPERATING_SYSTEM,
    USER_AGENT,
    VAPI,
    VERSION_CODE,
)
from eduvulcan.crypto.keypair import KeyPair
from eduvulcan.crypto.signer import sign_request
from eduvulcan.exceptions import (
    EndpointNotSupportedError,
    InvalidResponseError,
    ReauthRequiredError,
    VulcanApiError,
)
from eduvulcan.urls import require_https_url


def build_request_envelope(envelope: Any) -> dict[str, Any]:
    """Wrap a request payload in the standard Vulcan Hebe envelope."""
    now = datetime.now()
    return {
        "AppName": APP_NAME,
        "AppVersion": APP_VERSION,
        "Envelope": envelope,
        "NotificationToken": "",
        "API": int(VAPI),
        "RequestId": str(uuid.uuid4()),
        "Timestamp": int(time.time()),
        "TimestampFormatted": now.strftime("%Y-%m-%d %H:%M:%S"),
    }


class HebeHttpClient:
    """Low-level signed HTTP client for eduVULCAN Hebe endpoints."""

    def __init__(
        self,
        session: aiohttp.ClientSession | None = None,
        timeout_seconds: float = 30.0,
    ) -> None:
        self._external_session = session is not None
        self._session = session
        self._timeout = aiohttp.ClientTimeout(total=timeout_seconds)

    @property
    def session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            self._session = aiohttp.ClientSession(timeout=self._timeout)
            self._external_session = False
        return self._session

    async def close(self) -> None:
        if not self._external_session and self._session is not None and not self._session.closed:
            await self._session.close()
            self._session = None

    def _build_headers(self, keypair: KeyPair, body_json: str | None, url: str) -> dict[str, str]:
        date_gmt = formatdate(usegmt=True)
        sig = sign_request(
            fingerprint=keypair.fingerprint,
            private_key_b64=keypair.private_key,
            body=body_json,
            full_url=url,
            date_gmt=date_gmt,
        )
        headers = {
            "accept": "*/*",
            "accept-charset": "UTF-8",
            "content-type": "application/json",
            "user-agent": USER_AGENT,
            "vapi": VAPI,
            "vdate": date_gmt,
            "vdevicemodel": DEVICE_MODEL,
            "vos": OPERATING_SYSTEM,
            "vversioncode": VERSION_CODE,
            "signature": sig.signature_header,
            "vcanonicalurl": sig.canonical_url,
        }
        if sig.digest_header:
            headers["digest"] = sig.digest_header
        return headers

    async def _request(
        self,
        method: str,
        keypair: KeyPair,
        url: str,
        body: Any | None = None,
    ) -> Any:
        require_https_url(url)
        body_json = json.dumps(body, separators=(",", ":")) if body is not None else None
        headers = self._build_headers(keypair, body_json, url)

        async with self.session.request(
            method,
            url,
            headers=headers,
            data=body_json,
            timeout=self._timeout,
            allow_redirects=False,
        ) as resp:
            if 300 <= resp.status < 400:
                raise aiohttp.ClientError(f"Refusing redirect from authenticated API URL: {url}")
            if resp.status == 404:
                raise EndpointNotSupportedError(url)
            if resp.status in (401, 403):
                raise ReauthRequiredError(f"HTTP {resp.status} from {url}; device/token rejected.")
            resp.raise_for_status()
            data = await resp.json(content_type=None)

        if not isinstance(data, dict):
            raise InvalidResponseError(
                f"Expected JSON object from {url}, got {type(data).__name__}."
            )
        raw_status = data.get("Status")
        if raw_status is not None and not isinstance(raw_status, dict):
            raise InvalidResponseError(
                f"Expected 'Status' to be a JSON object from {url}, got {type(raw_status).__name__}."
            )
        status = raw_status or {}
        code = int(status.get("Code", 0))
        message = str(status.get("Message", ""))
        if code != 0:
            raise VulcanApiError(code, message)
        return data.get("Envelope")

    async def get(self, keypair: KeyPair, url: str) -> Any:
        return await self._request("GET", keypair, url)

    async def post(self, keypair: KeyPair, url: str, body: Any) -> Any:
        return await self._request("POST", keypair, url, body=body)
