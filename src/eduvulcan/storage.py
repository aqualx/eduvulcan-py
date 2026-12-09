"""Pluggable async session storage backends."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Protocol

from eduvulcan.models import SessionData


class SessionStorage(Protocol):
    """Protocol for persisting eduVULCAN session state."""

    async def load(self) -> SessionData | None: ...

    async def save(self, session: SessionData) -> None: ...

    async def clear(self) -> None: ...


def write_sensitive_text(path: str | Path, text: str) -> None:
    """Write a credential-bearing text file with owner-only permissions on POSIX."""
    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(target, flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
    except BaseException:
        try:
            os.close(fd)
        except OSError:
            pass
        raise

    if os.name == "posix":
        os.chmod(target, 0o600)


class MemoryStorage:
    """In-memory session storage (useful for tests or ephemeral scripts)."""

    def __init__(self, initial: SessionData | None = None) -> None:
        self._session: SessionData | None = initial

    async def load(self) -> SessionData | None:
        return self._session

    async def save(self, session: SessionData) -> None:
        self._session = session

    async def clear(self) -> None:
        self._session = None


class JsonFileStorage:
    """JSON file-backed session storage using non-blocking executor I/O."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)
        self._cache: SessionData | None = None

    async def load(self) -> SessionData | None:
        if self._cache is not None:
            return self._cache
        if not self._path.exists():
            return None

        def _read() -> str:
            return self._path.read_text(encoding="utf-8")

        raw = await asyncio.to_thread(_read)
        self._cache = SessionData.from_dict(json.loads(raw))
        return self._cache

    async def save(self, session: SessionData) -> None:
        payload = json.dumps(session.to_dict(), indent=2, ensure_ascii=False)

        def _write() -> None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            tmp_path: str | None = None
            try:
                with tempfile.NamedTemporaryFile(
                    mode="w",
                    encoding="utf-8",
                    dir=self._path.parent,
                    prefix=f".{self._path.name}.",
                    suffix=".tmp",
                    delete=False,
                ) as tmp:
                    tmp_path = tmp.name
                    tmp.write(payload)
                    tmp.flush()
                    os.fsync(tmp.fileno())
                if os.name == "posix":
                    os.chmod(tmp_path, 0o600)
                os.replace(tmp_path, self._path)
            except BaseException:
                if tmp_path is not None:
                    try:
                        os.unlink(tmp_path)
                    except OSError:
                        pass
                raise

        await asyncio.to_thread(_write)
        self._cache = session

    async def clear(self) -> None:
        self._cache = None

        def _unlink() -> None:
            if self._path.exists():
                self._path.unlink()

        await asyncio.to_thread(_unlink)


class CallbackStorage:
    """Callback-backed storage ideal for Home Assistant ConfigEntry / Store integration."""

    def __init__(
        self,
        loader: Callable[[], Awaitable[dict[str, Any] | None]],
        saver: Callable[[dict[str, Any] | None], Awaitable[None]],
    ) -> None:
        self._loader = loader
        self._saver = saver
        self._cache: SessionData | None = None

    async def load(self) -> SessionData | None:
        if self._cache is not None:
            return self._cache
        data = await self._loader()
        if data is None:
            return None
        self._cache = SessionData.from_dict(data)
        return self._cache

    async def save(self, session: SessionData) -> None:
        await self._saver(session.to_dict())
        self._cache = session

    async def clear(self) -> None:
        self._cache = None
        await self._saver(None)
