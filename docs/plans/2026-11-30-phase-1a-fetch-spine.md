# Phase 1A (Fetch spine) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the `fetch` operation works end to end in deterministic (D) mode. Given a URL, Smart Crawler:
- decides whether it may fetch it;
- fetches it politely and safely;
- stores the raw bytes and every policy decision;
- returns a clean Markdown `Document` that traces back to that stored snapshot.

**Architecture:** new v1 packages grow inside `src/smart_crawler/`, beside the frozen v0 modules:
- `domain`: models, identifiers and URLs.
- `policy`: network guard, robots.txt, AI-usage signals and the gate.
- `fetch`: HTTP, tier 1.
- `storage`: SQLite plus content-addressed blobs.
- `process`: HTML and text into a `Document`.
- `orchestration`: the `Acquirer`.
- `interfaces`: the CLI.

Every network request goes through one `HttpFetcher`, which applies the SSRF guard and the honest user agent. Every page request also goes through one `PolicyGate`. Tests never touch the network: they use `httpx.MockTransport` and a fake DNS resolver.

**Tech Stack:**
- Python 3.12 and asyncio.
- httpx, Protego, trafilatura (XML output, rendered to Markdown by our own code), extruct (microdata and OpenGraph), lxml with cssselect, and py3langid.
- pydantic v2 and SQLite (WAL).
- pytest with pytest-asyncio; ruff and mypy (strict).

**Spec:**
- [v1 platform design](../design/2026-11-30-v1-platform-design.md): §5, §5.4 and §5.5, and the Phase 1 row of §6.
- ADRs [0005](../decisions/0005-provenance-first-data-model.md), [0006](../decisions/0006-tiered-fetching.md), [0008](../decisions/0008-crawler-etiquette.md) and [0009](../decisions/0009-sqlite-first-storage.md).
- The [Phase 1 milestone map](2026-11-30-phase-1-overview.md).

## Global Constraints

- **Python and dependencies:**
  - `requires-python = ">=3.12"`. Add dependencies with `uv add` and run everything with `uv run`.
  - Runtime dependencies added in this milestone are exactly: `httpx>=0.29`, `protego>=0.6.2` (the release that fixed its wildcard ReDoS, advisory GHSA-wjmf-p669-5m5p), `trafilatura>=2.4`, `extruct>=0.18`, `py3langid>=0.4`, `cssselect>=1.3` and `lxml>=6.1`.
  - The only dev dependency added is `types-lxml`.
  - Nothing that downloads models or calls paid APIs.
- **No shadowing of v0:** no v1 module or package may be named `agent`, `browser`, `config`, `crawler`, `discovery`, `documents`, `extractor`, `frontier`, `main` or `retry` directly under `smart_crawler/`. v0 files stay unmodified.
- **Bot identity:** the user agent is exactly `SmartCrawler/<package version> (+<contact URL>)`.
  - Building it without a contact URL raises `ConfigError`.
  - The contact URL must be `https://` and contain no `@`. It is never a personal email.
- **One way out to the network:** every HTTP request, including robots.txt, goes through `HttpFetcher`. Every page request also goes through `PolicyGate.authorize` first, and every redirect hop goes through it too.
- **Fixed numbers:**

  | Limit | Value |
  |---|---|
  | page body cap (after decompression) | 10 MiB |
  | robots.txt parse cap | 500 KiB (truncated, not rejected) |
  | redirects followed for pages | 10 |
  | redirects followed for robots.txt | 5; more means "unavailable" |
  | connect / read / total timeouts | 10 s / 30 s / 60 s |
  | robots.txt cache TTL | 24 h (300 s for "unreachable") |
  | minimum interval between requests to one host | 1.0 s |
  | largest crawl-delay honored | 30 s; longer means autonomous requests are denied |
  | loophole guard | more than 10 user-initiated requests to one host within 600 s are treated as autonomous |
- **Tests:**
  - No test touches the network or the real DNS.
  - Shared fixtures live in `tests/conftest.py`.
  - Test file basenames are unique across `tests/`.
  - Synthetic HTML fixtures live in `tests/fixtures/html/` and are written by us. They must not contain `/home/<name>` or `/Users/<name>`, because the readiness scan flags those strings.
- **Type checking:** mypy strict covers `scripts/` and every v1 module. Untyped libraries (`extruct`, `py3langid`) are imported only inside `process/` and get `ignore_missing_imports` overrides.
- **Docs in the same commit:**
  - A behavior change updates its concept or reference doc in the same commit.
  - New docs are added to `REQUIRED_DOCS` in `tests/docs/test_docs_conventions.py`.
  - New ADRs follow `docs/decisions/0000-template.md`.
- **Public repository:** no absolute home paths, personal names or emails in committed files (`make readiness`).
- **Commits:** each ends with `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. `make check` is green before every commit.

## Review Focus

1. **Mis-declared or undeclared character encodings:**
   - Expected: a windows-1252 page whose only declaration is a `<meta charset>`, and a UTF-8 page with a BOM that the header contradicts, both decode to correct text.
   - Tests: Task 10, `test_windows_1252_meta_charset` and `test_bom_wins_over_header`.
2. **Hostile response sizes and timing:**
   - Expected: a gzip bomb is stopped by the cap on decompressed bytes, and a server that drips bytes forever is stopped by the total timeout. Neither exhausts memory or hangs.
   - Tests: Task 6, `test_gzip_bomb_is_stopped` and `test_slow_body_hits_total_timeout`.
3. **Redirect chains that change what is being fetched:**
   - Expected: a redirect into a private network or to a non-HTTP scheme, a loop, or, for autonomous requests, a hop to a robots-disallowed path on another host is stopped and recorded.
   - Tests: Task 6 (private, scheme, loop), Task 8 `test_autonomous_redirect_hop_obeys_robots`, and Task 12 `test_redirect_to_private_address_is_denied_and_recorded`.
4. **Malformed robots.txt:**
   - Expected: HTML served as robots.txt, a BOM with CRLF line endings, a file over 500 KiB, or more than 5 redirects is handled per RFC 9309 without crashing.
   - Tests: Task 7.
5. **Malformed or adversarial JSON-LD:**
   - Expected: invalid JSON, `@graph` nesting, string booleans (`"False"`) and `hasPart` lists never crash processing. The paywall rule still fires whenever a page declares itself not free.
   - Tests: Tasks 9 and 10.

---

## File Structure

| Path | Responsibility | Task |
|---|---|---|
| `pyproject.toml` | dependencies, mypy scope, console scripts | 1, 12 |
| `src/smart_crawler/settings.py` | environment settings, contact URL validation, user agent | 1 |
| `src/smart_crawler/domain/{__init__,ids,models}.py` | domain models and identifiers | 2 |
| `src/smart_crawler/domain/urls.py` | URL normalization, origin, robots URL | 3 |
| `src/smart_crawler/policy/{__init__,network}.py` | SSRF guard: public-address checks, resolver | 4 |
| `src/smart_crawler/storage/{__init__,blobs,schema,store}.py` | blob store, migrations, async `Store` | 5 |
| `src/smart_crawler/fetch/{__init__,http}.py` | tier-1 HTTP fetcher | 6 |
| `tests/conftest.py` | shared fixtures: fake resolver, recording site transport, fake clock and sleep, settings | 6 |
| `src/smart_crawler/policy/{signals,robots}.py` | Content-Signal and Content-Usage parsing; robots.txt file and cache | 7 |
| `src/smart_crawler/policy/gate.py` | rate limiter, loophole guard, `PolicyGate` | 8 |
| `src/smart_crawler/process/{__init__,render,paywall}.py` | trafilatura XML → Markdown + blocks; paywall rule | 9 |
| `src/smart_crawler/process/{decode,structured,metadata,links,language,html}.py` | `process_html` and its parts | 10 |
| `src/smart_crawler/process/{challenge,document}.py` | challenge detection; `build_document` | 11 |
| `src/smart_crawler/orchestration/{__init__,acquirer}.py` | `Acquirer.fetch` | 12 |
| `src/smart_crawler/interfaces/{__init__,cli}.py` | `smart-crawler fetch` | 12 |
| `docs/reference/{configuration,cli}.md` | configuration keys; CLI reference | 1, 12 |
| `docs/concepts/{data-model-and-provenance,fetch-pipeline}.md` | concept docs | 2, 5, 8, 11, 12 |
| `docs/decisions/0016-ai-usage-signal-interpretation.md` | how unsettled AI-usage standards are applied | 7 |
| `README.md`, `docs/roadmap.md`, `docs/plans/README.md`, `docs/concepts/{README,glossary}.md`, `docs/reference/README.md` | indexes and status | 1, 2, 8, 12, 13 |

---

### Task 1: Dependencies, type-check scope, settings and bot identity

**Files:**
- Modify: `pyproject.toml`
- Create: `src/smart_crawler/settings.py`, `docs/reference/configuration.md`
- Modify: `docs/reference/README.md`, `tests/docs/test_docs_conventions.py` (`REQUIRED_DOCS`)
- Test: `tests/unit/test_settings.py`

**Interfaces:**
- Produces:
  - `BOT_TOKEN: str = "SmartCrawler"`
  - `class ConfigError(Exception)`
  - `@dataclass(frozen=True) class Settings` with fields `contact_url: str | None` and `data_dir: Path = Path("data/store")`
  - `Settings.from_env(env: Mapping[str, str]) -> Settings`, which reads `SMART_CRAWLER_CONTACT_URL` (blank means `None`) and `SMART_CRAWLER_DATA_DIR`
  - `validate_contact_url(url: str) -> str`
  - `user_agent(settings: Settings) -> str`

- [ ] **Step 1: Add the dependencies**

```bash
uv add "httpx>=0.29" "protego>=0.6.2" "trafilatura>=2.4" "extruct>=0.18" "py3langid>=0.4" "cssselect>=1.3" "lxml>=6.1"
uv add --dev types-lxml
uv run python -c "import httpx, protego, trafilatura, extruct, py3langid, cssselect, lxml; print('ok')"
```
Expected: `ok`.

- [ ] **Step 2: Widen the mypy scope to v1 code**

In `[tool.mypy]`:
- set `files = ["scripts", "src/smart_crawler"]`;
- add `exclude = ['^src/smart_crawler/(agent|browser|config|crawler|discovery|documents|extractor|frontier|main|retry)\.py$']`;
- add an override: `[[tool.mypy.overrides]]` with `module = ["extruct", "extruct.*", "py3langid", "py3langid.*"]` and `ignore_missing_imports = true`.

Run: `uv run mypy`
Expected: `Success: no issues found`.

- [ ] **Step 3: Write the failing tests** in `tests/unit/test_settings.py`

```python
CONTACT = "https://github.com/example-org/smart-crawler"

def test_user_agent_format():
    ua = user_agent(Settings(contact_url=CONTACT))
    assert ua == f"SmartCrawler/{importlib.metadata.version('smart-crawler')} (+{CONTACT})"

def test_missing_contact_url_refuses():
    with pytest.raises(ConfigError, match="SMART_CRAWLER_CONTACT_URL"):
        user_agent(Settings(contact_url=None))

def test_blank_env_value_is_missing():
    assert Settings.from_env({"SMART_CRAWLER_CONTACT_URL": "  "}).contact_url is None

@pytest.mark.parametrize("bad", ["mailto:someone@example.com", "someone@example.com",
                                 "https://user@example.com/", "http://github.com/example-org/x", "github.com/x"])
def test_rejects_unsuitable_contact_urls(bad):
    with pytest.raises(ConfigError):
        validate_contact_url(bad)

def test_from_env_validates_contact_url():
    with pytest.raises(ConfigError):
        Settings.from_env({"SMART_CRAWLER_CONTACT_URL": "someone@example.com"})

def test_data_dir_default_and_override():
    assert Settings.from_env({}).data_dir == Path("data/store")
    assert Settings.from_env({"SMART_CRAWLER_DATA_DIR": "x/y"}).data_dir == Path("x/y")
```

- [ ] **Step 4: Run it to make sure it fails**

Run: `uv run pytest tests/unit/test_settings.py -q`
Expected: FAIL with `ModuleNotFoundError: No module named 'smart_crawler.settings'`.

- [ ] **Step 5: Implement `src/smart_crawler/settings.py`**

The version comes from `importlib.metadata.version("smart-crawler")`. `validate_contact_url` requires the `https` scheme, a host, and no `@` anywhere.

- [ ] **Step 6: Run the tests to make sure they pass**

Run: `uv run pytest tests/unit/test_settings.py -q`
Expected: `10 passed`.

- [ ] **Step 7: Document the configuration**

- Create `docs/reference/configuration.md`:
  - **v1 keys:** a table of `SMART_CRAWLER_CONTACT_URL` (required for live fetching; the GitHub repository URL; `https`, never an email) and `SMART_CRAWLER_DATA_DIR` (default `data/store`).
  - **v0 keys:** a sentence pointing to [`.env.example`](../../.env.example).
- Update `docs/reference/README.md` to list it.
- Add `reference/configuration.md` to `REQUIRED_DOCS`.

- [ ] **Step 8: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add pyproject.toml uv.lock src/smart_crawler/settings.py tests/unit/test_settings.py docs/reference tests/docs/test_docs_conventions.py
git commit -m "feat: add v1 settings and bot identity"
```

---

### Task 2: Domain model and identifiers

**Files:**
- Create: `src/smart_crawler/domain/__init__.py` (re-exports), `src/smart_crawler/domain/ids.py`, `src/smart_crawler/domain/models.py`
- Create: `docs/concepts/data-model-and-provenance.md`
- Modify: `docs/concepts/README.md`, `docs/concepts/glossary.md`, `REQUIRED_DOCS`
- Test: `tests/unit/test_domain_models.py`

**Interfaces:**
- Produces in `domain/ids.py`:
  - `new_id() -> str`: 26 lowercase hex characters. The first 12 are the millisecond Unix time, so ids sort by creation time; the remaining 14 are random.
  - `document_id(snapshot_id: str, processor_version: str) -> str`: the first 32 hex characters of `sha256(f"{snapshot_id}\n{processor_version}")`.
- Produces in `domain/models.py`, as `StrEnum`s:
  - `RequestClass`: `USER_INITIATED = "user-initiated"`, `AUTONOMOUS = "autonomous"`
  - `FetchTier`: `HTTP = "http"`
  - `Access`: `OPEN = "open"`, `PAYWALL_STRIPPED = "paywall-stripped"`, `PAYWALL_WITHHELD = "paywall-withheld"`, `AI_USE_WITHHELD = "ai-use-withheld"`, `BLOCKED = "blocked"`, `HTTP_ERROR = "http-error"`, `UNSUPPORTED = "unsupported"`
  - `BlockKind`: `heading`, `paragraph`, `list`, `table`, `code`, `quote`
  - `RobotsStatus`: `parsed`, `unavailable`, `unreachable`
  - `DenyReason`: `robots-disallow`, `robots-unreachable`, `ai-signal`, `crawl-delay-too-long`, `unsafe-target`
- Produces pydantic models, all `frozen=True, extra="forbid"`:
  - `AiSignals`:
    - fields: `content_signal: dict[str, bool] = {}`, `content_usage: dict[str, bool] = {}`, `sources: list[str] = []`
    - method `denies_ai_input() -> bool`: true when `content_signal["ai-input"] is False` or `content_usage["ai-use"] is False`
  - `RobotsVerdict`: `robots_url: str`, `status: RobotsStatus`, `snapshot_id: str | None`, `applied: bool`, `allowed: bool`, `crawl_delay: float | None`
  - `PolicyDecision`: `id: str`, `decided_at: datetime`, `url: str`, `requested_class: RequestClass`, `effective_class: RequestClass`, `allowed: bool`, `reason: DenyReason | None`, `detail: str = ""`, `robots: RobotsVerdict | None`, `signals: AiSignals`
  - `Redirect`: `url: str`, `status: int`
  - `Snapshot`:
    - identity and kind: `id: str`, `kind: Literal["page", "robots"]`
    - request: `request_url: str`, `final_url: str`, `redirects: list[Redirect]`, `request_class: RequestClass`, `decision_id: str | None`
    - response: `status: int`, `headers: list[tuple[str, str]]`, `content_type: str | None`, `fetched_at: datetime`, `tier: FetchTier`
    - body: `body_sha256: str` (pattern `^[0-9a-f]{64}$`), `body_size: int`, `truncated: bool = False`
  - `Block`: `kind: BlockKind`, `start: int`, `end: int`, `level: int | None = None`
  - `Outlink`: `url: str`, `text: str`, `rel: list[str] = []`
  - `StructuredData`: `jsonld: list[dict[str, Any]] = []`, `microdata: list[dict[str, Any]] = []`, `opengraph: list[dict[str, Any]] = []`
  - `Document`:
    - provenance: `id`, `snapshot_id`, `body_sha256`, `url`, `canonical_url: str | None`, `fetched_at: datetime`, `content_type: str | None`, `processor_version: str`
    - access: `access: Access`
    - metadata: `title: str | None`, `authors: list[str]`, `published: str | None`, `modified: str | None` (both `YYYY-MM-DD`), `language: str | None`, `language_source: Literal["text", "html-lang"] | None`
    - content: `markdown: str`, `blocks: list[Block]`, `outlinks: list[Outlink]`, `structured_data: StructuredData`
    - `warnings: list[str]`
    - validator: blocks are in order, do not overlap, and satisfy `0 <= start < end <= len(markdown)`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_domain_models.py`
  - `test_new_id_is_time_ordered_hex`: two ids created 2 ms apart sort in creation order; each matches `^[0-9a-f]{26}$`.
  - `test_document_id_is_deterministic`: equal inputs give equal ids; a different `processor_version` gives a different id.
  - `test_snapshot_rejects_bad_sha`: `body_sha256="abc"` raises `ValidationError`.
  - `test_document_json_round_trip`: `Document.model_validate_json(doc.model_dump_json()) == doc`, for a document with two blocks, an outlink and JSON-LD.
  - `test_blocks_must_lie_inside_markdown`: `markdown="abc"` with `Block(kind="paragraph", start=0, end=4)` raises `ValidationError`.
  - `test_blocks_must_not_overlap`: blocks `(0, 5)` and `(3, 8)` over 10 characters raise `ValidationError`.
  - `test_models_are_frozen`: assigning `doc.title = "x"` raises `ValidationError`.
  - `test_ai_signals_denies_ai_input`:
    - `content_signal={"ai-input": False}` → `True`;
    - `content_usage={"ai-use": False}` → `True`;
    - `content_signal={"ai-train": False}` → `False`.

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_domain_models.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `domain/ids.py` and `domain/models.py`, and re-export the public names from `domain/__init__.py`.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_domain_models.py -q`
Expected: `8 passed`.

- [ ] **Step 5: Write the concept doc**

Create `docs/concepts/data-model-and-provenance.md` with these sections:
- **Snapshot:** what one fetch records, and why it is immutable.
- **Content addressing:**
  - Raw bytes are stored under their SHA-256, while each fetch record gets its own time-ordered id.
  - That way the same bytes fetched twice share one blob but stay two observations. This refines [ADR 0005](../decisions/0005-provenance-first-data-model.md)'s "sha256 id": the blob is content-addressed, the record is not.
- **PolicyDecision:** what is recorded, and why denials are recorded too.
- **Document:** Markdown plus blocks with character offsets; why blocks, not a DOM; the access states.
- **Deterministic document ids:** re-processing a snapshot with the same processor gives the same document.
- **What comes later:** Evidence and field values (1D), `capabilities_used` (1C).

Then:
- Move the doc from "Planned" to "Available now" in `docs/concepts/README.md`.
- Add glossary entries for **request class**, **policy decision**, **block** and **access state**, each linking to the new doc.
- Add the doc to `REQUIRED_DOCS`.

- [ ] **Step 6: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/domain tests/unit/test_domain_models.py docs/concepts tests/docs/test_docs_conventions.py
git commit -m "feat: add v1 domain model for snapshots, decisions and documents"
```

---

### Task 3: URL normalization

**Files:**
- Create: `src/smart_crawler/domain/urls.py`
- Test: `tests/unit/test_urls.py`

**Interfaces:**
- Produces:
  - `class InvalidUrl(ValueError)`
  - `normalize_url(url: str) -> str`
  - `origin(url: str) -> str`
  - `host_of(url: str) -> str`
  - `robots_url(url: str) -> str`
- Rules:
  - Strip surrounding whitespace.
  - Accept only `http` and `https`; require a host; reject userinfo.
  - Lowercase the scheme and host, and IDNA-encode the host.
  - Drop default ports and the fragment, and drop an empty `?`.
  - An empty path becomes `/`; resolve dot segments.
  - Decode percent-escapes of unreserved characters, uppercase the remaining escapes, and percent-encode characters that are not allowed (UTF-8).
  - Keep query parameter order. Tracking-parameter stripping is deferred to Phase 2's dedup work.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_urls.py`

```python
@pytest.mark.parametrize(("raw", "expected"), [
    ("HTTP://Example.ORG:80/a/./b/../c?x=1#frag", "http://example.org/a/c?x=1"),
    ("https://example.org", "https://example.org/"),
    ("https://example.org:8443/p", "https://example.org:8443/p"),
    ("https://example.org/%7euser/%2fx", "https://example.org/~user/%2Fx"),
    ("https://example.org/a b", "https://example.org/a%20b"),
    ("https://bücher.example/", "https://xn--bcher-kva.example/"),
    ("https://example.org/?", "https://example.org/"),
    ("https://example.org/p?b=2&a=1", "https://example.org/p?b=2&a=1"),
    ("https://[::1]:8080/", "https://[::1]:8080/"),
    ("  https://example.org/x  ", "https://example.org/x"),
])
def test_normalize_url(raw, expected):
    assert normalize_url(raw) == expected

@pytest.mark.parametrize("bad", ["ftp://example.org/", "javascript:alert(1)", "mailto:a@example.org",
                                 "https:///nohost", "https://user:pw@example.org/", ""])
def test_invalid_urls_are_rejected(bad):
    with pytest.raises(InvalidUrl):
        normalize_url(bad)

def test_origin_host_and_robots_url():
    assert origin("https://Example.org:443/a?b") == "https://example.org"
    assert origin("http://example.org:8080/x") == "http://example.org:8080"
    assert host_of("https://Example.org:8080/") == "example.org"
    assert robots_url("https://example.org/a/b?c") == "https://example.org/robots.txt"

def test_normalization_is_idempotent():
    url = "HTTPS://Example.org/a/../%7eb?q=1#x"
    assert normalize_url(normalize_url(url)) == normalize_url(url)
```

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_urls.py -q`
Expected: FAIL with `ImportError`.

- [ ] **Step 3: Implement** `domain/urls.py` with `urllib.parse`. Re-export the names from `domain/__init__.py`.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_urls.py -q`
Expected: `18 passed`.

- [ ] **Step 5: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/domain tests/unit/test_urls.py
git commit -m "feat: add URL normalization"
```

---

### Task 4: Network guard (SSRF)

**Files:**
- Create: `src/smart_crawler/policy/__init__.py`, `src/smart_crawler/policy/network.py`
- Test: `tests/unit/test_network_guard.py`

**Interfaces:**
- Produces:
  - `Resolver = Callable[[str, int], Awaitable[list[str]]]`
  - `class UnsafeTarget(Exception)`, with the reason as its message
  - `is_public_address(address: str) -> bool`:
    - uses `ipaddress` and is true only when the address `is_global` and is not multicast;
    - IPv4-mapped IPv6 is judged by its IPv4 address.
  - `async def system_resolver(host: str, port: int) -> list[str]`: `loop.getaddrinfo`, deduplicated.
  - `async def resolve_public(host: str, port: int, resolver: Resolver) -> list[str]`:
    - an IP-literal host is checked without calling the resolver;
    - if any resolved address is not public, or none resolves, it raises `UnsafeTarget`;
    - resolver `OSError`s propagate.
  - `check_peer(server_addr: tuple[Any, ...] | None) -> None`: raises `UnsafeTarget("peer address unavailable")` for `None` (fail closed), or when `server_addr[0]` is not public.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_network_guard.py`
  - `test_non_public_addresses`: parametrized over `127.0.0.1`, `10.1.2.3`, `172.16.0.1`, `192.168.1.1`, `169.254.169.254`, `100.64.0.1`, `0.0.0.0`, `::1`, `fe80::1`, `fc00::1`, `::ffff:127.0.0.1` and `224.0.0.1`. Each is not public.
  - `test_public_addresses`: parametrized over `93.184.215.14` and `2606:4700:4700::1111`. Each is public.
  - `test_mixed_resolution_is_unsafe`: a resolver returning `["93.184.215.14", "10.0.0.1"]` raises `UnsafeTarget`, with `10.0.0.1` in the message.
  - `test_ip_literal_skips_resolver`: `resolve_public("127.0.0.1", 80, resolver)` raises, where the resolver fails the test if called. `resolve_public("::1", 80, …)` behaves the same.
  - `test_empty_resolution_is_unsafe`: a resolver returning `[]` raises.
  - `test_check_peer`:
    - `check_peer(None)` raises, matching `peer address unavailable`;
    - `check_peer(("10.0.0.1", 443))` raises;
    - `check_peer(("93.184.215.14", 443))` returns `None`;
    - `check_peer(("2606:4700:4700::1111", 443, 0, 0))` returns `None`.

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_network_guard.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `policy/network.py`.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_network_guard.py -q`
Expected: `18 passed`.

- [ ] **Step 5: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/policy tests/unit/test_network_guard.py
git commit -m "feat: add network guard against requests to non-public addresses"
```

---

### Task 5: Storage: blob store, migrations and `Store`

**Files:**
- Create: `src/smart_crawler/storage/__init__.py`, `blobs.py`, `schema.py`, `store.py`
- Modify: `docs/concepts/data-model-and-provenance.md` (a "Storage" section)
- Test: `tests/unit/test_blob_store.py`, `tests/unit/test_store.py`

**Interfaces:**
- Consumes: the Task 2 models.
- Produces:
  - `BlobStore(root: Path)`:
    - `put(data: bytes) -> str` returns the SHA-256 hex. It is idempotent and atomic: a temporary file, fsync, then `os.replace`. Blobs are gzip-compressed.
    - `get(sha256: str) -> bytes` raises `KeyError` if the blob is absent, and `ValueError` if the decompressed bytes don't hash to `sha256`.
    - `path_for(sha256: str) -> Path` returns `root/<sha[0:2]>/<sha[2:4]>/<sha>.gz`.
  - `MIGRATIONS: tuple[str, ...]` in `schema.py`. Applying `MIGRATIONS[i]` sets `PRAGMA user_version = i + 1`. Migration 1 creates:
    - `policy_decisions(id TEXT PRIMARY KEY, decided_at TEXT NOT NULL, url TEXT NOT NULL, allowed INTEGER NOT NULL, reason TEXT, json TEXT NOT NULL)`
    - `snapshots(id TEXT PRIMARY KEY, kind TEXT NOT NULL, final_url TEXT NOT NULL, fetched_at TEXT NOT NULL, body_sha256 TEXT NOT NULL, decision_id TEXT REFERENCES policy_decisions(id), json TEXT NOT NULL)`
    - `documents(id TEXT PRIMARY KEY, snapshot_id TEXT NOT NULL REFERENCES snapshots(id), canonical_url TEXT, processor_version TEXT NOT NULL, json TEXT NOT NULL)`
    - the index `snapshots_by_url ON snapshots(final_url, fetched_at)`
  - `open_database(path: Path) -> sqlite3.Connection`:
    - sets `journal_mode=WAL`, `foreign_keys=ON` and `busy_timeout=5000`;
    - uses `check_same_thread=False`;
    - applies any pending migrations, each in its own transaction.
  - `Store`:
    - `Store.open(data_dir: Path) -> Store` creates `data_dir/smart_crawler.db` and `data_dir/blobs/`.
    - Async methods, each running its SQLite work through `asyncio.to_thread` behind a `threading.Lock`:
      - `save_decision(decision: PolicyDecision) -> None` and `get_decision(decision_id: str) -> PolicyDecision`
      - `save_snapshot(snapshot: Snapshot, body: bytes) -> None`:
        - writes the blob first, then the row;
        - raises `ValueError` before writing anything if `sha256(body)` doesn't match the snapshot.
      - `get_snapshot(snapshot_id: str) -> Snapshot` (`KeyError` when absent)
      - `read_body(snapshot: Snapshot) -> bytes`
      - `save_document(document: Document) -> None` (an upsert by id)
      - `get_document(document_id: str) -> Document` (`KeyError` when absent)
      - `close() -> None`

- [ ] **Step 1: Write the failing tests**

`tests/unit/test_blob_store.py`:
- `test_put_returns_sha256_and_round_trips`
- `test_put_is_idempotent`: the same data twice gives one file and the same hash.
- `test_blob_is_gzip_on_disk`: `gzip.decompress(path_for(h).read_bytes()) == data`.
- `test_get_missing_raises_key_error`
- `test_corrupted_blob_raises_value_error`: overwrite the file with the gzip of other bytes.

`tests/unit/test_store.py`:
- `test_open_sets_wal_and_migrates`: `PRAGMA journal_mode` is `wal`, and `user_version == len(MIGRATIONS)`.
- `test_open_twice_is_idempotent`
- `test_decision_snapshot_document_round_trip`: each `get_*` returns a model equal to the one saved.
- `test_snapshot_with_wrong_hash_is_rejected`: `ValueError`, and `get_snapshot` then raises `KeyError`.
- `test_snapshot_requires_known_decision`: a `decision_id` that wasn't saved raises `sqlite3.IntegrityError`.
- `test_saved_data_is_visible_to_a_second_store`: after `save_snapshot` returns, a second `Store.open` on the same directory, opened without closing the first, reads it.
- `test_save_document_twice_keeps_one_row`

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_blob_store.py tests/unit/test_store.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `storage/blobs.py`, `storage/schema.py` and `storage/store.py`.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_blob_store.py tests/unit/test_store.py -q`
Expected: `12 passed`.

- [ ] **Step 5: Document the storage**

Add a "Storage" section to `docs/concepts/data-model-and-provenance.md` covering:
- the directory layout;
- why the blob is written before its row, so a crash leaves at worst an unreferenced blob and never a row without bytes;
- migrations via `user_version`;
- the [ADR 0009](../decisions/0009-sqlite-first-storage.md) link.

- [ ] **Step 6: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/storage tests/unit/test_blob_store.py tests/unit/test_store.py docs/concepts
git commit -m "feat: add SQLite store with content-addressed blobs"
```

---

### Task 6: HTTP fetcher (tier 1)

**Files:**
- Create: `src/smart_crawler/fetch/__init__.py`, `src/smart_crawler/fetch/http.py`, `tests/conftest.py`
- Test: `tests/unit/test_http_fetcher.py`

**Interfaces:**
- Consumes:
  - `normalize_url` and `InvalidUrl` (Task 3)
  - `Resolver`, `resolve_public`, `check_peer` and `UnsafeTarget` (Task 4)
  - `Redirect` (Task 2)
- Produces:
  - `@dataclass(frozen=True) class Limits` with `max_body_bytes: int = 10 * 2**20`, `connect_timeout: float = 10.0`, `read_timeout: float = 30.0`, `total_timeout: float = 60.0` and `max_redirects: int = 10`.
  - `@dataclass(frozen=True) class RawResponse`:
    - `request_url: str`, `final_url: str`, `status: int`, `headers: list[tuple[str, str]]` (names lowercased)
    - `content_type: str | None`, `body: bytes` (decompressed), `redirects: list[Redirect]`, `fetched_at: datetime` (UTC), `truncated: bool`
  - `class FetchError(Exception)` with attributes `reason: Literal["network", "timeout", "too_large", "too_many_redirects", "bad_redirect"]` and `detail: str`.
  - `RedirectHook = Callable[[str], Awaitable[None]]`
  - `class HttpFetcher`:
    - `__init__(self, user_agent: str, *, limits: Limits = Limits(), transport: httpx.AsyncBaseTransport | None = None, resolver: Resolver = system_resolver, verify_peer: bool = True)`
    - `verify_peer: bool`, a read-only property
    - `async def get(self, url: str, *, max_bytes: int | None = None, overflow: Literal["error", "truncate"] = "error", max_redirects: int | None = None, on_redirect: RedirectHook | None = None) -> RawResponse`
    - `async def aclose(self) -> None`
- Behavior of `get`:
  - Redirects are followed manually.
  - Every hop is resolved against the current URL, normalized, restricted to `http` and `https` (else `bad_redirect`), checked with `resolve_public`, and passed to `on_redirect` before it is requested.
  - With `verify_peer`, `check_peer(response.extensions["network_stream"].get_extra_info("server_addr"))` runs before the body is read.
  - The body is streamed. When it passes `max_bytes`, the fetcher raises `too_large` or truncates, depending on `overflow`.
  - The whole call runs under `asyncio.timeout(total_timeout)`.
  - The request headers are `User-Agent` and `Accept: text/html,application/xhtml+xml;q=0.9,text/plain;q=0.8,*/*;q=0.5`.
- `tests/conftest.py` fixtures:
  - `public_resolver`, which resolves every name to `["93.184.215.14"]`.
  - `site`, a factory taking `routes: Mapping[str, httpx.Response | Callable[[httpx.Request], httpx.Response | Awaitable[httpx.Response]]]`. It returns a `RecordingTransport` (an `httpx.MockTransport` subclass with `requests: list[httpx.Request]`) that answers unknown URLs with 404.
  - `clock`, a `FakeClock` starting at `1000.0` with `__call__()` and `advance(seconds)`.
  - `fake_sleep`, which records each duration and advances `clock`.
  - `test_settings(tmp_path)`, which returns `Settings(contact_url="https://github.com/example-org/smart-crawler", data_dir=tmp_path / "store")`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_http_fetcher.py`

All tests use `verify_peer=False` with the `site` transport and `public_resolver`, except `test_verify_peer_fails_closed_without_peer_info`.
- `test_sends_bot_user_agent`: the recorded request's `User-Agent` equals the configured UA.
- `test_follows_redirects_and_records_chain`:
  - setup: `https://site.test/a` →301→ `/b` →302→ `/c` →200;
  - `final_url == "https://site.test/c"`;
  - `redirects == [Redirect(url="https://site.test/a", status=301), Redirect(url="https://site.test/b", status=302)]`.
- `test_relative_location_is_resolved`: `https://site.test/x/y` → `Location: ../z` ends at `https://site.test/z`.
- `test_redirect_loop_fails`: `/a` → `/a` raises `FetchError` with reason `too_many_redirects`.
- `test_redirect_to_non_http_scheme_fails`: `Location: file:///etc/passwd` raises `bad_redirect`.
- `test_redirect_to_private_address_is_unsafe`: `Location: http://127.0.0.1/admin` raises `UnsafeTarget`, and no request to `127.0.0.1` was recorded.
- `test_on_redirect_hook_sees_each_hop_and_can_abort`: the hook records `["https://site.test/b", "https://site.test/c"]`. A hook that raises `RuntimeError("stop")` stops the fetch with that error.
- `test_body_over_limit_fails`: `max_bytes=1000` with a 5000-byte body raises `too_large`.
- `test_truncate_mode_returns_prefix`: `max_bytes=100, overflow="truncate"` returns `len(body) == 100` and `truncated is True`.
- `test_gzip_bomb_is_stopped`: the gzip of 5 MiB of zeros with `Content-Encoding: gzip` and `max_bytes=10_000` raises `too_large`.
- `test_slow_body_hits_total_timeout`: an `httpx.AsyncByteStream` yielding a chunk every 0.2 s, with `Limits(total_timeout=0.05)`, raises `timeout`.
- `test_network_error_is_wrapped`: a transport raising `httpx.ConnectError` raises reason `network`.
- `test_headers_and_content_type_recorded`: a response header `Content-Type: text/html; charset=utf-8` gives `content_type == "text/html; charset=utf-8"` and `("content-type", "text/html; charset=utf-8") in headers`.
- `test_verify_peer_fails_closed_without_peer_info`: `verify_peer=True` with the mock transport, which has no network stream, raises `UnsafeTarget` matching `peer address unavailable`.

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_http_fetcher.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `fetch/http.py`. Use one `httpx.AsyncClient(transport=…, follow_redirects=False, timeout=httpx.Timeout(…))`.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_http_fetcher.py -q`
Expected: `14 passed`.

- [ ] **Step 5: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/fetch tests/conftest.py tests/unit/test_http_fetcher.py
git commit -m "feat: add tier-1 HTTP fetcher with redirect, size and time limits"
```

---

### Task 7: robots.txt and AI-usage signals

**Files:**
- Create: `src/smart_crawler/policy/signals.py`, `src/smart_crawler/policy/robots.py`
- Create: `docs/decisions/0016-ai-usage-signal-interpretation.md`
- Modify: `docs/decisions/README.md` (index), `REQUIRED_DOCS`
- Test: `tests/unit/test_signals.py`, `tests/unit/test_robots.py`

**Interfaces:**
- Consumes:
  - `HttpFetcher`, `FetchError` and `UnsafeTarget` (Tasks 4 and 6)
  - `Store` (Task 5)
  - `robots_url` and `origin` (Task 3)
  - `AiSignals`, `RobotsStatus`, `Snapshot` and `new_id` (Task 2)
- Produces in `policy/signals.py`:
  - `parse_content_signal(value: str) -> dict[str, bool]`:
    - Cloudflare Content Signals syntax: comma-separated `key=yes|no`;
    - keys and values are case-insensitive;
    - other values are ignored.
  - `parse_content_usage(value: str) -> dict[str, bool]`:
    - the aipref vocabulary (draft-ietf-aipref-vocab-08 §6.5) over a Structured Fields dictionary;
    - members are separated by commas outside quoted strings, and each member is `key[=value][;params]`;
    - a key that doesn't match `^[a-z*][a-z0-9_.*-]*$` fails the whole parse, giving `{}`;
    - the last duplicate key wins;
    - only the tokens `y` and `n` set a preference.
  - `combine(*signals: AiSignals) -> AiSignals`: for each key, `False` wins over `True`; sources are concatenated.
- Produces in `policy/robots.py`:
  - `ROBOTS_MAX_BYTES = 500 * 1024`
  - `class RobotsFile`, built by `RobotsFile.parse(text: str)`:
    - `can_fetch(url: str) -> bool` and `crawl_delay() -> float | None`, both via Protego with `BOT_TOKEN`.
    - `signals_for(url: str) -> AiSignals`, from our own group scan:
      - Use our product-token group if one exists, else `*`.
      - For each of `Content-Signal` and `Content-Usage`: if the chosen group has no lines of that type, use the `*` group's lines.
      - A rule may start with a `/path`. The rules with the longest prefix matching the URL path apply; a rule without a path matches every path with length 0.
      - Combine the matching rules most-restrictively.
      - Record sources as `"robots:Content-Signal"` and `"robots:Content-Usage"`.
  - `@dataclass(frozen=True) class RobotsResult`: `robots_url: str`, `status: RobotsStatus`, `file: RobotsFile | None`, `snapshot_id: str | None`.
  - `RobotsCache`:
    - `__init__(self, fetcher: HttpFetcher, store: Store, *, clock: Callable[[], float], ttl_s: float = 86400.0, unreachable_ttl_s: float = 300.0)`
    - `async def get(self, url: str) -> RobotsResult`, which:
      - fetches `robots_url(url)` with `max_bytes=ROBOTS_MAX_BYTES, overflow="truncate", max_redirects=5`;
      - stores every received response as a `Snapshot(kind="robots", request_class=AUTONOMOUS, decision_id=None)`;
      - maps 2xx → `parsed`, 4xx → `unavailable`, and 5xx, `FetchError` (`network` or `timeout`) or `UnsafeTarget` → `unreachable`;
      - treats `too_many_redirects` as `unavailable` (RFC 9309 §2.3.1.2);
      - caches per origin, using `unreachable_ttl_s` for unreachable results.

- [ ] **Step 1: Write the failing tests**

`tests/unit/test_signals.py`:
- `test_parse_content_signal`:
  - `"search=yes, ai-input=no, ai-train=no"` → `{"search": True, "ai-input": False, "ai-train": False}`;
  - `"AI-Input=No"` → `{"ai-input": False}`;
  - `"ai-input=maybe"` → `{}`.
- `test_parse_content_usage`, parametrized:
  - `"train-ai=n"` → `{"train-ai": False}`
  - `"train-ai=y, search=n"` → `{"train-ai": True, "search": False}`
  - `'train-ai=y, train-ai, search=n, search="n"'` → `{}`
  - `"train-ai;allow=n, train-ai=y"` → `{"train-ai": True}`
  - `"Train-AI=n"` → `{}`
  - `'ai-use=n;note="a, b", search=y'` → `{"ai-use": False, "search": True}`
  - `""` → `{}`
- `test_combine_is_most_restrictive`: `{"ai-use": True}` combined with `{"ai-use": False}` gives `False`.

`tests/unit/test_robots.py`, parsing:
- `test_our_group_takes_precedence_over_star`:
  - setup: `*` has `Disallow: /private/`; `SmartCrawler` has `Disallow: /nobots/`;
  - `/private/x` is allowed and `/nobots/a` is not.
- `test_groups_for_other_bots_are_not_applied`: a file with only `User-agent: GPTBot` / `Disallow: /` allows everything.
- `test_crawl_delay_from_star_group`: `*` with `Crawl-delay: 2` gives `2.0`.
- `test_signals_fall_back_to_star_group`:
  - setup: `*` has `Content-Signal: ai-input=no`; our group exists with only `Disallow: /x`;
  - `signals_for(...).denies_ai_input()` is `True`.
- `test_content_usage_is_path_scoped`:
  - setup: `*` has `Content-Usage: ai-use=n` and `Content-Usage: /ai-ok/ ai-use=y`;
  - `/ai-ok/p` gives `content_usage == {"ai-use": True}`; `/other` gives `{"ai-use": False}`.
- `test_bom_and_crlf`: `"﻿User-agent: *\r\nDisallow: /x\r\n"` disallows `/x/y`.
- `test_html_served_as_robots_allows_all`: `"<html><body>Not found</body></html>"` allows everything and gives empty signals.

`tests/unit/test_robots.py`, the cache, using the `site` transport, `public_resolver`, `clock` and a `Store` in `tmp_path`:
- `test_parsed_robots_is_stored_as_snapshot`: 200 → `parsed`, and `(await store.get_snapshot(result.snapshot_id)).kind == "robots"`.
- `test_404_is_unavailable`: 404 → `unavailable`, `file is None`.
- `test_503_and_network_error_are_unreachable`
- `test_more_than_five_redirects_is_unavailable`
- `test_only_first_500_kib_is_parsed`:
  - setup: `"User-agent: *\n"`, then comment padding past 500 KiB, then `"Disallow: /late/"`;
  - `/late/x` is allowed, and the stored snapshot has `truncated is True`.
- `test_results_are_cached_per_origin`: two `get` calls make 1 robots request; after `clock.advance(86401)`, 2.
- `test_unreachable_is_cached_briefly`: after `clock.advance(301)`, robots.txt is requested again.

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_signals.py tests/unit/test_robots.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `policy/signals.py` and `policy/robots.py`.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_signals.py tests/unit/test_robots.py -q`
Expected: `23 passed`.

- [ ] **Step 5: Write ADR 0016, "Interpreting AI-usage signals"**

Status: `Accepted (2026-11-30)`, proposed in the Phase 1A plan, approved by the project owner with the plan.

**Context:**
- [ADR 0008](../decisions/0008-crawler-etiquette.md) commits to honoring explicit AI-usage signals, but neither standard is settled.
- Content Signals is an individual draft, draft-romm-aipref-contentsignals-00, with the labels `search`, `ai-input` and `ai-train`.
- The IETF aipref vocabulary (draft-08) defines `train-ai`, `ai-use` and `search`. Its attachment (draft-ietf-aipref-attach-05) defines a `Content-Usage` robots.txt rule with an optional path, and an HTTP response header.

**Decision:**
- **Categories that bind us:** our use is `ai-input` (Content Signals) and `ai-use` (aipref). `ai-train`, `train-ai` and `search` don't constrain us, because we never train and build no search index for others.
- **robots.txt:** signals come from the group RFC 9309 selects for us. If that group carries no signals of a type, the `*` group's apply.
- **Conflicts:** they resolve to the most restrictive value (vocab §5.1).
- **Timing:** a `no`/`n` from robots.txt denies the request before it is made, for both request classes. A `Content-Usage: ai-use=n` response header withholds the text after the fetch. The snapshot is kept as the audit record.

**Consequences:**
- The `*` fallback can withhold more than a strict reading requires.
- Re-evaluate when either draft becomes an RFC.

**Alternatives considered:**
- *Our group only:* a site that adds a group just for us would silently lose its site-wide AI preference.
- *Ignore headers until an RFC:* an explicit signal would be ignored.

Then:
- Add the ADR to the `docs/decisions/README.md` index and to `REQUIRED_DOCS`.
- Cite the drafts by URL with `(accessed 2026-11-30)`:
  - https://datatracker.ietf.org/doc/draft-ietf-aipref-vocab/
  - https://datatracker.ietf.org/doc/draft-ietf-aipref-attach/
  - https://datatracker.ietf.org/doc/draft-romm-aipref-contentsignals/

- [ ] **Step 6: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/policy tests/unit/test_signals.py tests/unit/test_robots.py docs/decisions tests/docs/test_docs_conventions.py
git commit -m "feat: add robots.txt handling and AI-usage signal parsing (ADR 0016)"
```

---

### Task 8: Policy gate

**Files:**
- Create: `src/smart_crawler/policy/gate.py`
- Create: `docs/concepts/fetch-pipeline.md`
- Modify: `docs/concepts/README.md`, `docs/concepts/glossary.md`, `REQUIRED_DOCS`
- Test: `tests/unit/test_policy_gate.py`

**Interfaces:**
- Consumes:
  - `RobotsCache` and `RobotsResult` (Task 7)
  - `Store` (Task 5)
  - `host_of` (Task 3)
  - `PolicyDecision`, `RobotsVerdict`, `DenyReason`, `RequestClass` and `new_id` (Task 2)
- Produces:
  - `Clock = Callable[[], float]` and `Sleep = Callable[[float], Awaitable[None]]`
  - `RateLimiter(*, clock: Clock, sleep: Sleep, min_interval_s: float = 1.0)`, with `async def wait(self, host: str, delay_s: float = 0.0) -> None`:
    - request starts to one host are spaced by at least `max(min_interval_s, delay_s)`;
    - the first request to a host never waits;
    - hosts are independent.
  - `BurstGuard(*, clock: Clock, threshold: int = 10, window_s: float = 600.0)`, with `def classify(self, host: str, requested: RequestClass) -> RequestClass`:
    - counts the user-initiated requests to the host within the window, including this one;
    - beyond `threshold`, returns `AUTONOMOUS`.
  - `class PolicyDenied(Exception)`, with the attribute `decision: PolicyDecision`.
  - `PolicyGate(robots: RobotsCache, store: Store, *, clock: Clock, limiter: RateLimiter, burst: BurstGuard, max_crawl_delay_s: float = 30.0)`:
    - `async def authorize(self, url: str, requested: RequestClass, *, hop: bool = False) -> PolicyDecision`:
      1. **Classify:** `effective = requested if hop else burst.classify(host, requested)`.
      2. **Robots and signals:** get the robots result; signals come from `file.signals_for(url)` when it was parsed.
      3. **Deny for AI signals** with `AI_SIGNAL` when `signals.denies_ai_input()`.
      4. **Autonomous only:**
         - deny `ROBOTS_UNREACHABLE` when robots.txt is unreachable;
         - deny `ROBOTS_DISALLOW` when it doesn't permit the URL;
         - deny `CRAWL_DELAY_TOO_LONG` when the crawl-delay is above `max_crawl_delay_s`.
      5. **Persist the decision**, allowed or not. If it was denied, raise `PolicyDenied`.
      6. **Wait:** otherwise `await limiter.wait(host, crawl_delay if effective is AUTONOMOUS else 0.0)` and return the decision.

      `RobotsVerdict.applied` is true exactly when the effective class is autonomous.
    - `async def record_unsafe(self, url: str, requested: RequestClass, detail: str) -> PolicyDecision` persists and returns a denied decision with `UNSAFE_TARGET` and `detail`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_policy_gate.py`

The gate is built from a `RobotsCache` over the `site` transport, with `clock`, `fake_sleep` and a `Store` in `tmp_path`.
- `test_autonomous_request_obeys_robots`: with `Disallow: /private/`, `authorize(".../private/x", AUTONOMOUS)` raises `PolicyDenied`; its `decision.reason == ROBOTS_DISALLOW`, and `(await store.get_decision(d.id)).allowed is False`.
- `test_user_initiated_request_skips_robots_rules`: the same URL as `USER_INITIATED` is allowed, `decision.robots.applied is False`, and robots.txt was requested once.
- `test_ai_input_signal_denies_every_class`: `Content-Signal: ai-input=no` denies both classes with `AI_SIGNAL`.
- `test_content_usage_ai_use_n_denies`: `Content-Usage: ai-use=n` gives `AI_SIGNAL`.
- `test_unreachable_robots_denies_autonomous_only`: robots.txt answering 503 gives `ROBOTS_UNREACHABLE` for autonomous requests and allows user-initiated ones.
- `test_burst_of_user_requests_becomes_autonomous`:
  - setup: `Disallow: /p`;
  - user-initiated requests 1–10 to `/p` are allowed;
  - the 11th has `effective_class == AUTONOMOUS` and is denied `ROBOTS_DISALLOW`;
  - after `clock.advance(601)`, the next one is allowed.
- `test_redirect_hops_do_not_count_toward_burst`: 20 calls with `hop=True` never escalate.
- `test_autonomous_redirect_hop_obeys_robots`: `authorize(".../private/x", AUTONOMOUS, hop=True)` is denied.
- `test_rate_limit_spaces_requests_per_host`: two authorizations to `site.test` give `fake_sleep.durations == [1.0]`; a third to `other.test` adds nothing.
- `test_crawl_delay_applies_to_autonomous_only`:
  - setup: `Crawl-delay: 5`;
  - two autonomous requests wait `5.0`;
  - on a fresh gate, two user-initiated requests wait `1.0`.
- `test_excessive_crawl_delay_denies_autonomous`: `Crawl-delay: 120` gives `CRAWL_DELAY_TOO_LONG` for autonomous requests and allows user-initiated ones.
- `test_record_unsafe_persists_denial`: the stored decision has `reason == UNSAFE_TARGET` and the given detail.

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_policy_gate.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `policy/gate.py`. Each host gets its own `asyncio.Lock`, held only while the limiter computes and sleeps.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_policy_gate.py -q`
Expected: `12 passed`.

- [ ] **Step 5: Write the fetch-pipeline concept doc**

Create `docs/concepts/fetch-pipeline.md` with these sections:
- **Identity:** the user agent and the contact URL.
- **Network guard:** checks before connecting and after connecting; why the check fails closed.
- **HTTP fetching:** manual redirects, and caps on decompressed bytes.
- **robots.txt:** RFC 9309 status rules, the 500 KiB cap, caching.
- **AI-usage signals:** a summary that links ADR 0016 (`../decisions/0016-ai-usage-signal-interpretation.md`).
- **Request classes:**
  - The system decides the class.
  - The loophole guard, with its numbers.
  - Redirect hops.
- **Rate limits and crawl-delay.**
- **Every decision is recorded:** link [ADR 0008](../decisions/0008-crawler-etiquette.md).

Then:
- Move the doc to "Available now" in the concepts README.
- Add glossary entries for **loophole guard** and **AI-usage signal**.
- Add the doc to `REQUIRED_DOCS`.

- [ ] **Step 6: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/policy tests/unit/test_policy_gate.py docs/concepts tests/docs/test_docs_conventions.py
git commit -m "feat: add policy gate with request classes, rate limits and loophole guard"
```

---

### Task 9: Main-content rendering and the paywall rule

**Files:**
- Create: `src/smart_crawler/process/__init__.py`, `src/smart_crawler/process/render.py`, `src/smart_crawler/process/paywall.py`
- Create: `tests/fixtures/html/article.html`, a synthetic news article whose markup is listed in Step 1
- Test: `tests/unit/test_render.py`, `tests/unit/test_paywall.py`

**Interfaces:**
- Consumes: `Block` and `BlockKind` (Task 2).
- Produces in `render.py`:
  - `extract_main_xml(html: str, url: str) -> str | None`: `trafilatura.extract(..., output_format="xml", include_tables=True, include_links=False, include_comments=False, include_formatting=True, url=url)`.
  - `render_main_content(xml: str) -> tuple[str, list[Block]]`:
    - renders trafilatura's XML into our Markdown and records each block's span;
    - `hi` is rendered as plain text, so the Markdown carries no emphasis markers and quotes match the text;
    - whitespace is collapsed except inside `code`, and `lb` becomes a newline;
    - blocks are separated by a blank line;
    - list items render as `- ` (`ul`) or `1. ` (`ol`), with nested lists indented by 2 spaces;
    - a table's first row becomes the header row, and `|` inside a cell is escaped as `\|`;
    - `code` becomes a fenced block with its whitespace kept; `quote` lines are prefixed with `> `;
    - `graphic` is skipped;
    - each `Block` spans exactly its rendered text, and headings carry `level` taken from `rend="hN"`.
- Produces in `paywall.py`:
  - `@dataclass(frozen=True) class PaywallInfo`: `paywalled: bool`, `selectors: tuple[str, ...]`
  - `find_paywall(jsonld: Sequence[Mapping[str, Any]]) -> PaywallInfo`:
    - searches recursively, including `@graph` and lists;
    - `isAccessibleForFree` set to `false` or to the string `"False"`/`"false"` marks the page as paywalled;
    - collects the `cssSelector` of each `hasPart` (an object or a list) whose own `isAccessibleForFree` is false.
  - `strip_paywalled(tree: lxml.html.HtmlElement, selectors: Sequence[str]) -> int` removes every matching element and returns the count. An invalid selector is skipped.
- Note: trafilatura cleans the tree it is given in place, so `extract_main_xml` takes the HTML string. Other consumers parse their own tree.

- [ ] **Step 1: Write the failing tests**

`tests/fixtures/html/article.html` has:
- `<html lang="en">` and the title `Jupiter facts | Space Site`;
- `<link rel="canonical" href="https://site.test/jupiter">`, `og:title` and `og:type=article`, and `meta name=author` set to `Ada Writer`;
- JSON-LD `NewsArticle`:
  - `headline: Jupiter facts`, `datePublished: 2024-03-01`, `dateModified: 2024-05-02`;
  - `isAccessibleForFree: false`;
  - `hasPart`: one non-free `WebPageElement` with `cssSelector: .paywalled`.
- Navigation links to `Home` and `About us`.
- An `<article>` containing, in order:
  - an `h1`, then the paragraph `Jupiter is the fifth planet from the Sun and the largest in the Solar System.`;
  - an `h2` `Moons`, then a paragraph with a link `/galilean` (`Galilean moons`);
  - a 4-item `ul` (Io, Europa, Ganymede, Callisto);
  - a 2-column table with a header row;
  - a `<pre><code>` block whose body contains a blank line;
  - `<div class="paywalled"><p>Subscriber-only analysis: the Great Red Spot is shrinking.</p></div>`;
  - a microdata `Product` with name `Telescope X` and price `199.99`.
- A footer `Copyright 2024 Space Site. All rights reserved.`

`tests/unit/test_render.py`:
- `test_render_golden`: hand-written trafilatura-style XML renders exactly as follows.

  Input XML:
  ~~~xml
  <doc><main>
  <head rend="h1">Jupiter facts</head>
  <p>Jupiter is the <hi rend="#b">fifth</hi> planet.</p>
  <list rend="ul"><item>Io</item><item>Europa<list rend="ul"><item>Ice</item></list></item></list>
  <list rend="ol"><item>First</item><item>Second</item></list>
  <table><row><cell role="head">Moon</cell><cell role="head">Diameter</cell></row><row><cell>Io</cell><cell>3,643 | km</cell></row></table>
  <code>def mass():
      return 1

  print(mass())</code>
  <quote>Eppur si muove.</quote>
  <p>Line one<lb/>line two</p>
  </main></doc>
  ~~~

  Expected Markdown:
  ~~~markdown
  # Jupiter facts

  Jupiter is the fifth planet.

  - Io
  - Europa
    - Ice

  1. First
  2. Second

  | Moon | Diameter |
  | --- | --- |
  | Io | 3,643 \| km |

  ```
  def mass():
      return 1

  print(mass())
  ```

  > Eppur si muove.

  Line one
  line two
  ~~~

  The block kinds are `[heading, paragraph, list, list, table, code, quote, paragraph]`, and the heading has `level == 1`.
- `test_block_spans_cover_rendered_text`:
  - for the golden case, `markdown[b.start:b.end]` equals the piece between the blank-line separators;
  - the first block's text is `# Jupiter facts`;
  - the spans don't overlap.
- `test_table_without_head_row_uses_first_row`
- `test_extract_main_xml_on_article_fixture`: the XML contains `Jupiter is the fifth planet`, and the rendered code block keeps its internal blank line.

`tests/unit/test_paywall.py`:
- `test_finds_non_free_part_selector`: the fixture's JSON-LD gives `PaywallInfo(True, (".paywalled",))`.
- `test_string_false_counts_as_not_free`: `"isAccessibleForFree": "False"` gives paywalled. `"True"` and `true` don't.
- `test_has_part_list_keeps_only_non_free_selectors`: of two parts, only the one marked not free contributes its selector.
- `test_graph_nesting_is_searched`: `[{"@graph": [article]}]` is found.
- `test_paywall_without_selectors`: `PaywallInfo(True, ())`.
- `test_no_paywall`: `[]` and `[{"@type": "WebPage"}]` both give `PaywallInfo(False, ())`.
- `test_strip_removes_elements`: stripping the fixture returns `1`, and `Subscriber-only` is gone from the serialized HTML. An invalid selector `"[["` returns `0` without raising.

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_render.py tests/unit/test_paywall.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `process/render.py` and `process/paywall.py`.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_render.py tests/unit/test_paywall.py -q`
Expected: `11 passed`.

- [ ] **Step 5: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/process tests/fixtures/html/article.html tests/unit/test_render.py tests/unit/test_paywall.py
git commit -m "feat: render main content to Markdown blocks and apply the paywall rule"
```

---

### Task 10: HTML processing pipeline

**Files:**
- Create: `src/smart_crawler/process/{decode,structured,metadata,links,language,html}.py`
- Create: `tests/fixtures/html/links.html`
- Test: `tests/unit/test_process_html.py`

**Interfaces:**
- Consumes:
  - `render.py` and `paywall.py` (Task 9)
  - `normalize_url` and `InvalidUrl` (Task 3)
  - `Access`, `Block`, `Outlink` and `StructuredData` (Task 2)
- Produces:
  - `decode_html(body: bytes, content_type: str | None) -> tuple[str, str]` returns `(text, encoding)`. The encoding is chosen in this order: a BOM, then the header charset, then a `<meta charset>` or `http-equiv` charset in the first 4 KiB, then `charset_normalizer`, then UTF-8 with replacement characters.
  - `extract_structured(tree: lxml.html.HtmlElement, html: str, url: str) -> tuple[StructuredData, list[str]]` returns the data plus warnings:
    - JSON-LD is parsed by our code, one `<script type="application/ld+json">` at a time; top-level lists are flattened, and invalid JSON adds the warning `jsonld-parse-error`.
    - Microdata and OpenGraph come from `extruct.extract(html, base_url=url, syntaxes=["microdata", "opengraph"], uniform=True)`; any exception adds `structured-data-error`.
  - `@dataclass(frozen=True) class PageMetadata`: `title`, `authors: tuple[str, ...]`, `published`, `modified`, `canonical_url`, `site_name`.
  - `extract_metadata(html: str, url: str, structured: StructuredData) -> PageMetadata`:
    - `title`, `authors` (split on `"; "`), `site_name` and `canonical_url` come from `trafilatura.extract_metadata`. The canonical URL is normalized, or `None` if invalid.
    - `published` and `modified` come from the first JSON-LD item with `datePublished`/`dateModified`, cut to `YYYY-MM-DD`. Otherwise `published` falls back to trafilatura's date and `modified` stays `None`.
  - `extract_outlinks(tree: lxml.html.HtmlElement, base_url: str) -> list[Outlink]`:
    - resolves links against `<base href>` if present, normalizes them, and keeps only `http(s)`;
    - drops pure same-page fragments;
    - deduplicates by URL, keeping the first;
    - collapses anchor text whitespace and splits `rel` into tokens.
  - `detect_language(markdown: str, html_lang: str | None) -> tuple[str | None, Literal["text", "html-lang"] | None]`:
    - text of at least 200 characters uses the `py3langid` code with source `text`;
    - otherwise the primary subtag of `html_lang`, lowercased, with source `html-lang`;
    - otherwise `(None, None)`.
  - `@dataclass(frozen=True) class ProcessedHtml`: `markdown`, `blocks`, `access: Access`, `metadata`, `structured`, `outlinks`, `language`, `language_source`, `warnings: tuple[str, ...]`.
  - `process_html(body: bytes, *, url: str, content_type: str | None) -> ProcessedHtml`:
    1. Decode.
    2. Parse a tree for structured data, outlinks and the paywall.
    3. Apply the paywall rule:
       - with selectors: strip them, serialize the stripped tree, extract and render it, and set access `PAYWALL_STRIPPED`;
       - without selectors: set `markdown=""`, `blocks=[]` and `PAYWALL_WITHHELD`;
       - otherwise: `OPEN`.
    4. Empty main content adds the warning `no-main-content`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_process_html.py`
  - `test_article_fixture_end_to_end`: for `process_html(article.html, url="https://site.test/jupiter", content_type="text/html; charset=utf-8")`:
    - **text:** the Markdown starts with `# Jupiter facts` and contains `Jupiter is the fifth planet from the Sun`. It doesn't contain `All rights reserved`, `About us` or `Subscriber-only`.
    - **access:** `PAYWALL_STRIPPED`.
    - **metadata:**
      - `title == "Jupiter facts"`, `authors == ("Ada Writer",)`
      - `published == "2024-03-01"`, `modified == "2024-05-02"`
      - `canonical_url == "https://site.test/jupiter"`
    - **structured data:** `structured.jsonld[0]["@type"] == "NewsArticle"` and `structured.microdata[0]["name"] == "Telescope X"`.
    - **language:** `language == "en"`.
    - **links:** `Outlink(url="https://site.test/galilean", text="Galilean moons", rel=[])` is among the outlinks.
  - `test_windows_1252_meta_charset`: bytes `<html><head><meta charset="windows-1252"><title>Caf\xe9 news</title></head><body><article><p>` plus about 300 characters of English ending in `caf\xe9.</p></article></body></html>`, with `content_type="text/html"`:
    - `metadata.title == "Café news"`;
    - `"café." in markdown`.
  - `test_bom_wins_over_header`: UTF-8 bytes with a BOM and the header `text/html; charset=iso-8859-1` decode `naïve` correctly.
  - `test_malformed_jsonld_is_ignored`: one script with `{"@type": "Article",, }` plus one valid script. There is no exception, `len(structured.jsonld) == 1`, and the warnings include `jsonld-parse-error`.
  - `test_outlinks_resolved_normalized_and_filtered`, on `links.html` (`<base href="https://site.test/docs/">`), giving exactly these URLs in order:
    - `guide.html` → `https://site.test/docs/guide.html`;
    - `/a#frag` → `https://site.test/a`;
    - `HTTPS://Other.test/X` → `https://other.test/X`;
    - `javascript:void(0)`, `mailto:x@example.org`, `#top` and a repeated `guide.html` are dropped;
    - `rel="nofollow sponsored"` gives `rel == ["nofollow", "sponsored"]`.
  - `test_language_prefers_text_over_html_lang`:
    - `lang="de"` with 300+ characters of English gives `("en", "text")`;
    - short text with `lang="fr-CA"` gives `("fr", "html-lang")`;
    - short text without `lang` gives `(None, None)`.
  - `test_page_without_main_content`: `<html><body></body></html>` gives `markdown == ""`, `blocks == []`, and `no-main-content` in the warnings.
  - `test_paywall_without_selectors_withholds_text`: access is `PAYWALL_WITHHELD`, the Markdown is empty, and `metadata.title` is still set.

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_process_html.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** the six modules. `process_html` is the only public entry point that later tasks use.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_process_html.py -q`
Expected: `8 passed`.

- [ ] **Step 5: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/process tests/fixtures/html/links.html tests/unit/test_process_html.py
git commit -m "feat: process HTML into Markdown, metadata, structured data and outlinks"
```

---

### Task 11: Blocked pages, response signals and document assembly

**Files:**
- Create: `src/smart_crawler/process/challenge.py`, `src/smart_crawler/process/document.py`
- Create: `tests/fixtures/html/challenge.html`, a synthetic challenge interstitial with the title `Just a moment...` and no article text
- Modify: `docs/concepts/fetch-pipeline.md` (a "Processing" section), `docs/concepts/data-model-and-provenance.md` (what each access state means)
- Test: `tests/unit/test_challenge.py`, `tests/unit/test_build_document.py`

**Interfaces:**
- Consumes:
  - `process_html` (Task 10)
  - `parse_content_usage` (Task 7)
  - `Snapshot`, `Document`, `Access` and `document_id` (Task 2)
- Produces:
  - `detect_challenge(status: int, headers: Sequence[tuple[str, str]], body_head: str) -> str | None` returns a vendor label or `None`. The rules, in order:
    1. the header `cf-mitigated: challenge` → `cloudflare`;
    2. a `<title>` of `Just a moment...` or `Attention Required! | Cloudflare` → `cloudflare`;
    3. a body containing `captcha-delivery.com` → `datadome`;
    4. a body containing `px-captcha` → `perimeterx`;
    5. only when the status is 401, 403, 429 or 503: a body containing (case-insensitively) `verify you are a human`, `are you a robot` or `enable javascript and cookies to continue` → `generic`.

    `body_head` is the first 64 KiB, decoded.
  - `PROCESSOR_VERSION = "html-v1"`
  - `build_document(snapshot: Snapshot, body: bytes) -> Document` checks, in this order:
    1. **Status 402:** `BLOCKED`, with the warning `blocked: payment required (pay-per-crawl); not bypassed`.
    2. **A challenge:** `BLOCKED`, with the warning `blocked: <vendor> challenge (not bypassed)`.
    3. **Status ≥ 400:** `HTTP_ERROR`.
    4. **A `Content-Usage` header with `ai-use=n`:** `AI_USE_WITHHELD`, with the warning `withheld: Content-Usage ai-use=n`.
    5. **HTML:** an HTML or XHTML content type, or no content type with a body that starts, after whitespace, with `<` → `process_html`.
    6. **Plain text:** `text/plain` → the decoded text, with paragraph blocks split on blank lines, as `OPEN`.
    7. **Anything else:** `UNSUPPORTED`, with the warning `unsupported content type: <type>`.

    In addition:
    - `snapshot.truncated` adds the warning `truncated`.
    - Every non-text outcome has `markdown == ""` and `blocks == []`.
    - `id = document_id(snapshot.id, PROCESSOR_VERSION)`.
    - `url`, `fetched_at`, `body_sha256` and `content_type` come from the snapshot, never from page content.

- [ ] **Step 1: Write the failing tests**

`tests/unit/test_challenge.py`:
- `test_cloudflare_header`: 403 with `cf-mitigated: challenge` → `"cloudflare"`.
- `test_cloudflare_title`: the `challenge.html` fixture at 503 → `"cloudflare"`.
- `test_datadome_marker`: 403 with `captcha-delivery.com` in the body → `"datadome"`.
- `test_article_mentioning_captcha_is_not_blocked`: status 200, with an article about CAPTCHAs that says `verify you are a human` → `None`.

`tests/unit/test_build_document.py`, with snapshots built by a local helper `make_snapshot(status, headers, body, content_type)`:
- `test_html_article_document`:
  - `access == PAYWALL_STRIPPED` for `article.html`;
  - `doc.id == document_id(snap.id, "html-v1")`;
  - `doc.body_sha256 == snap.body_sha256` and `doc.url == snap.final_url`.
- `test_challenge_is_blocked_without_text`: `access == BLOCKED`, `markdown == ""`, and `"blocked: cloudflare challenge (not bypassed)" in warnings`.
- `test_payment_required_is_blocked`: 402 gives `BLOCKED`, with a warning containing `payment required`.
- `test_http_error_has_no_text`: 404 HTML gives `HTTP_ERROR` and empty Markdown.
- `test_content_usage_header_withholds_text`: 200 with `content-usage: ai-use=n` gives `AI_USE_WITHHELD` and empty Markdown.
- `test_plain_text_document`: `text/plain` with `"Para one.\n\nPara two."` gives `OPEN` and 2 paragraph blocks.
- `test_unsupported_type`: `application/octet-stream` gives `UNSUPPORTED`.
- `test_missing_content_type_sniffs_html`: `None` with a body of `"  <!doctype html>…"` is processed as HTML.
- `test_processing_is_deterministic`: building twice from the same snapshot gives equal documents.
- `test_truncated_snapshot_is_flagged`: `"truncated" in warnings`.

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/unit/test_challenge.py tests/unit/test_build_document.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `process/challenge.py` and `process/document.py`.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/unit/test_challenge.py tests/unit/test_build_document.py -q`
Expected: `14 passed`.

- [ ] **Step 5: Document the processing**

- In `fetch-pipeline.md`, add a "Processing" section covering:
  - the order of the checks;
  - why challenges are detected and not solved;
  - the paywall rule;
  - why trafilatura's XML output is rendered by our own code: no emphasis markers, kept whitespace in code, exact block spans.
- In `data-model-and-provenance.md`, explain each access state.

- [ ] **Step 6: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/process tests/fixtures/html/challenge.html tests/unit/test_challenge.py tests/unit/test_build_document.py docs/concepts
git commit -m "feat: assemble documents with blocked, withheld and unsupported states"
```

---

### Task 12: `Acquirer.fetch` and the `smart-crawler fetch` command

**Files:**
- Create: `src/smart_crawler/orchestration/__init__.py`, `src/smart_crawler/orchestration/acquirer.py`
- Create: `src/smart_crawler/interfaces/__init__.py`, `src/smart_crawler/interfaces/cli.py`
- Modify: `pyproject.toml` (`[project.scripts]`)
- Create: `docs/reference/cli.md`
- Modify: `docs/reference/configuration.md` (the fixed limits table), `docs/reference/README.md`, `docs/concepts/fetch-pipeline.md` ("End to end"), `README.md`, `REQUIRED_DOCS`
- Test: `tests/integration/test_acquirer_fetch.py`, `tests/unit/test_cli.py`

**Interfaces:**
- Consumes: everything above.
- Produces in `orchestration/acquirer.py`, re-exported from `orchestration/__init__.py` together with `PolicyDenied`, `ConfigError` and `InvalidUrl`:
  - `class FetchFailed(Exception)`, with attributes `reason: str` and `url: str`.
  - `class Acquirer`:
    - `@classmethod async def open(cls, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None, resolver: Resolver | None = None, verify_peer: bool = True, clock: Clock = time.monotonic, sleep: Sleep = asyncio.sleep) -> Acquirer`.
      - It calls `user_agent(settings)` first, so a missing contact URL raises `ConfigError` before anything is opened.
      - The keyword parameters are test seams. Production code passes only `settings`.
    - `store: Store` and `fetcher: HttpFetcher`, read-only properties.
    - `async def fetch(self, url: str) -> Document`:
      1. Normalize the URL.
      2. `decision = await gate.authorize(url, USER_INITIATED)`.
      3. `raw = await fetcher.get(url, on_redirect=hop)`, where `hop` calls `gate.authorize(next_url, decision.effective_class, hop=True)`.
      4. On `UnsafeTarget`: `gate.record_unsafe`, then raise `PolicyDenied`. On `FetchError`: raise `FetchFailed(reason, url)`.
      5. Save a `Snapshot(kind="page", tier=HTTP, request_class=decision.effective_class, decision_id=decision.id, …)` with the body.
      6. `build_document`, then `save_document`, then return the document.
    - `async def aclose(self) -> None`, plus `__aenter__`/`__aexit__`.
- Produces in `interfaces/cli.py`:
  - `main(argv: Sequence[str] | None = None, *, env: Mapping[str, str] | None = None, open_acquirer: Callable[[Settings], Awaitable[Acquirer]] | None = None) -> int`.
  - When `env` is `None`, it calls `dotenv.load_dotenv()` and uses `os.environ`.
  - Subcommand `fetch URL [--json] [--data-dir DIR]`:
    - The default output is YAML front matter (`url`, `canonical_url`, `title`, `fetched_at`, `access`, `language`, `snapshot_id`, `document_id`), then the Markdown.
    - `--json` prints `Document.model_dump_json(indent=2)`.
    - Warnings go to stderr.
  - Exit codes:

    | Code | Meaning |
    |---|---|
    | 0 | a document was returned, whatever its access state |
    | 2 | configuration or usage error |
    | 3 | policy denied (the reason goes to stderr) |
    | 4 | the fetch failed |
- `pyproject.toml`:
  - `smart-crawler = "smart_crawler.interfaces.cli:main"`
  - `smart-crawler-v0 = "smart_crawler.main:main"`

- [ ] **Step 1: Write the failing tests**

`tests/integration/test_acquirer_fetch.py`:
- Setup:
  - the `site` transport serves `https://site.test/robots.txt` and the fixture pages;
  - the fixtures `public_resolver`, `clock`, `fake_sleep` and `test_settings` are used;
  - the acquirer is opened with `verify_peer=False`.
- `test_fetch_returns_document_with_full_provenance`:
  - the Markdown contains `Jupiter is the fifth planet`;
  - the stored snapshot's body hashes to `doc.body_sha256`;
  - the decision behind `snapshot.decision_id` is allowed, with `effective_class == USER_INITIATED`;
  - `snapshot.final_url == doc.url`.
- `test_documents_survive_reopen`: after `aclose()`, `Store.open(data_dir).get_document(doc.id) == doc`.
- `test_user_fetch_of_robots_disallowed_page_is_allowed`
- `test_ai_input_signal_denies_without_requesting_page`: raises `PolicyDenied`, and the recorded request paths are exactly `["/robots.txt"]`.
- `test_challenge_page_is_recorded_blocked`: `access == BLOCKED`, and the snapshot is stored.
- `test_redirect_to_private_address_is_denied_and_recorded`:
  - setup: the page answers 302 → `http://10.0.0.5/`;
  - raises `PolicyDenied` with `reason == UNSAFE_TARGET`, and that decision is in the store.
- `test_missing_contact_url_refuses_to_open`: `Settings(contact_url=None, data_dir=…)` raises `ConfigError`, and no database file is created.
- `test_production_wiring_verifies_peer`: `Acquirer.open(test_settings)` with no seams has `acq.fetcher.verify_peer is True`.

`tests/unit/test_cli.py`, using an `open_acquirer` factory over the `site` transport:
- `test_fetch_prints_front_matter_and_markdown`: `main(["fetch", "https://site.test/jupiter"], env={...contact...}, open_acquirer=…) == 0`; stdout starts with `---\nurl: https://site.test/jupiter\n` and contains `snapshot_id:` and `# Jupiter facts`.
- `test_fetch_json_output_is_a_document`: `Document.model_validate_json(stdout)` succeeds.
- `test_missing_contact_url_exits_2`: `main(["fetch", url], env={}) == 2`, with `SMART_CRAWLER_CONTACT_URL` on stderr.
- `test_policy_denied_exits_3`: stderr contains `ai-signal`.
- `test_fetch_failure_exits_4`

- [ ] **Step 2: Run them to make sure they fail**

Run: `uv run pytest tests/integration/test_acquirer_fetch.py tests/unit/test_cli.py -q`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement** `orchestration/acquirer.py` and `interfaces/cli.py`, then update `[project.scripts]` and run `uv sync`.

- [ ] **Step 4: Run them to make sure they pass**

Run: `uv run pytest tests/integration/test_acquirer_fetch.py tests/unit/test_cli.py -q`
Expected: `13 passed`.

Run: `uv run smart-crawler-v0 --help`
Expected: the v0 usage text.

- [ ] **Step 5: Write the reference docs and the README**

- `docs/reference/cli.md`: the `fetch` command, its flags, output formats and exit codes.
- `docs/reference/configuration.md`: add the fixed limits table from the Global Constraints.
- `fetch-pipeline.md`: an "End to end" walkthrough of one `fetch`.
- `README.md`:
  - a "Using v1 (in development)" section with `uv run smart-crawler fetch <url>` and the contact-URL requirement;
  - the v0 instructions now use `smart-crawler-v0`.
- `REQUIRED_DOCS` and the reference README updated.

- [ ] **Step 6: Verify and commit**

Run: `make check`
Expected: every step passes.

```bash
git add src/smart_crawler/orchestration src/smart_crawler/interfaces pyproject.toml uv.lock tests/integration tests/unit/test_cli.py docs README.md tests/docs/test_docs_conventions.py
git commit -m "feat: add Acquirer.fetch and the smart-crawler fetch command"
```

---

### Task 13: Milestone close

**Files:**
- Modify: `docs/roadmap.md` (Phase 1 status `in progress (1A done)`), `docs/plans/README.md`

- [ ] **Step 1: Update the status**

Set the roadmap's Phase 1 status to `in progress (1A done)`. Make sure `docs/plans/README.md` lists the overview and this plan.

- [ ] **Step 2: Run the full verification**

Run: `make check`
Expected: every step passes, including the 16 v0 tests.

Run: `SMART_CRAWLER_CONTACT_URL= uv run smart-crawler fetch https://site.test/; echo "exit $?"`. The empty variable keeps `.env` from supplying a value, because `load_dotenv` never overrides a variable that is already set.
Expected: `exit 2`, with the contact-URL message on stderr.

- [ ] **Step 3: Live smoke test (only if the project owner has set `SMART_CRAWLER_CONTACT_URL`)**

Run: `uv run smart-crawler fetch https://en.wikipedia.org/wiki/Jupiter`
Expected: exit code 0, front matter with `access: open` and `language: en`, and Markdown that starts with the article title.

If the contact URL is not set, skip this step and record that in the ledger.

- [ ] **Step 4: Commit**

```bash
git add docs/roadmap.md docs/plans/README.md
git commit -m "docs: mark Phase 1A done"
```
