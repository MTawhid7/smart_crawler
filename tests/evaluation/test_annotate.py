import gzip
import json
import shutil
import zlib
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from smart_crawler.evaluation.annotate import (
    decoded_body,
    draw_sample,
    main,
    page_view,
    render_view,
    resolve,
    review_sheet,
)
from smart_crawler.evaluation.corpus import Case, save_manifest
from smart_crawler.evaluation.fixtures import Exchange, RecordedExchange, write_fixture
from smart_crawler.evaluation.gold import load_gold

PAGE = """<!doctype html><html lang="en"><head>
<title>Harbor lights | Example News</title>
<link rel="canonical" href="https://news.test/harbor-lights">
<meta name="author" content="Ines Calder">
<script type="application/ld+json">{"@context": "https://schema.org", "@graph": [
 {"@type": "NewsArticle", "headline": "Harbor lights", "datePublished": "2026-11-02T08:00:00Z",
  "author": [{"@type": "Person", "name": "Ines Calder"}]}]}</script>
</head><body>
<nav><a href="/">Home</a> <a href="/world">World news</a></nav>
<article><h1>Harbor lights</h1>
<p>The harbor lights were switched to LEDs last spring. The change cut the port's power bill by half.</p>
<p>Fishing crews say the new lights are easier to see in fog. Some still miss the old yellow glow.</p>
<p>The council will vote on the remaining lamps in January.</p>
</article>
<footer><p>Copyright 2026 Example News</p></footer>
</body></html>"""


def make_case(case_id: str, page_type: str = "news") -> Case:
    return Case.model_validate(
        {
            "id": case_id,
            "url": f"https://news.test/{case_id}",
            "page_type": page_type,
            "operations": ["fetch"],
            "language": "en",
            "license": "unknown",
            "redistributable": False,
            "fixture": f"eval/fixtures/local/{case_id}/",
            "gold": f"eval/gold/{case_id}.yaml",
        }
    )


def setup_case(root: Path, case_id: str = "news-harbor") -> Case:
    case = make_case(case_id)
    write_fixture(
        root / case.fixture,
        case.id,
        [
            RecordedExchange("https://news.test/robots.txt", 404, [], b""),
            RecordedExchange(case.url, 301, [("location", "/harbor-lights")], b""),
            RecordedExchange(
                "https://news.test/harbor-lights",
                200,
                [("content-type", "text/html; charset=utf-8"), ("content-encoding", "gzip")],
                gzip.compress(PAGE.encode()),
            ),
        ],
        user_agent="ua",
        recorded_at=datetime(2026, 11, 30, tzinfo=UTC),
    )
    save_manifest(root / "eval/corpus/manifest.yaml", [case])
    return case


def test_decoded_body_handles_gzip_and_deflate() -> None:
    def exchange(encoding: str) -> Exchange:
        return Exchange(url="u", status=200, headers=[("content-encoding", encoding)], body="b")

    assert decoded_body(exchange("gzip"), gzip.compress(b"hello")) == b"hello"
    assert decoded_body(exchange("deflate"), zlib.compress(b"hello")) == b"hello"
    raw = zlib.compressobj(wbits=-15)
    assert decoded_body(exchange("deflate"), raw.compress(b"hello") + raw.flush()) == b"hello"
    plain = Exchange(url="u", status=200, headers=[], body="b")
    assert decoded_body(plain, b"hello") == b"hello"


def test_page_view_uses_the_final_page_and_head_facts(tmp_path: Path) -> None:
    view = page_view(setup_case(tmp_path), tmp_path)
    assert view.url == "https://news.test/harbor-lights"
    assert "The council will vote on the remaining lamps in January." in view.paragraphs
    assert view.head["title"] == ["Harbor lights | Example News"]
    assert view.head["h1"] == ["Harbor lights"]
    assert view.head["canonical"] == ["https://news.test/harbor-lights"]
    assert view.head["lang"] == ["en"]
    assert view.head["meta author"] == ["Ines Calder"]
    assert view.head["jsonld datePublished"] == ["2026-11-02T08:00:00Z"]
    assert view.head["jsonld author"] == ["Ines Calder"]


def test_resolve_returns_verbatim_sentences(tmp_path: Path) -> None:
    view = page_view(setup_case(tmp_path), tmp_path)
    number = (
        view.paragraphs.index(
            "The harbor lights were switched to LEDs last spring. "
            "The change cut the port's power bill by half."
        )
        + 1
    )
    assert resolve(view, f"p{number}") == "The harbor lights were switched to LEDs last spring."
    assert resolve(view, f"p{number}s2") == "The change cut the port's power bill by half."
    assert resolve(view, f"p{number}*").startswith("The harbor lights")
    with pytest.raises(ValueError):
        resolve(view, "p999")
    with pytest.raises(ValueError):
        resolve(view, f"p{number}s9")
    with pytest.raises(ValueError):
        resolve(view, "x1")


def test_render_view_numbers_long_and_short_paragraphs(tmp_path: Path) -> None:
    view = page_view(setup_case(tmp_path), tmp_path)
    text = render_view(view)
    assert "p1 Home" in text  # short paragraphs are listed compactly
    assert "The harbor lights were switched to LEDs" in text
    assert "jsonld datePublished: 2026-11-02T08:00:00Z" in text
    grepped = render_view(view, grep="council")
    assert "The council will vote" in grepped
    assert "The harbor lights" not in grepped


def test_draft_writes_gold_that_passes_check(tmp_path: Path) -> None:
    case = setup_case(tmp_path)
    view = page_view(case, tmp_path)
    long = [n + 1 for n, p in enumerate(view.paragraphs) if len(p) >= 40]
    short = [
        n + 1
        for n, p in enumerate(view.paragraphs)
        if p in ("Home World news", "Copyright 2026 Example News")
    ]
    args = [
        "draft",
        case.id,
        "--include",
        ",".join(f"p{n}" for n in long),
        "--exclude",
        ",".join(f"p{n}*" for n in short),
        "--title",
        "Harbor lights",
        "--published",
        "2026-11-02",
        "--author",
        "Ines Calder",
        "--language",
        "en",
        "--canonical",
        "https://news.test/harbor-lights",
    ]
    assert main(args, root=tmp_path) == 0
    gold = load_gold(tmp_path / "eval/gold/news-harbor.yaml")
    assert (
        gold.main_content.must_include[0] == "The harbor lights were switched to LEDs last spring."
    )
    assert gold.main_content.must_exclude == ["Home World news", "Copyright 2026 Example News"]
    assert gold.metadata.authors == ["Ines Calder"]
    assert gold.review.status == "draft"
    assert main(["check", case.id], root=tmp_path) == 0


def test_check_fails_on_a_quote_the_page_does_not_have(tmp_path: Path) -> None:
    case = setup_case(tmp_path)
    assert (
        main(
            [
                "draft",
                case.id,
                "--include-text",
                "A sentence that is not on the page.",
                "--exclude-text",
                "Home",
            ],
            root=tmp_path,
        )
        == 0
    )
    assert main(["check", case.id], root=tmp_path) == 1


def test_draw_sample_is_stratified_and_reproducible() -> None:
    sizes = {"news": 5, "wikipedia": 4, "forum": 3, "paywall": 2, "challenge": 1}
    cases = [make_case(f"{t}-{n}", t) for t, count in sizes.items() for n in range(count)]
    sample = draw_sample(cases)
    assert sample == draw_sample(list(reversed(cases)))
    per_type = Counter(sample_id.rsplit("-", 1)[0] for sample_id in sample)
    assert per_type == {t: max(1, round(0.2 * n)) for t, n in sizes.items()}
    assert draw_sample(cases, seed=1) != sample or len(sample) == len(sizes)


def test_review_sets_status_reviewer_and_date(tmp_path: Path) -> None:
    case = setup_case(tmp_path)
    main(["draft", case.id, "--include-text", "The council will vote"], root=tmp_path)
    code = main(
        ["review", case.id, "--status", "human-verified", "--note", "checked against the page"],
        root=tmp_path,
    )
    assert code == 0
    review = load_gold(tmp_path / "eval/gold/news-harbor.yaml").review
    assert review.status == "human-verified"
    assert review.reviewer == "project owner"
    assert review.reviewed_at == date.today()
    assert review.note == "checked against the page"


def test_review_sheet_lists_every_sampled_case(tmp_path: Path) -> None:
    case = setup_case(tmp_path)
    main(
        ["draft", case.id, "--include-text", "The council will vote", "--title", "Harbor lights"],
        root=tmp_path,
    )
    sheet = review_sheet([case], {case.id: load_gold(tmp_path / "eval/gold/news-harbor.yaml")})
    assert "news-harbor" in sheet
    assert case.url in sheet
    assert "The council will vote" in sheet
    assert "Harbor lights" in sheet
    assert (
        f"`{case.fixture}`" in sheet
    )  # the recorded copy, for pages that changed or are synthetic
    assert main(["sheet", "--out", str(tmp_path / "sheet.md")], root=tmp_path) == 0
    assert "news-harbor" in (tmp_path / "sheet.md").read_text()


def test_fixture_json_is_untouched_by_drafting(tmp_path: Path) -> None:
    case = setup_case(tmp_path)
    before = json.loads((tmp_path / case.fixture / "fixture.json").read_text())
    main(["draft", case.id, "--include-text", "The council will vote"], root=tmp_path)
    assert json.loads((tmp_path / case.fixture / "fixture.json").read_text()) == before


def test_check_skips_cases_without_a_fixture(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    case = setup_case(tmp_path)
    main(["draft", case.id, "--include-text", "The council will vote"], root=tmp_path)
    shutil.rmtree(tmp_path / case.fixture)
    assert main(["check"], root=tmp_path) == 0
    assert "news-harbor: skipped, no fixture on this machine" in capsys.readouterr().out


def test_draw_sample_only_grows_when_page_types_are_added() -> None:
    sizes = {"news": 5, "wikipedia": 4, "forum": 3}
    cases = [make_case(f"{t}-{n}", t) for t, count in sizes.items() for n in range(count)]
    more = cases + [make_case(f"pdf-{n}", "pdf") for n in range(4)]
    assert set(draw_sample(cases)) <= set(draw_sample(more))
