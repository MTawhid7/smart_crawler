"""CI replays every committed (public) case that has gold and checks the invariants.

Quality numbers are reported, not asserted: no targets exist before the
Phase 1 baseline (methodology, "Targets"). The invariants hold in every run.
"""

from pathlib import Path

from smart_crawler.evaluation.corpus import load_manifest
from smart_crawler.evaluation.runner import run_fetch

ROOT = Path(__file__).parents[2]


async def test_replay_public_subset_holds_the_invariants(tmp_path: Path) -> None:
    cases = [c for c in load_manifest(ROOT / "eval/corpus/manifest.yaml") if c.redistributable]
    with_gold = [
        c for c in cases if c.gold and (ROOT / c.gold).is_file() and "fetch" in c.operations
    ]
    result = await run_fetch(cases, root=ROOT, data_dir=tmp_path / "store")
    assert len(result.scores) == len(with_gold)
    assert result.provenance == []
    assert result.violations == []
    assert result.misses == {}
    assert [s.case_id for s in result.scores if s.forbidden_found] == []
