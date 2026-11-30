"""Check that the files git tracks are safe to publish in a public repository.

Usage: python scripts/check_public_readiness.py [REPO]

Scans every file in the git index (committed or staged) of REPO (default: the
current directory) for two kinds of problem:

* paths that must never be published (environment files, crawl output,
  virtual environments, local databases, macOS metadata, non-redistributable
  evaluation fixtures);
* text that leaks local or secret information (absolute home-directory paths,
  API keys, private keys, access tokens).

Binary files are skipped for the content scan.
"""

from __future__ import annotations

import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

_CONTENT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("absolute home path", re.compile(r"/(?:Users|home)/[A-Za-z0-9._-]+")),
    ("Google API key", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
    ("private key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("API secret key", re.compile(r"\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]


@dataclass(frozen=True)
class Finding:
    path: str
    line: int | None
    reason: str


def forbidden_path_reason(path: str) -> str | None:
    """Return why a repository-relative path must not be published, or None."""
    parts = PurePosixPath(path).parts
    name = parts[-1]
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return "environment file"
    if parts[0] == "data":
        return "crawl output directory"
    if parts[0] == ".venv":
        return "virtual environment"
    if name.endswith((".db", ".sqlite", ".sqlite3")):
        return "database file"
    if name == ".DS_Store":
        return "macOS metadata"
    if path.startswith("eval/fixtures/local/"):
        return "non-redistributable fixture"
    return None


def scan_text(text: str) -> list[tuple[int, str]]:
    """Return (1-based line, reason) for every leak found in the text."""
    findings: list[tuple[int, str]] = []
    for number, line in enumerate(text.splitlines(), start=1):
        for reason, pattern in _CONTENT_PATTERNS:
            if pattern.search(line):
                findings.append((number, reason))
    return findings


def is_binary(data: bytes) -> bool:
    """Treat data with a NUL byte near the start, or invalid UTF-8, as binary."""
    if b"\x00" in data[:8192]:
        return True
    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        return True
    return False


def tracked_files(repo: Path) -> list[str]:
    """Return the repository-relative paths in the git index, in git's order."""
    result = subprocess.run(["git", "ls-files", "-z"], cwd=repo, capture_output=True, check=True)
    return [path for path in result.stdout.decode("utf-8").split("\0") if path]


def check_repo(repo: Path) -> list[Finding]:
    """Return every publication problem in the repository's tracked files."""
    findings: list[Finding] = []
    for path in tracked_files(repo):
        reason = forbidden_path_reason(path)
        if reason is not None:
            findings.append(Finding(path, None, reason))
        file = repo / path
        if not file.is_file():
            continue  # staged deletion or submodule
        data = file.read_bytes()
        if is_binary(data):
            continue
        for line, content_reason in scan_text(data.decode("utf-8")):
            findings.append(Finding(path, line, content_reason))
    return findings


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    findings = check_repo(Path(args[0]) if args else Path("."))
    for finding in findings:
        location = finding.path if finding.line is None else f"{finding.path}:{finding.line}"
        print(f"{location}: {finding.reason}")
    if findings:
        print(f"{len(findings)} public-readiness problem(s)")
        return 1
    print("public-readiness OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
