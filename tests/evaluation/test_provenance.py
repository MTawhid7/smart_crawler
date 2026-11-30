"""The independent provenance checker and policy auditor catch tampering with a real store."""

import ast
import gzip
import sqlite3
from datetime import UTC, datetime
from pathlib import Path

import pytest
from conftest import FakeClock, FakeSleep

from smart_crawler.evaluation import audit, provenance
from smart_crawler.evaluation.audit import audit_policy
from smart_crawler.evaluation.fixtures import RecordedExchange, ReplayTransport, write_fixture
from smart_crawler.evaluation.provenance import check_provenance
from smart_crawler.orchestration import Acquirer
from smart_crawler.policy.network import Resolver
from smart_crawler.settings import Settings

HTML = (
    "<!doctype html><html lang='en'><head><title>Mill</title></head><body><article>"
    + "".join(
        f"<p>The old water mill on the river still grinds flour on Saturdays, part {n}.</p>"
        for n in range(6)
    )
    + "</article></body></html>"
).encode()


@pytest.fixture
async def fetched(
    tmp_path: Path,
    test_settings: Settings,
    public_resolver: Resolver,
    clock: FakeClock,
    fake_sleep: FakeSleep,
) -> tuple[Path, list[str]]:
    directory = tmp_path / "fixture"
    page = [("content-type", "text/html; charset=utf-8")]
    write_fixture(
        directory,
        "mill",
        [
            RecordedExchange("https://mill.test/robots.txt", 200, [], b"User-agent: *\nAllow: /\n"),
            RecordedExchange("https://mill.test/a", 200, page, HTML),
            RecordedExchange("https://mill.test/b", 301, [("location", "/c")], b""),
            RecordedExchange("https://mill.test/c", 200, page, HTML.replace(b"Mill", b"Mill C")),
        ],
        user_agent="ua",
        recorded_at=datetime(2026, 11, 30, tzinfo=UTC),
    )
    acquirer = await Acquirer.open(
        test_settings,
        transport=ReplayTransport(directory),
        resolver=public_resolver,
        verify_peer=False,
        clock=clock,
        sleep=fake_sleep,
    )
    async with acquirer:
        ids = [
            (await acquirer.fetch(url)).id for url in ("https://mill.test/a", "https://mill.test/b")
        ]
    return test_settings.data_dir, ids


def sql(data_dir: Path, statement: str, *params: object) -> None:
    with sqlite3.connect(data_dir / "smart_crawler.db") as conn:
        conn.execute(statement, params)


def decision_of(data_dir: Path, document_id: str) -> str:
    with sqlite3.connect(data_dir / "smart_crawler.db") as conn:
        row = conn.execute(
            "SELECT s.decision_id FROM documents d JOIN snapshots s ON s.id = d.snapshot_id"
            " WHERE d.id = ?",
            (document_id,),
        ).fetchone()
    return str(row[0])


async def test_clean_run_has_no_problems(fetched: tuple[Path, list[str]]) -> None:
    data_dir, ids = fetched
    assert check_provenance(data_dir, ids) == []
    assert audit_policy(data_dir) == []


async def test_unknown_document_is_a_problem(fetched: tuple[Path, list[str]]) -> None:
    data_dir, _ = fetched
    assert check_provenance(data_dir, ["0" * 32]) == [f"{'0' * 32}: no document row"]


async def test_corrupted_blob_is_caught(fetched: tuple[Path, list[str]]) -> None:
    data_dir, ids = fetched
    for blob in (data_dir / "blobs").rglob("*.gz"):
        blob.write_bytes(gzip.compress(b"something else"))
    problems = check_provenance(data_dir, ids[:1])
    assert any("blob" in p and "does not hash" in p for p in problems)


async def test_wrong_document_id_is_caught(fetched: tuple[Path, list[str]]) -> None:
    data_dir, ids = fetched
    sql(
        data_dir,
        "UPDATE documents SET json = json_set(json, '$.processor_version', 'other') WHERE id = ?",
        ids[0],
    )
    assert any("document id" in p for p in check_provenance(data_dir, ids[:1]))


async def test_snapshot_without_allowed_decision_is_caught(fetched: tuple[Path, list[str]]) -> None:
    data_dir, ids = fetched
    sql(
        data_dir,
        "UPDATE policy_decisions SET json = json_set(json, '$.allowed', json('false')) WHERE id = ?",
        decision_of(data_dir, ids[0]),
    )
    assert any("not an allowed decision" in p for p in check_provenance(data_dir, ids[:1]))
    assert any("without an allowed decision" in v for v in audit_policy(data_dir))


async def test_redirected_document_traces_to_its_final_hop(fetched: tuple[Path, list[str]]) -> None:
    data_dir, ids = fetched
    with sqlite3.connect(data_dir / "smart_crawler.db") as conn:
        url = conn.execute(
            "SELECT json_extract(json, '$.url') FROM policy_decisions WHERE id = ?",
            (decision_of(data_dir, ids[1]),),
        ).fetchone()[0]
    assert url == "https://mill.test/c"
    assert check_provenance(data_dir, ids[1:]) == []


async def test_allowed_decision_with_denying_signal_is_a_violation(
    fetched: tuple[Path, list[str]],
) -> None:
    data_dir, ids = fetched
    sql(
        data_dir,
        "UPDATE policy_decisions"
        " SET json = json_set(json, '$.signals.content_signal', json('{\"ai-input\": false}'))"
        " WHERE id = ?",
        decision_of(data_dir, ids[0]),
    )
    assert any("ai-input" in v for v in audit_policy(data_dir))


async def test_autonomous_admission_against_robots_is_a_violation(
    fetched: tuple[Path, list[str]],
) -> None:
    data_dir, ids = fetched
    sql(
        data_dir,
        "UPDATE policy_decisions SET json = json_set(json, '$.effective_class', 'autonomous',"
        " '$.robots.applied', json('true'), '$.robots.allowed', json('false')) WHERE id = ?",
        decision_of(data_dir, ids[0]),
    )
    assert any("robots.txt" in v for v in audit_policy(data_dir))


async def test_admissions_closer_than_the_interval_are_a_violation(
    fetched: tuple[Path, list[str]],
) -> None:
    data_dir, _ = fetched
    assert audit_policy(data_dir, min_interval_s=1.0) == []
    violations = audit_policy(data_dir, min_interval_s=5.0)
    assert violations and all("mill.test" in v and "apart" in v for v in violations)


@pytest.mark.parametrize("module", [provenance, audit])
def test_checkers_import_no_storage_domain_or_model_code(module: object) -> None:
    tree = ast.parse(Path(module.__file__).read_text())  # type: ignore[attr-defined]
    imported = {
        name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for name in (
            [alias.name for alias in node.names]
            if isinstance(node, ast.Import)
            else [node.module or ""]
        )
    }
    assert not any(name.startswith(("smart_crawler", "pydantic")) for name in imported), imported
