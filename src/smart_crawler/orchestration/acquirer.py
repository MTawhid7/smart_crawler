"""The Acquirer: Smart Crawler's Python API.

Milestone 1A provides `fetch`: one user-initiated request, end to end, with a
policy decision, a stored snapshot and a stored document. The other
operations (`extract`, `ingest`, `watch`, `research`) arrive in later
milestones on the same parts.
"""

from __future__ import annotations

import asyncio
import hashlib
import time
from types import TracebackType

import httpx

from smart_crawler.domain import (
    Document,
    FetchTier,
    PolicyDecision,
    RequestClass,
    Snapshot,
    new_id,
    normalize_url,
)
from smart_crawler.fetch.http import FetchError, HttpFetcher
from smart_crawler.policy.gate import (
    BurstGuard,
    Clock,
    PolicyDenied,
    PolicyGate,
    RateLimiter,
    Sleep,
)
from smart_crawler.policy.network import Resolver, UnsafeTarget, system_resolver
from smart_crawler.policy.robots import RobotsCache
from smart_crawler.process.document import build_document
from smart_crawler.settings import Settings, user_agent
from smart_crawler.storage import Store


class FetchFailed(Exception):
    """The request was allowed but did not produce a response."""

    def __init__(self, reason: str, url: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {url}" + (f" ({detail})" if detail else ""))
        self.reason = reason
        self.url = url


class Acquirer:
    def __init__(self, store: Store, fetcher: HttpFetcher, gate: PolicyGate) -> None:
        self._store = store
        self._fetcher = fetcher
        self._gate = gate

    @classmethod
    async def open(
        cls,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        resolver: Resolver | None = None,
        verify_peer: bool = True,
        clock: Clock = time.time,
        sleep: Sleep = asyncio.sleep,
    ) -> Acquirer:
        """Open the store and wire the pipeline. Production code passes only settings.

        The keyword arguments are test seams: an in-process transport, a fake
        resolver, a fake clock. Without a contact URL this raises ConfigError
        before anything is created.
        """
        agent = user_agent(settings)
        store = Store.open(settings.data_dir)
        fetcher = HttpFetcher(
            agent,
            transport=transport,
            resolver=resolver or system_resolver,
            verify_peer=verify_peer,
        )
        gate = PolicyGate(
            RobotsCache(fetcher, store, clock=clock),
            store,
            clock=clock,
            limiter=RateLimiter(clock=clock, sleep=sleep, history=store.last_admission),
            burst=BurstGuard(),
        )
        return cls(store, fetcher, gate)

    @property
    def store(self) -> Store:
        return self._store

    @property
    def fetcher(self) -> HttpFetcher:
        return self._fetcher

    async def fetch(self, url: str) -> Document:
        """Fetch one URL the caller supplied (a user-initiated request) and return its Document.

        Raises InvalidUrl, PolicyDenied (nothing fetched, the decision is stored)
        or FetchFailed.
        """
        target = normalize_url(url)
        decision = await self._gate.authorize(target, RequestClass.USER_INITIATED)
        latest: list[PolicyDecision] = [decision]

        async def authorize_hop(next_url: str) -> None:
            latest.append(await self._gate.authorize(next_url, decision.effective_class, hop=True))

        try:
            raw = await self._fetcher.get(target, on_redirect=authorize_hop)
        except UnsafeTarget as exc:
            denied = await self._gate.record_unsafe(target, decision.effective_class, str(exc))
            raise PolicyDenied(denied) from exc
        except FetchError as exc:
            raise FetchFailed(exc.reason, target, exc.detail) from exc

        snapshot = Snapshot(
            id=new_id(),
            kind="page",
            request_url=raw.request_url,
            final_url=raw.final_url,
            redirects=raw.redirects,
            status=raw.status,
            headers=raw.headers,
            content_type=raw.content_type,
            fetched_at=raw.fetched_at,
            tier=FetchTier.HTTP,
            request_class=decision.effective_class,
            decision_id=latest[-1].id,  # the decision that allowed the URL whose bytes these are
            body_sha256=hashlib.sha256(raw.body).hexdigest(),
            body_size=len(raw.body),
            truncated=raw.truncated,
        )
        await self._store.save_snapshot(snapshot, raw.body)
        document = build_document(snapshot, raw.body)
        await self._store.save_document(document)
        return document

    async def aclose(self) -> None:
        await self._fetcher.aclose()
        await self._store.close()

    async def __aenter__(self) -> Acquirer:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()
