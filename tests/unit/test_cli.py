from collections.abc import Callable, Mapping
from pathlib import Path

import httpx
import pytest

from smart_crawler.domain import Document
from smart_crawler.interfaces.cli import main
from smart_crawler.orchestration import Acquirer, ConfigError
from smart_crawler.settings import Settings

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "html"
ARTICLE = (FIXTURES / "article.html").read_bytes()
URL = "https://site.test/jupiter"
CONTACT = "https://github.com/example-org/smart-crawler"


def fail(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("connection refused", request=request)


@pytest.fixture
def run_cli(site, public_resolver, clock, fake_sleep, tmp_path: Path, capsys):  # type: ignore[no-untyped-def]
    def run(argv: list[str], robots: str = "User-agent: *\nDisallow:\n", page: object = None):  # type: ignore[no-untyped-def]
        page_route = page or httpx.Response(
            200, headers={"Content-Type": "text/html; charset=utf-8"}, content=ARTICLE
        )
        transport = site(
            {"https://site.test/robots.txt": httpx.Response(200, text=robots), URL: page_route}
        )

        def opener(settings: Settings):  # type: ignore[no-untyped-def]
            return Acquirer.open(
                settings,
                transport=transport,
                resolver=public_resolver,
                verify_peer=False,
                clock=clock,
                sleep=fake_sleep,
            )

        env: Mapping[str, str] = {
            "SMART_CRAWLER_CONTACT_URL": CONTACT,
            "SMART_CRAWLER_DATA_DIR": str(tmp_path / "store"),
        }
        code = main(argv, env=env, open_acquirer=opener)
        captured = capsys.readouterr()
        return code, captured.out, captured.err

    return run


def test_fetch_prints_front_matter_and_markdown(
    run_cli: Callable[..., tuple[int, str, str]],
) -> None:
    code, out, _ = run_cli(["fetch", URL])
    assert code == 0
    assert out.startswith(f"---\nurl: {URL}\n")
    assert "snapshot_id:" in out
    assert "# Jupiter facts" in out


def test_fetch_json_output_is_a_document(run_cli: Callable[..., tuple[int, str, str]]) -> None:
    code, out, _ = run_cli(["fetch", "--json", URL])
    assert code == 0
    assert Document.model_validate_json(out).url == URL


def test_missing_contact_url_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["fetch", URL], env={}) == 2
    assert "SMART_CRAWLER_CONTACT_URL" in capsys.readouterr().err


def test_policy_denied_exits_3(run_cli: Callable[..., tuple[int, str, str]]) -> None:
    code, _, err = run_cli(["fetch", URL], robots="User-agent: *\nContent-Signal: ai-input=no\n")
    assert code == 3
    assert "ai-signal" in err


def test_fetch_failure_exits_4(run_cli: Callable[..., tuple[int, str, str]]) -> None:
    code, _, err = run_cli(["fetch", URL], page=fail)
    assert code == 4
    assert "network" in err


def test_unexpected_error_exits_1_without_traceback(capsys: pytest.CaptureFixture[str]) -> None:
    async def broken(settings: Settings) -> Acquirer:
        raise RuntimeError("boom")

    env = {"SMART_CRAWLER_CONTACT_URL": CONTACT}
    assert main(["fetch", URL], env=env, open_acquirer=broken) == 1
    err = capsys.readouterr().err
    assert "internal error" in err
    assert "boom" in err
    assert "Traceback" not in err


def test_env_file_is_read_from_the_working_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("SMART_CRAWLER_CONTACT_URL", raising=False)
    monkeypatch.delenv("SMART_CRAWLER_DATA_DIR", raising=False)
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".env").write_text(
        "SMART_CRAWLER_CONTACT_URL=https://github.com/example-org/from-cwd\n"
        f"SMART_CRAWLER_DATA_DIR={tmp_path / 'store'}\n"
    )
    seen: list[Settings] = []

    async def capture(settings: Settings) -> Acquirer:
        seen.append(settings)
        raise ConfigError("stop here")

    assert main(["fetch", URL], open_acquirer=capture) == 2
    assert seen[0].contact_url == "https://github.com/example-org/from-cwd"
