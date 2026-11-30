"""Tests for scripts/check_public_readiness.py.

Sample secrets and home paths are built by concatenation so that this file
itself never matches the scanner's patterns.
"""

import subprocess
from pathlib import Path

import pytest
from check_public_readiness import (
    Finding,
    check_repo,
    forbidden_path_reason,
    is_binary,
    main,
    scan_text,
)

HOME = "/" + "Users/alice/project"


def test_forbidden_path_reason() -> None:
    assert forbidden_path_reason(".env") == "environment file"
    assert forbidden_path_reason("config/.env") == "environment file"
    assert forbidden_path_reason(".env.local") == "environment file"
    assert forbidden_path_reason(".env.example") is None
    assert forbidden_path_reason("data/smart_crawl/results.json") == "crawl output directory"
    assert forbidden_path_reason(".venv/bin/python") == "virtual environment"
    assert forbidden_path_reason("state.db") == "database file"
    assert forbidden_path_reason("docs/.DS_Store") == "macOS metadata"
    assert forbidden_path_reason("eval/fixtures/local/a.html") == "non-redistributable fixture"
    assert forbidden_path_reason("src/smart_crawler/config.py") is None


def test_scan_text_findings() -> None:
    text = "\n".join(
        [
            "see " + HOME,
            "AIza" + "A" * 35,
            "-----BEGIN RSA " + "PRIVATE KEY-----",
            "token sk-" + "ant-" + "a" * 30,
            "gh" + "p_" + "a" * 36,
            "AKIA" + "B" * 16,
        ]
    )
    assert scan_text(text) == [
        (1, "absolute home path"),
        (2, "Google API key"),
        (3, "private key"),
        (4, "API secret key"),
        (5, "GitHub token"),
        (6, "AWS access key"),
    ]


def test_scan_text_clean() -> None:
    text = (
        "Get a key at https://aistudio.google.com/apikey\n"
        "CHROME=/Applications/Google Chrome Canary.app\n"
    )
    assert scan_text(text) == []


def test_is_binary() -> None:
    assert is_binary(b"\x00\x01") is True
    assert is_binary("héllo".encode()) is False
    assert is_binary(b"\xff\xfe\xfa") is True


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def test_check_repo_end_to_end(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / ".env").write_text("GEMINI_API_KEY=x\n")
    (tmp_path / "notes.md").write_text("ok\npath " + HOME + "\n")
    (tmp_path / "pic.png").write_bytes(b"\x89PNG\x00\x00" + HOME.encode())
    _git(tmp_path, "add", "-f", ".env", "notes.md", "pic.png")
    assert check_repo(tmp_path) == [
        Finding(".env", None, "environment file"),
        Finding("notes.md", 2, "absolute home path"),
    ]


def test_main_ok(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / "README.md").write_text("# Clean\n")
    _git(tmp_path, "add", "README.md")
    assert main([str(tmp_path)]) == 0
    assert "public-readiness OK" in capsys.readouterr().out


def test_scans_staged_content_not_the_working_tree(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    config = tmp_path / "config.py"
    config.write_text("KEY = '" + "AIza" + "A" * 35 + "'\n")
    _git(tmp_path, "add", "config.py")
    config.write_text("KEY = 'redacted'\n")  # cleaned on disk, but the key is still staged
    assert check_repo(tmp_path) == [Finding("config.py", 1, "Google API key")]


def test_scans_files_deleted_from_disk_but_still_staged(tmp_path: Path) -> None:
    _git(tmp_path, "init", "-q")
    notes = tmp_path / "notes.md"
    notes.write_text("path " + HOME + "\n")
    _git(tmp_path, "add", "notes.md")
    notes.unlink()
    assert check_repo(tmp_path) == [Finding("notes.md", 1, "absolute home path")]
