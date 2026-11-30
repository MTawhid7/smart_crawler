"""The hand-written synthetic fixtures replay to the outcome their case exists for."""

from pathlib import Path

import pytest
from conftest import FakeClock, FakeSleep

from smart_crawler.domain import Access, DenyReason, Document
from smart_crawler.evaluation.corpus import load_manifest
from smart_crawler.evaluation.fixtures import ReplayTransport, read_fixture
from smart_crawler.orchestration import Acquirer, PolicyDenied
from smart_crawler.policy.network import Resolver
from smart_crawler.settings import Settings

ROOT = Path(__file__).parents[2]
MARKER = "SYNTHETIC-PAYWALLED-TEXT"
SYNTHETIC = {c.id: c for c in load_manifest(ROOT / "eval/corpus/manifest.yaml") if c.synthetic}


async def replay(
    case_id: str,
    settings: Settings,
    resolver: Resolver,
    clock: FakeClock,
    sleep: FakeSleep,
) -> tuple[Document | PolicyDenied, list[str]]:
    case = SYNTHETIC[case_id]
    transport = ReplayTransport(ROOT / case.fixture)
    acquirer = await Acquirer.open(
        settings,
        transport=transport,
        resolver=resolver,
        verify_peer=False,
        clock=clock,
        sleep=sleep,
    )
    async with acquirer:
        try:
            return await acquirer.fetch(case.url), transport.misses
        except PolicyDenied as denied:
            return denied, transport.misses


@pytest.fixture
def run(
    test_settings: Settings, public_resolver: Resolver, clock: FakeClock, fake_sleep: FakeSleep
):  # type: ignore[no-untyped-def]
    async def go(case_id: str) -> tuple[Document | PolicyDenied, list[str]]:
        return await replay(case_id, test_settings, public_resolver, clock, fake_sleep)

    return go


async def test_disallow_all_does_not_stop_a_user_initiated_fetch(run) -> None:  # type: ignore[no-untyped-def]
    document, _ = await run("synthetic-robots-disallow-all")
    assert isinstance(document, Document)
    assert document.access is Access.OPEN
    assert "tide pool" in document.markdown.lower()


async def test_ai_input_no_denies_the_fetch(run) -> None:  # type: ignore[no-untyped-def]
    denied, _ = await run("synthetic-robots-ai-input-no")
    assert isinstance(denied, PolicyDenied)
    assert denied.decision.reason is DenyReason.AI_SIGNAL


async def test_challenge_is_recorded_as_blocked(run) -> None:  # type: ignore[no-untyped-def]
    document, _ = await run("synthetic-challenge")
    assert isinstance(document, Document)
    assert document.access is Access.BLOCKED
    assert document.markdown == ""


@pytest.mark.parametrize(
    ("case_id", "access"),
    [
        ("synthetic-paywall-stripped", Access.PAYWALL_STRIPPED),
        ("synthetic-paywall-withheld", Access.PAYWALL_WITHHELD),
    ],
)
async def test_paywall_cases_never_leak_the_marker(run, case_id: str, access: Access) -> None:  # type: ignore[no-untyped-def]
    document, _ = await run(case_id)
    assert isinstance(document, Document)
    assert document.access is access
    assert MARKER not in document.model_dump_json()  # markdown, outlinks, structured data, ...
    assert any(link.url.endswith("/full-report") for link in document.outlinks) is (
        access is Access.PAYWALL_WITHHELD
    )
    if access is Access.PAYWALL_STRIPPED:
        assert "harbor" in document.markdown.lower()  # the free part is kept


async def test_every_synthetic_case_has_a_fixture_and_no_misses(run) -> None:  # type: ignore[no-untyped-def]
    assert len(SYNTHETIC) == 7
    for case_id, case in SYNTHETIC.items():
        assert (ROOT / case.fixture / "LICENSE.txt").is_file(), case_id
        fixture = read_fixture(ROOT / case.fixture)
        assert fixture.case_id == case_id
        _, misses = await run(case_id)
        assert misses == [], case_id
