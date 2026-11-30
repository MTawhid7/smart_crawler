# Phase 0 (Foundation) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:**
- Put the v0 prototype under version control without changing its behavior.
- Lay the engineering and documentation foundation for the v1 platform.

**Architecture:**
- **v0 stays untouched.** Its code remains as the top-level modules of `smart_crawler` (`src/smart_crawler/*.py`) and its tests as `tests/test_*.py`. v1 grows in subpackages and test subfolders from Phase 1, so the tooling treats top-level modules and tests as legacy and excludes them from lint and type checks.
- **Two stdlib-only scripts plus a pytest module enforce the design's rules.** `scripts/check_docs_links.py`, `scripts/check_public_readiness.py` and `tests/docs/test_docs_conventions.py` run in `make check` and in CI.
- **Docs follow the design's §7 structure.**

**Tech Stack:** Python 3.12, uv, pytest (+ pytest-asyncio, pytest-cov), ruff, mypy (strict), make, GitHub Actions, plain Markdown.

**Spec:** `docs/design/2026-11-30-v1-platform-design.md` (created in Task 2 from the approved design).

## Global Constraints

- **Python and deps:** `requires-python = ">=3.12"`. Manage dependencies with `uv add` and run everything with `uv run`.
- **License:** Apache-2.0 (`LICENSE` file plus `license = "Apache-2.0"` in `pyproject.toml`).
- **Never commit:**
  - `.env` or any variant except `.env.example`
  - `.venv/`, `data/`, `*.db`, `.DS_Store`, `eval/fixtures/local/`
  - absolute home paths (`/Users/…`, `/home/…`)
  - personal names or email addresses. Refer to "the project owner" instead.
- **Bot identity format:** `SmartCrawler/<version> (+<GitHub repo URL>)`. The contact URL never defaults to a personal email.
- **v0 is frozen:** do not modify `src/smart_crawler/*.py` or `tests/test_*.py`. `uv run pytest` must keep the 16 v0 tests passing.
- **Nothing is pushed:** no remote is added.
- **Scripts:** standard library only, so they run in CI without extras.
- **Research notes:**
  - End with `## Implications for us` and `## Sources`.
  - Each source is either a URL verified in the design session (or opened while writing) or a full bibliographic citation without URL, followed by `(accessed 2026-11-30)`.
  - Claims not verified in the design session are marked `(unverified)`.
  - Vendor-reported numbers are labeled as vendor claims.
- **ADRs:** sections `## Status`, `## Context`, `## Decision`, `## Consequences`, plus optional `## Alternatives considered`. The status value is `Accepted (2026-11-30)`. Who decided is written as "project owner" (decided in the design session) or "proposed in design, approved by project owner".
- **Assessment:** every claim cites `file:line` in the v0 code.
- **Commit messages:** each ends with the trailer `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`.
- **Case-insensitive filesystem (macOS):** change the case of `docs/ROADMAP.md` only with `git mv`. Never create `roadmap.md` beside it.

## Review Focus

1. **Heading anchors.** Headings with punctuation, inline code, em-dashes, or duplicates (`## Sources` twice) must resolve exactly as GitHub renders them: `#sources`, `#sources-1`, `#51-capability-tiers--graceful-degradation`. Tests in Task 3.
2. **Code samples.** Link syntax inside fenced code blocks or inline code (`[x](missing.md)`) must not be treated as a link. Tests in Task 3.
3. **Directory and encoded links.** Links to directories (`[ADRs](decisions/)`) and URL-encoded paths (`my%20file.md`) resolve when the target exists. Tests in Task 3.
4. **Binary files.** Binary tracked files (images, PDFs, SQLite) must be skipped by the readiness scan without crashing. Test in Task 4.
5. **`.env` variants.** `.env` files under other names or folders (`config/.env`, `.env.local`) must be flagged, while `.env.example` is allowed. Test in Task 4.

---

## File Structure

| Path | Responsibility | Task |
|---|---|---|
| `.gitignore` | ignore macOS metadata, local DBs, non-redistributable fixtures | 1 |
| `README.md` | v0 local-path link removed (Task 1); full rewrite (Task 11) | 1, 11 |
| `docs/design/2026-11-30-v1-platform-design.md` | the approved design (spec) | 2 |
| `docs/plans/2026-11-30-phase-0-foundation.md` | this plan | 2 |
| `pyproject.toml` | deps, tool config, license metadata | 3, 4 |
| `Makefile` | `check`, `lint`, `typecheck`, `test`, `docs-check`, `readiness` | 3, 4 |
| `.github/workflows/ci.yml` | runs `make check` (inert until pushed) | 3 |
| `scripts/check_docs_links.py` + `tests/scripts/test_check_docs_links.py` | relative link + anchor checker | 3 |
| `scripts/check_public_readiness.py` + `tests/scripts/test_check_public_readiness.py` | forbidden paths, home paths, secrets in tracked files | 4 |
| `LICENSE`, `.env.example` | Apache-2.0 text; contact-URL placeholder | 4 |
| `tests/docs/test_docs_conventions.py` | required docs, research/ADR structure, no emails | 5 |
| `docs/concepts/{README,glossary,v0-prototype-design}.md`, `docs/{guides,reference,journal,plans}/README.md` | doc skeleton | 5 |
| `docs/assessment/2026-11-30-v0-prototype-assessment.md` | v0 assessment | 6 |
| `docs/research/*.md` (README + 15 notes) | research knowledge base | 7, 8 |
| `docs/decisions/*.md` (README + 0000–0015) | ADRs | 9 |
| `docs/evaluation/{README,methodology,annotation-guidelines,corpus}.md` | evaluation docs | 10 |
| `docs/roadmap.md` (renamed from `docs/ROADMAP.md`), `docs/journal/2026-11-30-from-prototype-to-v1-design.md`, `docs/index.md` | roadmap, first journal entry, docs map | 11 |

---

### Task 1: Git baseline of the v0 prototype

**Files:**
- Modify: `.gitignore` (append)
- Modify: `README.md:41` (remove the absolute `file://` link only)

**Interfaces:**
- Produces: a repository on branch `main` with one commit and the tag `v0-prototype`.

- [ ] **Step 1: Append to `.gitignore`**

```gitignore

# macOS metadata
.DS_Store

# Local databases and crawl state
*.db

# Eval fixtures that may not be redistributed (re-recorded locally)
eval/fixtures/local/
```

- [ ] **Step 2: Fix the local path in `README.md:41`**

Replace the markdown link `` [`.env`](file:///…/.env) `` with plain `` `.env` ``. The rest of the line stays as it is.

- [ ] **Step 3: Scan files that would be committed**

Run: `grep -rnI --exclude-dir=.venv --exclude-dir=data --exclude-dir=.pytest_cache --exclude-dir=__pycache__ --exclude=.env -E '/(Users|home)/[A-Za-z0-9._-]+|AIza[0-9A-Za-z_-]{35}' .`
Expected: no output. Matches inside `docs/plans/` are acceptable, because Step 4 does not stage that directory.

- [ ] **Step 4: Initialize git and stage everything except this plan**

Run: `git init -b main && git add -A -- . ':!docs/plans'`
Then run: `git ls-files | grep -E '(^|/)\.env$|^data/|^\.venv/|\.db$|\.DS_Store$'`
Expected: no output.

- [ ] **Step 5: Commit and tag**

```bash
git commit -m "chore: baseline v0 prototype" -m "Unmodified v0 code and tests. README local-path link removed and .gitignore extended ahead of public release." -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
git tag -a v0-prototype -m "v0 prototype baseline (before the v1 rebuild)"
```

- [ ] **Step 6: Verify**

Run: `git log --oneline && git tag && uv run pytest -q`
Expected: one commit, `v0-prototype`, `16 passed`.

---

### Task 2: Commit the design (spec) and this plan

**Files:**
- Create: `docs/design/2026-11-30-v1-platform-design.md`. Its source is the approved design from the session, `~/.claude/plans/pasted-content-id-44aa-i-am-twinkly-comet-of-b43eb4b1-e8b4-4b8a-90c7-4a2386c647c2.md`.
- Add: `docs/plans/2026-11-30-phase-0-foundation.md` (this file).

**Interfaces:**
- Produces: the spec at `docs/design/2026-11-30-v1-platform-design.md`, which every later task cites by section number.

- [ ] **Step 1: Copy the approved design with these edits only**
  - Title: `# Smart Crawler v1 — Platform Design`, followed by the line `Status: approved 2026-11-30.`
  - Replace the absolute repository path in Context with "this repository".
  - Replace "the user" / "user decision" with "the project owner" / "project-owner decision".
  - Replace "(my call)" with "(design decision)".
  - Rename `## 8. Execution after approval (Phase 0)` to `## 8. Phase 0 execution`.
  - In §8 step 4, replace the quoted `file:///…` text with "an absolute `file://` link into a local home directory".

- [ ] **Step 2: Verify that no local paths or user references remain**

Run: `grep -nE '/(Users|home)/|the user' docs/design/2026-11-30-v1-platform-design.md`
Expected: no output.

- [ ] **Step 3: Commit**

```bash
git add docs/design docs/plans
git commit -m "docs: add v1 platform design and Phase 0 plan" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Dev tooling and docs link checker

**Files:**
- Modify: `pyproject.toml`
- Create: `Makefile`, `.github/workflows/ci.yml`, `scripts/check_docs_links.py`, `tests/scripts/test_check_docs_links.py`

**Interfaces:**
- Produces, in `scripts/check_docs_links.py`:
  - `@dataclass(frozen=True) class BrokenLink: file: Path; line: int; target: str; reason: str`, where `reason` is one of `"missing file"`, `"missing anchor"`, `"absolute path"`.
  - `github_slug(heading: str) -> str`
  - `heading_anchors(markdown: str) -> set[str]`, which also includes `<a id="…">` and `<a name="…">` values.
  - `iter_links(markdown: str) -> Iterator[tuple[int, str]]`, yielding (1-based line, raw target) for inline links, images and reference definitions.
  - `find_broken_links(files: Iterable[Path]) -> list[BrokenLink]`
  - `main(argv: list[str] | None = None) -> int`. Arguments are files or directories. With no arguments it checks `README.md` plus `docs/**/*.md` under the current directory. It prints `"{file}:{line}: {target} ({reason})"` for each problem, then `"{n} broken link(s)"`, and returns 1. With no problems it prints `docs links OK` and returns 0.
- Produces `make check` (`lint typecheck test docs-check`), which Task 4 extends with `readiness`.

- [ ] **Step 1: Add dependencies**

Run: `uv add pydantic && uv add --dev ruff mypy pytest-asyncio pytest-cov`
Expected: `pyproject.toml` and `uv.lock` are updated, and `pydantic` is listed under `[project] dependencies`.

- [ ] **Step 2: Edit `pyproject.toml`**

Set `requires-python = ">=3.12"`. Replace `[tool.pytest.ini_options]` and add the tool sections:

```toml
[tool.pytest.ini_options]
pythonpath = ["src", "scripts"]
testpaths = ["tests"]
asyncio_mode = "auto"
asyncio_default_fixture_loop_scope = "function"

[tool.ruff]
line-length = 100
target-version = "py312"
# v0 prototype modules and tests are legacy: unchanged until replaced (Phase 1+).
extend-exclude = ["src/smart_crawler/*.py", "tests/test_*.py"]

[tool.ruff.lint]
select = ["E", "W", "F", "I", "B", "UP", "SIM", "RUF"]
ignore = ["E501"]  # line length is owned by `ruff format`

[tool.mypy]
python_version = "3.12"
strict = true
files = ["scripts"]
```

- [ ] **Step 3: Write the failing tests in `tests/scripts/test_check_docs_links.py`**

```python
from pathlib import Path
from check_docs_links import BrokenLink, find_broken_links, github_slug, heading_anchors, iter_links, main

def test_github_slug_examples() -> None:
    assert github_slug("Key sources") == "key-sources"
    assert github_slug("5.1 Capability tiers & graceful degradation") == "51-capability-tiers--graceful-degradation"
    assert github_slug("The `Acquirer` API") == "the-acquirer-api"
    assert github_slug("Smart Crawler v1 — Platform Design") == "smart-crawler-v1--platform-design"
    assert github_slug("snake_case stays") == "snake_case-stays"

def test_heading_anchors_dedupes_and_skips_code_and_reads_html_ids() -> None:
    md = "# Intro\n## Sources\n```\n# not a heading\n```\n## Sources\n<a id=\"custom\"></a>\n"
    assert heading_anchors(md) == {"intro", "sources", "sources-1", "custom"}

def test_iter_links_skips_code_and_reads_references() -> None:
    md = ("```\n[x](missing.md)\n```\n"
          "see `[y](missing.md)` and ``[w](gone.md)`` and [z](real.md)\n"
          "![img](pic.png)\n[a][ref]\n\n[ref]: other.md\n")
    assert list(iter_links(md)) == [(4, "real.md"), (5, "pic.png"), (8, "other.md")]

def _write(root: Path, name: str, text: str) -> Path:
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path

def test_missing_file_and_missing_anchor(tmp_path: Path) -> None:
    a = _write(tmp_path, "a.md", "[b](b.md)\n[ok](c.md#sources-1)\n[bad](c.md#nope)\n")
    _write(tmp_path, "c.md", "## Sources\n## Sources\n")
    assert find_broken_links([a]) == [
        BrokenLink(a, 1, "b.md", "missing file"),
        BrokenLink(a, 3, "c.md#nope", "missing anchor"),
    ]

def test_same_file_anchor_titles_directories_encoded_external_absolute(tmp_path: Path) -> None:
    (tmp_path / "decisions").mkdir()
    _write(tmp_path, "my file.md", "# T\n")
    a = _write(tmp_path, "a.md", "# Intro\n[s](#intro)\n[t](my%20file.md \"Title\")\n[d](decisions/)\n"
               "[e](https://example.com/x)\n[m](mailto:someone@example.com)\n[abs](/etc/hosts)\n"
               "[f](file:///tmp/x)\n")
    assert find_broken_links([a]) == [
        BrokenLink(a, 7, "/etc/hosts", "absolute path"),
        BrokenLink(a, 8, "file:///tmp/x", "absolute path"),
    ]

def test_main_reports_and_returns_nonzero(tmp_path: Path, capsys) -> None:
    _write(tmp_path, "a.md", "[b](b.md)\n")
    assert main([str(tmp_path)]) == 1
    out = capsys.readouterr().out
    assert "a.md:1: b.md (missing file)" in out and "1 broken link(s)" in out

def test_main_ok(tmp_path: Path, capsys) -> None:
    _write(tmp_path, "a.md", "# A\n[self](#a)\n")
    assert main([str(tmp_path)]) == 0
    assert "docs links OK" in capsys.readouterr().out
```

- [ ] **Step 4: Run the tests to confirm they fail**

Run: `uv run pytest tests/scripts/test_check_docs_links.py -q`
Expected: collection error `ModuleNotFoundError: No module named 'check_docs_links'`.

- [ ] **Step 5: Implement `scripts/check_docs_links.py`**

Use the stdlib only, with the signatures in Interfaces.
- **Slug:** GitHub style. Render the heading text first: drop backticks (keep the code text), turn `[t](u)` into `t`, drop `*`. Then lowercase, remove every character that is not a letter, digit, space, `-` or `_`, and replace each space with `-`. Duplicate slugs get `-1`, `-2` suffixes in document order.
- **Code skipping:** fenced blocks start and end with ```` ``` ```` or `~~~`. Blank out inline code spans before matching links. A code span opens and closes with backtick runs of equal length, so both `` ` `` and ``` `` ``` spans count.
- **Link targets:**
  - Strip `<…>` and an optional `"title"`.
  - Skip `http:`, `https:` and `mailto:` targets.
  - A target starting with `/` or `file:` is reported as `"absolute path"`.
  - URL-decode the path part and resolve it against the linking file's directory. An empty path means the same file.
  - Check anchors only when the target is a `.md` file.

Add `if __name__ == "__main__": raise SystemExit(main())`.

- [ ] **Step 6: Run the tests to confirm they pass**

Run: `uv run pytest tests/scripts/test_check_docs_links.py -q`
Expected: `7 passed`.

- [ ] **Step 7: Create the `Makefile` and the CI workflow**

```make
.PHONY: check lint typecheck test docs-check
check: lint typecheck test docs-check
lint:
	uv run ruff check .
	uv run ruff format --check .
typecheck:
	uv run mypy
test:
	uv run pytest
docs-check:
	uv run python scripts/check_docs_links.py
```

`.github/workflows/ci.yml`: trigger on `push` and `pull_request`. One job on `ubuntu-latest` with these steps:
1. `actions/checkout@v4`
2. `astral-sh/setup-uv@v6`
3. `uv sync`
4. `make check`

Bump the action majors to the current ones when first pushed.

- [ ] **Step 8: Run all checks**

Run: `make check`
Expected: ruff passes with no findings, mypy reports `Success: no issues found`, pytest reports `23 passed`, and the link checker prints `docs links OK`.

If ruff complains, run `uv run ruff format scripts tests/scripts` and fix any remaining findings. Intentional Unicode in test data, such as the em-dash in the slug test, takes `# noqa: RUF001`.

- [ ] **Step 9: Commit**

```bash
git add pyproject.toml uv.lock Makefile .github scripts/check_docs_links.py tests/scripts
git commit -m "build: add dev tooling, CI workflow and docs link checker" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Public-readiness checker, license and contact placeholder

**Files:**
- Create: `scripts/check_public_readiness.py`, `tests/scripts/test_check_public_readiness.py`, `LICENSE`
- Modify: `pyproject.toml` (license metadata), `Makefile` (`readiness` target), `.env.example` (append)

**Interfaces:**
- Produces, in `scripts/check_public_readiness.py`:
  - `@dataclass(frozen=True) class Finding: path: str; line: int | None; reason: str`
  - `forbidden_path_reason(path: str) -> str | None`, returning one of these reasons:

    | Reason | Matches |
    |---|---|
    | `"environment file"` | basename `.env` or starting with `.env.`, except `.env.example` |
    | `"crawl output directory"` | first path part `data` |
    | `"virtual environment"` | first path part `.venv` |
    | `"database file"` | `.db`, `.sqlite`, `.sqlite3` |
    | `"macOS metadata"` | basename `.DS_Store` |
    | `"non-redistributable fixture"` | prefix `eval/fixtures/local/` |

  - `scan_text(text: str) -> list[tuple[int, str]]`, returning (1-based line, reason) pairs. Reasons and patterns:

    | Reason | Pattern |
    |---|---|
    | `"absolute home path"` | `/(?:Users\|home)/[A-Za-z0-9._-]+` |
    | `"Google API key"` | `AIza[0-9A-Za-z_-]{35}` |
    | `"private key"` | `-----BEGIN [A-Z ]*PRIVATE KEY-----` |
    | `"API secret key"` | `\bsk-(?:ant-)?[A-Za-z0-9_-]{20,}` |
    | `"GitHub token"` | `\bgh[pousr]_[A-Za-z0-9]{36,}` |
    | `"AWS access key"` | `\bAKIA[0-9A-Z]{16}\b` |

  - `is_binary(data: bytes) -> bool`: true if there is a NUL in the first 8192 bytes or the data is not valid UTF-8.
  - `tracked_files(repo: Path) -> list[str]`: `git ls-files -z`, which includes staged files.
  - `check_repo(repo: Path) -> list[Finding]`: path findings use `line=None`. Binary files are skipped for the content scan.
  - `main(argv: list[str] | None = None) -> int`: the optional argument is the repo path (default cwd). It prints `"{path}:{line}: {reason}"` (or `"{path}: {reason}"`) per finding and returns 1, otherwise prints `public-readiness OK` and returns 0.

- [ ] **Step 1: Write the failing tests in `tests/scripts/test_check_public_readiness.py`**

The test source builds its sample strings by concatenation, so the repo's own scan stays clean.

```python
import subprocess
from pathlib import Path
from check_public_readiness import Finding, check_repo, forbidden_path_reason, is_binary, main, scan_text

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
    text = "\n".join([
        "see " + HOME,
        "AIza" + "A" * 35,
        "-----BEGIN RSA " + "PRIVATE KEY-----",
        "token sk-" + "ant-" + "a" * 30,
        "gh" + "p_" + "a" * 36,
        "AKIA" + "B" * 16,
    ])
    assert scan_text(text) == [
        (1, "absolute home path"), (2, "Google API key"), (3, "private key"),
        (4, "API secret key"), (5, "GitHub token"), (6, "AWS access key"),
    ]

def test_scan_text_clean() -> None:
    text = "Get a key at https://aistudio.google.com/apikey\nCHROME=/Applications/Google Chrome Canary.app\n"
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

def test_main_ok(tmp_path: Path, capsys) -> None:
    _git(tmp_path, "init", "-q")
    (tmp_path / "README.md").write_text("# Clean\n")
    _git(tmp_path, "add", "README.md")
    assert main([str(tmp_path)]) == 0
    assert "public-readiness OK" in capsys.readouterr().out
```

Findings must come back in `git ls-files` order (alphabetical), path findings before content findings for the same file.

- [ ] **Step 2: Run the tests to confirm they fail**

Run: `uv run pytest tests/scripts/test_check_public_readiness.py -q`
Expected: `ModuleNotFoundError: No module named 'check_public_readiness'`.

- [ ] **Step 3: Implement `scripts/check_public_readiness.py`**

Use the stdlib only, with the signatures and patterns in Interfaces. Write the home-path regex as `/(?:Users|home)/…` so the script's own source never matches it. Add `if __name__ == "__main__": raise SystemExit(main())`.

- [ ] **Step 4: Run the tests to confirm they pass**

Run: `uv run pytest tests/scripts/test_check_public_readiness.py -q`
Expected: `6 passed`.

- [ ] **Step 5: Add the license, metadata and contact placeholder**
  - Run `curl -fsSL https://www.apache.org/licenses/LICENSE-2.0.txt -o LICENSE`. Verify with `head -4 LICENSE`, which should show `Apache License` and `Version 2.0, January 2004`.
  - In `pyproject.toml` `[project]`, add `license = "Apache-2.0"` and `license-files = ["LICENSE"]`.
  - Append to `.env.example`:

```dotenv

# Contact URL placed in the crawler's User-Agent: SmartCrawler/<version> (+<contact URL>).
# Use the project's public GitHub repository URL. Never use a personal email address.
# v1 refuses live fetching while this is empty.
SMART_CRAWLER_CONTACT_URL=
```

  - In the `Makefile`, add `readiness` to `.PHONY` and to `check`, and add the target `readiness:` → `uv run python scripts/check_public_readiness.py`.

- [ ] **Step 6: Verify**

Run: `uv sync && git add -A && make check`
Expected:
- `uv sync` succeeds, which shows the license metadata is accepted.
- The test count is `29 passed`.
- `docs links OK` and `public-readiness OK` are printed.

If readiness flags a pre-existing file, fix that file (never weaken a pattern) and rerun.

- [ ] **Step 7: Commit**

```bash
git add LICENSE pyproject.toml uv.lock Makefile .env.example scripts/check_public_readiness.py tests/scripts/test_check_public_readiness.py
git commit -m "chore: Apache-2.0 license, public-readiness checker, contact-URL placeholder" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Docs conventions test and docs skeleton

**Files:**
- Create: `tests/docs/test_docs_conventions.py`, `docs/concepts/README.md`, `docs/concepts/glossary.md`, `docs/guides/README.md`, `docs/reference/README.md`, `docs/journal/README.md`, `docs/plans/README.md`
- Move: `git mv docs/CONCEPTS.md docs/concepts/v0-prototype-design.md`, then prepend a historical banner.

**Interfaces:**
- Produces `REQUIRED_DOCS: list[str]` in `tests/docs/test_docs_conventions.py`, holding paths relative to `docs/`. **Tasks 6–11 append their files to this list.**

- [ ] **Step 1: Write `tests/docs/test_docs_conventions.py`**

Define `DOCS = Path(__file__).resolve().parents[2] / "docs"`. `REQUIRED_DOCS` starts with these entries:
- `concepts/README.md`
- `concepts/glossary.md`
- `concepts/v0-prototype-design.md`
- `design/2026-11-30-v1-platform-design.md`
- `guides/README.md`
- `reference/README.md`
- `journal/README.md`
- `plans/README.md`

Tests:
- `test_required_docs_exist`: assert `[p for p in REQUIRED_DOCS if not (DOCS / p).is_file()] == []`.
- `test_every_doc_starts_with_h1` (parametrized over `DOCS.rglob("*.md")`): the first non-empty line starts with `"# "`.
- `test_research_notes_structure` (parametrized over `docs/research/*.md` except `README.md`): the note contains `"\n## Implications for us"` and `"\n## Sources"`, and the text after `## Sources` contains `"http"` and `"accessed 2026-"`.
- `test_adr_structure` (parametrized over `docs/decisions/[0-9][0-9][0-9][0-9]-*.md` except `0000-template.md`): headings `## Status`, `## Context`, `## Decision` and `## Consequences` all appear, in that order.
- `test_no_email_addresses_in_docs`: assert that no `docs/**/*.md` file contains an address matching `[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}`. Allowed: the RFC 2606 example domains (`example.com`, `example.org`, `example.net`) and `noreply@` addresses (the commit trailer).

- [ ] **Step 2: Run the tests to confirm the required-docs test fails**

Run: `uv run pytest tests/docs -q`
Expected: `test_required_docs_exist` FAILS and lists the missing skeleton files.

- [ ] **Step 3: Create the skeleton**

Every file starts with an H1.
- **`concepts/README.md`:** "How it works" explanations. List the planned concept docs from design §7, with this rule: *a concept doc is written in the same change as the code it explains*.
- **`guides/README.md`:** how-tos (task-oriented), starting in Phase 1.
- **`reference/README.md`:** API, CLI, config and schemas, generated where possible from Phase 1.
- **`journal/README.md`:** dated lessons-learned entries, at least one per phase, named `YYYY-MM-DD-<slug>.md`.
- **`plans/README.md`:** implementation plans per phase. Link to the Phase 0 plan.
- **`concepts/glossary.md`:** one-to-two-sentence definitions, each pointing to the design section that uses the term:
  - snapshot, document, evidence, span grounding
  - verified / fuzzy / unverified
  - capability tier (D/L/A), degradation curve, `llm_policy`
  - site recipe, wrapper induction, record segmentation, template fingerprint, drift
  - frontier, politeness, user-initiated vs autonomous request
  - robots.txt (RFC 9309), Content Signals, AI preferences (aipref)
  - SimHash, conditional GET
  - walking skeleton, ADR
- **`concepts/v0-prototype-design.md`:** add the banner `> **Historical (v0 prototype).** Describes the design preserved at tag \`v0-prototype\`. Superseded by [the v1 design](../design/2026-11-30-v1-platform-design.md); see the assessment for why.` Keep the body unchanged.

- [ ] **Step 4: Verify**

Run: `make check`
Expected: everything passes, including `tests/docs` (empty parametrizations are reported as skipped).

- [ ] **Step 5: Commit**

```bash
git add -A docs tests/docs
git commit -m "docs: add docs skeleton, glossary and conventions tests" -m "Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: v0 assessment

**Files:**
- Create: `docs/assessment/2026-11-30-v0-prototype-assessment.md`
- Modify: `docs/design/2026-11-30-v1-platform-design.md` §1 (add one line linking to the assessment), `tests/docs/test_docs_conventions.py` (`REQUIRED_DOCS` += the assessment; add `test_assessment_cites_code`, which asserts at least 15 matches of `\b\w+\.py:\d+`)

**Interfaces:**
- Consumes: `REQUIRED_DOCS` (Task 5).

- [ ] **Step 1: Add the assessment to `REQUIRED_DOCS` and add `test_assessment_cites_code`, then run `uv run pytest tests/docs -q`**
Expected: both tests FAIL.

- [ ] **Step 2: Write the assessment**

The content comes from spec §1, expanded. Sections:
1. **Method:** every module was read, the tests were run, the outputs and timestamps were inspected, and the CPython 3.12 `urllib/robotparser.py` was checked at lines 63 and 229.
2. **What v0 is:** a flow diagram of the v0 pipeline.
3. **Findings:** one subsection per finding 1–10 from spec §1. Each subsection has three parts: *Evidence* (`file:line`), *Impact*, and *What v1 does instead* (cite the design section or ADR number in plain text).
4. **Maturity scorecard:** define the 0–5 rubric (0 absent, 1 spike, 2 works on happy path, 3 tested and reliable, 4 measured and hardened, 5 production-proven).
5. **What we salvage.**
6. **Challenged assumptions:** from spec §6.
7. **Verdict.**

Refer to the README's former local link without quoting the path.

- [ ] **Step 3: Verify**

Run: `make check`
Expected: all pass.

- [ ] **Step 4: Commit**

Message: `docs: add v0 prototype assessment`, with the trailer.

---

### Task 7: Research notes, part 1 (crawling and extraction)

**Files:**
- Create in `docs/research/`:
  - `README.md`: a reading list with a status per note, the citation rules from Global Constraints, and a suggested reading order.
  - The seven notes listed in Step 2.
- Modify: `REQUIRED_DOCS` (+8).

Every note uses this template:
- `# Title`
- `> Living note · last reviewed 2026-11-30`
- `## Why this matters to us`
- `## Key ideas`, which explains the concepts for a learner
- `## Key works`: a table of work, year, contribution and how we use it
- `## Verified facts vs vendor claims` (only where applicable)
- `## Implications for us`: bullets naming the design section or ADR
- `## Open questions`
- `## Sources`

- [ ] **Step 1: Add the 8 files to `REQUIRED_DOCS`. Run `uv run pytest tests/docs -q`; expect FAIL.**

- [ ] **Step 2: Write the notes. Each must cover the works listed below** (source list: spec §4 and its Key sources).
  - **`crawler-architecture.md`:**
    - Mercator (Heydon & Najork 1999): front/back queues
    - IRLbot (Lee et al. 2008)
    - Olston & Najork, *Web Crawling* (FnTIR 2010)
    - BUbiNG (Boldi et al. 2014)
    - Heritrix / Nutch / StormCrawler
    - concepts: URL-seen and content-seen tests, DNS and robots caching, politeness vs priority
  - **`fetching-and-rendering.md`:**
    - when JavaScript matters
    - Crawlee adaptive crawler (rendering-type prediction, ~10% detection ratio)
    - Cloudflare `render:false`
    - Markdown for Agents (`Accept: text/markdown`, Feb 2026, opt-in per zone, 2 MB origin limit)
    - llms.txt
    - RFC 9110/9111 conditional requests
    - bundled Chromium vs Canary
    - resource blocking
  - **`content-extraction.md`:**
    - Boilerpipe (WSDM 2010), jusText, CETR (2010), Readability
    - trafilatura (Apache-2.0 since 1.8.0)
    - WCXB 2026: per-page-type F1; these figures were reported by a related author
    - MinerU-HTML / MainWebBench (self-reported), ReaderLM-v2, PACE 2026
  - **`classic-web-information-extraction.md`:**
    - wrapper induction: Kushmerick 1997, STALKER, RoadRunner (VLDB 2001), ExAlg (SIGMOD 2003)
    - record detection: MDR (KDD 2003), DEPTA (WWW 2005), VIPS (2003)
    - WebTables (VLDB 2008)
    - surveys: Chang et al. TKDE 2006, Ferrara et al. KBS 2014
    - example-driven libraries: Scrapely and AutoScraper (status: apparently unmaintained); `mdr` and `sde` ports
    - schema.org / JSON-LD via extruct
    - typed recognizers: dateparser, htmldate, price-parser, quantulum3, pint, phonenumbers, usaddress
    - benchmarks: SWDE (SIGIR 2011; 80 sites, 124,291 pages), PLAtE, WebSRC, LiveWeb-IE 2026, AXE 2026
    - FreeDOM (KDD 2020) as the ML contrast
  - **`deterministic-qa-and-weak-supervision.md`:** TREC QA (1999–2007), AskMSR (2002), IBM DeepQA (AI Magazine 2010), BM25 (Robertson & Zaragoza 2009), Snorkel (VLDB 2017), Evaporate (VLDB 2023).
  - **`llm-extraction-economics.md`:**
    - AutoScraper paper (8.27 s → 0.30 s/page)
    - Evaporate's code-synthesis cost reduction
    - Co-Scraper 2026
    - indirect-extraction study (arXiv 2506.21585)
    - Kadoa blog, labeled as a vendor source
    - break-even reasoning and the teaching loop (spec §5.3)
  - **`focused-and-llm-guided-crawling.md`:**
    - Chakrabarti et al. (WWW 1999)
    - Craw4LLM (2025)
    - Neural Prioritisation (ICTIR 2025)
    - LLM page classification for crawling (2025)
    - Crawl4AI adaptive crawling (v0.7.0+)
    - OwlerLite (2026)
    - Data Scout and PatchScout: only their titles were seen, so mark them `(unverified)`

- [ ] **Step 3: Verify**

Run: `make check`
Expected: all pass, with the research parametrizations no longer skipped.

- [ ] **Step 4: Commit**

Message: `docs: add research notes on crawling and extraction`, with the trailer.

---

### Task 8: Research notes, part 2 (quality, safety, standards, tools)

**Files:**
- Create in `docs/research/`, using the Task 7 template: the eight notes listed in Step 2.
- Modify: `docs/research/README.md` (add them to the reading list), `REQUIRED_DOCS` (+8).

- [ ] **Step 1: Add the 8 files to `REQUIRED_DOCS`. Run `uv run pytest tests/docs -q`; expect FAIL.**

- [ ] **Step 2: Write the notes. Each must cover the items listed below.**
  - **`document-parsing.md`:**
    - Docling (arXiv 2501.17887, MIT)
    - Marker (license thresholds), MinerU, olmOCR / olmOCR-Bench
    - Datalab's vendor-run scores: 76.0 / 72.7 / 50.3
    - READoc (2024)
    - GROBID
    - scholarly APIs: arXiv, OpenAlex, Crossref, Semantic Scholar, PubMed
    - page-level provenance
  - **`dedup-and-freshness.md`:**
    - Broder 1997 (MinHash)
    - Charikar 2002 (SimHash)
    - Manku et al. WWW 2007 (64-bit SimHash, k = 3)
    - Cho & Garcia-Molina (SIGMOD 2000; TOIT 2003)
    - ETag / Last-Modified / 304
    - sitemap `lastmod` and `changefreq`
    - OwlerLite 2026
    - Cloudflare `maxAge` and `modifiedSince`
  - **`source-credibility.md`:**
    - arXiv 2502.04426 (LLM ratings; the ~77% figure)
    - AuthorityBench (2603.25092)
    - TREC 2025 DRAGUN (2603.23125)
    - MBFC's Western-source limits; NewsGuard (commercial)
    - Wikipedia "Reliable sources/Perennial sources"
    - ClaimReview
    - FineWeb-Edu / DCLM label-then-distill
    - the reliability-weighted retrieval paper (2026, abstract only)
    - fitness for purpose
  - **`verification-and-attribution.md`:** AIS, ALCE, RARR, FActScore, SAFE, CoVe, MiniCheck (EMNLP 2024; 770M parameters, ~400× cheaper; LLM-AggreFact), and how these map to the honesty rules in spec §5.4.
  - **`agentic-browsing.md`:**
    - WebArena, Mind2Web, WebVoyager, SeeAct, BrowseComp, WebWalker
    - browser-use, Stagehand, Playwright MCP (accessibility tree)
    - why the agent is the top escalation tier
  - **`llm-agent-security.md`:**
    - Greshake et al. 2023
    - AgentDojo, WASP
    - CaMeL (arXiv 2503.18813) and the dual-LLM pattern
    - CUA defense (arXiv 2601.09923)
    - Chrome's User Alignment Critic
    - SSRF
    - v0's injection exposure
  - **`web-standards-and-etiquette.md`:**
    - RFC 9309: 4xx/5xx semantics, a parse limit of at least 500 KiB, caching
    - CPython robotparser limits (verified lines)
    - Protego: RFC 9309 matching; fetching left to the caller; ReDoS advisory
    - sitemaps, OpenSearch descriptors, llms.txt
    - IETF aipref: vocabulary draft-08 (Sept 2026); April 2026 minutes on purpose-based categories
    - Content Signals (search / ai-input / ai-train)
    - Web Bot Auth and RFC 9421
    - pay-per-crawl (HTTP 402)
    - WARC (ISO 28500), Memento (RFC 7089)
    - `isAccessibleForFree` paywall markup
    - named AI bots (training / search / user-initiated), giving the context for the RFC-only decision
  - **`tools-landscape.md`:**
    - comparison table: Crawl4AI (v0.9.x), Crawlee, Scrapy, Firecrawl (AGPL-3.0), Cloudflare Browser Run (full verified facts from spec §4), Jina Reader, browser-use, Stagehand
    - search APIs: Parallel, Exa, Tavily and Brave numbers, labeled vendor-reported; the Artificial Analysis Search Index marked `(unverified)`
    - a final table of what we use, adapt, or only benchmark

- [ ] **Step 3: Verify**

Run: `make check`
Expected: all pass.

- [ ] **Step 4: Commit**

Message: `docs: add research notes on quality, safety, standards and tools`, with the trailer.

---

### Task 9: Architecture decision records

**Files:**
- Create in `docs/decisions/`:
  - `README.md`: the ADR index table (number, title, status, link) and how to add an ADR.
  - `0000-template.md` and the fifteen ADRs listed in Step 2.
- Modify: `REQUIRED_DOCS` (+17).

- [ ] **Step 1: Add the 17 files to `REQUIRED_DOCS`. Run the docs tests; expect FAIL.**

- [ ] **Step 2: Write the ADRs.** Each decision comes from the cited spec section. Include `## Alternatives considered` wherever the spec names alternatives.
  - `0001-record-architecture-decisions.md`: MADR-style format, numbering, statuses, when an ADR is required (spec §7 rules)
  - `0002-rebuild-core-salvage-selectively.md`: spec §1 verdict and salvage list; v0 kept at tag `v0-prototype`
  - `0003-own-the-core-ports-and-adapters.md`: spec §3 foundation options; project-owner decision
  - `0004-python-asyncio-uv.md`: spec §2 constraints
  - `0005-provenance-first-data-model.md`: spec §5.4 contracts and honesty rules
  - `0006-tiered-fetching.md`:
    - tiers: httpx → bundled Chromium (Canary dropped) → agent
    - escalation on a failed sufficiency check
    - spec §5 diagram
  - `0007-llm-usage-policy.md`:
    - spec §5.3 roles; `llm_policy` modes
    - content-reading LLMs get no tools; follow parsed links only
    - provider port; Gemini first
  - `0008-crawler-etiquette.md`: spec §5.5 in full. Alternatives: purpose-aware and strict, with their coverage trade-off. Project-owner decision.
  - `0009-sqlite-first-storage.md`: SQLite (WAL) plus a blob directory behind repositories; Postgres later
  - `0010-evaluation-driven-development.md`: spec §6 harness, tiers, invariants; targets set from the baseline
  - `0011-deterministic-first-walking-skeleton.md`: spec §6 sequencing
  - `0012-capability-tiers-graceful-degradation.md`: spec §5.1 and §5.3; English-first dictionaries (project-owner decision)
  - `0013-site-recipes.md`: spec §5.2 level 3; recipe YAML specifics are left to Phase 3
  - `0014-license-and-fixture-redistribution.md`: Apache-2.0; spec §6 fixture licensing; project-owner decision
  - `0015-eval-gold-production.md`: spec §6 gold production; project-owner decision

- [ ] **Step 3: Verify**

Run: `make check`
Expected: all pass.

- [ ] **Step 4: Commit**

Message: `docs: add architecture decision records 0001-0015`, with the trailer.

---

### Task 10: Evaluation methodology, annotation guidelines, corpus spec

**Files:**
- Create: `docs/evaluation/README.md`, `methodology.md`, `annotation-guidelines.md`, `corpus.md`
- Modify: `REQUIRED_DOCS` (+4)

- [ ] **Step 1: Add the 4 files to `REQUIRED_DOCS`. Run the docs tests; expect FAIL.**

- [ ] **Step 2: Write the docs**
  - **`methodology.md`:**
    - **Tiers:** D, D+L, D+L+A, and the degradation curve.
    - **Run modes:** replay (CI, no keys) and live (periodic).
    - **Metrics per operation:**

      | Operation | Metrics |
      |---|---|
      | fetch / ingest | main-content include/exclude recall and precision; metadata accuracy |
      | extract | field precision/recall per page type |
      | research | citation precision, support rate, extractive-answer hit rate |
      | watch | change-class accuracy |
      | all | cost/page, latency, fetch-tier accuracy |

    - **Phase 1 invariants:** spec §6 table, verbatim.
    - **Reporting:** `docs/evaluation/results/YYYY-MM-DD-<experiment>.md` with config, corpus version, tier and metrics.
    - **Targets:** set by ADR after the Phase 1 baseline.
  - **`annotation-guidelines.md`:**
    - **Gold types:** main content `must_include` / `must_exclude` sentences (verbatim), metadata, schema records (each value with a verbatim quote), Q&A (answer plus supporting `{case_id, quote}`), and change pairs (`unchanged` / `minor` / `major`).
    - **Verbatim rule:** each quote is copied from the fixture's processed text, and scripts check that it exists.
    - **Review:** Claude drafts. The project owner reviews a stratified ~20% sample, chosen per page type with `random.Random(20261130)`, plus all disputed items.
    - **Statuses:** `draft`, `human-verified`, `disputed`.
    - **Arbitration rule:** when a pipeline uses a Claude model, only the `human-verified` subset decides scores.
  - **`corpus.md`:**
    - **Manifest schema:** YAML, `eval/corpus/manifest.yaml`, created in Phase 1. Fields:
      - `id`, `url`, `page_type`, `operations`, `language`
      - `license`, `redistributable`
      - `fixture` (`eval/fixtures/public/…` or `eval/fixtures/local/…`)
      - `recorded_at`, `gold` (`eval/gold/<id>.yaml`), `notes`
    - **Gold file schema:** matches the annotation guidelines.
    - **Page-type mix, 48 cases:**

      | Page type | Cases |
      |---|---|
      | news | 5 |
      | docs | 5 |
      | JS SPA | 4 |
      | listing | 5 |
      | product/entity | 4 |
      | forum | 3 |
      | Wikipedia | 4 |
      | government | 4 |
      | PDF paper | 4 |
      | long-form | 3 |
      | robots-disallowed (synthetic) | 2 |
      | challenge/bot-protected (synthetic) | 1 |
      | paywall (synthetic) | 2 |
      | non-English | 2 |

    - **Fixture licensing table:** what may be committed (spec §6), with attribution records.
    - **Re-record script contract:** Phase 1. Polite live fetch with the real User-Agent; writes `eval/fixtures/local/`.

- [ ] **Step 3: Verify**

Run: `make check`
Expected: all pass.

- [ ] **Step 4: Commit**

Message: `docs: add evaluation methodology, annotation guidelines and corpus spec`, with the trailer.

---

### Task 11: Roadmap, journal, docs index, README; final verification

**Files:**
- Move: `git mv docs/ROADMAP.md docs/roadmap.md` (a case-only rename, done via git), then rewrite the content.
- Create: `docs/journal/2026-11-30-from-prototype-to-v1-design.md`, `docs/index.md`
- Modify: `README.md` (rewrite), `REQUIRED_DOCS` (+3; final list)

- [ ] **Step 1: Run `git mv docs/ROADMAP.md docs/roadmap.md`, add the 3 files to `REQUIRED_DOCS`, run the docs tests, and expect FAIL** (journal and index are missing).

- [ ] **Step 2: Write the content**
  - **`roadmap.md`:** the spec §6 phase table plus a Status column (Phase 0: done when this task is committed; the others: planned), exit criteria verbatim, and "how the roadmap changes" (by ADR).
  - **Journal entry:** lessons from v0 and the design session:
    - "implemented" ≠ validated end-to-end
    - prompt instructions aren't mechanisms
    - LLM-per-step is an inverted cost model
    - rules become robust when managed
    - measure before setting targets
  - **`docs/index.md`:** a map of every folder, plus three reading paths:
    - *Newcomer:* README → assessment → design → glossary
    - *Engineer:* design → ADRs → concepts → roadmap
    - *Researcher:* research README → notes → evaluation
  - **`README.md` rewrite:**
    1. Name and one-line purpose.
    2. Status: v0 preserved at `v0-prototype`; v1 in development; Phase 0 complete.
    3. The five operations.
    4. Documentation links.
    5. v0 quick start: the existing `uv sync`, `.env` and run commands.
    6. Development: `make check`.
    7. Responsible crawling: honest User-Agent; `SMART_CRAWLER_CONTACT_URL` must be set before v1 live fetching.
    8. License: Apache-2.0.

- [ ] **Step 3: Final verification (spec §9)**

Run: `make check && git status --short && git log --oneline && git tag && git ls-files | grep -E '(^|/)\.env$|^data/|^\.venv/|\.db$'`
Expected:
- `make check` is all green: 16 v0 tests plus 13 script tests plus the docs tests pass, and both `docs links OK` and `public-readiness OK` are printed.
- The working tree is clean apart from this task's changes.
- Eleven commits; tag `v0-prototype`.
- The last grep prints nothing.

- [ ] **Step 4: Commit**

Message: `docs: add roadmap, journal entry, docs index; rewrite README`, with the trailer.

- [ ] **Step 5: Stop for review.** Phase 1 starts with its own `superpowers:writing-plans` pass. Nothing is pushed.
