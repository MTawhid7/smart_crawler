"""The policy gate: one place that decides whether a page request may be made.

Implements the "RFC-only" policy of ADR 0008:

- the request class is decided by the system; a burst of user-initiated
  requests to one host is treated as autonomous (the loophole guard);
- robots.txt rules apply to autonomous requests only;
- explicit AI-usage signals apply to every request (ADR 0016);
- every allowed request waits for its host's rate limit (and, when
  autonomous, its crawl-delay);
- every decision, allowed or denied, is stored before anything else happens.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime

from smart_crawler.domain import (
    AiSignals,
    DenyReason,
    PolicyDecision,
    RequestClass,
    RobotsStatus,
    RobotsVerdict,
    host_of,
    new_id,
)
from smart_crawler.policy.robots import RobotsCache
from smart_crawler.storage import Store

Clock = Callable[[], float]
Sleep = Callable[[float], Awaitable[None]]


class RateLimiter:
    """Spaces request starts to the same host by a minimum interval."""

    def __init__(self, *, clock: Clock, sleep: Sleep, min_interval_s: float = 1.0) -> None:
        self._clock = clock
        self._sleep = sleep
        self._min_interval_s = min_interval_s
        self._last_start: dict[str, float] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def wait(self, host: str, delay_s: float = 0.0) -> None:
        async with self._locks.setdefault(host, asyncio.Lock()):
            interval = max(self._min_interval_s, delay_s)
            last = self._last_start.get(host)
            if last is not None:
                remaining = last + interval - self._clock()
                if remaining > 0:
                    await self._sleep(remaining)
            self._last_start[host] = self._clock()


class BurstGuard:
    """Treats more than `threshold` user-initiated requests to a host in a window as autonomous.

    Without it, a caller could turn one-off fetches, which skip robots.txt,
    into a crawl simply by calling fetch() in a loop.
    """

    def __init__(self, *, clock: Clock, threshold: int = 10, window_s: float = 600.0) -> None:
        self._clock = clock
        self._threshold = threshold
        self._window_s = window_s
        self._events: dict[str, deque[float]] = {}

    def classify(self, host: str, requested: RequestClass) -> RequestClass:
        if requested is not RequestClass.USER_INITIATED:
            return requested
        now = self._clock()
        events = self._events.setdefault(host, deque())
        while events and events[0] <= now - self._window_s:
            events.popleft()
        events.append(now)
        return RequestClass.AUTONOMOUS if len(events) > self._threshold else requested


class PolicyDenied(Exception):
    def __init__(self, decision: PolicyDecision) -> None:
        reason = decision.reason.value if decision.reason else "denied"
        detail = f" ({decision.detail})" if decision.detail else ""
        super().__init__(f"{reason}: {decision.url}{detail}")
        self.decision = decision


class PolicyGate:
    def __init__(
        self,
        robots: RobotsCache,
        store: Store,
        *,
        clock: Clock,
        limiter: RateLimiter,
        burst: BurstGuard,
        max_crawl_delay_s: float = 30.0,
    ) -> None:
        self._robots = robots
        self._store = store
        self._clock = clock
        self._limiter = limiter
        self._burst = burst
        self._max_crawl_delay_s = max_crawl_delay_s

    async def authorize(
        self, url: str, requested: RequestClass, *, hop: bool = False
    ) -> PolicyDecision:
        """Decide, record, and (if allowed) wait for the rate limit; raise PolicyDenied if not.

        Redirect hops pass hop=True: they continue one request, so they keep
        its class and do not count toward the loophole guard.
        """
        host = host_of(url)
        effective = requested if hop else self._burst.classify(host, requested)
        autonomous = effective is RequestClass.AUTONOMOUS
        robots = await self._robots.get(url)
        robots_file = robots.file
        signals = robots_file.signals_for(url) if robots_file is not None else AiSignals()
        if robots_file is not None:
            robots_allows = robots_file.can_fetch(url)
        else:
            robots_allows = robots.status is not RobotsStatus.UNREACHABLE
        crawl_delay = robots_file.crawl_delay() if robots_file is not None else None

        reason: DenyReason | None = None
        detail = ""
        if signals.denies_ai_input():
            reason = DenyReason.AI_SIGNAL
            detail = "AI-usage signal from " + ", ".join(signals.sources)
        elif autonomous and robots.status is RobotsStatus.UNREACHABLE:
            reason = DenyReason.ROBOTS_UNREACHABLE
            detail = f"{robots.robots_url} could not be fetched; retry later"
        elif autonomous and not robots_allows:
            reason = DenyReason.ROBOTS_DISALLOW
        elif autonomous and crawl_delay is not None and crawl_delay > self._max_crawl_delay_s:
            reason = DenyReason.CRAWL_DELAY_TOO_LONG
            detail = f"crawl-delay {crawl_delay}s exceeds {self._max_crawl_delay_s}s"

        decision = PolicyDecision(
            id=new_id(),
            decided_at=datetime.now(UTC),
            url=url,
            requested_class=requested,
            effective_class=effective,
            allowed=reason is None,
            reason=reason,
            detail=detail,
            robots=RobotsVerdict(
                robots_url=robots.robots_url,
                status=robots.status,
                snapshot_id=robots.snapshot_id,
                applied=autonomous,
                allowed=robots_allows,
                crawl_delay=crawl_delay,
            ),
            signals=signals,
        )
        await self._store.save_decision(decision)
        if reason is not None:
            raise PolicyDenied(decision)
        delay = crawl_delay if autonomous and crawl_delay is not None else 0.0
        await self._limiter.wait(host, delay)
        return decision

    async def record_unsafe(self, url: str, requested: RequestClass, detail: str) -> PolicyDecision:
        """Record a request the network guard stopped (a non-public address)."""
        decision = PolicyDecision(
            id=new_id(),
            decided_at=datetime.now(UTC),
            url=url,
            requested_class=requested,
            effective_class=requested,
            allowed=False,
            reason=DenyReason.UNSAFE_TARGET,
            detail=detail,
            robots=None,
            signals=AiSignals(),
        )
        await self._store.save_decision(decision)
        return decision
