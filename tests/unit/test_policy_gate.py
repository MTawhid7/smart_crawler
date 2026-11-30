from collections.abc import AsyncIterator, Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path

import httpx
import pytest

from smart_crawler.domain import DenyReason, RequestClass
from smart_crawler.fetch.http import HttpFetcher
from smart_crawler.policy.gate import BurstGuard, PolicyDenied, PolicyGate, RateLimiter
from smart_crawler.policy.robots import RobotsCache
from smart_crawler.storage import Store

UA = "SmartCrawler/0.1.0 (+https://github.com/example-org/smart-crawler)"
USER = RequestClass.USER_INITIATED
AUTO = RequestClass.AUTONOMOUS


@dataclass
class GateKit:
    gate: PolicyGate
    store: Store
    transport: httpx.MockTransport


@pytest.fixture
async def make_gate(  # type: ignore[no-untyped-def]
    tmp_path: Path, site, public_resolver, clock, fake_sleep
) -> AsyncIterator[Callable[[str | int], Awaitable[GateKit]]]:
    stores: list[Store] = []

    async def build(robots: str | int) -> GateKit:
        response = (
            httpx.Response(robots, text="error")
            if isinstance(robots, int)
            else httpx.Response(200, text=robots)
        )
        transport = site(
            {
                "https://site.test/robots.txt": response,
                "https://other.test/robots.txt": httpx.Response(404),
            }
        )
        store = Store.open(tmp_path / f"store{len(stores)}")
        stores.append(store)
        fetcher = HttpFetcher(UA, transport=transport, resolver=public_resolver, verify_peer=False)
        gate = PolicyGate(
            RobotsCache(fetcher, store, clock=clock),
            store,
            clock=clock,
            limiter=RateLimiter(clock=clock, sleep=fake_sleep, history=store.last_admission),
            burst=BurstGuard(),
        )
        return GateKit(gate, store, transport)

    yield build
    for store in stores:
        await store.close()


async def test_autonomous_request_obeys_robots(make_gate) -> None:
    kit = await make_gate("User-agent: *\nDisallow: /private/\n")
    with pytest.raises(PolicyDenied) as caught:
        await kit.gate.authorize("https://site.test/private/x", AUTO)
    decision = caught.value.decision
    assert decision.reason is DenyReason.ROBOTS_DISALLOW
    assert (await kit.store.get_decision(decision.id)).allowed is False


async def test_user_initiated_request_skips_robots_rules(make_gate) -> None:
    kit = await make_gate("User-agent: *\nDisallow: /private/\n")
    decision = await kit.gate.authorize("https://site.test/private/x", USER)
    assert decision.allowed is True
    assert decision.robots is not None
    assert decision.robots.applied is False
    assert kit.transport.paths.count("/robots.txt") == 1


async def test_ai_input_signal_denies_every_class(make_gate) -> None:
    kit = await make_gate("User-agent: *\nContent-Signal: ai-input=no\n")
    for request_class in (USER, AUTO):
        with pytest.raises(PolicyDenied) as caught:
            await kit.gate.authorize("https://site.test/page", request_class)
        assert caught.value.decision.reason is DenyReason.AI_SIGNAL


async def test_content_usage_ai_use_n_denies(make_gate) -> None:
    kit = await make_gate("User-agent: *\nContent-Usage: ai-use=n\n")
    with pytest.raises(PolicyDenied) as caught:
        await kit.gate.authorize("https://site.test/page", USER)
    assert caught.value.decision.reason is DenyReason.AI_SIGNAL


async def test_unreachable_robots_denies_autonomous_only(make_gate) -> None:
    kit = await make_gate(503)
    with pytest.raises(PolicyDenied) as caught:
        await kit.gate.authorize("https://site.test/page", AUTO)
    assert caught.value.decision.reason is DenyReason.ROBOTS_UNREACHABLE
    assert (await kit.gate.authorize("https://site.test/page", USER)).allowed is True


async def test_burst_of_user_requests_becomes_autonomous(make_gate, clock) -> None:
    kit = await make_gate("User-agent: *\nDisallow: /p\n")
    for _ in range(10):
        assert (await kit.gate.authorize("https://site.test/p", USER)).allowed is True
    with pytest.raises(PolicyDenied) as caught:
        await kit.gate.authorize("https://site.test/p", USER)
    assert caught.value.decision.effective_class is AUTO
    assert caught.value.decision.reason is DenyReason.ROBOTS_DISALLOW
    clock.advance(601)
    assert (await kit.gate.authorize("https://site.test/p", USER)).allowed is True


async def test_redirect_hops_do_not_count_toward_burst(make_gate) -> None:
    kit = await make_gate("User-agent: *\nDisallow: /p\n")
    for _ in range(20):
        decision = await kit.gate.authorize("https://site.test/p", USER, hop=True)
        assert decision.effective_class is USER


async def test_autonomous_redirect_hop_obeys_robots(make_gate) -> None:
    kit = await make_gate("User-agent: *\nDisallow: /private/\n")
    with pytest.raises(PolicyDenied):
        await kit.gate.authorize("https://site.test/private/x", AUTO, hop=True)


async def test_rate_limit_spaces_requests_per_host(make_gate, fake_sleep) -> None:
    kit = await make_gate("User-agent: *\nDisallow:\n")
    await kit.gate.authorize("https://site.test/a", USER)
    await kit.gate.authorize("https://site.test/b", USER)
    assert fake_sleep.durations == [1.0]
    await kit.gate.authorize("https://other.test/a", USER)
    assert fake_sleep.durations == [1.0]


async def test_crawl_delay_applies_to_autonomous_only(make_gate, fake_sleep) -> None:
    kit = await make_gate("User-agent: *\nCrawl-delay: 5\n")
    await kit.gate.authorize("https://site.test/a", AUTO)
    await kit.gate.authorize("https://site.test/b", AUTO)
    assert fake_sleep.durations == [5.0]
    fresh = await make_gate("User-agent: *\nCrawl-delay: 5\n")
    await fresh.gate.authorize("https://site.test/a", USER)
    await fresh.gate.authorize("https://site.test/b", USER)
    assert fake_sleep.durations == [5.0, 1.0]


async def test_excessive_crawl_delay_denies_autonomous(make_gate) -> None:
    kit = await make_gate("User-agent: *\nCrawl-delay: 120\n")
    with pytest.raises(PolicyDenied) as caught:
        await kit.gate.authorize("https://site.test/a", AUTO)
    assert caught.value.decision.reason is DenyReason.CRAWL_DELAY_TOO_LONG
    assert (await kit.gate.authorize("https://site.test/a", USER)).allowed is True


async def test_record_unsafe_persists_denial(make_gate) -> None:
    kit = await make_gate("User-agent: *\nDisallow:\n")
    decision = await kit.gate.record_unsafe(
        "https://site.test/a", USER, "10.0.0.1 is not a public address"
    )
    stored = await kit.store.get_decision(decision.id)
    assert stored.reason is DenyReason.UNSAFE_TARGET
    assert stored.allowed is False
    assert stored.detail == "10.0.0.1 is not a public address"


# --- across processes: two gates sharing one store ---------------------------


@pytest.fixture
async def gate_pair(  # type: ignore[no-untyped-def]
    tmp_path: Path, site, public_resolver, clock, fake_sleep
) -> AsyncIterator[tuple[PolicyGate, PolicyGate, Store]]:
    store = Store.open(tmp_path / "shared")
    gates = []
    for _ in range(2):  # each gate has its own in-memory state, like a separate process
        transport = site(
            {
                "https://site.test/robots.txt": httpx.Response(
                    200, text="User-agent: *\nDisallow: /p\n"
                )
            }
        )
        fetcher = HttpFetcher(UA, transport=transport, resolver=public_resolver, verify_peer=False)
        gates.append(
            PolicyGate(
                RobotsCache(fetcher, store, clock=clock),
                store,
                clock=clock,
                limiter=RateLimiter(clock=clock, sleep=fake_sleep, history=store.last_admission),
                burst=BurstGuard(),
            )
        )
    yield gates[0], gates[1], store
    await store.close()


async def test_loophole_guard_spans_processes(gate_pair) -> None:
    first, second, _ = gate_pair
    for _ in range(10):
        assert (await first.authorize("https://site.test/p", USER)).allowed is True
    with pytest.raises(PolicyDenied) as caught:
        await second.authorize("https://site.test/p", USER)
    assert caught.value.decision.effective_class is AUTO


async def test_rate_limit_spans_processes(gate_pair, fake_sleep) -> None:
    first, second, _ = gate_pair
    await first.authorize("https://site.test/a", USER)
    await second.authorize("https://site.test/b", USER)
    assert fake_sleep.durations == [1.0]


async def test_hop_decisions_are_recorded_and_not_counted(gate_pair) -> None:
    first, second, store = gate_pair
    for _ in range(20):
        decision = await first.authorize("https://site.test/p", USER, hop=True)
        assert (await store.get_decision(decision.id)).hop is True
    assert (await second.authorize("https://site.test/p", USER)).effective_class is USER


async def test_allowed_decision_time_is_the_admission_time(make_gate, clock) -> None:
    kit = await make_gate("User-agent: *\nDisallow:\n")
    await kit.gate.authorize("https://site.test/a", USER)
    second = await kit.gate.authorize("https://site.test/b", USER)
    assert second.decided_at.timestamp() == pytest.approx(clock())
