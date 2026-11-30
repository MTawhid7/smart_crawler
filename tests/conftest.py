"""Shared fixtures for v1 tests. Nothing here touches the network or real DNS."""

from __future__ import annotations

import inspect
from collections.abc import Awaitable, Callable, Mapping
from pathlib import Path

import httpx
import pytest

from smart_crawler.policy.network import Resolver
from smart_crawler.settings import Settings

PUBLIC_IP = "93.184.215.14"
TEST_CONTACT_URL = "https://github.com/example-org/smart-crawler"

Route = httpx.Response | Callable[[httpx.Request], httpx.Response | Awaitable[httpx.Response]]


class RecordingTransport(httpx.MockTransport):
    """Serves fixed routes by exact URL (404 otherwise) and records every request."""

    def __init__(self, routes: Mapping[str, Route]) -> None:
        self.requests: list[httpx.Request] = []
        self._routes = dict(routes)
        super().__init__(self._handle)

    async def _handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        route = self._routes.get(str(request.url))
        if route is None:
            return httpx.Response(404, text="not found")
        if isinstance(route, httpx.Response):
            # A fresh response each time, sharing the (re-iterable) byte stream.
            return httpx.Response(route.status_code, headers=route.headers.raw, stream=route.stream)
        result = route(request)
        return await result if inspect.isawaitable(result) else result

    @property
    def paths(self) -> list[str]:
        return [request.url.path for request in self.requests]


class FakeClock:
    """Seconds since the epoch, advanced only by the test (or by FakeSleep)."""

    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeSleep:
    def __init__(self, clock: FakeClock) -> None:
        self.clock = clock
        self.durations: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.durations.append(seconds)
        self.clock.advance(seconds)


@pytest.fixture
def public_resolver() -> Resolver:
    async def resolve(host: str, port: int) -> list[str]:
        return [PUBLIC_IP]

    return resolve


@pytest.fixture
def site() -> Callable[[Mapping[str, Route]], RecordingTransport]:
    return RecordingTransport


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def fake_sleep(clock: FakeClock) -> FakeSleep:
    return FakeSleep(clock)


@pytest.fixture
def test_settings(tmp_path: Path) -> Settings:
    return Settings(contact_url=TEST_CONTACT_URL, data_dir=tmp_path / "store")
