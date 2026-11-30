import asyncio
import gzip
import tracemalloc
import zlib
from collections.abc import AsyncIterator

import httpx
import pytest

from smart_crawler.domain import Redirect
from smart_crawler.fetch.http import FetchError, HttpFetcher, Limits
from smart_crawler.policy.network import Resolver, UnsafeTarget

UA = "SmartCrawler/0.1.0 (+https://github.com/example-org/smart-crawler)"


def streamed(body: bytes, headers: dict[str, str] | None = None) -> httpx.Response:
    """A response whose body arrives as a stream, as from the network (not pre-read)."""
    return httpx.Response(200, headers=headers or {}, stream=httpx.ByteStream(body))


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
        {"https://site.test/": lambda request: streamed(bomb, {"Content-Encoding": "gzip"})}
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


# --- hardening after the final review ---------------------------------------


async def test_redirect_to_malformed_host_is_bad_redirect(site, public_resolver) -> None:
    transport = site({"https://site.test/a": redirect("http://[evil/")})
    with pytest.raises(FetchError) as caught:
        await fetcher_for(transport, public_resolver).get("https://site.test/a")
    assert caught.value.reason == "bad_redirect"


async def test_accept_encoding_is_explicit(site, public_resolver) -> None:
    transport = site({"https://site.test/": httpx.Response(200, text="ok")})
    await fetcher_for(transport, public_resolver).get("https://site.test/")
    assert transport.requests[0].headers["Accept-Encoding"] == "gzip, deflate"


@pytest.mark.parametrize("coding", ["gzip", "deflate", "raw-deflate"])
async def test_compressed_bodies_are_decoded(site, public_resolver, coding: str) -> None:
    text = b"hello compressed world " * 100
    if coding == "gzip":
        payload = gzip.compress(text)
    else:
        wbits = zlib.MAX_WBITS if coding == "deflate" else -zlib.MAX_WBITS
        compressor = zlib.compressobj(wbits=wbits)
        payload = compressor.compress(text) + compressor.flush()
    header = "gzip" if coding == "gzip" else "deflate"
    transport = site(
        {"https://site.test/": lambda request: streamed(payload, {"Content-Encoding": header})}
    )
    result = await fetcher_for(transport, public_resolver).get("https://site.test/")
    assert result.body == text


async def test_stacked_content_encoding_is_rejected(site, public_resolver) -> None:
    payload = gzip.compress(gzip.compress(b"\0" * 2**20))
    transport = site(
        {
            "https://site.test/": lambda request: streamed(
                payload, {"Content-Encoding": "gzip, gzip"}
            )
        }
    )
    with pytest.raises(FetchError) as caught:
        await fetcher_for(transport, public_resolver).get("https://site.test/")
    assert caught.value.reason == "unsupported_encoding"


class ChunkedStream(httpx.AsyncByteStream):
    def __init__(self, payload: bytes, size: int = 64 * 1024) -> None:
        self._payload = payload
        self._size = size

    async def __aiter__(self) -> AsyncIterator[bytes]:
        for start in range(0, len(self._payload), self._size):
            yield self._payload[start : start + self._size]


def gzip_of_zeros(megabytes: int) -> bytes:
    compressor = zlib.compressobj(wbits=16 + zlib.MAX_WBITS)
    block = b"\0" * 2**20
    parts = [compressor.compress(block) for _ in range(megabytes)]
    return b"".join(parts) + compressor.flush()


async def test_streamed_gzip_bomb_memory_is_bounded(site, public_resolver) -> None:
    payload = gzip_of_zeros(400)  # ~400 KB on the wire, 400 MiB inflated
    transport = site(
        {
            "https://site.test/": lambda request: httpx.Response(
                200, headers={"Content-Encoding": "gzip"}, stream=ChunkedStream(payload)
            )
        }
    )
    fetcher = fetcher_for(transport, public_resolver)
    tracemalloc.start()
    try:
        with pytest.raises(FetchError) as caught:
            await fetcher.get("https://site.test/")
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert caught.value.reason == "too_large"
    assert peak < 40 * 2**20


class FakeNetworkStream:
    def __init__(self, address: tuple[str, int]) -> None:
        self._address = address

    def get_extra_info(self, name: str) -> object:
        return self._address if name == "server_addr" else None


async def test_private_peer_in_response_is_unsafe(site, public_resolver) -> None:
    transport = site(
        {
            "https://site.test/": lambda request: httpx.Response(
                200, text="ok", extensions={"network_stream": FakeNetworkStream(("10.0.0.1", 443))}
            )
        }
    )
    fetcher = HttpFetcher(UA, transport=transport, resolver=public_resolver, verify_peer=True)
    with pytest.raises(UnsafeTarget):
        await fetcher.get("https://site.test/")


async def test_connect_time_check_sends_nothing_to_a_rebound_address(public_resolver) -> None:
    received: list[bytes] = []

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        try:
            data = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=2)
            received.append(data)
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\nConnection: close\r\n\r\nok")
            await writer.drain()
        except (asyncio.IncompleteReadError, TimeoutError, ConnectionError):
            pass
        finally:
            writer.close()

    server = await asyncio.start_server(handle, "127.0.0.1", 0)
    port = server.sockets[0].getsockname()[1]
    # The fake resolver says "public"; the real connection lands on 127.0.0.1,
    # as with DNS rebinding.
    fetcher = HttpFetcher(UA, resolver=public_resolver, verify_peer=True)
    try:
        with pytest.raises(UnsafeTarget):
            await fetcher.get(f"http://localhost:{port}/secret")
    finally:
        await fetcher.aclose()
        server.close()
        await server.wait_closed()
    assert received == []
