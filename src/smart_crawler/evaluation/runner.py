"""Replay the corpus through the real `fetch` operation and report against gold.

    uv run python scripts/eval_fetch.py [--subset public|all] [--markdown PATH] [--json PATH]

Each case is fetched from its fixture by a real Acquirer (fetcher, decoder,
policy gate, processing), with the real clock, so rate-limit waits are real.
After the run, the independent provenance checker and policy auditor read the
store the run wrote. The command exits 1 when an invariant fails.
"""

from __future__ import annotations

import argparse
import asyncio
import dataclasses
import hashlib
import json
import subprocess
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from smart_crawler.evaluation.annotate import page_view
from smart_crawler.evaluation.audit import audit_policy
from smart_crawler.evaluation.corpus import Case, load_manifest
from smart_crawler.evaluation.fixtures import FIXTURE_FILE, ReplayTransport
from smart_crawler.evaluation.gold import Gold, check_gold, load_gold
from smart_crawler.evaluation.metrics import Aggregate, FetchScore, Outcome, aggregate, score_fetch
from smart_crawler.evaluation.provenance import check_provenance
from smart_crawler.orchestration import Acquirer, FetchFailed, InvalidUrl, PolicyDenied
from smart_crawler.process.document import PROCESSOR_VERSION
from smart_crawler.settings import Settings

# Replay never reaches the network; this contact URL is a reserved name (RFC 2606).
REPLAY_CONTACT_URL = "https://replay.invalid/smart-crawler"
REPLAY_ADDRESS = "93.184.215.14"  # any public address: the SSRF guard checks it, nothing connects
ALL_STATUSES = {"draft", "human-verified"}


async def _public_resolver(host: str, port: int) -> list[str]:
    return [REPLAY_ADDRESS]


@dataclass
class RunResult:
    scores: list[FetchScore] = field(default_factory=list)
    misses: dict[str, list[str]] = field(default_factory=dict)
    gold_problems: dict[str, list[str]] = field(default_factory=dict)  # failed the verbatim check
    provenance: list[str] = field(default_factory=list)
    violations: list[str] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)
    config: dict[str, str] = field(default_factory=dict)
    documents: int = 0

    @property
    def forbidden(self) -> dict[str, list[str]]:
        return {s.case_id: s.forbidden_found for s in self.scores if s.forbidden_found}

    @property
    def invariants(self) -> dict[str, bool]:
        return {
            "provenance": not self.provenance,
            "policy": not self.violations,
            "paywall": not self.forbidden,
            "replay": not self.misses,
            "gold": not self.gold_problems,
        }

    @property
    def ok(self) -> bool:
        return all(self.invariants.values())

    def to_json(self) -> str:
        data = dataclasses.asdict(self)
        data["invariants"] = self.invariants
        return json.dumps(data, indent=2, ensure_ascii=False)


def _git_commit(root: Path) -> str:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            check=True,
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"
    return completed.stdout.strip()


async def _fetch_one(case: Case, directory: Path, settings: Settings) -> tuple[Outcome, list[str]]:
    transport = ReplayTransport(directory)
    acquirer = await Acquirer.open(
        settings, transport=transport, resolver=_public_resolver, verify_peer=False
    )
    async with acquirer:
        try:
            outcome = Outcome("document", await acquirer.fetch(case.url))
        except PolicyDenied as exc:
            outcome = Outcome("denied", deny_reason=exc.decision.reason, detail=str(exc))
        except (FetchFailed, InvalidUrl) as exc:
            outcome = Outcome("failed", detail=str(exc))
    return outcome, transport.misses


def _gold_problems(case: Case, root: Path, gold: Gold) -> list[str]:
    """The verbatim check, run before a case is scored."""
    content = gold.main_content
    if not (content.must_include or content.must_exclude or gold.expected.forbidden):
        return check_gold(gold, [])  # nothing to look up in the page
    try:
        paragraphs = page_view(case, root).paragraphs
    except ValueError as exc:
        return [f"cannot read the recorded page: {exc}"]
    return check_gold(gold, paragraphs)


async def run_fetch(cases: list[Case], *, root: Path, data_dir: Path) -> RunResult:
    result = RunResult(
        config={
            "commit": _git_commit(root),
            "processor_version": PROCESSOR_VERSION,
            "started_at": datetime.now(UTC).isoformat(timespec="seconds"),
            "tier": "D",
            "mode": "replay",
        }
    )
    settings = Settings(contact_url=REPLAY_CONTACT_URL, data_dir=data_dir)
    document_ids: list[str] = []
    for case in cases:
        gold_path = root / (case.gold or f"eval/gold/{case.id}.yaml")
        if "fetch" not in case.operations:
            result.skipped[case.id] = "no fetch operation"
        elif not (root / case.fixture / FIXTURE_FILE).is_file():
            result.skipped[case.id] = "no fixture here (local fixtures are recorded per machine)"
        elif not gold_path.is_file():
            result.skipped[case.id] = "no gold"
        elif problems := _gold_problems(case, root, load_gold(gold_path)):
            result.gold_problems[case.id] = problems  # never scored against broken gold
        else:
            outcome, misses = await _fetch_one(case, root / case.fixture, settings)
            if misses:
                result.misses[case.id] = misses
            if outcome.document is not None:
                document_ids.append(outcome.document.id)
            result.scores.append(score_fetch(case, load_gold(gold_path), outcome))
    result.documents = len(document_ids)
    if result.scores:
        result.provenance = check_provenance(data_dir, document_ids)
        result.violations = audit_policy(data_dir)
    return result


# --- report -------------------------------------------------------------------------


def _percent(value: float | None) -> str:
    return "—" if value is None else f"{value:.0%}"


def _aggregate_table(aggregates: dict[str, Aggregate]) -> list[str]:
    if not aggregates:
        return ["No cases with this gold status yet."]
    lines = [
        "| Page type | Cases | Inclusion recall | Exclusion precision | Metadata accuracy "
        "| Outcome accuracy | Unstated dates |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, agg in aggregates.items():
        label = "**all**" if name == "all" else name
        lines.append(
            f"| {label} | {agg.cases} | {_percent(agg.inclusion_recall)} | "
            f"{_percent(agg.exclusion_precision)} | {_percent(agg.metadata_accuracy)} | "
            f"{_percent(agg.outcome_accuracy)} | {agg.unstated_dates} |"
        )
    return lines


def render_report(result: RunResult) -> str:
    verified = sum(s.gold_status == "human-verified" for s in result.scores)
    lines = ["## Configuration", "", "| Setting | Value |", "|---|---|"]
    lines += [f"| {key} | `{value}` |" for key, value in result.config.items()]
    lines += [
        f"| cases scored | {len(result.scores)} ({verified} with human-verified gold) |",
        "",
        "## Invariants",
        "",
        "| Invariant | Result |",
        "|---|---|",
        f"| Provenance: every document traces to an allowed decision, a snapshot and a blob "
        f"that hashes to its name | {'holds' if not result.provenance else 'FAILS'} "
        f"({result.documents} documents, {len(result.provenance)} problems) |",
        f"| Policy: no request allowed against AI-usage signals or robots.txt, no admissions "
        f"closer than the rate limit | {'holds' if not result.violations else 'FAILS'} "
        f"({len(result.violations)} violations) |",
        f"| Paywall: no text marked as paywalled is extracted | "
        f"{'holds' if not result.forbidden else 'FAILS'} ({len(result.forbidden)} cases) |",
        f"| Replay: every request was recorded | {'holds' if not result.misses else 'FAILS'} "
        f"({sum(len(m) for m in result.misses.values())} misses) |",
        f"| Gold: every gold file passes the verbatim check against its fixture | "
        f"{'holds' if not result.gold_problems else 'FAILS'} "
        f"({len(result.gold_problems)} cases not scored) |",
    ]
    gold_lines = [f"{case_id}: {p}" for case_id, ps in result.gold_problems.items() for p in ps]
    for title, problems in (
        ("Provenance problems", result.provenance),
        ("Violations", result.violations),
        ("Gold problems", gold_lines),
    ):
        if problems:
            lines += ["", f"### {title}", "", *[f"- {p}" for p in problems]]
    lines += [
        "",
        "## Aggregates: all gold",
        "",
        *_aggregate_table(aggregate(result.scores, statuses=ALL_STATUSES)),
    ]
    lines += [
        "",
        "## Aggregates: human-verified gold only",
        "",
        *_aggregate_table(aggregate(result.scores, statuses={"human-verified"})),
        "",
        "## Per case",
        "",
        "| Case | Type | Gold | Outcome | Included | Excluded | Metadata | Unstated dates |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for s in result.scores:
        meta_ok = sum(s.metadata.values())
        wrong = [name for name, ok in s.metadata.items() if not ok]
        lines.append(
            f"| `{s.case_id}` | {s.page_type} | {s.gold_status} | "
            f"{'ok' if s.outcome_ok else 'WRONG'} | {s.included}/{s.include_total} | "
            f"{s.excluded}/{s.exclude_total} | {meta_ok}/{len(s.metadata)}"
            + (f" (wrong: {', '.join(wrong)})" if wrong else "")
            + f" | {', '.join(s.unstated_dates) or '—'} |"
        )
    if result.skipped:
        lines += ["", "## Skipped", "", "| Case | Reason |", "|---|---|"]
        lines += [f"| `{case_id}` | {reason} |" for case_id, reason in result.skipped.items()]
    return "\n".join(lines) + "\n"


# --- command line -------------------------------------------------------------------


def main(argv: Sequence[str] | None = None, *, root: Path = Path(".")) -> int:
    parser = argparse.ArgumentParser(prog="eval_fetch.py", description=__doc__)
    parser.add_argument("--subset", choices=["public", "all"], default="all")
    parser.add_argument("--manifest", type=Path)
    parser.add_argument("--markdown", type=Path, help="write the report here")
    parser.add_argument("--json", type=Path, help="write the full result here")
    args = parser.parse_args(argv)
    manifest = args.manifest or root / "eval/corpus/manifest.yaml"
    cases = load_manifest(manifest)
    if args.subset == "public":
        cases = [case for case in cases if case.redistributable]
    with tempfile.TemporaryDirectory(prefix="smart-crawler-eval-") as data_dir:
        result = asyncio.run(run_fetch(cases, root=root, data_dir=Path(data_dir)))
    result.config["subset"] = args.subset
    result.config["manifest_sha256"] = hashlib.sha256(manifest.read_bytes()).hexdigest()[:16]
    for path, text in ((args.markdown, render_report(result)), (args.json, result.to_json())):
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
    overall = aggregate(result.scores, statuses=ALL_STATUSES).get("all")
    print(
        f"{len(result.scores)} cases scored, {len(result.skipped)} skipped; "
        f"inclusion {_percent(overall.inclusion_recall if overall else None)}, "
        f"exclusion {_percent(overall.exclusion_precision if overall else None)}; "
        f"invariants {'hold' if result.ok else 'FAIL'}"
    )
    return 0 if result.ok else 1
