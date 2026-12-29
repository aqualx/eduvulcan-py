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


async def test_bootstrap_generates_keypair_off_event_loop(monkeypatch):
    import threading

    from eduvulcan import EduVulcanClient, MemoryStorage
    import eduvulcan.client as client_mod
    from eduvulcan.models import ApContent

    loop_thread = threading.current_thread()
    keygen_threads: list[threading.Thread] = []
    real_generate_keypair = client_mod.generate_keypair

    def tracked_generate_keypair():
        keygen_threads.append(threading.current_thread())
        return real_generate_keypair()

    async def fake_fetch_routing_rules(_session):
        return {}

    async def fake_register_jwt_for_all_tenants(**_kwargs):
        return ["https://tenant.example/api"]

    async def fake_register_hebe_students(_http, _keypair, _rest_url):
        return []

    monkeypatch.setattr(client_mod, "generate_keypair", tracked_generate_keypair)
    monkeypatch.setattr(
        client_mod,
        "parse_ap_input",
        lambda _raw: ApContent(
            access_token="tok",
            tokens=["jwt"],
            email="u@example.invalid",
            alias="u",
            given_name="A",
            surname="B",
            success=True,
            error_message=None,
        ),
    )
    monkeypatch.setattr(client_mod, "fetch_routing_rules", fake_fetch_routing_rules)
    monkeypatch.setattr(client_mod, "register_jwt_for_all_tenants", fake_register_jwt_for_all_tenants)
    monkeypatch.setattr(client_mod, "register_hebe_students", fake_register_hebe_students)

    storage = MemoryStorage()
    async with EduVulcanClient(storage=storage) as client:
        students = await client.bootstrap("{}")

    assert students == []
    assert len(keygen_threads) == 1
    assert keygen_threads[0] is not loop_thread
    saved = await storage.load()
    assert saved is not None
    assert len(saved.keypair.fingerprint) == 40
