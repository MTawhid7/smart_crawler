"""The lint configuration must cover all new code and exclude only the frozen v0 files."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _ruff_reports(path: str) -> bool:
    """Lint an unused import as if it lived at `path`; True if ruff reported it."""
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "ruff",
            "check",
            "--no-cache",
            "--force-exclude",
            "--stdin-filename",
            path,
            "-",
        ],
        input="import os\n",
        capture_output=True,
        text=True,
        cwd=ROOT,
    )
    return result.returncode != 0


@pytest.mark.parametrize(
    "path",
    [
        "src/smart_crawler/domain/models.py",
        "src/smart_crawler/fetch/http/client.py",
        "tests/unit/test_models.py",
        "scripts/new_tool.py",
    ],
)
def test_new_code_is_linted(path: str) -> None:
    assert _ruff_reports(path)


@pytest.mark.parametrize("path", ["src/smart_crawler/agent.py", "tests/test_frontier.py"])
def test_frozen_v0_files_are_excluded(path: str) -> None:
    assert not _ruff_reports(path)
