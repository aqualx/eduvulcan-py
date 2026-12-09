"""HTTP request signing for Vulcan/eduVULCAN mobile Hebe API."""

from __future__ import annotations

import base64
import hashlib
import re
from dataclasses import dataclass
from urllib.parse import quote

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa

_MOBILE_PATH_RE = re.compile(r"(api/mobile/.+)")


@dataclass(frozen=True, slots=True)
class SignatureResult:
    """Computed signature headers for a single HTTP request."""

    digest_header: str | None
    canonical_url: str
    signature_header: str


def _get_digest(body: str | None) -> str:
    if not body:
        return ""
    digest_bytes = hashlib.sha256(body.encode("utf-8")).digest()
    return base64.b64encode(digest_bytes).decode("ascii")


def _get_encoded_path(full_url: str) -> str:
    match = _MOBILE_PATH_RE.search(full_url)
    if not match:
        raise ValueError(f"Invalid mobile API URL (missing 'api/mobile/...'): {full_url}")
    return quote(match.group(1), safe="").lower()


def _sign_value(values: str, private_key_b64: str) -> str:
    priv_der = base64.b64decode(private_key_b64)
    private_key = serialization.load_der_private_key(priv_der, password=None)
    if not isinstance(private_key, rsa.RSAPrivateKey):
        raise TypeError("Expected an RSA private key.")
    signature = private_key.sign(
        values.encode("utf-8"),
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
    return base64.b64encode(signature).decode("ascii")


def sign_request(
    fingerprint: str,
    private_key_b64: str,
    body: str | None,
    full_url: str,
    date_gmt: str,
) -> SignatureResult:
    """Compute Digest, vCanonicalUrl, and Signature headers matching Vulcan mobile API."""
    canonical_url = _get_encoded_path(full_url)
    digest = _get_digest(body)

    parts: list[tuple[str, str]] = [("vCanonicalUrl", canonical_url)]
    if body:
        parts.append(("Digest", digest))
    parts.append(("vDate", date_gmt))

    header_names = " ".join(name for name, _ in parts)
    header_values = "".join(val for _, val in parts)
    signature_b64 = _sign_value(header_values, private_key_b64)

    return SignatureResult(
        digest_header=f"SHA-256={digest}" if body else None,
        canonical_url=canonical_url,
        signature_header=(
            f'keyId="{fingerprint}",headers="{header_names}",'
            f'algorithm="sha256withrsa",signature=Base64(sha256withrsa({signature_b64}))'
        ),
    )
