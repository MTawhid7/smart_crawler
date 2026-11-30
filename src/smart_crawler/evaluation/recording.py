"""Recording evaluation fixtures from the live web.

Each case is fetched once through the real Acquirer: a user-initiated request,
with the configured bot identity, through the real policy gate. Every HTTP
exchange is written to the case's fixture directory, whatever the outcome; a
denial or a failure is itself a result worth keeping.

    uv run python scripts/record_fixtures.py [--only ID ...] [--max-age-days N]
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Literal

import httpx
from dotenv import find_dotenv, load_dotenv

from smart_crawler.evaluation.corpus import Case, load_manifest, save_manifest
from smart_crawler.evaluation.fixtures import FIXTURE_FILE, RecordingTransport, write_fixture
from smart_crawler.orchestration import Acquirer, ConfigError, FetchFailed, InvalidUrl, PolicyDenied
from smart_crawler.policy.gate import Clock, Sleep
from smart_crawler.policy.network import Resolver, system_resolver
from smart_crawler.settings import Settings, user_agent

DEFAULT_MANIFEST = Path("eval/corpus/manifest.yaml")
DEFAULT_DATA_DIR = Path("data/eval-recording")
EXIT_OK = 0
EXIT_USAGE = 2


@dataclass(frozen=True)
class RecordOutcome:
    case_id: str
    result: Literal["document", "denied", "failed"]
    access: str | None
    detail: str
    recorded_at: datetime


def license_text(case: Case, retrieved: date) -> str:
    return (
        f"License: {case.license}\n"
        f"Source: {case.url}\n"
        f"Attribution: {case.attribution}\n"
        f"Retrieved: {retrieved.isoformat()}\n"
        "Recorded by Smart Crawler's scripts/record_fixtures.py for evaluation; "
        "the bodies are stored exactly as the server sent them.\n"
    )


async def record_case(
    case: Case,
    settings: Settings,
    root: Path,
    *,
    inner: httpx.AsyncBaseTransport,
    resolver: Resolver = system_resolver,
    verify_peer: bool = True,
    clock: Clock = time.time,
    sleep: Sleep = asyncio.sleep,
) -> RecordOutcome:
    """Fetch one case live and write its fixture."""
    recorder = RecordingTransport(inner)
    acquirer = await Acquirer.open(
        settings,
        transport=recorder,
        resolver=resolver,
        verify_peer=verify_peer,
        clock=clock,
        sleep=sleep,
    )
    result: Literal["document", "denied", "failed"]
    access: str | None = None
    async with acquirer:
        try:
            document = await acquirer.fetch(case.url)
        except PolicyDenied as exc:
            result, detail = "denied", str(exc)
        except (FetchFailed, InvalidUrl) as exc:
            result, detail = "failed", str(exc)
        else:
            result, access, detail = "document", document.access.value, "; ".join(document.warnings)
    recorded_at = datetime.now(UTC)
    directory = root / case.fixture
    write_fixture(
        directory,
        case.id,
        recorder.exchanges,
        user_agent=user_agent(settings),
        recorded_at=recorded_at,
    )
    if case.redistributable:
        (directory / "LICENSE.txt").write_text(license_text(case, recorded_at.date()))
    return RecordOutcome(case.id, result, access, detail, recorded_at)


def _due(case: Case, root: Path, only: set[str], max_age: timedelta | None) -> bool:
    if case.synthetic:
        return False
    if only:
        return case.id in only
    if not (root / case.fixture / FIXTURE_FILE).is_file():
        return True
    if max_age is None or case.recorded_at is None:
        return max_age is not None
    return datetime.now(UTC) - case.recorded_at > max_age


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="record_fixtures.py",
        description="Record evaluation fixtures from the live web (missing ones by default).",
    )
    parser.add_argument("--only", nargs="+", default=[], metavar="ID", help="record these cases")
    parser.add_argument(
        "--max-age-days", type=float, help="also re-record fixtures older than this"
    )
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--root", type=Path, default=Path("."), help="the repository root")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--dry-run", action="store_true", help="list the cases, fetch nothing")
    return parser


async def _record_all(
    cases: list[Case],
    due: list[Case],
    args: argparse.Namespace,
    settings: Settings,
    inner_factory: Callable[[], httpx.AsyncBaseTransport],
    resolver: Resolver,
    verify_peer: bool,
) -> None:
    by_id = {case.id: index for index, case in enumerate(cases)}
    for case in due:
        outcome = await record_case(
            case,
            settings,
            args.root,
            inner=inner_factory(),
            resolver=resolver,
            verify_peer=verify_peer,
        )
        cases[by_id[case.id]] = case.model_copy(update={"recorded_at": outcome.recorded_at})
        save_manifest(args.manifest, cases)  # after every case, so an interruption keeps progress
        print(f"{case.id:45} {outcome.result:9} {outcome.access or '-':18} {outcome.detail}")


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    inner_factory: Callable[[], httpx.AsyncBaseTransport] | None = None,
    resolver: Resolver = system_resolver,
    verify_peer: bool = True,
) -> int:
    args = _parser().parse_args(argv)
    if env is None:
        load_dotenv(find_dotenv(usecwd=True))
        env = os.environ
    try:
        settings = replace(Settings.from_env(env), data_dir=args.data_dir)
        user_agent(settings)  # refuses to start without a contact URL
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    cases = load_manifest(args.manifest)
    max_age = timedelta(days=args.max_age_days) if args.max_age_days is not None else None
    due = [case for case in cases if _due(case, args.root, set(args.only), max_age)]
    if args.dry_run:
        for case in due:
            print(f"would record {case.id}: {case.url}")
        return EXIT_OK
    asyncio.run(
        _record_all(
            cases,
            due,
            args,
            settings,
            inner_factory or httpx.AsyncHTTPTransport,
            resolver,
            verify_peer,
        )
    )
    return EXIT_OK
