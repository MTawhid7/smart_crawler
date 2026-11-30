"""Page metadata: title, authors, dates, canonical URL, site name.

The rule from the annotation guidelines applies here too: record what the
page states, never infer. A page without a canonical link has no canonical URL.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any
from urllib.parse import urljoin

import lxml.html

from smart_crawler.domain import StructuredData, normalize_url
from smart_crawler.process._trafilatura import trafilatura

_ISO_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


@dataclass(frozen=True)
class PageMetadata:
    title: str | None
    authors: tuple[str, ...]
    published: str | None
    modified: str | None
    canonical_url: str | None
    site_name: str | None


def _walk(node: Any) -> Iterator[dict[str, Any]]:
    if isinstance(node, list):
        for item in node:
            yield from _walk(item)
    elif isinstance(node, dict):
        yield node
        for value in node.values():
            yield from _walk(value)


def _jsonld_date(structured: StructuredData, key: str) -> str | None:
    for item in _walk(structured.jsonld):
        value = item.get(key)
        if isinstance(value, str) and (match := _ISO_DATE.match(value.strip())):
            return match.group(1)
    return None


def _canonical(tree: lxml.html.HtmlElement, url: str) -> str | None:
    candidates = tree.xpath(
        "//link[contains(concat(' ', normalize-space(@rel), ' '), ' canonical ')]/@href"
        " | //meta[@property='og:url']/@content"
    )
    for href in candidates:
        try:
            return normalize_url(urljoin(url, str(href).strip()))
        except ValueError:  # InvalidUrl, or urljoin rejecting a malformed host
            continue
    return None


def extract_metadata(
    tree: lxml.html.HtmlElement, html: str, url: str, structured: StructuredData
) -> PageMetadata:
    found = trafilatura.extract_metadata(html, default_url=url)
    title = (found.title or None) if found else None
    author = (found.author or "") if found else ""
    published = _jsonld_date(structured, "datePublished")
    if published is None and found is not None and found.date:
        published = found.date
    return PageMetadata(
        title=title,
        authors=tuple(name.strip() for name in author.split(";") if name.strip()),
        published=published,
        modified=_jsonld_date(structured, "dateModified"),
        canonical_url=_canonical(tree, url),
        site_name=(found.sitename or None) if found else None,
    )
