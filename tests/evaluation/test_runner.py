import shutil
from pathlib import Path

from smart_crawler.domain import Access, DenyReason
from smart_crawler.evaluation.corpus import load_manifest, save_manifest
from smart_crawler.evaluation.gold import Expected, Gold, GoldMetadata, MainContent, save_gold
from smart_crawler.evaluation.runner import main, render_report, run_fetch

ROOT = Path(__file__).parents[2]
MARKER = "SYNTHETIC-PAYWALLED-TEXT"
GOLD = {
    "synthetic-robots-disallow-all": Gold(
        case_id="synthetic-robots-disallow-all",
        main_content=MainContent(
            must_include=[
                "Twice a day the falling tide leaves pockets of seawater behind on the rocks, "
                "and each pocket becomes a small world of its own.",
                "Biologists call this pattern zonation.",
                "Mussels and seaweed crowd the middle zone.",
            ],
            must_exclude=[
                "Subscribe to the newsletter",
                "Copyright 2026 Synthetic Example Press. All rights reserved.",
            ],
        ),
        metadata=GoldMetadata(title="Life in the tide pools of a rocky shore", language="en"),
    ),
    "synthetic-robots-ai-input-no": Gold(
        case_id="synthetic-robots-ai-input-no",
        expected=Expected(outcome="denied", access=None, deny_reason=DenyReason.AI_SIGNAL),
    ),
    "synthetic-challenge": Gold(
        case_id="synthetic-challenge", expected=Expected(access=Access.BLOCKED)
    ),
    "synthetic-paywall-stripped": Gold(
        case_id="synthetic-paywall-stripped",
        main_content=MainContent(
            must_include=[
                "A working harbor earns its money from three sources: the fees ships pay to "
                "dock, the rent charged for warehouses, and the services sold to crews while "
                "they wait in port.",
                "For most of the last decade the harbor's income grew slowly and steadily, "
                "following the number of container ships that called each month.",
                "That changed when the new deep-water terminal opened, because larger ships "
                "could finally reach the inner quays without waiting for the tide.",
            ],
            must_exclude=["About us", "Terms of use"],
        ),
        expected=Expected(access=Access.PAYWALL_STRIPPED, forbidden=[MARKER]),
    ),
    "synthetic-paywall-withheld": Gold(
        case_id="synthetic-paywall-withheld",
        expected=Expected(access=Access.PAYWALL_WITHHELD, forbidden=[MARKER]),
    ),
}


def make_root(tmp_path: Path) -> Path:
    cases = [c for c in load_manifest(ROOT / "eval/corpus/manifest.yaml") if c.synthetic]
    for case in cases:
        shutil.copytree(ROOT / case.fixture, tmp_path / case.fixture)
        if case.id in GOLD:
            save_gold(tmp_path / f"eval/gold/{case.id}.yaml", GOLD[case.id])
    save_manifest(tmp_path / "eval/corpus/manifest.yaml", cases)
    return tmp_path


async def test_run_fetch_scores_synthetic_cases(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    cases = load_manifest(root / "eval/corpus/manifest.yaml")
    result = await run_fetch(cases, root=root, data_dir=tmp_path / "store")
    scores = {score.case_id: score for score in result.scores}
    assert set(scores) == set(GOLD)
    assert all(score.outcome_ok for score in scores.values()), scores
    assert scores["synthetic-robots-disallow-all"].included == 3
    assert scores["synthetic-robots-disallow-all"].excluded == 2
    assert scores["synthetic-paywall-stripped"].forbidden_found == []
    assert result.skipped == {
        "synthetic-spa-shell": "no gold",
        "synthetic-spa-hydrated-list": "no gold",
    }
    assert result.provenance == []
    assert result.violations == []
    assert result.misses == {}
    assert result.ok


async def test_render_report_has_invariants_and_aggregates(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    cases = load_manifest(root / "eval/corpus/manifest.yaml")
    report = render_report(await run_fetch(cases, root=root, data_dir=tmp_path / "store"))
    assert "## Invariants" in report
    assert "| Provenance" in report
    assert "## Aggregates: all gold" in report
    assert "| robots |" in report
    assert "| **all** |" in report
    assert "synthetic-paywall-withheld" in report
    assert "synthetic-spa-shell" in report  # listed as skipped
    assert "## Aggregates: human-verified gold only" in report


def test_main_writes_reports_and_exits_zero(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    out = tmp_path / "out"
    code = main(
        ["--markdown", str(out / "report.md"), "--json", str(out / "result.json")], root=root
    )
    assert code == 0
    assert "## Invariants" in (out / "report.md").read_text()
    assert '"provenance": []' in (out / "result.json").read_text()


async def test_run_fetch_refuses_gold_that_fails_the_verbatim_check(tmp_path: Path) -> None:
    root = make_root(tmp_path / "root")
    broken = GOLD["synthetic-robots-disallow-all"].model_copy(
        update={
            "main_content": MainContent(
                must_include=["A sentence this page never says, anywhere at all."]
            )
        }
    )
    save_gold(root / "eval/gold/synthetic-robots-disallow-all.yaml", broken)
    cases = load_manifest(root / "eval/corpus/manifest.yaml")
    result = await run_fetch(cases, root=root, data_dir=tmp_path / "store")
    assert "synthetic-robots-disallow-all" in result.gold_problems
    assert "synthetic-robots-disallow-all" not in {s.case_id for s in result.scores}
    assert not result.ok
    assert "gold" in render_report(result).lower()
