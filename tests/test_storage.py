"""Tests for JsonFileStorage atomic persistence."""

import json
import os

import pytest

from eduvulcan import JsonFileStorage, SessionData
from eduvulcan.crypto import generate_keypair
from eduvulcan.models import ApContent
from eduvulcan.storage import write_sensitive_text


def _make_session(access_token: str) -> SessionData:
    return SessionData(
        keypair=generate_keypair(),
        ap=ApContent(success=True, tokens=["tok"], access_token=access_token),
        rest_urls=["https://tenant.example/example"],
        students=[],
        updated_at="2026-12-08T00:00:00Z",
    )


@pytest.mark.asyncio
async def test_json_file_storage_round_trip(tmp_path):
    path = tmp_path / "nested" / "session.json"
    storage = JsonFileStorage(path)
    session = _make_session("token-1")

    await storage.save(session)
    assert path.exists()

    reloaded = await JsonFileStorage(path).load()
    assert reloaded is not None
    assert reloaded.ap.access_token == "token-1"


@pytest.mark.asyncio
async def test_json_file_storage_preserves_existing_file_on_replace_failure(tmp_path, monkeypatch):
    path = tmp_path / "session.json"
    storage = JsonFileStorage(path)
    await storage.save(_make_session("original-token"))
    original_raw = path.read_text(encoding="utf-8")

    def _boom(src: str, dst: object) -> None:
        raise OSError("disk failure during replace")

    monkeypatch.setattr(os, "replace", _boom)

    with pytest.raises(OSError, match="disk failure during replace"):
        await storage.save(_make_session("new-token"))

    assert path.read_text(encoding="utf-8") == original_raw
    assert json.loads(path.read_text(encoding="utf-8"))["ap"]["AccessToken"] == "original-token"
    assert [p.name for p in tmp_path.iterdir()] == ["session.json"]


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permissions are not available on this platform")
def test_write_sensitive_text_uses_owner_only_permissions(tmp_path):
    path = tmp_path / "credentials.txt"

    write_sensitive_text(path, "sensitive")

    assert path.read_text(encoding="utf-8") == "sensitive"
    assert path.stat().st_mode & 0o777 == 0o600
