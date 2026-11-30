"""Evaluation fixtures: every HTTP exchange of one recorded fetch, byte for byte.

A fixture directory holds `fixture.json` (the exchanges, in order) and one body
file per exchange. Bodies are stored as the server sent them, still
content-encoded, so replay runs the real fetcher and decoder.

RecordingTransport wraps a real transport while recording; ReplayTransport
serves a fixture back. Both are httpx transports, so the Acquirer, the policy
gate and processing run unchanged in either mode.
"""

from __future__ import annotations

import shutil
import uuid
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict

FIXTURE_FILE = "fixture.json"
RECORDING_MAX_BODY = 12 * 2**20  # above the fetcher's 10 MiB page cap, so its overflow still shows

# Fixtures are published, so they keep only the response headers that replay
# and processing use. Everything else is dropped: cookies (some carry a
# location), headers that echo the client's address, and tracking ids.
KEPT_HEADERS = frozenset(
    [
        "age",
        "cache-control",
        "cf-mitigated",
        "content-disposition",
        "content-encoding",
        "content-language",
        "content-length",
        "content-type",
        "content-usage",
        "date",
        "etag",
        "expires",
        "last-modified",
        "link",
        "location",
        "refresh",
        "retry-after",
        "server",
        "vary",
        "x-robots-tag",
    ]
)


def replay_headers(headers: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The headers a fixture keeps, in their original order."""
    return [(name, value) for name, value in headers if name.lower() in KEPT_HEADERS]


class Exchange(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    url: str
    status: int
    headers: list[tuple[str, str]]
    body: str  # file name, relative to the fixture directory


class Fixture(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    case_id: str
    recorded_at: datetime | None
    user_agent: str | None
    exchanges: list[Exchange]


@dataclass(frozen=True)
class RecordedExchange:
    url: str
    status: int
    headers: list[tuple[str, str]]
    body: bytes  # raw, still content-encoded


def read_fixture(directory: Path) -> Fixture:
    return Fixture.model_validate_json((directory / FIXTURE_FILE).read_text(encoding="utf-8"))


def fixture_body(directory: Path, exchange: Exchange) -> bytes:
    return (directory / exchange.body).read_bytes()


def write_fixture(
    directory: Path,
    case_id: str,
    recorded: list[RecordedExchange],
    *,
    user_agent: str,
    recorded_at: datetime,
) -> None:
    """Write a fixture, replacing any earlier one only once the new one is complete."""
    staging = directory.with_name(f".{directory.name}.{uuid.uuid4().hex}.tmp")
    staging.mkdir(parents=True)
    try:
        exchanges = []
        for number, item in enumerate(recorded, start=1):
            if not isinstance(item.body, bytes):
                raise TypeError(f"exchange {item.url}: body must be bytes")
            name = f"{number:03d}.bin"
            (staging / name).write_bytes(item.body)
            exchanges.append(
                Exchange(
                    url=item.url,
                    status=item.status,
                    headers=replay_headers(item.headers),
                    body=name,
                )
            )
        fixture = Fixture(
            case_id=case_id, recorded_at=recorded_at, user_agent=user_agent, exchanges=exchanges
        )
        (staging / FIXTURE_FILE).write_text(fixture.model_dump_json(indent=2) + "\n")
        retired = directory.with_name(f".{directory.name}.{uuid.uuid4().hex}.old")
        if directory.exists():
            directory.rename(retired)
        staging.rename(directory)
        shutil.rmtree(retired, ignore_errors=True)
    finally:
        shutil.rmtree(staging, ignore_errors=True)


class _RecordedPeer:
    """Stands in for the network stream once the recorded body has been read.

    The fetcher's backstop peer check asks the response's network stream for the
    connected address. The real stream may be closed by then, so the address is
    captured before the body is read and answered from here.
    """

    def __init__(self, server_addr: Any) -> None:
        self._server_addr = server_addr

    def get_extra_info(self, name: str) -> Any:
        return self._server_addr if name == "server_addr" else None


class RecordingTransport(httpx.AsyncBaseTransport):
    """Passes requests to a real transport and records every exchange."""

    def __init__(self, inner: httpx.AsyncBaseTransport, *, max_body: int = RECORDING_MAX_BODY):
        self._inner = inner
        self._max_body = max_body
        self.exchanges: list[RecordedExchange] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        response = await self._inner.handle_async_request(request)
        stream = response.extensions.get("network_stream")
        server_addr = stream.get_extra_info("server_addr") if stream is not None else None
        chunks: list[bytes] = []
        size = 0
        try:
            async for chunk in response.stream:  # type: ignore[union-attr]
                chunks.append(chunk)
                size += len(chunk)
                if size > self._max_body:
                    break
        finally:
            await response.aclose()
        body = b"".join(chunks)[: self._max_body + 1]
        headers = [
            (name.decode("latin-1").lower(), value.decode("latin-1"))
            for name, value in response.headers.raw
        ]
        self.exchanges.append(
            RecordedExchange(str(request.url), response.status_code, headers, body)
        )
        extensions = dict(response.extensions)
        if stream is not None:
            extensions["network_stream"] = _RecordedPeer(server_addr)
        return httpx.Response(
            response.status_code,
            headers=response.headers.raw,
            stream=httpx.ByteStream(body),
            extensions=extensions,
        )

    async def aclose(self) -> None:
        await self._inner.aclose()


class ReplayTransport(httpx.AsyncBaseTransport):
    """Serves a recorded fixture by exact URL; anything else is a counted miss."""

    def __init__(self, directory: Path) -> None:
        fixture = read_fixture(directory)
        self._routes: dict[str, tuple[Exchange, bytes]] = {}
        for exchange in fixture.exchanges:
            self._routes.setdefault(exchange.url, (exchange, fixture_body(directory, exchange)))
        self.misses: list[str] = []

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        found = self._routes.get(url)
        if found is None:
            self.misses.append(url)
            return httpx.Response(
                404,
                headers=[("content-type", "text/plain")],
                stream=httpx.ByteStream(b"not recorded"),
            )
        exchange, body = found
        return httpx.Response(
            exchange.status, headers=exchange.headers, stream=httpx.ByteStream(body)
        )
