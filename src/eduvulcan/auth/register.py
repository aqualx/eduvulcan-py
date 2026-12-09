"""Device registration and pupil discovery for eduVULCAN."""

from __future__ import annotations

import uuid
from typing import Any

from eduvulcan.auth.ap import get_tenant_from_token
from eduvulcan.auth.routing import resolve_tenant_host
from eduvulcan.constants import DEVICE_MODEL, ENDPOINTS, OPERATING_SYSTEM
from eduvulcan.crypto.keypair import KeyPair
from eduvulcan.http import HebeHttpClient, build_request_envelope
from eduvulcan.models import Student


async def register_jwt_for_all_tenants(
    http: HebeHttpClient,
    keypair: KeyPair,
    tokens: list[str],
    tenant_overrides: dict[str, str] | None = None,
    routing_rules: dict[str, str] | None = None,
) -> list[str]:
    """Register the device KeyPair against each unique tenant in `tokens`.

    Returns list of RestURLs (one per unique tenant).
    """
    unique_tenants = list(dict.fromkeys(get_tenant_from_token(t) for t in tokens))
    rest_urls: list[str] = []

    for tenant in unique_tenants:
        host = resolve_tenant_host(
            tenant, overrides=tenant_overrides, routing_rules=routing_rules
        )
        rest_url = f"{host}/{tenant}"
        url = f"{rest_url}/{ENDPOINTS['REGISTER_JWT']}"

        body = build_request_envelope(
            {
                "OS": OPERATING_SYSTEM,
                "DeviceModel": DEVICE_MODEL,
                "Certificate": keypair.certificate,
                "CertificateType": "X509",
                "CertificateThumbprint": keypair.fingerprint,
                "Tokens": tokens,
                "selfIdentifier": str(uuid.uuid4()),
            }
        )
        await http.post(keypair, url, body)
        rest_urls.append(rest_url)

    return rest_urls


async def register_hebe_students(
    http: HebeHttpClient,
    keypair: KeyPair,
    rest_url: str,
) -> list[Student]:
    """Fetch all pupils accessible under a registered `rest_url`."""
    url = f"{rest_url}/{ENDPOINTS['REGISTER_HEBE']}?mode=2"
    raw_pupils: list[dict[str, Any]] = await http.get(keypair, url)
    return [Student.from_hebe(rest_url, p) for p in raw_pupils]
