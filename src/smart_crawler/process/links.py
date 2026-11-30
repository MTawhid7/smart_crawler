"""Outlinks: every followable link on a page, resolved and normalized."""

from __future__ import annotations

import contextlib
from urllib.parse import urljoin

import lxml.html

from smart_crawler.domain import Outlink, normalize_url


def extract_outlinks(tree: lxml.html.HtmlElement, base_url: str) -> list[Outlink]:
    """Return the page's http(s) links in page order, first occurrence of each URL kept."""
    base = base_url
    for href in tree.xpath("//base/@href"):
        with contextlib.suppress(ValueError):  # a malformed <base> is ignored, as browsers do
            base = normalize_url(urljoin(base_url, str(href).strip()))
        break
    seen: set[str] = set()
    links: list[Outlink] = []
    for anchor in tree.iter("a"):
        href = (anchor.get("href") or "").strip()
        if not href or href.startswith("#"):
            continue
        try:
            url = normalize_url(urljoin(base, href))
        except ValueError:  # InvalidUrl (javascript:, mailto:, tel:) or a malformed URL
            continue
        if url in seen:
            continue
        seen.add(url)
        links.append(
            Outlink(
                url=url,
                text=" ".join(anchor.text_content().split()),
                rel=(anchor.get("rel") or "").lower().split(),
            )
        )
    return links
