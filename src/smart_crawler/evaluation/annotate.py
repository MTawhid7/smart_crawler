"""The gold annotation tool: view a recorded page, draft gold by reference, check, sample, review.

Gold quotes are picked by reference (p12 = paragraph 12's first sentence,
p12s2 = its second sentence, p12* = the whole paragraph), so the tool writes
the page's own text and nothing is retyped (the verbatim rule).

    uv run python scripts/gold.py show ID [--grep PATTERN]
    uv run python scripts/gold.py draft ID --include p3,p17s2 --exclude p1* [...]
    uv run python scripts/gold.py check [ID ...]
    uv run python scripts/gold.py sample
    uv run python scripts/gold.py sheet --out PATH
    uv run python scripts/gold.py review ID --status human-verified --note TEXT
"""

from __future__ import annotations

import argparse
import contextlib
import gzip
import hashlib
import json
import re
import sys
import zlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import lxml.etree
import lxml.html

from smart_crawler.domain import Access, DenyReason
from smart_crawler.evaluation.corpus import Case, load_manifest
from smart_crawler.evaluation.fixtures import FIXTURE_FILE, Exchange, fixture_body, read_fixture
from smart_crawler.evaluation.gold import (
    Expected,
    Gold,
    GoldMetadata,
    MainContent,
    Review,
    check_gold,
    load_gold,
    save_gold,
)
from smart_crawler.evaluation.text import reference_paragraphs, sentences
from smart_crawler.process.decode import decode_html

SAMPLE_SEED = 20261130
SAMPLE_SHARE = 0.2
SHORT = 40  # characters: shorter paragraphs are navigation-like and listed compactly
_REF = re.compile(r"^p(\d+)(?:s(\d+)|(\*))?$")


@dataclass(frozen=True)
class PageView:
    case_id: str
    url: str
    paragraphs: list[str]
    head: dict[str, list[str]]


def decoded_body(exchange: Exchange, raw: bytes) -> bytes:
    """A recorded body with its content coding removed (gzip or deflate)."""
    coding = next(
        (value.strip().lower() for name, value in exchange.headers if name == "content-encoding"),
        "",
    )
    if coding in ("gzip", "x-gzip"):
        return gzip.decompress(raw)
    if coding == "deflate":
        try:
            return zlib.decompress(raw)
        except zlib.error:
            return zlib.decompress(raw, -15)  # raw deflate, without the zlib wrapper
    return raw


def _content_type(exchange: Exchange) -> str | None:
    return next((v for k, v in exchange.headers if k == "content-type"), None)


def _final_page(directory: Path) -> tuple[Exchange, bytes]:
    fixture = read_fixture(directory)
    pages = [e for e in fixture.exchanges if not e.url.endswith("/robots.txt")]
    if not pages:
        raise ValueError(f"{directory}: no page exchange recorded")
    final = pages[-1]
    return final, decoded_body(final, fixture_body(directory, final))


def _jsonld_items(data: Any) -> Iterator[dict[str, Any]]:
    stack = [data]
    while stack:
        item = stack.pop()
        if isinstance(item, list):
            stack.extend(reversed(item))
        elif isinstance(item, dict):
            yield item
            stack.extend(v for v in item.values() if isinstance(v, (dict, list)))


def _names(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return _names(value.get("name"))
    if isinstance(value, list):
        return [name for item in value for name in _names(item)]
    return []


def _head_facts(body: bytes, content_type: str | None) -> dict[str, list[str]]:
    facts: dict[str, list[str]] = {}

    def add(key: str, value: object) -> None:
        text = " ".join(str(value).split()) if value is not None else ""
        if text and text not in facts.setdefault(key, []):
            facts[key].append(text)

    text, _ = decode_html(body, content_type)
    text = re.sub(r"^\s*<\?xml[^>]*\?>", "", text, count=1)
    try:
        root = lxml.html.document_fromstring(text)
    except (lxml.etree.ParserError, ValueError):
        return facts
    for element in root.iter("title"):
        add("title", element.text_content())
    for element in root.iter("h1"):
        add("h1", element.text_content())
        break
    add("lang", root.get("lang"))
    for link in root.iter("link"):
        if "canonical" in (link.get("rel") or "").lower().split():
            add("canonical", link.get("href"))
    for meta in root.iter("meta"):
        key = (meta.get("name") or meta.get("property") or "").lower()
        if key in {"author", "article:published_time", "article:modified_time", "og:title"}:
            add(f"meta {key}", meta.get("content"))
    for element in root.iter("time"):
        if len(facts.get("time", [])) < 5:
            add("time", element.get("datetime") or element.text_content())
    for script in root.iter("script"):
        if (script.get("type") or "").lower() != "application/ld+json":
            continue
        with contextlib.suppress(ValueError):  # malformed JSON-LD is common; skip it
            for item in _jsonld_items(json.loads(script.text or "")):
                for key in ("headline", "datePublished", "dateModified"):
                    add(f"jsonld {key}", item.get(key) if isinstance(item.get(key), str) else None)
                for name in _names(item.get("author")):
                    add("jsonld author", name)
    return facts


def page_view(case: Case, root: Path) -> PageView:
    final, body = _final_page(root / case.fixture)
    content_type = _content_type(final)
    return PageView(
        case_id=case.id,
        url=final.url,
        paragraphs=reference_paragraphs(body, content_type),
        head=_head_facts(body, content_type),
    )


def resolve(view: PageView, ref: str) -> str:
    """The verbatim text a reference names: p12, p12s2 or p12*."""
    match = _REF.match(ref.strip())
    if not match:
        raise ValueError(f"not a paragraph reference: {ref!r} (use p12, p12s2 or p12*)")
    number = int(match.group(1))
    if not 1 <= number <= len(view.paragraphs):
        raise ValueError(f"{ref}: the page has paragraphs p1-p{len(view.paragraphs)}")
    paragraph = view.paragraphs[number - 1]
    if match.group(3):
        return paragraph
    parts = sentences(paragraph)
    index = int(match.group(2) or 1)
    if not 1 <= index <= len(parts):
        raise ValueError(f"{ref}: paragraph {number} has {len(parts)} sentence(s)")
    return parts[index - 1]


def render_view(
    view: PageView, *, width: int = 110, window: int = 12, grep: str | None = None
) -> str:
    numbered = list(enumerate(view.paragraphs, start=1))
    lines = [f"# {view.case_id}: {view.url} ({len(numbered)} paragraphs)", "", "## Page facts"]
    lines += [f"{key}: {' | '.join(values)}" for key, values in view.head.items()]

    def row(number: int, text: str) -> str:
        count = len(sentences(text))
        return f"p{number} [{count}s] {text[:width]}" + ("…" if len(text) > width else "")

    if grep:
        pattern = re.compile(grep, re.IGNORECASE)
        lines += ["", f"## Paragraphs matching {grep!r}"]
        lines += [row(n, p) for n, p in numbered if pattern.search(p)]
        return "\n".join(lines)
    long = [(n, p) for n, p in numbered if len(p) >= SHORT]
    short = [(n, p) for n, p in numbered if len(p) < SHORT]
    if len(long) <= 3 * window:
        sections = [("Long paragraphs", long)]
    else:
        middle = len(long) // 2 - window // 2
        sections = [
            ("Long paragraphs: start", long[:window]),
            ("Long paragraphs: middle", long[middle : middle + window]),
            ("Long paragraphs: end", long[-window:]),
        ]
    for title, rows in sections:
        lines += ["", f"## {title}"] + [row(n, p) for n, p in rows]
    shown = short if len(short) <= 100 else short[:60] + short[-40:]
    lines += ["", f"## Short paragraphs ({len(short)}, {len(shown)} shown)"]
    lines.append(" · ".join(f"p{n} {p}" for n, p in shown))
    return "\n".join(lines)


def draw_sample(
    cases: list[Case], seed: int = SAMPLE_SEED, share: float = SAMPLE_SHARE
) -> list[str]:
    """A stratified sample of case ids: max(1, round(share * n)) per page type.

    Within a page type, cases are ranked by a seeded hash of their id, so a case's
    chance of being drawn never depends on other page types: adding the gold of a
    new page type adds cases to the sample and removes none.
    """
    groups: dict[str, list[str]] = {}
    for case in cases:
        groups.setdefault(case.page_type, []).append(case.id)
    chosen: list[str] = []
    for page_type in sorted(groups):
        ranked = sorted(
            groups[page_type],
            key=lambda case_id: hashlib.sha256(f"{seed}:{case_id}".encode()).hexdigest(),
        )
        chosen += sorted(ranked[: max(1, round(share * len(ranked)))])
    return chosen


def _quoted(items: list[str]) -> list[str]:
    return [f"{n}. “{item}”" for n, item in enumerate(items, start=1)] or ["(none)"]


def review_sheet(cases: list[Case], golds: dict[str, Gold]) -> str:
    lines = [
        "# Gold review sample",
        "",
        f"Drawn with seed {SAMPLE_SEED} (cases ranked by a seeded hash of their id), {SAMPLE_SHARE:.0%} per page type "
        "(at least one case each), from the cases that have gold.",
        "",
        "For each case, open the URL and check that:",
        "",
        "- every **must include** sentence belongs to the page's main content;",
        "- every **must exclude** snippet is boilerplate (navigation, footer, banners);",
        "- the **metadata** is what the page states (an empty field means the page does not "
        "state it);",
        "- the **expected outcome** is right.",
        "",
        "Reply with the case ids you accept, and for any you dispute, the item and why.",
    ]
    for number, case in enumerate(cases, start=1):
        gold = golds[case.id]
        meta = gold.metadata
        expected = gold.expected
        lines += [
            "",
            f"## {number}. `{case.id}` ({case.page_type})",
            "",
            f"- URL: {case.url}",
            f"- Recorded copy: `{case.fixture}` (what the gold was drafted from; "
            "`scripts/gold.py show " + case.id + "` prints it)",
            f"- Expected outcome: {expected.outcome}"
            + (f", access `{expected.access.value}`" if expected.access else "")
            + (f", denied for `{expected.deny_reason.value}`" if expected.deny_reason else ""),
            f"- Title: {meta.title or '—'}",
            f"- Published / modified: {meta.published or '—'} / {meta.modified or '—'}",
            f"- Authors: {', '.join(meta.authors) or '—'}",
            f"- Language: {meta.language or '—'}; canonical URL: {meta.canonical_url or '—'}",
            "",
            "Must include:",
            "",
            *_quoted(gold.main_content.must_include),
            "",
            "Must exclude:",
            "",
            *_quoted(gold.main_content.must_exclude),
        ]
        if expected.forbidden:
            lines += ["", "Must never be extracted:", "", *_quoted(expected.forbidden)]
    return "\n".join(lines) + "\n"


# --- command line -------------------------------------------------------------------


def _refs(view: PageView, value: str | None) -> list[str]:
    return [resolve(view, ref) for ref in (value or "").split(",") if ref.strip()]


def _gold_path(root: Path, case: Case) -> Path:
    return root / (case.gold or f"eval/gold/{case.id}.yaml")


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="gold.py", description="Draft and review gold data.")
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("show", help="print a recorded page's numbered paragraphs")
    show.add_argument("case_id")
    show.add_argument("--grep", help="only paragraphs matching this regular expression")
    show.add_argument("--window", type=int, default=12)
    draft = commands.add_parser("draft", help="write a case's gold file (status draft)")
    draft.add_argument("case_id")
    draft.add_argument("--include", help="comma-separated references: p3,p17s2,p20*")
    draft.add_argument("--exclude", help="comma-separated references")
    draft.add_argument("--include-text", action="append", default=[])
    draft.add_argument("--exclude-text", action="append", default=[])
    for name in ("title", "published", "modified", "language", "canonical"):
        draft.add_argument(f"--{name}")
    draft.add_argument("--author", action="append", default=[])
    draft.add_argument("--outcome", choices=["document", "denied", "failed"], default="document")
    draft.add_argument("--access", choices=[a.value for a in Access] + ["none"], default="open")
    draft.add_argument("--deny-reason", choices=[r.value for r in DenyReason])
    draft.add_argument("--forbidden", action="append", default=[])
    draft.add_argument("--note", default="")
    check = commands.add_parser("check", help="verify gold quotes against the recorded pages")
    check.add_argument("case_ids", nargs="*")
    commands.add_parser("sample", help="print the seeded review sample")
    sheet = commands.add_parser("sheet", help="write the review sheet for the sample")
    sheet.add_argument("--out", type=Path, required=True)
    review = commands.add_parser("review", help="record the owner's review of a case")
    review.add_argument("case_id")
    review.add_argument("--status", choices=["draft", "human-verified", "disputed"], required=True)
    review.add_argument("--note", default="")
    review.add_argument("--reviewer", default="project owner")
    return parser


def main(
    argv: Sequence[str] | None = None, *, root: Path = Path("."), manifest: Path | None = None
) -> int:
    args = _parser().parse_args(argv)
    cases = {
        case.id: case for case in load_manifest(manifest or root / "eval/corpus/manifest.yaml")
    }
    with_gold = [case for case in cases.values() if _gold_path(root, case).is_file()]

    if args.command == "show":
        print(render_view(page_view(cases[args.case_id], root), window=args.window, grep=args.grep))
        return 0
    if args.command == "draft":
        case = cases[args.case_id]
        view = page_view(case, root)
        access = None if args.access == "none" else Access(args.access)
        gold = Gold(
            case_id=case.id,
            main_content=MainContent(
                must_include=_refs(view, args.include) + args.include_text,
                must_exclude=_refs(view, args.exclude) + args.exclude_text,
            ),
            metadata=GoldMetadata(
                title=args.title,
                published=args.published,
                modified=args.modified,
                authors=args.author,
                language=args.language,
                canonical_url=args.canonical,
            ),
            expected=Expected(
                outcome=args.outcome,
                access=access,
                deny_reason=DenyReason(args.deny_reason) if args.deny_reason else None,
                forbidden=args.forbidden,
            ),
            review=Review(note=args.note),
        )
        save_gold(_gold_path(root, case), gold)
        print(f"wrote {_gold_path(root, case)}")
        return 0
    if args.command == "check":
        selected = [cases[i] for i in args.case_ids] if args.case_ids else with_gold
        problems = 0
        for case in selected:
            if not (root / case.fixture / FIXTURE_FILE).is_file():
                print(f"{case.id}: skipped, no fixture on this machine")
                continue
            for problem in check_gold(
                load_gold(_gold_path(root, case)), page_view(case, root).paragraphs
            ):
                problems += 1
                print(f"{case.id}: {problem}")
        print(f"{len(selected)} case(s) checked, {problems} problem(s)")
        return 1 if problems else 0
    if args.command == "sample":
        print("\n".join(draw_sample(with_gold)))
        return 0
    if args.command == "sheet":
        sample = [cases[i] for i in draw_sample(with_gold)]
        golds = {case.id: load_gold(_gold_path(root, case)) for case in sample}
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(review_sheet(sample, golds), encoding="utf-8")
        print(f"wrote {args.out} ({len(sample)} cases)")
        return 0
    if args.command == "review":
        case = cases[args.case_id]
        path = _gold_path(root, case)
        gold = load_gold(path)
        review = Review(
            status=args.status, reviewer=args.reviewer, reviewed_at=date.today(), note=args.note
        )
        save_gold(path, gold.model_copy(update={"review": review}))
        print(f"{case.id}: {args.status}")
        return 0
    print(f"unknown command {args.command}", file=sys.stderr)  # pragma: no cover
    return 2  # pragma: no cover
