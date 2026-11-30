"""Persistent SQLite URL frontier with path scoping, depth limits, and sitemap discovery."""

import fnmatch
import sqlite3
import threading
import time
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse

import requests


class DomainRateLimiter:
    """Enforces a minimum delay between requests to the same domain across worker threads."""

    def __init__(self, min_delay_seconds: float) -> None:
        self.min_delay_seconds = max(0.0, min_delay_seconds)
        self._lock = threading.Lock()
        self._last_seen: dict[str, float] = {}

    def wait_for_slot(self, url: str) -> None:
        """Sleep if needed so requests to the same domain are spaced by min_delay_seconds."""
        if self.min_delay_seconds <= 0:
            return
        domain = urlparse(url).netloc.lower()
        while True:
            with self._lock:
                now = time.monotonic()
                last = self._last_seen.get(domain, 0.0)
                remaining = (last + self.min_delay_seconds) - now
                if remaining <= 0:
                    self._last_seen[domain] = now
                    return
            time.sleep(min(remaining, 0.25))


def matches_scope(
    url: str,
    base_domain: str,
    include_patterns: list[str] | None = None,
    exclude_patterns: list[str] | None = None,
    same_domain_only: bool = True,
) -> bool:
    """Return True if url is within the allowed domain and path wildcard filters."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"}:
        return False
    if same_domain_only and parsed.netloc.lower() != base_domain.lower():
        return False

    path = parsed.path or "/"
    if exclude_patterns and any(fnmatch.fnmatch(path, pat) for pat in exclude_patterns):
        return False
    if include_patterns and not any(fnmatch.fnmatch(path, pat) for pat in include_patterns):
        return False
    return True


def parse_sitemap_xml(xml_text: str) -> tuple[list[str], list[str]]:
    """Extract (page_urls, child_sitemap_urls) from a sitemap XML document."""
    root = ET.fromstring(xml_text)
    # Strip XML namespace if present: {http://www.sitemaps.org/schemas/sitemap/0.9}url
    tag_name = root.tag.split("}")[-1].lower()
    page_urls: list[str] = []
    sitemap_urls: list[str] = []

    if tag_name == "urlset":
        for loc in root.findall(".//{*}loc"):
            if loc.text and loc.text.strip():
                page_urls.append(loc.text.strip())
    elif tag_name == "sitemapindex":
        for loc in root.findall(".//{*}loc"):
            if loc.text and loc.text.strip():
                sitemap_urls.append(loc.text.strip())

    return page_urls, sitemap_urls


def discover_sitemap_urls(
    start_url: str,
    include_patterns: list[str] | None = None,
    exclude_patterns: list[str] | None = None,
    max_urls: int = 50,
) -> list[str]:
    """Fetch /sitemap.xml for start_url's origin and return matching page URLs."""
    parsed = urlparse(start_url)
    base_domain = parsed.netloc
    sitemap_url = f"{parsed.scheme}://{base_domain}/sitemap.xml"
    headers = {"User-Agent": "SmartCrawlerLearningBot/0.1 (educational)"}

    discovered: list[str] = []
    try:
        resp = requests.get(sitemap_url, headers=headers, timeout=15)
        resp.raise_for_status()
        pages, child_sitemaps = parse_sitemap_xml(resp.text)
    except Exception:
        return []

    for child_url in child_sitemaps[:3]:  # Cap child sitemaps to stay gentle
        if len(pages) >= max_urls:
            break
        try:
            child_resp = requests.get(child_url, headers=headers, timeout=15)
            child_resp.raise_for_status()
            child_pages, _ = parse_sitemap_xml(child_resp.text)
            pages.extend(child_pages)
        except Exception:
            continue

    for url in pages:
        if len(discovered) >= max_urls:
            break
        if matches_scope(
            url,
            base_domain=base_domain,
            include_patterns=include_patterns,
            exclude_patterns=exclude_patterns,
            same_domain_only=True,
        ):
            discovered.append(url)

    return discovered


class CrawlFrontier:
    """SQLite-backed breadth-first URL queue supporting resume across runs."""

    def __init__(
        self,
        db_path: Path,
        base_domain: str,
        max_depth: int = 1,
        include_patterns: list[str] | None = None,
        exclude_patterns: list[str] | None = None,
        same_domain_only: bool = True,
        resume: bool = False,
    ) -> None:
        self.db_path = db_path
        self.base_domain = base_domain
        self.max_depth = max_depth
        self.include_patterns = include_patterns or []
        self.exclude_patterns = exclude_patterns or []
        self.same_domain_only = same_domain_only
        self._lock = threading.Lock()

        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        if not resume and self.db_path.exists():
            self.db_path.unlink()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS frontier (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    url TEXT UNIQUE NOT NULL,
                    depth INTEGER NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def enqueue(self, url: str, depth: int) -> bool:
        """Add a URL to the queue if it is within depth/scope and not already known."""
        if depth > self.max_depth:
            return False
        if not matches_scope(
            url,
            base_domain=self.base_domain,
            include_patterns=self.include_patterns,
            exclude_patterns=self.exclude_patterns,
            same_domain_only=self.same_domain_only,
        ):
            return False

        now = datetime.now(timezone.utc).isoformat()
        with self._lock, sqlite3.connect(self.db_path) as conn:
            cursor = conn.execute(
                "INSERT OR IGNORE INTO frontier (url, depth, status, updated_at) VALUES (?, ?, 'pending', ?)",
                (url, depth, now),
            )
            conn.commit()
            return cursor.rowcount > 0

    def pop_next(self) -> tuple[str, int] | None:
        """Return the next pending (url, depth) in breadth-first order, or None."""
        with self._lock, sqlite3.connect(self.db_path) as conn:
            row = conn.execute(
                "SELECT url, depth FROM frontier WHERE status = 'pending' ORDER BY depth ASC, id ASC LIMIT 1"
            ).fetchone()
            if not row:
                return None
            url, depth = str(row[0]), int(row[1])
            now = datetime.now(timezone.utc).isoformat()
            conn.execute(
                "UPDATE frontier SET status = 'in_progress', updated_at = ? WHERE url = ?",
                (now, url),
            )
            conn.commit()
            return url, depth

    def mark_status(self, url: str, status: str) -> None:
        """Update a URL's status ('done' or 'failed')."""
        now = datetime.now(timezone.utc).isoformat()
        with self._lock, sqlite3.connect(self.db_path) as conn:
            conn.execute(
                "UPDATE frontier SET status = ?, updated_at = ? WHERE url = ?",
                (status, now, url),
            )
            conn.commit()

    def known_urls(self) -> set[str]:
        """Return all URLs already in the frontier (pending, done, or failed)."""
        with self._lock, sqlite3.connect(self.db_path) as conn:
            rows = conn.execute("SELECT url FROM frontier").fetchall()
        return {str(r[0]) for r in rows}
