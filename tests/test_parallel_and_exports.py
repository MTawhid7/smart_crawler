"""Unit tests for per-domain rate limiting and Markdown exports."""

import time
from pathlib import Path

from smart_crawler.browser import PageSnapshot
from smart_crawler.crawler import _save_markdown_report, _save_page_markdown
from smart_crawler.frontier import DomainRateLimiter


def test_domain_rate_limiter_enforces_delay() -> None:
    limiter = DomainRateLimiter(min_delay_seconds=0.12)
    t0 = time.monotonic()
    limiter.wait_for_slot("https://example.com/a")
    limiter.wait_for_slot("https://example.com/b")
    elapsed = time.monotonic() - t0
    assert elapsed >= 0.11


def test_save_page_markdown_and_report(tmp_path: Path) -> None:
    snapshot = PageSnapshot(
        url="https://example.com/planets",
        title="Planets Overview",
        scroll_y=0,
        scroll_height=900,
        viewport_height=900,
        visible_text="# Planets\n\n- Mercury\n- Venus",
        interactive_elements=[],
        images=[],
    )
    page_md = _save_page_markdown(snapshot, tmp_path / "pages")
    assert page_md.exists()
    text = page_md.read_text(encoding="utf-8")
    assert "# Planets Overview" in text
    assert "- Mercury" in text

    report = _save_markdown_report(
        start_url="https://example.com/planets",
        goal="List planets",
        items=[
            {
                "title": "Mercury",
                "summary": "Smallest planet",
                "fields": {"order": 1},
                "image_urls": [],
                "local_image_paths": [],
                "local_document_path": None,
                "source_url": "https://example.com/planets",
                "evidence_quote": "Mercury is the smallest planet.",
            }
        ],
        output_dir=tmp_path,
    )
    report_text = report.read_text(encoding="utf-8")
    assert "# Smart Crawler Report" in report_text
    assert "## 1. Mercury" in report_text
    assert "> Mercury is the smallest planet." in report_text
