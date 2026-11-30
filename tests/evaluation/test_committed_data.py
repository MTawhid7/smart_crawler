"""Guards on the committed evaluation data: verbatim gold and publishable fixtures."""

from pathlib import Path

from smart_crawler.evaluation.annotate import page_view
from smart_crawler.evaluation.corpus import load_manifest
from smart_crawler.evaluation.fixtures import KEPT_HEADERS, Fixture, read_fixture
from smart_crawler.evaluation.gold import check_gold, load_gold

ROOT = Path(__file__).parents[2]
CASES = load_manifest(ROOT / "eval/corpus/manifest.yaml")


def unlisted_headers(fixture: Fixture) -> list[str]:
    return sorted(
        {name for e in fixture.exchanges for name, _ in e.headers if name not in KEPT_HEADERS}
    )


def test_unlisted_headers_are_reported() -> None:
    fixture = Fixture.model_validate(
        {
            "case_id": "x",
            "recorded_at": None,
            "user_agent": None,
            "exchanges": [
                {
                    "url": "https://x.test/",
                    "status": 200,
                    "headers": [["content-type", "text/html"], ["set-cookie", "a=b"]],
                    "body": "001.bin",
                }
            ],
        }
    )
    assert unlisted_headers(fixture) == ["set-cookie"]


def test_public_fixtures_keep_only_allowed_headers() -> None:
    """Public fixtures are published: no cookies, no echoed client address."""
    for case in CASES:
        if case.redistributable:
            assert unlisted_headers(read_fixture(ROOT / case.fixture)) == [], case.id


def test_public_gold_passes_the_verbatim_check() -> None:
    for case in CASES:
        gold_path = ROOT / (case.gold or "")
        if case.redistributable and case.gold and gold_path.is_file():
            gold = load_gold(gold_path)
            assert gold.case_id == case.id
            assert check_gold(gold, page_view(case, ROOT).paragraphs) == [], case.id
