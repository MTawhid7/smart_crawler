"""The paywall rule (ADR 0008): text marked as not free is never extracted.

Publishers mark paywalled content with schema.org structured data:
``isAccessibleForFree: false`` on the page, and ``hasPart`` elements with a
``cssSelector`` naming the paywalled sections. Those sections are often in
the HTML, hidden by JavaScript; extracting them would circumvent the paywall.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import lxml.html
from cssselect import SelectorError
from lxml.cssselect import CSSSelector


@dataclass(frozen=True)
class PaywallInfo:
    paywalled: bool
    selectors: tuple[str, ...]


def _not_free(value: Any) -> bool:
    return value is False or (isinstance(value, str) and value.strip().lower() == "false")


def find_paywall(jsonld: Sequence[Mapping[str, Any]]) -> PaywallInfo:
    """Find whether JSON-LD declares the page not free, and which parts are paywalled."""
    paywalled = False
    selectors: list[str] = []

    def visit(node: Any) -> None:
        nonlocal paywalled
        if isinstance(node, list):
            for item in node:
                visit(item)
            return
        if not isinstance(node, Mapping):
            return
        if _not_free(node.get("isAccessibleForFree")):
            paywalled = True
        parts = node.get("hasPart")
        for part in parts if isinstance(parts, list) else [parts]:
            if isinstance(part, Mapping) and _not_free(part.get("isAccessibleForFree")):
                selector = part.get("cssSelector")
                cleaned = selector.strip() if isinstance(selector, str) else ""
                if cleaned and cleaned not in selectors:
                    selectors.append(cleaned)
        for key, value in node.items():
            if key != "hasPart":
                visit(value)

    visit(list(jsonld))
    return PaywallInfo(paywalled or bool(selectors), tuple(selectors))


def strip_paywalled(tree: lxml.html.HtmlElement, selectors: Sequence[str]) -> int:
    """Remove every element matching the selectors; return how many were removed."""
    removed = 0
    for selector in selectors:
        try:
            matcher = CSSSelector(selector)
        except SelectorError:
            continue
        for element in matcher(tree):
            element.drop_tree()  # keeps the text that follows the element
            removed += 1
    return removed
