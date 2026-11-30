"""robots.txt (RFC 9309): fetching, status rules, caching, and AI-usage signals.

Protego evaluates Allow/Disallow and Crawl-delay for our product token. It
ignores lines it does not know, so the AI-usage signal lines (Content-Signal,
Content-Usage) are read by our own group scanner, using the same group
selection: our token's group if there is one, else ``*`` (ADR 0016).
"""

from __future__ import annotations

import asyncio
import hashlib
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import quote, urlsplit

from protego import Protego

from smart_crawler.domain import (
    AiSignals,
    FetchTier,
    RequestClass,
    RobotsStatus,
    Snapshot,
    new_id,
    origin,
    robots_url,
)
from smart_crawler.fetch.http import FetchError, HttpFetcher
from smart_crawler.policy.network import UnsafeTarget
from smart_crawler.policy.signals import combine, parse_content_signal, parse_content_usage
from smart_crawler.settings import BOT_TOKEN
from smart_crawler.storage import Store

ROBOTS_MAX_BYTES = 500 * 1024  # RFC 9309 §2.5: parse at least 500 KiB
ROBOTS_MAX_REDIRECTS = 5  # RFC 9309 §2.3.1.2
_SIGNAL_FIELDS: tuple[tuple[str, Literal["content_signal", "content_usage"], str], ...] = (
    ("content-signal", "content_signal", "robots:Content-Signal"),
    ("content-usage", "content_usage", "robots:Content-Usage"),
)


@dataclass
class _Group:
    agents: list[str] = field(default_factory=list)
    rules: list[tuple[str, str]] = field(default_factory=list)


def _scan_groups(text: str) -> list[_Group]:
    groups: list[_Group] = []
    current: _Group | None = None
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        name, sep, value = line.partition(":")
        if not sep:
            continue
        name = name.strip().lower()
        value = value.strip()
        if name == "user-agent":
            if current is None or current.rules:
                current = _Group()
                groups.append(current)
            current.agents.append(value.lower())
        elif current is not None:
            current.rules.append((name, value))
    return groups


_ESCAPE = re.compile(r"%[0-9a-fA-F]{2}")
_PATTERN_SAFE = ":/?#[]@!$&'()*+,;=%-._~"


def _canonical_escapes(text: str) -> str:
    return _ESCAPE.sub(lambda m: m.group(0).upper(), quote(text, safe=_PATTERN_SAFE))


def _pattern_matches(pattern: str, target: str) -> bool:
    """RFC 9309 §2.2.2 path matching: '*' matches any characters, a final '$' anchors."""
    anchored = pattern.endswith("$")
    body = pattern[:-1] if anchored else pattern
    regex = ".*".join(re.escape(part) for part in _canonical_escapes(body).split("*"))
    return re.match(regex + ("$" if anchored else ""), target) is not None


def _split_rule(value: str) -> tuple[str, str]:
    """Split '[/path] preferences' into (path, preferences); no path means ''."""
    if not value.startswith("/"):
        return "", value
    for index, char in enumerate(value):
        if char in (" ", "\t"):
            return value[:index], value[index:].strip()
    return value, ""


class RobotsFile:
    def __init__(self, text: str) -> None:
        self._protego = Protego.parse(text)
        groups = _scan_groups(text)
        token = BOT_TOKEN.lower()
        self._own_rules = [rule for g in groups if token in g.agents for rule in g.rules]
        self._star_rules = [rule for g in groups if "*" in g.agents for rule in g.rules]

    @classmethod
    def parse(cls, text: str) -> RobotsFile:
        return cls(text.lstrip("﻿"))

    def can_fetch(self, url: str) -> bool:
        return bool(self._protego.can_fetch(url, BOT_TOKEN))

    def crawl_delay(self) -> float | None:
        delay = self._protego.crawl_delay(BOT_TOKEN)
        return None if delay is None else float(delay)

    def signals_for(self, url: str) -> AiSignals:
        parts = urlsplit(url)
        target = _canonical_escapes(
            (parts.path or "/") + (f"?{parts.query}" if parts.query else "")
        )
        found: list[AiSignals] = []
        for rule_name, attribute, source in _SIGNAL_FIELDS:
            values = [v for name, v in self._own_rules if name == rule_name]
            if not values:
                values = [v for name, v in self._star_rules if name == rule_name]
            matching: list[tuple[int, str]] = []
            for value in values:
                path, prefs = _split_rule(value)
                # Content-Usage paths match like Allow/Disallow (aipref attach-05 §3.1).
                if not path or _pattern_matches(path, target):
                    matching.append((len(_canonical_escapes(path)), prefs))
            if not matching:
                continue
            longest = max(length for length, _ in matching)
            for length, prefs in matching:
                if length != longest:
                    continue
                if attribute == "content_signal":
                    found.append(
                        AiSignals(content_signal=parse_content_signal(prefs), sources=[source])
                    )
                else:
                    found.append(
                        AiSignals(content_usage=parse_content_usage(prefs), sources=[source])
                    )
        return combine(*found) if found else AiSignals()


@dataclass(frozen=True)
class RobotsResult:
    robots_url: str
    status: RobotsStatus
    file: RobotsFile | None
    snapshot_id: str | None


class RobotsCache:
    """Fetches, stores and caches robots.txt per origin (RFC 9309 §2.3-2.4)."""

    def __init__(
        self,
        fetcher: HttpFetcher,
        store: Store,
        *,
        clock: Callable[[], float],
        ttl_s: float = 86400.0,
        unreachable_ttl_s: float = 300.0,
    ) -> None:
        self._fetcher = fetcher
        self._store = store
        self._clock = clock
        self._ttl_s = ttl_s
        self._unreachable_ttl_s = unreachable_ttl_s
        self._cache: dict[str, tuple[float, RobotsResult]] = {}
        self._locks: dict[str, asyncio.Lock] = {}

    async def get(self, url: str) -> RobotsResult:
        key = origin(url)
        async with self._locks.setdefault(key, asyncio.Lock()):
            cached = self._cache.get(key)
            if cached is not None and cached[0] > self._clock():
                return cached[1]
            result = await self._fetch(robots_url(url))
            ttl = (
                self._unreachable_ttl_s
                if result.status is RobotsStatus.UNREACHABLE
                else self._ttl_s
            )
            self._cache[key] = (self._clock() + ttl, result)
            return result

    async def _fetch(self, url: str) -> RobotsResult:
        try:
            raw = await self._fetcher.get(
                url,
                max_bytes=ROBOTS_MAX_BYTES,
                overflow="truncate",
                max_redirects=ROBOTS_MAX_REDIRECTS,
            )
        except FetchError as exc:
            if exc.reason == "too_many_redirects":
                return RobotsResult(url, RobotsStatus.UNAVAILABLE, None, None)
            return RobotsResult(url, RobotsStatus.UNREACHABLE, None, None)
        except UnsafeTarget:
            return RobotsResult(url, RobotsStatus.UNREACHABLE, None, None)

        snapshot = Snapshot(
            id=new_id(),
            kind="robots",
            request_url=raw.request_url,
            final_url=raw.final_url,
            redirects=raw.redirects,
            status=raw.status,
            headers=raw.headers,
            content_type=raw.content_type,
            fetched_at=raw.fetched_at,
            tier=FetchTier.HTTP,
            request_class=RequestClass.AUTONOMOUS,
            decision_id=None,
            body_sha256=hashlib.sha256(raw.body).hexdigest(),
            body_size=len(raw.body),
            truncated=raw.truncated,
        )
        await self._store.save_snapshot(snapshot, raw.body)
        if 200 <= raw.status < 300:
            text = raw.body.decode("utf-8", errors="replace")
            return RobotsResult(url, RobotsStatus.PARSED, RobotsFile.parse(text), snapshot.id)
        if raw.status >= 500 or raw.status == 429:
            # 429 asks us to slow down; reading it as "no robots.txt" would do the opposite.
            return RobotsResult(url, RobotsStatus.UNREACHABLE, None, snapshot.id)
        return RobotsResult(url, RobotsStatus.UNAVAILABLE, None, snapshot.id)
