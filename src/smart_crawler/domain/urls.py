"""URL normalization (RFC 3986 §6), so one resource has one spelling.

Normalization is deliberately conservative: it only applies changes that
cannot change which resource a URL names (case of scheme and host, default
ports, dot segments, percent-encoding of unreserved characters, fragments).
Query parameters keep their order and are never dropped; per-site parameter
rules belong to deduplication (Phase 2).
"""

from __future__ import annotations

from urllib.parse import urlsplit

_SCHEMES = {"http": 80, "https": 443}
_HEX = "0123456789ABCDEFabcdef"
_UNRESERVED = frozenset("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._~")
_SUB_DELIMS = frozenset("!$&'()*+,;=")
_PATH_SAFE = _UNRESERVED | _SUB_DELIMS | frozenset(":@/")
_QUERY_SAFE = _PATH_SAFE | frozenset("?")


class InvalidUrl(ValueError):
    """The string is not an http(s) URL Smart Crawler can fetch."""


def _normalize_component(text: str, safe: frozenset[str]) -> str:
    """Decode escapes of unreserved characters, uppercase the rest, encode the unsafe."""
    out: list[str] = []
    i = 0
    while i < len(text):
        char = text[i]
        if char == "%" and _is_hex_pair(text, i + 1):
            decoded = chr(int(text[i + 1 : i + 3], 16))
            out.append(decoded if decoded in _UNRESERVED else "%" + text[i + 1 : i + 3].upper())
            i += 3
            continue
        if char in safe:
            out.append(char)
        else:
            out.extend(f"%{byte:02X}" for byte in char.encode("utf-8"))
        i += 1
    return "".join(out)


def _is_hex_pair(text: str, start: int) -> bool:
    return start + 1 < len(text) and text[start] in _HEX and text[start + 1] in _HEX


def _remove_dot_segments(path: str) -> str:
    segments = path.split("/")
    out: list[str] = []
    for segment in segments:
        if segment == ".":
            continue
        if segment == "..":
            if len(out) > 1:
                out.pop()
            continue
        out.append(segment)
    if segments[-1] in (".", ".."):
        out.append("")
    result = "/".join(out)
    return result if result.startswith("/") else "/" + result


def _encode_host(host: str) -> str:
    if ":" in host:  # IPv6 literal
        return f"[{host}]"
    try:
        return host.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise InvalidUrl(f"invalid host name {host!r}") from exc


def _split(url: str) -> tuple[str, str, int | None, str, str]:
    """Return (scheme, encoded host, explicit non-default port, path, query)."""
    candidate = url.strip()
    if not candidate:
        raise InvalidUrl("empty URL")
    try:
        parts = urlsplit(candidate)
        parts.hostname  # noqa: B018 - validates a bracketed host, raising ValueError if malformed
    except ValueError as exc:
        raise InvalidUrl(f"malformed URL {candidate!r}: {exc}") from exc
    scheme = parts.scheme.lower()
    if scheme not in _SCHEMES:
        raise InvalidUrl(f"unsupported scheme in {candidate!r}; only http and https are fetched")
    if "@" in parts.netloc:
        raise InvalidUrl(f"credentials in URLs are not supported: {candidate!r}")
    if not parts.hostname:
        raise InvalidUrl(f"no host in {candidate!r}")
    try:
        port = parts.port
    except ValueError as exc:
        raise InvalidUrl(f"invalid port in {candidate!r}") from exc
    if port == _SCHEMES[scheme]:
        port = None
    return scheme, _encode_host(parts.hostname), port, parts.path, parts.query


def normalize_url(url: str) -> str:
    """Return the normalized form of an http(s) URL, or raise InvalidUrl."""
    scheme, host, port, path, query = _split(url)
    netloc = host if port is None else f"{host}:{port}"
    norm_path = _remove_dot_segments(_normalize_component(path, _PATH_SAFE) or "/")
    norm_query = _normalize_component(query, _QUERY_SAFE)
    return f"{scheme}://{netloc}{norm_path}" + (f"?{norm_query}" if norm_query else "")


def origin(url: str) -> str:
    """Return scheme://host[:port] of a URL, normalized."""
    scheme, host, port, _, _ = _split(url)
    return f"{scheme}://{host}" + ("" if port is None else f":{port}")


def host_of(url: str) -> str:
    """Return the normalized host name of a URL (without brackets or port)."""
    _, host, _, _, _ = _split(url)
    return host.strip("[]")


def robots_url(url: str) -> str:
    """Return the robots.txt URL that governs a URL (RFC 9309 §2.3)."""
    return origin(url) + "/robots.txt"
