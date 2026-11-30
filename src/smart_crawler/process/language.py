"""Language detection: from the text when there is enough of it, else from <html lang>."""

from __future__ import annotations

from typing import Literal

import py3langid

MIN_TEXT_CHARS = 200

LanguageSource = Literal["text", "html-lang"]


def detect_language(
    markdown: str, html_lang: str | None
) -> tuple[str | None, LanguageSource | None]:
    """Return (ISO 639-1 code, where it came from), or (None, None).

    Text beats the lang attribute when there is enough of it, because page
    templates often declare one language for pages written in another.
    """
    text = markdown.strip()
    if len(text) >= MIN_TEXT_CHARS:
        code, _score = py3langid.classify(text)
        return str(code), "text"
    if html_lang:
        primary = html_lang.strip().replace("_", "-").split("-")[0].lower()
        if primary.isalpha():
            return primary, "html-lang"
    return None, None
