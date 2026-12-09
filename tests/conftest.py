"""Shared test helpers for mocking aiohttp.ClientSession without version-fragile monkeypatching."""

from __future__ import annotations

import json
from collections import deque
from dataclasses import dataclass
from typing import Any

import aiohttp


@dataclass
class MockRoute:
    method: str
    url: str
    status: int = 200
    payload: Any = None
    body: str = ""


class MockResponse:
    def __init__(self, status: int, payload: Any = None, body: str = "", url: str = "") -> None:
        self.status = status
        self._payload = payload
        self._body = body if payload is None else json.dumps(payload)
        self._url = url

    async def __aenter__(self) -> MockResponse:
        return self

    async def __aexit__(self, *_: object) -> None:
        return None

    async def text(self) -> str:
        return self._body

    async def json(self, content_type: str | None = None) -> Any:
        if self._payload is not None:
            return self._payload
        return json.loads(self._body)

    def raise_for_status(self) -> None:
        if self.status >= 400:
            raise aiohttp.ClientResponseError(
                request_info=None,  # type: ignore[arg-type]
                history=(),
                status=self.status,
                message=f"HTTP {self.status}",
            )


class MockHttpSession:
    """Minimal async aiohttp.ClientSession mock."""

    def __init__(self) -> None:
        self.closed = False
        self._routes: deque[MockRoute] = deque()
        self.requests: list[tuple[str, str]] = []

    def add(
        self,
        method: str,
        url: str,
        *,
        status: int = 200,
        payload: Any = None,
        body: str = "",
    ) -> None:
        self._routes.append(MockRoute(method.upper(), url, status=status, payload=payload, body=body))

    def get(self, url: str, **kwargs: Any) -> MockResponse:
        return self.request("GET", url, **kwargs)

    def post(self, url: str, **kwargs: Any) -> MockResponse:
        return self.request("POST", url, **kwargs)

    def request(self, method: str, url: str, **kwargs: Any) -> MockResponse:
        method_u = method.upper()
        self.requests.append((method_u, url))
        for idx, route in enumerate(self._routes):
            if route.method == method_u and route.url == url:
                del self._routes[idx]
                return MockResponse(route.status, payload=route.payload, body=route.body, url=url)
        raise AssertionError(f"Unexpected HTTP request: {method_u} {url}")

    async def close(self) -> None:
        self.closed = True
