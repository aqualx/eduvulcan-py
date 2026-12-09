"""RSA-2048 keypair and self-signed X.509 certificate generation for eduVULCAN."""

from __future__ import annotations

import base64
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID


@dataclass(frozen=True, slots=True)
class KeyPair:
    """Device cryptographic identity required by Vulcan Hebe API."""

    certificate: str  # Raw base64 DER (no PEM headers)
    private_key: str  # Raw base64 DER PKCS#8 (no PEM headers)
    fingerprint: str  # Lowercase hex SHA-1 fingerprint of the X.509 certificate

    def to_dict(self) -> dict[str, str]:
        return {
            "certificate": self.certificate,
            "private_key": self.private_key,
            "fingerprint": self.fingerprint,
        }

    @classmethod
    def from_dict(cls, data: dict[str, str]) -> KeyPair:
        return cls(
            certificate=data["certificate"],
            private_key=data["private_key"],
            fingerprint=data["fingerprint"],
        )


def generate_keypair() -> KeyPair:
    """Generate a new RSA-2048 keypair and self-signed X.509 certificate."""
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)

    subject = issuer = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "APP_CERTIFICATE CA Certificate")]
    )
    now = datetime.now(timezone.utc)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(1)
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=365 * 20))
        .sign(private_key, hashes.SHA256())
    )

    cert_der = cert.public_bytes(serialization.Encoding.DER)
    priv_der = private_key.private_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PrivateFormat.PKCS8,
        encryption_algorithm=serialization.NoEncryption(),
    )
    fingerprint = cert.fingerprint(hashes.SHA1()).hex().lower()

    return KeyPair(
        certificate=base64.b64encode(cert_der).decode("ascii"),
        private_key=base64.b64encode(priv_der).decode("ascii"),
        fingerprint=fingerprint,
    )
