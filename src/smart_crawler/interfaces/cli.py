"""The smart-crawler command line.

    smart-crawler fetch URL [--json] [--data-dir DIR]

Exit codes: 0 a document was returned (whatever its access state), 1 an
unexpected internal error, 2 usage or configuration error, 3 denied by
policy, 4 the fetch failed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from collections.abc import Awaitable, Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from smart_crawler.domain import Document
from smart_crawler.orchestration import (
    Acquirer,
    ConfigError,
    FetchFailed,
    InvalidUrl,
    PolicyDenied,
)
from smart_crawler.settings import Settings

EXIT_OK = 0
EXIT_INTERNAL = 1
EXIT_USAGE = 2
EXIT_DENIED = 3
EXIT_FAILED = 4

Opener = Callable[[Settings], Awaitable[Acquirer]]
_PLAIN_SCALAR = re.compile(r"[A-Za-z0-9][\w./:?=&%+~#@,-]*")


def _scalar(value: str | None) -> str:
    """A YAML scalar: plain when unambiguous, else a JSON (= YAML) double-quoted string."""
    if value is None:
        return "null"
    if _PLAIN_SCALAR.fullmatch(value) and ": " not in value and " #" not in value:
        return value
    return json.dumps(value, ensure_ascii=False)


def front_matter(document: Document) -> str:
    fields: list[tuple[str, str | None]] = [
        ("url", document.url),
        ("canonical_url", document.canonical_url),
        ("title", document.title),
        ("fetched_at", document.fetched_at.isoformat()),
        ("access", document.access.value),
        ("language", document.language),
        ("snapshot_id", document.snapshot_id),
        ("document_id", document.id),
    ]
    lines = [f"{name}: {_scalar(value)}" for name, value in fields]
    return "---\n" + "\n".join(lines) + "\n---\n"


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="smart-crawler",
        description="Smart Crawler v1: web acquisition with full provenance.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    fetch = commands.add_parser(
        "fetch", help="fetch one URL and print it as Markdown with provenance"
    )
    fetch.add_argument("url")
    fetch.add_argument("--json", action="store_true", help="print the full Document as JSON")
    fetch.add_argument("--data-dir", type=Path, help="override SMART_CRAWLER_DATA_DIR")
    return parser


async def _fetch(opener: Opener, settings: Settings, url: str, as_json: bool) -> int:
    try:
        acquirer = await opener(settings)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    try:
        document = await acquirer.fetch(url)
    except InvalidUrl as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    except PolicyDenied as exc:
        print(f"denied: {exc}", file=sys.stderr)
        return EXIT_DENIED
    except FetchFailed as exc:
        print(f"fetch failed: {exc}", file=sys.stderr)
        return EXIT_FAILED
    finally:
        await acquirer.aclose()
    for warning in document.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    if as_json:
        print(document.model_dump_json(indent=2))
    else:
        print(front_matter(document) + document.markdown)
    return EXIT_OK


def main(
    argv: Sequence[str] | None = None,
    *,
    env: Mapping[str, str] | None = None,
    open_acquirer: Opener | None = None,
) -> int:
    try:
        args = _parser().parse_args(argv)
    except SystemExit as exc:  # argparse exits on --help and on usage errors
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    if env is None:
        load_dotenv(find_dotenv(usecwd=True))  # the .env of the directory the user is in
        env = os.environ
    try:
        settings = Settings.from_env(env)
    except ConfigError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_USAGE
    if args.data_dir is not None:
        settings = replace(settings, data_dir=args.data_dir)
    try:
        return asyncio.run(_fetch(open_acquirer or Acquirer.open, settings, args.url, args.json))
    except Exception as exc:  # a bug, not a user error: say so in one line
        print(f"internal error: {type(exc).__name__}: {exc}", file=sys.stderr)
        return EXIT_INTERNAL


if __name__ == "__main__":
    raise SystemExit(main())
