"""Structured data embedded in pages: JSON-LD, microdata and OpenGraph."""

from __future__ import annotations

import json
from typing import Any

import extruct
import lxml.html

from smart_crawler.domain import StructuredData

_JSONLD_XPATH = (
    "//script[translate(normalize-space(@type), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
    " 'abcdefghijklmnopqrstuvwxyz')='application/ld+json']"
)


def _parse_jsonld(text: str) -> Any:
    cleaned = text.strip()
    if cleaned.startswith("<!--"):
        cleaned = cleaned.removeprefix("<!--").removesuffix("-->").strip()
    return json.loads(cleaned)


def extract_structured(
    tree: lxml.html.HtmlElement, html: str, url: str
) -> tuple[StructuredData, list[str]]:
    """Return the page's structured data plus warnings about what could not be read.

    JSON-LD is parsed one script at a time, so one broken script does not hide
    the others. Microdata and OpenGraph come from extruct.
    """
    warnings: list[str] = []
    jsonld: list[dict[str, Any]] = []
    for script in tree.xpath(_JSONLD_XPATH):
        text = script.text or ""
        if not text.strip():
            continue
        try:
            data = _parse_jsonld(text)
        except ValueError:
            if "jsonld-parse-error" not in warnings:
                warnings.append("jsonld-parse-error")
            continue
        items = data if isinstance(data, list) else [data]
        jsonld.extend(item for item in items if isinstance(item, dict))

    microdata: list[dict[str, Any]] = []
    opengraph: list[dict[str, Any]] = []
    try:
        found = extruct.extract(
            html, base_url=url, syntaxes=["microdata", "opengraph"], uniform=True
        )
        microdata = [item for item in found.get("microdata", []) if isinstance(item, dict)]
        opengraph = [item for item in found.get("opengraph", []) if isinstance(item, dict)]
    except Exception:  # extruct is a third-party parser of untrusted markup
        warnings.append("structured-data-error")
    return StructuredData(jsonld=jsonld, microdata=microdata, opengraph=opengraph), warnings
