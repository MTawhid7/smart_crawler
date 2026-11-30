"""Tier-1 fetching over plain HTTP (ADR 0006).

Every request Smart Crawler makes goes through HttpFetcher, which enforces:

- the honest user agent;
- the network guard, before each connection (DNS) and after it (peer address);
- manual redirects, each hop normalized, checked and offered to a hook (the
  policy gate) before it is requested;
- a cap on the decompressed body size, enforced while decompressing in
  bounded steps, and a total time limit.
"""

from __future__ import annotations

import asyncio
import zlib
from collections.abc import Awaitable, Callable, Iterator
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Literal
from urllib.parse import urljoin, urlsplit

import httpx

from smart_crawler.domain import Redirect, normalize_url
from smart_crawler.policy.network import (
    Resolver,
    UnsafeTarget,
    check_peer,
    resolve_public,
    system_resolver,
)

ACCEPT = "text/html,application/xhtml+xml;q=0.9,text/plain;q=0.8,*/*;q=0.5"
ACCEPT_ENCODING = "gzip, deflate"
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}
_DECODE_STEP = 64 * 1024  # most bytes one decompression step may produce

FetchErrorReason = Literal[
    "network",
    "timeout",
    "too_large",
    "too_many_redirects",
    "bad_redirect",
    "unsupported_encoding",
]
RedirectHook = Callable[[str], Awaitable[None]]


@dataclass(frozen=True)
class Limits:
    max_body_bytes: int = 10 * 2**20
    connect_timeout: float = 10.0
    read_timeout: float = 30.0
    total_timeout: float = 60.0
    max_redirects: int = 10


@dataclass(frozen=True)
class RawResponse:
    request_url: str
    final_url: str
    status: int
    headers: list[tuple[str, str]]
    content_type: str | None
    body: bytes
    redirects: list[Redirect]
    fetched_at: datetime
    truncated: bool


class FetchError(Exception):
    def __init__(self, reason: FetchErrorReason, detail: str) -> None:
        super().__init__(f"{reason}: {detail}")
        self.reason: FetchErrorReason = reason
        self.detail = detail


class _BodyDecoder:
    """Decompresses a body in bounded steps, so a compression bomb cannot exhaust memory.

    httpx's own decoders inflate a whole network chunk at once, through every
    listed coding: a few hundred bytes of stacked gzip can expand to hundreds
    of megabytes before any size check runs. Here each step yields at most
    _DECODE_STEP bytes, and only one coding (gzip or deflate) is accepted,
    which is all Accept-Encoding asks for.
    """

    def __init__(self, content_encoding: str | None, url: str) -> None:
        codings = [c.strip().lower() for c in (content_encoding or "").split(",") if c.strip()]
        codings = [c for c in codings if c != "identity"]
        if len(codings) > 1:
            raise FetchError("unsupported_encoding", f"{url}: stacked content codings {codings}")
        self._coding = codings[0] if codings else None
        if self._coding not in (None, "gzip", "x-gzip", "deflate"):
            raise FetchError("unsupported_encoding", f"{url}: content coding {self._coding!r}")
        self._url = url
        self._inflater: Any = (
            zlib.decompressobj(16 + zlib.MAX_WBITS) if self._coding in ("gzip", "x-gzip") else None
        )

    def feed(self, data: bytes) -> Iterator[bytes]:
        if self._coding is None:
            yield data
            return
        if (
            self._inflater is None
        ):  # deflate: zlib-wrapped as specified, or raw as some servers send
            wrapped = len(data) >= 2 and data[0] & 0x0F == 8 and (data[0] * 256 + data[1]) % 31 == 0
            self._inflater = zlib.decompressobj(zlib.MAX_WBITS if wrapped else -zlib.MAX_WBITS)
        pending = data
        try:
            while pending:
                piece = self._inflater.decompress(pending, _DECODE_STEP)
                pending = self._inflater.unconsumed_tail
                if piece:
                    yield piece
                elif not pending:
                    break
        except zlib.error as exc:
            raise FetchError("network", f"{self._url}: invalid compressed body: {exc}") from exc

    def flush(self) -> bytes:
        if self._inflater is None:
            return b""
        try:
            return bytes(self._inflater.flush(_DECODE_STEP))
        except zlib.error as exc:
            raise FetchError("network", f"{self._url}: invalid compressed body: {exc}") from exc


async def _check_connected_peer(event: str, info: dict[str, Any]) -> None:
    """httpcore trace hook: check the address right after the TCP connection opens.

    Raising here aborts before TLS and before any request bytes are sent, so a
    host name that resolves differently at connect time (DNS rebinding) never
    receives our request.
    """
    if event != "connection.connect_tcp.complete":
        return
    stream = info.get("return_value")
    try:
        check_peer(stream.get_extra_info("server_addr") if stream is not None else None)
    except UnsafeTarget:
        if stream is not None:
            await stream.aclose()
        raise


class HttpFetcher:
    def __init__(
        self,
        user_agent: str,
        *,
        limits: Limits = Limits(),
        transport: httpx.AsyncBaseTransport | None = None,
        resolver: Resolver = system_resolver,
        verify_peer: bool = True,
    ) -> None:
        self._limits = limits
        self._resolver = resolver
        self._verify_peer = verify_peer
        self._client = httpx.AsyncClient(
            transport=transport,
            follow_redirects=False,
            trust_env=False,  # no proxies from the environment: the peer check must see the server
            timeout=httpx.Timeout(limits.read_timeout, connect=limits.connect_timeout),
            headers={
                "User-Agent": user_agent,
                "Accept": ACCEPT,
                "Accept-Encoding": ACCEPT_ENCODING,
            },
        )

    @property
    def verify_peer(self) -> bool:
        return self._verify_peer

    async def aclose(self) -> None:
        await self._client.aclose()

    async def get(
        self,
        url: str,
        *,
        max_bytes: int | None = None,
        overflow: Literal["error", "truncate"] = "error",
        max_redirects: int | None = None,
        on_redirect: RedirectHook | None = None,
    ) -> RawResponse:
        limit = self._limits.max_body_bytes if max_bytes is None else max_bytes
        hops = self._limits.max_redirects if max_redirects is None else max_redirects
        try:
            async with asyncio.timeout(self._limits.total_timeout):
                return await self._get(url, limit, overflow, hops, on_redirect)
        except TimeoutError as exc:
            raise FetchError(
                "timeout", f"{url} took longer than {self._limits.total_timeout}s"
            ) from exc

    async def _check_target(self, url: str) -> None:
        parts = urlsplit(url)
        port = parts.port or (443 if parts.scheme == "https" else 80)
        try:
            await resolve_public(parts.hostname or "", port, self._resolver)
        except OSError as exc:
            raise FetchError("network", f"cannot resolve {parts.hostname}: {exc}") from exc

    async def _get(
        self,
        url: str,
        limit: int,
        overflow: Literal["error", "truncate"],
        hops: int,
        on_redirect: RedirectHook | None,
    ) -> RawResponse:
        request_url = current = normalize_url(url)
        redirects: list[Redirect] = []
        await self._check_target(current)
        while True:
            try:
                extensions = {"trace": _check_connected_peer} if self._verify_peer else None
                response = await self._client.send(
                    self._client.build_request("GET", current, extensions=extensions),
                    stream=True,
                )
            except httpx.TimeoutException as exc:
                raise FetchError("timeout", f"{current}: {exc}") from exc
            except httpx.HTTPError as exc:
                raise FetchError("network", f"{current}: {exc}") from exc
            try:
                if self._verify_peer:  # backstop: the connect-time hook ran already
                    stream = response.extensions.get("network_stream")
                    check_peer(stream.get_extra_info("server_addr") if stream is not None else None)
                location = response.headers.get("location")
                if response.status_code in _REDIRECT_STATUSES and location:
                    redirects.append(Redirect(url=current, status=response.status_code))
                    if len(redirects) > hops:
                        raise FetchError(
                            "too_many_redirects", f"more than {hops} from {request_url}"
                        )
                    try:
                        next_url = normalize_url(urljoin(current, location))
                    except ValueError as exc:  # InvalidUrl, or urljoin rejecting the Location
                        raise FetchError("bad_redirect", f"{current} -> {location}: {exc}") from exc
                    await self._check_target(next_url)
                    if on_redirect is not None:
                        await on_redirect(next_url)
                    current = next_url
                    continue
                fetched_at = datetime.now(UTC)
                body, truncated = await self._read_body(response, current, limit, overflow)
                return RawResponse(
                    request_url=request_url,
                    final_url=current,
                    status=response.status_code,
                    headers=[
                        (name.decode("latin-1").lower(), value.decode("latin-1"))
                        for name, value in response.headers.raw
                    ],
                    content_type=response.headers.get("content-type"),
                    body=body,
                    redirects=redirects,
                    fetched_at=fetched_at,
                    truncated=truncated,
                )
            finally:
                await response.aclose()

    @staticmethod
    async def _read_body(
        response: httpx.Response, url: str, limit: int, overflow: Literal["error", "truncate"]
    ) -> tuple[bytes, bool]:
        """Read the decompressed body, enforcing the size cap as bytes arrive."""
        if response.is_stream_consumed:
            # Only an in-process transport (tests, fixture replay) returns a response
            # that is already read and decoded; real responses arrive as streams.
            content = response.content
            if len(content) > limit:
                if overflow == "error":
                    raise FetchError("too_large", f"{url} is larger than {limit} bytes")
                return content[:limit], True
            return content, False
        decoder = _BodyDecoder(response.headers.get("content-encoding"), url)
        chunks: list[bytes] = []
        size = 0

        def add(piece: bytes) -> bool:
            """Append a decoded piece; return True when the cap truncated the body."""
            nonlocal size
            if size + len(piece) > limit:
                if overflow == "error":
                    raise FetchError("too_large", f"{url} is larger than {limit} bytes")
                chunks.append(piece[: limit - size])
                return True
            chunks.append(piece)
            size += len(piece)
            return False

        try:
            async for raw in response.aiter_raw():
                for piece in decoder.feed(raw):
                    if add(piece):
                        return b"".join(chunks), True
        except httpx.TimeoutException as exc:
            raise FetchError("timeout", f"{url}: {exc}") from exc
        except httpx.HTTPError as exc:
            raise FetchError("network", f"{url}: {exc}") from exc
        if add(decoder.flush()):
            return b"".join(chunks), True
        return b"".join(chunks), False
