"""Tests for RSA-2048 keypair generation and Hebe request signing."""

import base64

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding

from eduvulcan.crypto import generate_keypair, sign_request


def test_generate_keypair_format():
    kp = generate_keypair()
    assert "BEGIN" not in kp.certificate
    assert "BEGIN" not in kp.private_key
    assert len(kp.fingerprint) == 40
    assert kp.fingerprint == kp.fingerprint.lower()

    cert = x509.load_der_x509_certificate(base64.b64decode(kp.certificate))
    assert cert.fingerprint(hashes.SHA1()).hex().lower() == kp.fingerprint


def test_sign_request_get_and_post():
    kp = generate_keypair()
    date_gmt = "Fri, 04 Dec 2026 18:00:00 GMT"

    # GET request (no body -> no Digest header)
    get_sig = sign_request(
        kp.fingerprint,
        kp.private_key,
        None,
        "https://tenant.example/example/001/api/mobile/grade/byPupil?pupilId=1",
        date_gmt,
    )
    assert get_sig.digest_header is None
    assert get_sig.canonical_url == "api%2fmobile%2fgrade%2fbypupil%3fpupilid%3d1"
    assert f'keyId="{kp.fingerprint}"' in get_sig.signature_header
    assert 'headers="vCanonicalUrl vDate"' in get_sig.signature_header

    # POST request (with body -> Digest header included)
    body = '{"AppName":"DzienniczekPlus 3.0"}'
    post_sig = sign_request(
        kp.fingerprint,
        kp.private_key,
        body,
        "https://tenant.example/example/api/mobile/register/jwt",
        date_gmt,
    )
    assert post_sig.digest_header is not None
    assert post_sig.digest_header.startswith("SHA-256=")
    assert 'headers="vCanonicalUrl Digest vDate"' in post_sig.signature_header

    # Verify RSA-SHA256 signature mathematically
    sig_b64 = post_sig.signature_header.split("signature=Base64(sha256withrsa(")[1].rstrip(")")
    digest_b64 = post_sig.digest_header.removeprefix("SHA-256=")
    signed_payload = f"{post_sig.canonical_url}{digest_b64}{date_gmt}".encode("utf-8")

    priv = serialization.load_der_private_key(base64.b64decode(kp.private_key), password=None)
    priv.public_key().verify(
        base64.b64decode(sig_b64),
        signed_payload,
        padding.PKCS1v15(),
        hashes.SHA256(),
    )
