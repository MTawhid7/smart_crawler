import asyncio
import gzip
from collections.abc import AsyncIterator

import httpx
import pytest

from smart_crawler.domain import Redirect
from smart_crawler.fetch.http import FetchError, HttpFetcher, Limits
from smart_crawler.policy.network import Resolver, UnsafeTarget

UA = "SmartCrawler/0.1.0 (+https://github.com/example-org/smart-crawler)"


def redirect(location: str, status: int = 301) -> httpx.Response:
    return httpx.Response(status, headers={"Location": location})


def fetcher_for(
    transport: httpx.MockTransport, resolver: Resolver, limits: Limits | None = None
) -> HttpFetcher:
    return HttpFetcher(
        UA, transport=transport, resolver=resolver, verify_peer=False, limits=limits or Limits()
    )


async def test_sends_bot_user_agent(site, public_resolver) -> None:
    transport = site({"https://site.test/": httpx.Response(200, text="ok")})
    await fetcher_for(transport, public_resolver).get("https://site.test/")
    assert transport.requests[0].headers["User-Agent"] == UA


async def test_follows_redirects_and_records_chain(site, public_resolver) -> None:
    transport = site(
        {
            "https://site.test/a": redirect("/b", 301),
            "https://site.test/b": redirect("https://site.test/c", 302),
            "https://site.test/c": httpx.Response(200, text="done"),
        }
    )
    result = await fetcher_for(transport, public_resolver).get("https://site.test/a")
    assert result.request_url == "https://site.test/a"
    assert result.final_url == "https://site.test/c"
    assert result.status == 200
    assert result.body == b"done"
    assert result.redirects == [
        Redirect(url="https://site.test/a", status=301),
        Redirect(url="https://site.test/b", status=302),
    ]


async def test_relative_location_is_resolved(site, public_resolver) -> None:
    transport = site(
        {
            "https://site.test/x/y": redirect("../z"),
            "https://site.test/z": httpx.Response(200, text="z"),
        }
    )
    result = await fetcher_for(transport, public_resolver).get("https://site.test/x/y")
    assert result.final_url == "https://site.test/z"


async def test_redirect_loop_fails(site, public_resolver) -> None:
    transport = site({"https://site.test/a": redirect("/a")})
    with pytest.raises(FetchError) as caught:
        await fetcher_for(transport, public_resolver).get("https://site.test/a")
    assert caught.value.reason == "too_many_redirects"


async def test_redirect_to_non_http_scheme_fails(site, public_resolver) -> None:
    transport = site({"https://site.test/a": redirect("file:///etc/passwd")})
    with pytest.raises(FetchError) as caught:
        await fetcher_for(transport, public_resolver).get("https://site.test/a")
    assert caught.value.reason == "bad_redirect"


async def test_redirect_to_private_address_is_unsafe(site, public_resolver) -> None:
    transport = site({"https://site.test/a": redirect("http://127.0.0.1/admin")})
    with pytest.raises(UnsafeTarget):
        await fetcher_for(transport, public_resolver).get("https://site.test/a")
    assert all(request.url.host != "127.0.0.1" for request in transport.requests)


async def test_on_redirect_hook_sees_each_hop_and_can_abort(site, public_resolver) -> None:
    transport = site(
        {
            "https://site.test/a": redirect("/b"),
            "https://site.test/b": redirect("/c"),
            "https://site.test/c": httpx.Response(200, text="c"),
        }
    )
    seen: list[str] = []

    async def record(url: str) -> None:
        seen.append(url)

    await fetcher_for(transport, public_resolver).get("https://site.test/a", on_redirect=record)
    assert seen == ["https://site.test/b", "https://site.test/c"]

    async def stop(url: str) -> None:
        raise RuntimeError("stop")

    with pytest.raises(RuntimeError, match="stop"):
        await fetcher_for(transport, public_resolver).get("https://site.test/a", on_redirect=stop)


async def test_body_over_limit_fails(site, public_resolver) -> None:
    transport = site({"https://site.test/": httpx.Response(200, content=b"x" * 5000)})
    with pytest.raises(FetchError) as caught:
        await fetcher_for(transport, public_resolver).get("https://site.test/", max_bytes=1000)
    assert caught.value.reason == "too_large"


async def test_truncate_mode_returns_prefix(site, public_resolver) -> None:
    transport = site({"https://site.test/": httpx.Response(200, content=b"x" * 5000)})
    result = await fetcher_for(transport, public_resolver).get(
        "https://site.test/", max_bytes=100, overflow="truncate"
    )
    assert len(result.body) == 100
    assert result.truncated is True


async def test_gzip_bomb_is_stopped(site, public_resolver) -> None:
    bomb = gzip.compress(b"\0" * (5 * 2**20))
    transport = site(
        {
            "https://site.test/": lambda request: httpx.Response(
                200, headers={"Content-Encoding": "gzip"}, content=bomb
            )
        }
    )
    with pytest.raises(FetchError) as caught:
        await fetcher_for(transport, public_resolver).get("https://site.test/", max_bytes=10_000)
    assert caught.value.reason == "too_large"


class SlowStream(httpx.AsyncByteStream):
    async def __aiter__(self) -> AsyncIterator[bytes]:
        while True:
            yield b"x"
            await asyncio.sleep(0.2)


async def test_slow_body_hits_total_timeout(site, public_resolver) -> None:
    transport = site(
        {"https://site.test/": lambda request: httpx.Response(200, stream=SlowStream())}
    )
    fetcher = fetcher_for(transport, public_resolver, limits=Limits(total_timeout=0.05))
    with pytest.raises(FetchError) as caught:
        await fetcher.get("https://site.test/")
    assert caught.value.reason == "timeout"


async def test_network_error_is_wrapped(site, public_resolver) -> None:
    def fail(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    transport = site({"https://site.test/": fail})
    with pytest.raises(FetchError) as caught:
        await fetcher_for(transport, public_resolver).get("https://site.test/")
    assert caught.value.reason == "network"


async def test_headers_and_content_type_recorded(site, public_resolver) -> None:
    transport = site(
        {
            "https://site.test/": httpx.Response(
                200, headers={"Content-Type": "text/html; charset=utf-8"}, text="<p>hi</p>"
            )
        }
    )
    result = await fetcher_for(transport, public_resolver).get("https://site.test/")
    assert result.content_type == "text/html; charset=utf-8"
    assert ("content-type", "text/html; charset=utf-8") in result.headers


async def test_verify_peer_fails_closed_without_peer_info(site, public_resolver) -> None:
    transport = site({"https://site.test/": httpx.Response(200, text="ok")})
    fetcher = HttpFetcher(UA, transport=transport, resolver=public_resolver, verify_peer=True)
    assert fetcher.verify_peer is True
    with pytest.raises(UnsafeTarget, match="peer address unavailable"):
        await fetcher.get("https://site.test/")
