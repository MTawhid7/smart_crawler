"""Documentation conventions from the v1 design (docs/design/2026-11-30-v1-platform-design.md §7, §9).

REQUIRED_DOCS grows as each documentation task lands; the structural checks
apply to every research note and ADR that exists.
"""

import re
from pathlib import Path

import pytest

DOCS = Path(__file__).resolve().parents[2] / "docs"

REQUIRED_DOCS: list[str] = [
    "concepts/README.md",
    "concepts/glossary.md",
    "concepts/data-model-and-provenance.md",
    "concepts/fetch-pipeline.md",
    "concepts/v0-prototype-design.md",
    "design/2026-11-30-v1-platform-design.md",
    "guides/README.md",
    "reference/README.md",
    "reference/configuration.md",
    "reference/cli.md",
    "reference/evaluation-harness.md",
    "evaluation/results/2026-11-30-fetch-baseline.md",
    "journal/README.md",
    "plans/README.md",
    "assessment/2026-11-30-v0-prototype-assessment.md",
    "research/README.md",
    "research/crawler-architecture.md",
    "research/fetching-and-rendering.md",
    "research/content-extraction.md",
    "research/classic-web-information-extraction.md",
    "research/deterministic-qa-and-weak-supervision.md",
    "research/llm-extraction-economics.md",
    "research/focused-and-llm-guided-crawling.md",
    "research/document-parsing.md",
    "research/dedup-and-freshness.md",
    "research/source-credibility.md",
    "research/verification-and-attribution.md",
    "research/agentic-browsing.md",
    "research/llm-agent-security.md",
    "research/web-standards-and-etiquette.md",
    "research/tools-landscape.md",
    "decisions/README.md",
    "decisions/0000-template.md",
    "decisions/0001-record-architecture-decisions.md",
    "decisions/0002-rebuild-core-salvage-selectively.md",
    "decisions/0003-own-the-core-ports-and-adapters.md",
    "decisions/0004-python-asyncio-uv.md",
    "decisions/0005-provenance-first-data-model.md",
    "decisions/0006-tiered-fetching.md",
    "decisions/0007-llm-usage-policy.md",
    "decisions/0008-crawler-etiquette.md",
    "decisions/0009-sqlite-first-storage.md",
    "decisions/0010-evaluation-driven-development.md",
    "decisions/0011-deterministic-first-walking-skeleton.md",
    "decisions/0012-capability-tiers-graceful-degradation.md",
    "decisions/0013-site-recipes.md",
    "decisions/0014-license-and-fixture-redistribution.md",
    "decisions/0015-eval-gold-production.md",
    "decisions/0016-ai-usage-signal-interpretation.md",
    "evaluation/README.md",
    "evaluation/methodology.md",
    "evaluation/annotation-guidelines.md",
    "evaluation/corpus.md",
    "roadmap.md",
    "journal/2026-11-30-from-prototype-to-v1-design.md",
    "index.md",
]

_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_ALLOWED_EMAIL = re.compile(r"^noreply@|@example\.(?:com|org|net)$", re.IGNORECASE)


def _markdown_files() -> list[Path]:
    return sorted(DOCS.rglob("*.md"))


def _research_notes() -> list[Path]:
    return sorted(p for p in (DOCS / "research").glob("*.md") if p.name != "README.md")


def _adrs() -> list[Path]:
    return sorted(
        p
        for p in (DOCS / "decisions").glob("[0-9][0-9][0-9][0-9]-*.md")
        if p.name != "0000-template.md"
    )


def _id(path: Path) -> str:
    return str(path.relative_to(DOCS))


def test_required_docs_exist() -> None:
    assert [p for p in REQUIRED_DOCS if not (DOCS / p).is_file()] == []


@pytest.mark.parametrize("path", _markdown_files(), ids=_id)
def test_every_doc_starts_with_h1(path: Path) -> None:
    first = next(line for line in path.read_text(encoding="utf-8").splitlines() if line.strip())
    assert first.startswith("# ")


@pytest.mark.parametrize("path", _research_notes(), ids=_id)
def test_research_notes_structure(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    assert "\n## Implications for us" in text
    assert "\n## Sources" in text
    sources = text.split("\n## Sources", 1)[1]
    assert "http" in sources
    assert "accessed 2026-" in sources


@pytest.mark.parametrize("path", _adrs(), ids=_id)
def test_adr_structure(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    positions = [
        text.find(f"\n## {name}") for name in ("Status", "Context", "Decision", "Consequences")
    ]
    assert all(pos >= 0 for pos in positions), positions
    assert positions == sorted(positions)


def test_no_email_addresses_in_docs() -> None:
    leaks = [
        f"{_id(path)}: {address}"
        for path in _markdown_files()
        for address in _EMAIL.findall(path.read_text(encoding="utf-8"))
        if not _ALLOWED_EMAIL.search(address)
    ]
    assert leaks == []


def test_assessment_cites_code() -> None:
    text = (DOCS / "assessment/2026-11-30-v0-prototype-assessment.md").read_text(encoding="utf-8")
    assert len(re.findall(r"\b\w+\.py:\d+", text)) >= 15
