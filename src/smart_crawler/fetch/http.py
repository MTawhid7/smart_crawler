"""Tier-1 fetching over plain HTTP (ADR 0006).

Every request Smart Crawler makes goes through HttpFetcher, which enforces:

- the honest user agent;
- the network guard, before each connection (DNS) and after it (peer address);
- manual redirects, each hop normalized, checked and offered to a hook (the
  policy gate) before it is requested;
- a cap on the decompressed body size, and a total time limit.
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Literal
from urllib.parse import urljoin, urlsplit

import httpx

from smart_crawler.domain import InvalidUrl, Redirect, normalize_url
from smart_crawler.policy.network import Resolver, check_peer, resolve_public, system_resolver

ACCEPT = "text/html,application/xhtml+xml;q=0.9,text/plain;q=0.8,*/*;q=0.5"
_REDIRECT_STATUSES = {301, 302, 303, 307, 308}

FetchErrorReason = Literal["network", "timeout", "too_large", "too_many_redirects", "bad_redirect"]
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
            headers={"User-Agent": user_agent, "Accept": ACCEPT},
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
                response = await self._client.send(
                    self._client.build_request("GET", current), stream=True
                )
            except httpx.TimeoutException as exc:
                raise FetchError("timeout", f"{current}: {exc}") from exc
            except httpx.HTTPError as exc:
                raise FetchError("network", f"{current}: {exc}") from exc
            try:
                if self._verify_peer:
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
                    except InvalidUrl as exc:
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
        chunks: list[bytes] = []
        size = 0
        try:
            async for chunk in response.aiter_bytes():
                if size + len(chunk) > limit:
                    if overflow == "error":
                        raise FetchError("too_large", f"{url} is larger than {limit} bytes")
                    chunks.append(chunk[: limit - size])
                    return b"".join(chunks), True
                chunks.append(chunk)
                size += len(chunk)
        except httpx.TimeoutException as exc:
            raise FetchError("timeout", f"{url}: {exc}") from exc
        except httpx.HTTPError as exc:
            raise FetchError("network", f"{url}: {exc}") from exc
        return b"".join(chunks), False
