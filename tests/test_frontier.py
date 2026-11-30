"""Unit tests for URL frontier, path scoping, sitemap XML parsing, and resume."""

from pathlib import Path

from smart_crawler.frontier import CrawlFrontier, matches_scope, parse_sitemap_xml


def test_matches_scope_filters_domain_and_paths() -> None:
    assert matches_scope(
        "https://example.com/docs/intro",
        base_domain="example.com",
        include_patterns=["/docs/*"],
        exclude_patterns=["*/private*"],
    ) is True
    assert matches_scope(
        "https://other.com/docs/intro",
        base_domain="example.com",
        include_patterns=["/docs/*"],
    ) is False
    assert matches_scope(
        "https://example.com/docs/private",
        base_domain="example.com",
        include_patterns=["/docs/*"],
        exclude_patterns=["*/private*"],
    ) is False


def test_parse_sitemap_xml_urlset_and_index() -> None:
    urlset_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <url><loc>https://example.com/a</loc></url>
      <url><loc>https://example.com/b</loc></url>
    </urlset>
    """
    pages, sitemaps = parse_sitemap_xml(urlset_xml)
    assert pages == ["https://example.com/a", "https://example.com/b"]
    assert sitemaps == []

    index_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
      <sitemap><loc>https://example.com/sitemap-posts.xml</loc></sitemap>
    </sitemapindex>
    """
    pages2, sitemaps2 = parse_sitemap_xml(index_xml)
    assert pages2 == []
    assert sitemaps2 == ["https://example.com/sitemap-posts.xml"]


def test_frontier_depth_dedup_and_resume(tmp_path: Path) -> None:
    db_path = tmp_path / "crawl_state.db"
    frontier = CrawlFrontier(db_path=db_path, base_domain="example.com", max_depth=1)

    assert frontier.enqueue("https://example.com/", depth=0) is True
    assert frontier.enqueue("https://example.com/", depth=0) is False  # Duplicate ignored
    assert frontier.enqueue("https://example.com/p1", depth=1) is True
    assert frontier.enqueue("https://example.com/too-deep", depth=2) is False  # Exceeds max_depth

    first = frontier.pop_next()
    assert first == ("https://example.com/", 0)
    frontier.mark_status("https://example.com/", "done")

    # Simulate resuming in a new CrawlFrontier instance
    resumed = CrawlFrontier(db_path=db_path, base_domain="example.com", max_depth=1, resume=True)
    assert resumed.pop_next() == ("https://example.com/p1", 1)
    assert resumed.known_urls() == {"https://example.com/", "https://example.com/p1"}
