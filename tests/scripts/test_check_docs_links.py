"""Tests for scripts/check_docs_links.py (relative link and anchor checker)."""

from pathlib import Path

import pytest
from check_docs_links import (
    BrokenLink,
    find_broken_links,
    github_slug,
    heading_anchors,
    iter_links,
    main,
)


def test_github_slug_examples() -> None:
    assert github_slug("Key sources") == "key-sources"
    assert (
        github_slug("5.1 Capability tiers & graceful degradation")
        == "51-capability-tiers--graceful-degradation"
    )
    assert github_slug("The `Acquirer` API") == "the-acquirer-api"
    assert github_slug("Smart Crawler v1 — Platform Design") == "smart-crawler-v1--platform-design"
    assert github_slug("snake_case stays") == "snake_case-stays"


def test_heading_anchors_dedupes_and_skips_code_and_reads_html_ids() -> None:
    md = '# Intro\n## Sources\n```\n# not a heading\n```\n## Sources\n<a id="custom"></a>\n'
    assert heading_anchors(md) == {"intro", "sources", "sources-1", "custom"}


def test_iter_links_skips_code_and_reads_references() -> None:
    md = (
        "```\n[x](missing.md)\n```\n"
        "see `[y](missing.md)` and ``[w](gone.md)`` and [z](real.md)\n"
        "![img](pic.png)\n[a][ref]\n\n[ref]: other.md\n"
    )
    assert list(iter_links(md)) == [(4, "real.md"), (5, "pic.png"), (8, "other.md")]


def _write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def test_missing_file_and_missing_anchor(tmp_path: Path) -> None:
    a = _write(tmp_path, "a.md", "[b](b.md)\n[ok](c.md#sources-1)\n[bad](c.md#nope)\n")
    _write(tmp_path, "c.md", "## Sources\n## Sources\n")
    assert find_broken_links([a]) == [
        BrokenLink(a, 1, "b.md", "missing file"),
        BrokenLink(a, 3, "c.md#nope", "missing anchor"),
    ]


def test_same_file_anchor_titles_directories_encoded_external_absolute(tmp_path: Path) -> None:
    (tmp_path / "decisions").mkdir()
    _write(tmp_path, "my file.md", "# T\n")
    a = _write(
        tmp_path,
        "a.md",
        '# Intro\n[s](#intro)\n[t](my%20file.md "Title")\n[d](decisions/)\n'
        "[e](https://example.com/x)\n[m](mailto:someone@example.com)\n[abs](/etc/hosts)\n"
        "[f](file:///tmp/x)\n",
    )
    assert find_broken_links([a]) == [
        BrokenLink(a, 7, "/etc/hosts", "absolute path"),
        BrokenLink(a, 8, "file:///tmp/x", "absolute path"),
    ]


def test_main_reports_and_returns_nonzero(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _write(tmp_path, "a.md", "[b](b.md)\n")
    assert main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "a.md:1: b.md (missing file)" in out
    assert "1 broken link(s)" in out


def test_main_ok(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _write(tmp_path, "a.md", "# A\n[self](#a)\n")
    assert main([str(tmp_path)]) == 0
    assert "docs links OK" in capsys.readouterr().out


def test_link_case_must_match_the_file_on_disk(tmp_path: Path) -> None:
    _write(tmp_path, "roadmap.md", "# R\n")
    a = _write(tmp_path, "a.md", "[r](ROADMAP.md)\n[ok](roadmap.md)\n")
    assert find_broken_links([a]) == [BrokenLink(a, 1, "ROADMAP.md", "missing file")]


def test_windows_drive_path_is_an_absolute_path(tmp_path: Path) -> None:
    a = _write(tmp_path, "a.md", "[w](C:/docs/guide.md)\n")
    assert find_broken_links([a]) == [BrokenLink(a, 1, "C:/docs/guide.md", "absolute path")]


def test_fence_line_with_info_string_does_not_close_an_open_fence() -> None:
    md = "```\n```python\n[x](inside.md)\n```\n[y](after.md)\n"
    assert list(iter_links(md)) == [(5, "after.md")]
