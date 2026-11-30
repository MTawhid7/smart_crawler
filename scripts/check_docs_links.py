"""Check relative Markdown links and heading anchors in the project's docs.

Usage: python scripts/check_docs_links.py [PATH ...]

PATH may be a Markdown file or a directory (searched recursively for *.md).
With no PATH, checks README.md and docs/**/*.md under the current directory.
External links (http, https, mailto and other URI schemes) are not fetched.
Absolute paths and file: links are reported, because they break for anyone
who is not on the author's machine.
"""

from __future__ import annotations

import os
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import unquote

_FENCE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
# A closing fence carries no info string (CommonMark): "```python" never closes.
_FENCE_CLOSE = re.compile(r"^\s{0,3}(`{3,}|~{3,})\s*$")
_HEADING = re.compile(r"^\s{0,3}#{1,6}\s+(.*?)\s*#*\s*$")
_HTML_ANCHOR = re.compile(r"""<a\s+(?:[^>]*?\s)?(?:id|name)=["']([^"']+)["']""", re.IGNORECASE)
# One level of nested brackets in link text, e.g. [`code` [x]](target).
_INLINE_LINK = re.compile(
    r"!?\[(?:[^\[\]]|\[[^\[\]]*\])*\]"
    r"\(\s*(<[^>]*>|[^\s)]+)(?:\s+(?:\"[^\"]*\"|'[^']*'))?\s*\)"
)
_REFERENCE_DEF = re.compile(r"^\s{0,3}\[(?!\^)[^\]]+\]:\s*(<[^>]*>|\S+)")
# A code span opens and closes with backtick runs of equal length.
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`)(.+?)(?<!`)\1(?!`)")
_URI_SCHEME = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:[\\/]")


@dataclass(frozen=True)
class BrokenLink:
    file: Path
    line: int
    target: str
    reason: str


def github_slug(heading: str) -> str:
    """Return the anchor GitHub generates for a heading's text (before de-duplication)."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    text = text.replace("`", "").replace("*", "").strip().lower()
    text = "".join(ch for ch in text if ch.isalnum() or ch in " -_")
    return text.replace(" ", "-")


def _content_lines(markdown: str) -> Iterator[tuple[int, str]]:
    """Yield (1-based line number, line) for lines outside fenced code blocks."""
    fence: str | None = None
    for number, line in enumerate(markdown.splitlines(), start=1):
        match = _FENCE.match(line)
        if fence is None:
            if match:
                fence = match.group(1)
                continue
            yield number, line
        else:
            closer = _FENCE_CLOSE.match(line)
            if closer and closer.group(1)[0] == fence[0] and len(closer.group(1)) >= len(fence):
                fence = None


def heading_anchors(markdown: str) -> set[str]:
    """Return every anchor a Markdown document defines, de-duplicated the GitHub way."""
    anchors: set[str] = set()
    seen: dict[str, int] = {}
    for _, line in _content_lines(markdown):
        anchors.update(_HTML_ANCHOR.findall(line))
        heading = _HEADING.match(line)
        if heading is None:
            continue
        base = github_slug(heading.group(1))
        if base in seen:
            seen[base] += 1
            anchors.add(f"{base}-{seen[base]}")
        else:
            seen[base] = 0
            anchors.add(base)
    return anchors


def iter_links(markdown: str) -> Iterator[tuple[int, str]]:
    """Yield (line, target) for inline links, images and reference definitions."""
    for number, line in _content_lines(markdown):
        visible = _CODE_SPAN.sub(lambda m: " " * len(m.group(0)), line)
        for match in _INLINE_LINK.finditer(visible):
            yield number, match.group(1).strip("<>")
        reference = _REFERENCE_DEF.match(visible)
        if reference:
            yield number, reference.group(1).strip("<>")


def _exists_with_exact_case(base: Path, relative: str) -> bool:
    """True if `relative` exists under `base` with exactly this spelling.

    Path.exists() is case-insensitive on macOS and Windows, but GitHub is not:
    a link to ROADMAP.md must not pass because roadmap.md exists.
    """
    current = base
    for part in Path(relative).parts:
        if part == ".":
            continue
        if part == "..":
            current = current.parent
            continue
        try:
            names = os.listdir(current)
        except (FileNotFoundError, NotADirectoryError):
            return False
        if part not in names:
            return False
        current = current / part
    return True


def _problem(source: Path, target: str, anchor_cache: dict[Path, set[str]]) -> str | None:
    if target.lower().startswith("file:") or target.startswith("/") or _WINDOWS_DRIVE.match(target):
        return "absolute path"
    if _URI_SCHEME.match(target):
        return None  # external: http, https, mailto, …
    path_part, _, anchor = target.partition("#")
    destination = source if not path_part else source.parent / unquote(path_part)
    if path_part and not _exists_with_exact_case(source.parent, unquote(path_part)):
        return "missing file"
    if anchor and destination.is_file() and destination.suffix.lower() == ".md":
        key = destination.resolve()
        if key not in anchor_cache:
            anchor_cache[key] = heading_anchors(destination.read_text(encoding="utf-8"))
        if unquote(anchor) not in anchor_cache[key]:
            return "missing anchor"
    return None


def find_broken_links(files: Iterable[Path]) -> list[BrokenLink]:
    """Check every link in the given Markdown files and return the broken ones."""
    broken: list[BrokenLink] = []
    anchor_cache: dict[Path, set[str]] = {}
    for file in files:
        for line, target in iter_links(file.read_text(encoding="utf-8")):
            reason = _problem(file, target, anchor_cache)
            if reason is not None:
                broken.append(BrokenLink(file, line, target, reason))
    return broken


def _collect(paths: list[str]) -> list[Path]:
    if not paths:
        readme = [Path("README.md")] if Path("README.md").is_file() else []
        docs = sorted(Path("docs").rglob("*.md")) if Path("docs").is_dir() else []
        return readme + docs
    files: list[Path] = []
    for raw in paths:
        path = Path(raw)
        files.extend(sorted(path.rglob("*.md")) if path.is_dir() else [path])
    return files


def main(argv: list[str] | None = None) -> int:
    broken = find_broken_links(_collect(sys.argv[1:] if argv is None else argv))
    for item in broken:
        print(f"{item.file}:{item.line}: {item.target} ({item.reason})")
    if broken:
        print(f"{len(broken)} broken link(s)")
        return 1
    print("docs links OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
