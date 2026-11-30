"""Recognizing bot-protection challenges, so they are recorded as blocked, never solved.

ADR 0008: Smart Crawler does not bypass bot protection. A challenge page is
not content: processing it would store an interstitial as if it were the
page. The rules here are deliberately narrow: an article that merely talks
about CAPTCHAs must not be mistaken for a challenge.
"""

from __future__ import annotations

import html
import re
from collections.abc import Sequence

_TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.IGNORECASE | re.DOTALL)
_CLOUDFLARE_TITLES = {"just a moment...", "attention required! | cloudflare"}
_CHALLENGE_STATUSES = {401, 403, 429, 503}
_GENERIC_MARKERS = (
    "verify you are a human",
    "are you a robot",
    "enable javascript and cookies to continue",
)


def detect_challenge(status: int, headers: Sequence[tuple[str, str]], body_head: str) -> str | None:
    """Return the protection vendor if the response is a challenge page, else None."""
    for name, value in headers:
        if name.lower() == "cf-mitigated" and value.strip().lower() == "challenge":
            return "cloudflare"
    title = _TITLE.search(body_head)
    if title and " ".join(html.unescape(title.group(1)).split()).lower() in _CLOUDFLARE_TITLES:
        return "cloudflare"
    lowered = body_head.lower()
    if "captcha-delivery.com" in lowered:
        return "datadome"
    if "px-captcha" in lowered:
        return "perimeterx"
    if status in _CHALLENGE_STATUSES and any(marker in lowered for marker in _GENERIC_MARKERS):
        return "generic"
    return None
