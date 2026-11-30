from datetime import UTC, datetime
from pathlib import Path

import httpx
import pytest
from conftest import TEST_CONTACT_URL, FakeClock, FakeSleep

from smart_crawler.evaluation.corpus import Case, load_manifest, save_manifest
from smart_crawler.evaluation.fixtures import ReplayTransport, read_fixture
from smart_crawler.evaluation.recording import main, record_case
from smart_crawler.orchestration import Acquirer
from smart_crawler.policy.network import Resolver
from smart_crawler.settings import Settings

SENTENCE = "The lighthouse keeper wrote down the weather every four hours for forty years."
HTML = (
    "<!doctype html><html lang='en'><head><title>Keeper</title></head><body><article>"
    + "".join(f"<p>{SENTENCE} Entry {n} records the wind and the sea.</p>" for n in range(6))
    + "</article></body></html>"
)


def handler_for(robots: str = "User-agent: *\nAllow: /\n"):  # type: ignore[no-untyped-def]
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        return httpx.Response(200, headers={"content-type": "text/html"}, text=HTML)

    return handler


def make_case(case_id: str = "news-keeper", *, public: bool = False, **extra: object) -> Case:
    fields: dict[str, object] = {
        "id": case_id,
        "url": f"https://{case_id}.test/story",
        "page_type": "news",
        "operations": ["fetch"],
        "language": "en",
        "license": "CC-BY-4.0" if public else "unknown",
        "redistributable": public,
        "fixture": f"eval/fixtures/{'public' if public else 'local'}/{case_id}/",
        "attribution": "Example Authors" if public else "",
    }
    fields.update(extra)
    return Case.model_validate(fields)


async def test_record_case_writes_a_replayable_fixture(
    tmp_path: Path,
    test_settings: Settings,
    public_resolver: Resolver,
    clock: FakeClock,
    fake_sleep: FakeSleep,
) -> None:
    case = make_case()
    outcome = await record_case(
        case,
        test_settings,
        tmp_path,
        inner=httpx.MockTransport(handler_for()),
        resolver=public_resolver,
        verify_peer=False,
        clock=clock,
        sleep=fake_sleep,
    )
    assert outcome.result == "document"
    assert outcome.access == "open"
    directory = tmp_path / case.fixture
    assert [e.url for e in read_fixture(directory).exchanges] == [
        "https://news-keeper.test/robots.txt",
        "https://news-keeper.test/story",
    ]
    replay = ReplayTransport(directory)
    settings = Settings(contact_url=TEST_CONTACT_URL, data_dir=tmp_path / "replay-store")
    acquirer = await Acquirer.open(
        settings,
        transport=replay,
        resolver=public_resolver,
        verify_peer=False,
        clock=clock,
        sleep=fake_sleep,
    )
    async with acquirer:
        document = await acquirer.fetch(case.url)
    assert SENTENCE in document.markdown
    assert replay.misses == []
    assert not (directory / "LICENSE.txt").exists()  # local cases carry no license record


async def test_public_case_gets_a_license_file(
    tmp_path: Path,
    test_settings: Settings,
    public_resolver: Resolver,
    clock: FakeClock,
    fake_sleep: FakeSleep,
) -> None:
    case = make_case("wiki-keeper", public=True)
    await record_case(
        case,
        test_settings,
        tmp_path,
        inner=httpx.MockTransport(handler_for()),
        resolver=public_resolver,
        verify_peer=False,
        clock=clock,
        sleep=fake_sleep,
    )
    text = (tmp_path / case.fixture / "LICENSE.txt").read_text()
    assert "License: CC-BY-4.0" in text
    assert f"Source: {case.url}" in text
    assert "Attribution: Example Authors" in text
    assert f"Retrieved: {datetime.now(UTC).date().isoformat()}" in text


async def test_denied_case_is_recorded_with_its_robots_txt(
    tmp_path: Path,
    test_settings: Settings,
    public_resolver: Resolver,
    clock: FakeClock,
    fake_sleep: FakeSleep,
) -> None:
    case = make_case()
    outcome = await record_case(
        case,
        test_settings,
        tmp_path,
        inner=httpx.MockTransport(handler_for("User-agent: *\nContent-Signal: ai-input=no\n")),
        resolver=public_resolver,
        verify_peer=False,
        clock=clock,
        sleep=fake_sleep,
    )
    assert outcome.result == "denied"
    assert "ai-signal" in outcome.detail
    exchanges = read_fixture(tmp_path / case.fixture).exchanges
    assert [e.url for e in exchanges] == ["https://news-keeper.test/robots.txt"]


def test_main_refuses_without_a_contact_url(tmp_path: Path) -> None:
    manifest = tmp_path / "manifest.yaml"
    save_manifest(manifest, [make_case()])
    assert main(["--manifest", str(manifest), "--root", str(tmp_path)], env={}) == 2


def test_main_skips_synthetic_and_recent_cases(
    tmp_path: Path, public_resolver: Resolver, capsys: pytest.CaptureFixture[str]
) -> None:
    recent = make_case("news-recent", recorded_at=datetime.now(UTC))
    (tmp_path / recent.fixture).mkdir(parents=True)
    (tmp_path / recent.fixture / "fixture.json").write_text("{}")
    synthetic = make_case("synthetic-thing", url="https://thing.synthetic.example/", synthetic=True)
    missing = make_case("news-missing")
    manifest = tmp_path / "manifest.yaml"
    save_manifest(manifest, [recent, synthetic, missing])

    code = main(
        [
            "--manifest",
            str(manifest),
            "--root",
            str(tmp_path),
            "--data-dir",
            str(tmp_path / "store"),
            "--max-age-days",
            "30",
        ],
        env={"SMART_CRAWLER_CONTACT_URL": TEST_CONTACT_URL},
        inner_factory=lambda: httpx.MockTransport(handler_for()),
        resolver=public_resolver,
        verify_peer=False,
    )

    assert code == 0
    assert (tmp_path / missing.fixture / "fixture.json").is_file()
    assert not (tmp_path / synthetic.fixture).exists()
    assert (tmp_path / recent.fixture / "fixture.json").read_text() == "{}"
    by_id = {c.id: c for c in load_manifest(manifest)}
    assert by_id["news-missing"].recorded_at is not None
    assert by_id["synthetic-thing"].recorded_at is None
    output = capsys.readouterr().out
    assert "news-missing" in output
    assert "document" in output
