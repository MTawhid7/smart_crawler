import gzip
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from conftest import PUBLIC_IP, FakeClock, FakeSleep

from smart_crawler.evaluation.fixtures import (
    RecordedExchange,
    RecordingTransport,
    ReplayTransport,
    fixture_body,
    read_fixture,
    write_fixture,
)
from smart_crawler.fetch.http import FetchError, HttpFetcher, Limits
from smart_crawler.orchestration import Acquirer
from smart_crawler.policy.network import Resolver
from smart_crawler.settings import Settings

SENTENCE = "The tide pools at the northern end of the bay hold more species than any other habitat."
HTML = (
    "<!doctype html><html lang='en'><head><title>Tide pools</title></head><body><article>"
    + "".join(
        f"<p>{SENTENCE} Paragraph {n} adds a little more ordinary prose.</p>" for n in range(6)
    )
    + "</article></body></html>"
).encode()
ROBOTS = RecordedExchange(
    url="https://site.test/robots.txt",
    status=200,
    headers=[("content-type", "text/plain")],
    body=b"User-agent: *\nAllow: /\n",
)
WHEN = datetime(2026, 11, 30, 12, 0, tzinfo=UTC)


def page(url: str = "https://site.test/article", body: bytes = HTML) -> RecordedExchange:
    return RecordedExchange(url, 200, [("content-type", "text/html; charset=utf-8")], body)


def save(directory: Path, *exchanges: RecordedExchange) -> Path:
    write_fixture(directory, "case", list(exchanges), user_agent="ua", recorded_at=WHEN)
    return directory


async def replay_fetch(
    directory: Path,
    url: str,
    settings: Settings,
    resolver: Resolver,
    clock: FakeClock,
    sleep: FakeSleep,
) -> tuple[Acquirer, ReplayTransport, object]:
    replay = ReplayTransport(directory)
    acquirer = await Acquirer.open(
        settings, transport=replay, resolver=resolver, verify_peer=False, clock=clock, sleep=sleep
    )
    return acquirer, replay, await acquirer.fetch(url)


def test_fixture_round_trips(tmp_path: Path) -> None:
    directory = save(tmp_path / "f", ROBOTS, page())
    fixture = read_fixture(directory)
    assert fixture.case_id == "case"
    assert fixture.recorded_at == WHEN
    assert [e.url for e in fixture.exchanges] == [ROBOTS.url, "https://site.test/article"]
    assert fixture_body(directory, fixture.exchanges[1]) == HTML
    assert fixture.exchanges[0].headers == [("content-type", "text/plain")]


async def test_replay_serves_gzip_bodies_through_the_real_decoder(
    tmp_path: Path,
    test_settings: Settings,
    public_resolver: Resolver,
    clock: FakeClock,
    fake_sleep: FakeSleep,
) -> None:
    gz = RecordedExchange(
        "https://site.test/article",
        200,
        [("content-type", "text/html; charset=utf-8"), ("content-encoding", "gzip")],
        gzip.compress(HTML),
    )
    directory = save(tmp_path / "f", ROBOTS, gz)
    acquirer, replay, document = await replay_fetch(
        directory, "https://site.test/article", test_settings, public_resolver, clock, fake_sleep
    )
    async with acquirer:
        assert SENTENCE in document.markdown  # type: ignore[attr-defined]
        assert replay.misses == []


async def test_replay_follows_recorded_redirects(
    tmp_path: Path,
    test_settings: Settings,
    public_resolver: Resolver,
    clock: FakeClock,
    fake_sleep: FakeSleep,
) -> None:
    moved = RecordedExchange("https://site.test/old", 301, [("location", "/article")], b"")
    directory = save(tmp_path / "f", ROBOTS, moved, page())
    acquirer, replay, document = await replay_fetch(
        directory, "https://site.test/old", test_settings, public_resolver, clock, fake_sleep
    )
    async with acquirer:
        assert document.url == "https://site.test/article"  # type: ignore[attr-defined]
        snapshot = await acquirer.store.get_snapshot(document.snapshot_id)  # type: ignore[attr-defined]
        assert snapshot.redirects[0].status == 301
        assert replay.misses == []


async def test_unrecorded_url_is_a_counted_miss(
    tmp_path: Path,
    test_settings: Settings,
    public_resolver: Resolver,
    clock: FakeClock,
    fake_sleep: FakeSleep,
) -> None:
    directory = save(tmp_path / "f", page())
    acquirer, replay, document = await replay_fetch(
        directory, "https://site.test/article", test_settings, public_resolver, clock, fake_sleep
    )
    async with acquirer:
        assert SENTENCE in document.markdown  # type: ignore[attr-defined]
        assert replay.misses == ["https://site.test/robots.txt"]


async def test_recording_transport_captures_raw_bytes(
    test_settings: Settings,
    public_resolver: Resolver,
    clock: FakeClock,
    fake_sleep: FakeSleep,
) -> None:
    compressed = gzip.compress(HTML)

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text="User-agent: *\nAllow: /\n")
        return httpx.Response(
            200,
            headers={"content-type": "text/html", "content-encoding": "gzip"},
            content=compressed,
        )

    recorder = RecordingTransport(httpx.MockTransport(handler))
    acquirer = await Acquirer.open(
        test_settings,
        transport=recorder,
        resolver=public_resolver,
        verify_peer=False,
        clock=clock,
        sleep=fake_sleep,
    )
    async with acquirer:
        document = await acquirer.fetch("https://site.test/article")
    assert SENTENCE in document.markdown
    assert [e.url for e in recorder.exchanges] == [
        "https://site.test/robots.txt",
        "https://site.test/article",
    ]
    assert recorder.exchanges[1].body == compressed
    assert ("content-encoding", "gzip") in recorder.exchanges[1].headers


class _Peer:
    def __init__(self) -> None:
        self.closed = False

    def get_extra_info(self, name: str) -> object:
        if name == "server_addr" and not self.closed:
            return (PUBLIC_IP, 443)
        return None


class _ClosingStream(httpx.AsyncByteStream):
    def __init__(self, peer: _Peer) -> None:
        self._peer = peer

    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield HTML
        self._peer.closed = True  # the server closed the connection after the body


async def test_recording_keeps_the_peer_address_after_the_body_is_read() -> None:
    peer = _Peer()

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=_ClosingStream(peer), extensions={"network_stream": peer})

    recorder = RecordingTransport(httpx.MockTransport(handler))
    response = await recorder.handle_async_request(
        httpx.Request("GET", "https://site.test/article")
    )
    assert peer.closed
    stream = response.extensions["network_stream"]
    assert stream.get_extra_info("server_addr") == (PUBLIC_IP, 443)


async def test_recording_caps_the_body(public_resolver: Resolver) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, headers={"content-type": "text/plain"}, content=b"x" * 100)

    recorder = RecordingTransport(httpx.MockTransport(handler), max_body=10)
    fetcher = HttpFetcher(
        "ua",
        limits=Limits(max_body_bytes=10),
        transport=recorder,
        resolver=public_resolver,
        verify_peer=False,
    )
    try:
        with pytest.raises(FetchError) as caught:
            await fetcher.get("https://site.test/big")
    finally:
        await fetcher.aclose()
    assert caught.value.reason == "too_large"
    assert len(recorder.exchanges[0].body) == 11


def test_write_fixture_keeps_the_old_fixture_on_failure(tmp_path: Path) -> None:
    directory = save(tmp_path / "f", ROBOTS, page())
    broken = RecordedExchange("https://site.test/x", 200, [], "not bytes")  # type: ignore[arg-type]
    with pytest.raises(TypeError):
        write_fixture(directory, "case", [broken], user_agent="ua", recorded_at=WHEN)
    fixture = read_fixture(directory)
    assert len(fixture.exchanges) == 2
    assert fixture_body(directory, fixture.exchanges[1]) == HTML
    assert sorted(p.name for p in tmp_path.iterdir()) == ["f"]  # no temporary leftovers
    assert json.loads((directory / "fixture.json").read_text())["case_id"] == "case"


def test_write_fixture_keeps_only_replay_relevant_headers(tmp_path: Path) -> None:
    """Fixtures are published: no cookies, no echoed client address, no tracking ids."""
    response = RecordedExchange(
        "https://site.test/article",
        200,
        [
            ("content-type", "text/html"),
            ("content-encoding", "gzip"),
            ("set-cookie", "GeoIP=XX:Somewhere:12.34:56.78:v4; Path=/"),
            ("x-client-ip", "198.51.100.7"),
            ("x-analytics", "client=198.51.100.7"),
            ("cf-mitigated", "challenge"),
            ("location", "/next"),
            ("x-robots-tag", "noai"),
        ],
        b"",
    )
    directory = save(tmp_path / "f", response)
    assert read_fixture(directory).exchanges[0].headers == [
        ("content-type", "text/html"),
        ("content-encoding", "gzip"),
        ("cf-mitigated", "challenge"),
        ("location", "/next"),
        ("x-robots-tag", "noai"),
    ]
