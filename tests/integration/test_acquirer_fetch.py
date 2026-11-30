import hashlib
from collections.abc import Mapping
from pathlib import Path

import httpx
import pytest

from smart_crawler.domain import Access, DenyReason, RequestClass
from smart_crawler.orchestration import Acquirer, ConfigError, PolicyDenied
from smart_crawler.settings import Settings
from smart_crawler.storage import Store

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "html"
ARTICLE = (FIXTURES / "article.html").read_bytes()
CHALLENGE = (FIXTURES / "challenge.html").read_bytes()
HTML = {"Content-Type": "text/html; charset=utf-8"}


def routes(robots: str = "User-agent: *\nDisallow: /private/\n") -> Mapping[str, httpx.Response]:
    return {
        "https://site.test/robots.txt": httpx.Response(200, text=robots),
        "https://site.test/jupiter": httpx.Response(200, headers=HTML, content=ARTICLE),
        "https://site.test/private/jupiter": httpx.Response(200, headers=HTML, content=ARTICLE),
        "https://site.test/wall": httpx.Response(403, headers=HTML, content=CHALLENGE),
        "https://site.test/moved": httpx.Response(302, headers={"Location": "http://10.0.0.5/"}),
    }


@pytest.fixture
def open_with(site, public_resolver, clock, fake_sleep, test_settings):  # type: ignore[no-untyped-def]
    def opener(robots: str = "User-agent: *\nDisallow: /private/\n"):  # type: ignore[no-untyped-def]
        transport = site(routes(robots))
        acquirer = Acquirer.open(
            test_settings,
            transport=transport,
            resolver=public_resolver,
            verify_peer=False,
            clock=clock,
            sleep=fake_sleep,
        )
        return acquirer, transport

    return opener


async def test_fetch_returns_document_with_full_provenance(open_with) -> None:
    pending, _ = open_with()
    async with await pending as acquirer:
        doc = await acquirer.fetch("https://site.test/jupiter")
        assert "Jupiter is the fifth planet" in doc.markdown
        snapshot = await acquirer.store.get_snapshot(doc.snapshot_id)
        body = await acquirer.store.read_body(snapshot)
        assert hashlib.sha256(body).hexdigest() == doc.body_sha256
        assert snapshot.decision_id is not None
        decision = await acquirer.store.get_decision(snapshot.decision_id)
        assert decision.allowed is True
        assert decision.effective_class is RequestClass.USER_INITIATED
        assert snapshot.final_url == doc.url


async def test_documents_survive_reopen(open_with, test_settings: Settings) -> None:
    pending, _ = open_with()
    acquirer = await pending
    doc = await acquirer.fetch("https://site.test/jupiter")
    await acquirer.aclose()
    store = Store.open(test_settings.data_dir)
    assert await store.get_document(doc.id) == doc
    await store.close()


async def test_user_fetch_of_robots_disallowed_page_is_allowed(open_with) -> None:
    pending, _ = open_with()
    async with await pending as acquirer:
        doc = await acquirer.fetch("https://site.test/private/jupiter")
        assert doc.access is Access.PAYWALL_STRIPPED


async def test_ai_input_signal_denies_without_requesting_page(open_with) -> None:
    pending, transport = open_with("User-agent: *\nContent-Signal: ai-input=no\n")
    async with await pending as acquirer:
        with pytest.raises(PolicyDenied) as caught:
            await acquirer.fetch("https://site.test/jupiter")
    assert caught.value.decision.reason is DenyReason.AI_SIGNAL
    assert transport.paths == ["/robots.txt"]


async def test_challenge_page_is_recorded_blocked(open_with) -> None:
    pending, _ = open_with()
    async with await pending as acquirer:
        doc = await acquirer.fetch("https://site.test/wall")
        assert doc.access is Access.BLOCKED
        assert (await acquirer.store.get_snapshot(doc.snapshot_id)).status == 403


async def test_redirect_to_private_address_is_denied_and_recorded(open_with) -> None:
    pending, transport = open_with()
    async with await pending as acquirer:
        with pytest.raises(PolicyDenied) as caught:
            await acquirer.fetch("https://site.test/moved")
        decision = caught.value.decision
        assert decision.reason is DenyReason.UNSAFE_TARGET
        assert (await acquirer.store.get_decision(decision.id)).allowed is False
    assert all(request.url.host != "10.0.0.5" for request in transport.requests)


async def test_missing_contact_url_refuses_to_open(tmp_path: Path) -> None:
    data_dir = tmp_path / "never-created"
    with pytest.raises(ConfigError):
        await Acquirer.open(Settings(contact_url=None, data_dir=data_dir))
    assert not data_dir.exists()


async def test_production_wiring_verifies_peer(test_settings: Settings) -> None:
    acquirer = await Acquirer.open(test_settings)
    try:
        assert acquirer.fetcher.verify_peer is True
    finally:
        await acquirer.aclose()
