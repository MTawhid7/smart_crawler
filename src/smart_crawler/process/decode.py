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


def _labels(codec: str, *labels: str) -> dict[str, str]:
    return dict.fromkeys(labels, codec)


# Encoding labels as browsers interpret them (WHATWG Encoding Standard, the common
# labels of each encoding). A label outside this table is not a text encoding a
# browser would use (base64, rot13, punycode, ...) and is ignored. Note the
# deliberate aliases: ISO-8859-1 and ASCII mean windows-1252, Shift_JIS means
# Microsoft's cp932, EUC-KR means cp949, GB2312 means GBK.
_WHATWG_LABELS: dict[str, str] = {
    **_labels("utf-8", "utf-8", "utf8", "unicode-1-1-utf-8", "unicode11utf8", "unicode20utf8"),
    **_labels(
        "cp1252",
        "windows-1252",
        "cp1252",
        "x-cp1252",
        "iso-8859-1",
        "iso8859-1",
        "iso88591",
        "iso_8859-1",
        "iso_8859-1:1987",
        "latin1",
        "l1",
        "cp819",
        "ibm819",
        "csisolatin1",
        "iso-ir-100",
        "us-ascii",
        "ascii",
        "ansi_x3.4-1968",
        "csascii",
    ),
    **{f"windows-125{n}": f"cp125{n}" for n in range(9)},
    **{f"cp125{n}": f"cp125{n}" for n in range(9)},
    **{f"x-cp125{n}": f"cp125{n}" for n in range(9)},
    **_labels("cp1254", "iso-8859-9", "iso8859-9", "latin5", "l5", "iso_8859-9"),
    **_labels("cp874", "windows-874", "dos-874", "iso-8859-11", "iso8859-11", "tis-620"),
    **_labels("iso-8859-2", "iso-8859-2", "iso8859-2", "iso_8859-2", "latin2", "l2"),
    **_labels("iso-8859-3", "iso-8859-3", "iso8859-3", "latin3", "l3"),
    **_labels("iso-8859-4", "iso-8859-4", "iso8859-4", "latin4", "l4"),
    **_labels("iso-8859-5", "iso-8859-5", "iso8859-5", "cyrillic"),
    **_labels("iso-8859-6", "iso-8859-6", "iso8859-6", "arabic"),
    **_labels("iso-8859-7", "iso-8859-7", "iso8859-7", "greek", "greek8"),
    **_labels("iso-8859-8", "iso-8859-8", "iso8859-8", "hebrew", "iso-8859-8-i"),
    **_labels("iso-8859-10", "iso-8859-10", "latin6", "l6"),
    **_labels("iso-8859-13", "iso-8859-13", "iso8859-13"),
    **_labels("iso-8859-14", "iso-8859-14", "iso8859-14"),
    **_labels("iso-8859-15", "iso-8859-15", "iso8859-15", "latin9", "l9", "csisolatin9"),
    **_labels("iso-8859-16", "iso-8859-16"),
    **_labels("koi8-r", "koi8-r", "koi8", "koi", "cskoi8r"),
    **_labels("koi8-u", "koi8-u", "koi8-ru"),
    **_labels("cp866", "ibm866", "866", "cp866", "csibm866"),
    **_labels("mac-roman", "macintosh", "mac", "x-mac-roman", "csmacintosh"),
    **_labels("mac-cyrillic", "x-mac-cyrillic", "x-mac-ukrainian"),
    **_labels("gbk", "gbk", "gb2312", "gb_2312", "gb_2312-80", "chinese", "csgb2312", "x-gbk"),
    **_labels("gb18030", "gb18030"),
    **_labels("big5hkscs", "big5", "big5-hkscs", "cn-big5", "csbig5", "x-x-big5"),
    **_labels("euc_jp", "euc-jp", "cseucpkdfmtjapanese", "x-euc-jp"),
    **_labels("iso2022_jp", "iso-2022-jp", "csiso2022jp"),
    **_labels(
        "cp932",
        "shift_jis",
        "shift-jis",
        "sjis",
        "ms_kanji",
        "x-sjis",
        "windows-31j",
        "csshiftjis",
        "ms932",
    ),
    **_labels("cp949", "euc-kr", "ks_c_5601-1987", "korean", "windows-949", "cseuckr"),
    **_labels("utf-16-le", "utf-16", "utf-16le"),
    **_labels("utf-16-be", "utf-16be"),
}


def _known(label: str, *, from_meta: bool = False) -> str | None:
    codec = _WHATWG_LABELS.get(label.strip().strip("\"'").lower())
    if from_meta and codec in ("utf-16-le", "utf-16-be"):
        return "utf-8"  # a page that can declare itself in ASCII is not UTF-16
    return codec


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
    then a <meta> charset in the first 4 KiB, each label interpreted as the
    WHATWG Encoding Standard says. Without a usable declaration, UTF-8 if the
    bytes are valid UTF-8, else windows-1252 (the web's most common legacy
    encoding).
    """
    for bom, encoding in _BOMS:
        if body.startswith(bom):
            return body[len(bom) :].decode(encoding, errors="replace"), encoding
    declared = _header_charset(content_type)
    if declared is None:
        meta = _META_CHARSET.search(body[:4096])
        label = meta.group(1).decode("ascii", errors="ignore") if meta else ""
        declared = _known(label, from_meta=True) if label else None
    if declared is not None:
        return body.decode(declared, errors="replace"), declared
    try:
        return body.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        return body.decode("cp1252", errors="replace"), "cp1252"
