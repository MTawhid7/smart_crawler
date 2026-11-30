from pathlib import Path

import httpx
import pytest

from smart_crawler.domain import RobotsStatus
from smart_crawler.fetch.http import HttpFetcher
from smart_crawler.policy.robots import ROBOTS_MAX_BYTES, RobotsCache, RobotsFile
from smart_crawler.storage import Store

UA = "SmartCrawler/0.1.0 (+https://github.com/example-org/smart-crawler)"
ROBOTS = "https://site.test/robots.txt"


# --- parsing ---------------------------------------------------------------


def test_our_group_takes_precedence_over_star() -> None:
    robots = RobotsFile.parse(
        "User-agent: *\nDisallow: /private/\n\nUser-agent: SmartCrawler\nDisallow: /nobots/\n"
    )
    assert robots.can_fetch("https://site.test/private/x") is True
    assert robots.can_fetch("https://site.test/nobots/a") is False


def test_groups_for_other_bots_are_not_applied() -> None:
    robots = RobotsFile.parse("User-agent: GPTBot\nDisallow: /\n")
    assert robots.can_fetch("https://site.test/anything") is True


def test_crawl_delay_from_star_group() -> None:
    assert RobotsFile.parse("User-agent: *\nCrawl-delay: 2\n").crawl_delay() == 2.0


def test_signals_fall_back_to_star_group() -> None:
    robots = RobotsFile.parse(
        "User-agent: *\nContent-Signal: ai-input=no\n\nUser-agent: SmartCrawler\nDisallow: /x\n"
    )
    assert robots.signals_for("https://site.test/page").denies_ai_input() is True


def test_content_usage_is_path_scoped() -> None:
    robots = RobotsFile.parse(
        "User-agent: *\nContent-Usage: ai-use=n\nContent-Usage: /ai-ok/ ai-use=y\n"
    )
    assert robots.signals_for("https://site.test/ai-ok/p").content_usage == {"ai-use": True}
    assert robots.signals_for("https://site.test/other").content_usage == {"ai-use": False}


def test_bom_and_crlf() -> None:
    robots = RobotsFile.parse("﻿User-agent: *\r\nDisallow: /x\r\n")
    assert robots.can_fetch("https://site.test/x/y") is False


def test_html_served_as_robots_allows_all() -> None:
    robots = RobotsFile.parse("<html><body>Not found</body></html>")
    assert robots.can_fetch("https://site.test/anything") is True
    signals = robots.signals_for("https://site.test/anything")
    assert signals.content_signal == {}
    assert signals.content_usage == {}


# --- fetching and caching --------------------------------------------------


@pytest.fixture
async def store(tmp_path: Path):  # type: ignore[no-untyped-def]
    store = Store.open(tmp_path / "store")
    yield store
    await store.close()


def cache_for(transport: httpx.MockTransport, resolver, store: Store, clock) -> RobotsCache:  # type: ignore[no-untyped-def]
    fetcher = HttpFetcher(UA, transport=transport, resolver=resolver, verify_peer=False)
    return RobotsCache(fetcher, store, clock=clock)


async def test_parsed_robots_is_stored_as_snapshot(site, public_resolver, store, clock) -> None:
    transport = site({ROBOTS: httpx.Response(200, text="User-agent: *\nDisallow: /x\n")})
    result = await cache_for(transport, public_resolver, store, clock).get("https://site.test/a")
    assert result.status is RobotsStatus.PARSED
    assert result.file is not None
    assert result.snapshot_id is not None
    assert (await store.get_snapshot(result.snapshot_id)).kind == "robots"


async def test_404_is_unavailable(site, public_resolver, store, clock) -> None:
    transport = site({})
    result = await cache_for(transport, public_resolver, store, clock).get("https://site.test/a")
    assert result.status is RobotsStatus.UNAVAILABLE
    assert result.file is None


async def test_503_and_network_error_are_unreachable(site, public_resolver, store, clock) -> None:
    transport = site({ROBOTS: httpx.Response(503, text="busy")})
    result = await cache_for(transport, public_resolver, store, clock).get("https://site.test/a")
    assert result.status is RobotsStatus.UNREACHABLE

    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    transport = site({"https://other.test/robots.txt": fail})
    result = await cache_for(transport, public_resolver, store, clock).get("https://other.test/a")
    assert result.status is RobotsStatus.UNREACHABLE


async def test_more_than_five_redirects_is_unavailable(site, public_resolver, store, clock) -> None:
    routes: dict[str, httpx.Response] = {
        ROBOTS: httpx.Response(301, headers={"Location": "/r1"}),
    }
    for n in range(1, 7):
        routes[f"https://site.test/r{n}"] = httpx.Response(301, headers={"Location": f"/r{n + 1}"})
    transport = site(routes)
    result = await cache_for(transport, public_resolver, store, clock).get("https://site.test/a")
    assert result.status is RobotsStatus.UNAVAILABLE


async def test_only_first_500_kib_is_parsed(site, public_resolver, store, clock) -> None:
    padding = "# padding line\n" * (ROBOTS_MAX_BYTES // 15 + 10)
    text = "User-agent: *\n" + padding + "Disallow: /late/\n"
    transport = site({ROBOTS: httpx.Response(200, text=text)})
    result = await cache_for(transport, public_resolver, store, clock).get("https://site.test/a")
    assert result.file is not None
    assert result.file.can_fetch("https://site.test/late/x") is True
    assert result.snapshot_id is not None
    assert (await store.get_snapshot(result.snapshot_id)).truncated is True


async def test_results_are_cached_per_origin(site, public_resolver, store, clock) -> None:
    transport = site({ROBOTS: httpx.Response(200, text="User-agent: *\nDisallow:\n")})
    cache = cache_for(transport, public_resolver, store, clock)
    await cache.get("https://site.test/a")
    await cache.get("https://site.test/b")
    assert transport.paths.count("/robots.txt") == 1
    clock.advance(86401)
    await cache.get("https://site.test/c")
    assert transport.paths.count("/robots.txt") == 2


async def test_unreachable_is_cached_briefly(site, public_resolver, store, clock) -> None:
    transport = site({ROBOTS: httpx.Response(503, text="busy")})
    cache = cache_for(transport, public_resolver, store, clock)
    await cache.get("https://site.test/a")
    await cache.get("https://site.test/b")
    assert transport.paths.count("/robots.txt") == 1
    clock.advance(301)
    await cache.get("https://site.test/c")
    assert transport.paths.count("/robots.txt") == 2


def test_signal_paths_use_robots_wildcards() -> None:
    robots = RobotsFile.parse(
        "User-agent: *\nContent-Usage: /*.pdf$ ai-use=n\nContent-Usage: /docs/*/draft ai-use=n\n"
    )
    assert robots.signals_for("https://site.test/papers/a.pdf").content_usage == {"ai-use": False}
    assert robots.signals_for("https://site.test/papers/a.pdf?x=1").content_usage == {}
    assert robots.signals_for("https://site.test/docs/v2/draft-1").content_usage == {
        "ai-use": False
    }
    assert robots.signals_for("https://site.test/docs/final").content_usage == {}


def test_signal_paths_compare_percent_escapes_case_insensitively() -> None:
    robots = RobotsFile.parse("User-agent: *\nContent-Usage: /caf%c3%a9/ ai-use=n\n")
    assert robots.signals_for("https://site.test/caf%C3%A9/menu").content_usage == {"ai-use": False}


async def test_429_is_unreachable(site, public_resolver, store, clock) -> None:
    transport = site({ROBOTS: httpx.Response(429, text="slow down")})
    result = await cache_for(transport, public_resolver, store, clock).get("https://site.test/a")
    assert result.status is RobotsStatus.UNREACHABLE


async def test_malformed_robots_redirect_is_unreachable(
    site, public_resolver, store, clock
) -> None:
    transport = site({ROBOTS: httpx.Response(301, headers={"Location": "http://[evil/"})})
    result = await cache_for(transport, public_resolver, store, clock).get("https://site.test/a")
    assert result.status is RobotsStatus.UNREACHABLE
