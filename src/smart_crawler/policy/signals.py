"""Parsing explicit AI-usage signals (ADR 0008, ADR 0016).

Two vocabularies exist, neither yet an RFC:

- Cloudflare Content Signals, in robots.txt: ``Content-Signal: search=yes, ai-input=no``
  (draft-romm-aipref-contentsignals). Values are ``yes`` / ``no``.
- IETF AI Preferences (aipref): a Structured Fields dictionary such as
  ``train-ai=n, ai-use=y`` (draft-ietf-aipref-vocab-08 §6), carried by a
  robots.txt ``Content-Usage`` rule or a ``Content-Usage`` HTTP header
  (draft-ietf-aipref-attach-05).

A preference maps to True (allowed) or False (not allowed); anything else is
unknown and left out.
"""

from __future__ import annotations

import re

from smart_crawler.domain import AiSignals

_KEY = re.compile(r"[a-z*][a-z0-9_.*-]*")
_TOKEN = re.compile(r"[A-Za-z*][A-Za-z0-9!#$%&'*+.^_`|~:/-]*")
_NUMBER = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")


def parse_content_signal(value: str) -> dict[str, bool]:
    """Parse a Content-Signal value: comma-separated key=yes|no, case-insensitive."""
    prefs: dict[str, bool] = {}
    for member in value.split(","):
        key, sep, raw = member.partition("=")
        if not sep:
            continue
        answer = raw.strip().lower()
        if answer in ("yes", "y"):
            prefs[key.strip().lower()] = True
        elif answer in ("no", "n"):
            prefs[key.strip().lower()] = False
    return prefs


class _ParseError(ValueError):
    pass


class _DictionaryParser:
    """RFC 9651 §4.2.2 dictionaries, as far as the aipref vocabulary needs them.

    Each member's value is reduced to its token text, or None when it is not a
    token (a string, display string, number, boolean, byte sequence or inner
    list). Parameters are parsed and discarded, as the vocabulary requires.
    Every valid value must parse: an unsupported one would fail the whole
    dictionary and lose a stated preference.
    """

    def __init__(self, text: str) -> None:
        self.text = text.strip(" ")
        self.pos = 0

    def parse(self) -> dict[str, str | None]:
        members: dict[str, str | None] = {}
        if not self.text:
            return members
        while True:
            key = self._key()
            value: str | None = None
            if self._peek() == "=":
                self.pos += 1
                if self._peek() == "(":
                    self._inner_list()  # a valid value, but never a y/n token
                else:
                    value = self._bare_item()
            self._parameters()
            members[key] = value  # the last occurrence of a key wins
            self._skip_ows()
            if self.pos >= len(self.text):
                return members
            if self._peek() != ",":
                raise _ParseError(f"expected ',' at {self.pos}")
            self.pos += 1
            self._skip_ows()
            if self.pos >= len(self.text):
                raise _ParseError("trailing comma")

    def _peek(self) -> str:
        return self.text[self.pos] if self.pos < len(self.text) else ""

    def _skip_ows(self) -> None:
        while self._peek() in (" ", "\t") and self._peek():
            self.pos += 1

    def _match(self, pattern: re.Pattern[str]) -> str:
        found = pattern.match(self.text, self.pos)
        if found is None:
            raise _ParseError(f"unexpected character at {self.pos}")
        self.pos = found.end()
        return found.group(0)

    def _key(self) -> str:
        return self._match(_KEY)

    def _bare_item(self) -> str | None:
        char = self._peek()
        if char == '"':
            self._string()
            return None
        if char == "%":  # display string (RFC 9651 §3.3.8)
            self.pos += 1
            if self._peek() != '"':
                raise _ParseError("bad display string")
            self._string()
            return None
        if char == "?":
            if self.text[self.pos : self.pos + 2] not in ("?0", "?1"):
                raise _ParseError("bad boolean")
            self.pos += 2
            return None
        if char == ":":
            end = self.text.find(":", self.pos + 1)
            if end < 0:
                raise _ParseError("unterminated byte sequence")
            self.pos = end + 1
            return None
        if char == "-" or char.isdigit():
            self._match(_NUMBER)
            return None
        return self._match(_TOKEN)

    def _inner_list(self) -> None:
        """Skip an inner list: '(' items separated by spaces ')'. Its parameters follow."""
        self.pos += 1
        while True:
            while self._peek() == " ":
                self.pos += 1
            if self._peek() == ")":
                self.pos += 1
                return
            if self.pos >= len(self.text):
                raise _ParseError("unterminated inner list")
            self._bare_item()
            self._parameters()
            if self._peek() not in (" ", ")"):
                raise _ParseError(f"unexpected character in inner list at {self.pos}")

    def _string(self) -> None:
        self.pos += 1
        while self.pos < len(self.text):
            char = self.text[self.pos]
            if char == "\\":
                self.pos += 2
                continue
            self.pos += 1
            if char == '"':
                return
        raise _ParseError("unterminated string")

    def _parameters(self) -> None:
        while self._peek() == ";":
            self.pos += 1
            while self._peek() == " ":
                self.pos += 1
            self._key()
            if self._peek() == "=":
                self.pos += 1
                self._bare_item()


def parse_content_usage(value: str) -> dict[str, bool]:
    """Parse an aipref statement of preference; any parse failure means 'unknown'."""
    try:
        members = _DictionaryParser(value).parse()
    except _ParseError:
        return {}
    return {key: token == "y" for key, token in members.items() if token in ("y", "n")}


def _restrictive_merge(maps: list[dict[str, bool]]) -> dict[str, bool]:
    merged: dict[str, bool] = {}
    for prefs in maps:
        for key, allowed in prefs.items():
            merged[key] = merged.get(key, True) and allowed
    return merged


def combine(*signals: AiSignals) -> AiSignals:
    """Merge signals so that, per category, any 'not allowed' wins (aipref vocab §5.1)."""
    return AiSignals(
        content_signal=_restrictive_merge([s.content_signal for s in signals]),
        content_usage=_restrictive_merge([s.content_usage for s in signals]),
        sources=[source for s in signals for source in s.sources],
    )
