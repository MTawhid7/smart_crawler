"""Turning an HTML response's bytes into text with the right character encoding."""

from __future__ import annotations

import codecs
import re

_META_CHARSET = re.compile(
    rb"""<meta[^>]+charset\s*=\s*["']?\s*([A-Za-z0-9._:-]+)""", re.IGNORECASE
)
_BOMS: tuple[tuple[bytes, str], ...] = (
    (codecs.BOM_UTF8, "utf-8"),
    (codecs.BOM_UTF16_LE, "utf-16-le"),
    (codecs.BOM_UTF16_BE, "utf-16-be"),
)


def _known(encoding: str) -> str | None:
    try:
        return codecs.lookup(encoding.strip().strip("\"'")).name
    except LookupError:
        return None


def _header_charset(content_type: str | None) -> str | None:
    if not content_type:
        return None
    for param in content_type.split(";")[1:]:
        name, _, value = param.partition("=")
        if name.strip().lower() == "charset" and value.strip():
            return _known(value)
    return None


def decode_html(body: bytes, content_type: str | None) -> tuple[str, str]:
    """Return (text, encoding used).

    Order, as browsers do: a byte-order mark, then the Content-Type charset,
    then a <meta> charset in the first 4 KiB. Without any declaration, UTF-8
    if the bytes are valid UTF-8, else windows-1252 (the web's most common
    legacy encoding).
    """
    for bom, encoding in _BOMS:
        if body.startswith(bom):
            return body[len(bom) :].decode(encoding, errors="replace"), encoding
    declared = _header_charset(content_type)
    if declared is None:
        meta = _META_CHARSET.search(body[:4096])
        declared = _known(meta.group(1).decode("ascii", errors="ignore")) if meta else None
    if declared is not None:
        return body.decode(declared, errors="replace"), declared
    try:
        return body.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return body.decode("cp1252", errors="replace"), "cp1252"
