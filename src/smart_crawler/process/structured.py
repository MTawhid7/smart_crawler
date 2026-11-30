"""Structured data embedded in pages: JSON-LD, microdata and OpenGraph."""

from __future__ import annotations

import json
import re
from typing import Any

import extruct
import lxml.html

from smart_crawler.domain import StructuredData

_JSONLD_XPATH = (
    "//script[translate(normalize-space(@type), 'ABCDEFGHIJKLMNOPQRSTUVWXYZ',"
    " 'abcdefghijklmnopqrstuvwxyz')='application/ld+json']"
)


MAX_DEPTH = 64
_SURROGATE = re.compile("[\ud800-\udfff]")


class _TooDeep(ValueError):
    pass


def _clean(value: Any, depth: int = 0) -> Any:
    """Copy parsed data, refusing nesting beyond MAX_DEPTH and replacing lone surrogates.

    Deeper data could not be stored (serialization has a depth limit) and
    would exhaust recursion in every consumer; lone surrogates cannot be
    encoded as UTF-8.
    """
    if depth > MAX_DEPTH:
        raise _TooDeep
    if isinstance(value, str):
        return _SURROGATE.sub("\ufffd", value)
    if isinstance(value, list):
        return [_clean(item, depth + 1) for item in value]
    if isinstance(value, dict):
        return {_SURROGATE.sub("\ufffd", str(k)): _clean(v, depth + 1) for k, v in value.items()}
    return value


def _clean_items(items: list[Any], warnings: list[str]) -> list[dict[str, Any]]:
    cleaned: list[dict[str, Any]] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            cleaned.append(_clean(item))
        except _TooDeep:
            if "jsonld-too-deep" not in warnings:
                warnings.append("jsonld-too-deep")
    return cleaned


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
        except RecursionError:
            if "jsonld-too-deep" not in warnings:
                warnings.append("jsonld-too-deep")
            continue
        except ValueError:
            if "jsonld-parse-error" not in warnings:
                warnings.append("jsonld-parse-error")
            continue
        jsonld.extend(_clean_items(data if isinstance(data, list) else [data], warnings))

    microdata: list[dict[str, Any]] = []
    opengraph: list[dict[str, Any]] = []
    try:
        found = extruct.extract(
            html, base_url=url, syntaxes=["microdata", "opengraph"], uniform=True
        )
        microdata = _clean_items(found.get("microdata", []), warnings)
        opengraph = _clean_items(found.get("opengraph", []), warnings)
    except Exception:  # extruct is a third-party parser of untrusted markup
        warnings.append("structured-data-error")
    return StructuredData(jsonld=jsonld, microdata=microdata, opengraph=opengraph), warnings
