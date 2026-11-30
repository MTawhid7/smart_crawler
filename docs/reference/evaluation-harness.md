# Evaluation harness

The commands that record the corpus, draft and review gold, and measure `fetch`. The code lives in `smart_crawler.evaluation`. Why the harness works the way it does is in the [methodology](../evaluation/methodology.md), [corpus](../evaluation/corpus.md) and [annotation guidelines](../evaluation/annotation-guidelines.md).

| Command | Does |
|---|---|
| `uv run python scripts/record_fixtures.py` | records fixtures from the live web |
| `uv run python scripts/gold.py …` | shows recorded pages, drafts and checks gold, draws the review sample |
| `uv run python scripts/eval_fetch.py` (or `make eval`) | replays the corpus through `fetch` and reports against gold |

## `scripts/record_fixtures.py`

```
record_fixtures.py [--only ID ...] [--max-age-days N] [--dry-run]
                   [--manifest PATH] [--root DIR] [--data-dir DIR]
```

What it records:
- By default, every non-synthetic case whose fixture is missing.
- `--max-age-days N` also re-records fixtures older than *N* days.
- `--only` records exactly the cases named.

How it fetches:
- Each case goes through the real `Acquirer`, as a user-initiated request with the bot's real identity, so `SMART_CRAWLER_CONTACT_URL` must be set ([configuration](configuration.md)).
- The policy decisions and snapshots go to `--data-dir` (default `data/eval-recording`), not to your main store.

What it writes:
- Every case gets its fixture directory, whatever the outcome. A denial or failure is printed, and the fixture keeps the robots.txt that caused it.
- Public cases also get a `LICENSE.txt` naming the license, source, attribution and retrieval date.
- The case's `recorded_at` in the manifest is updated after each case.

A fixture keeps every HTTP exchange of the fetch (robots.txt, redirect hops, the page) with bodies as the server sent them (still compressed), and only these response headers:
- `age`, `cache-control`, `cf-mitigated`;
- `content-disposition`, `content-encoding`, `content-language`, `content-length`, `content-type`, `content-usage`;
- `date`, `etag`, `expires`, `last-modified`, `link`, `location`, `refresh`, `retry-after`, `server`, `vary`, `x-robots-tag`.

Cookies, headers that echo the client's address, and tracking ids are dropped, because public fixtures are published.

## `scripts/gold.py`

| Subcommand | Does |
|---|---|
| `show ID [--grep REGEX] [--window N]` | prints the recorded page's numbered paragraphs (start, middle and end windows, or the paragraphs matching `--grep`) and the page's own metadata (title, `lang`, canonical link, dates and authors from meta tags and JSON-LD) |
| `draft ID --include REFS --exclude REFS [metadata] [expectations]` | writes `eval/gold/ID.yaml` with status `draft` |
| `check [ID ...]` | runs the verbatim checker on every gold file (or those named), skipping cases whose fixture is not on this machine; exits 1 on any problem |
| `sample` | prints the seeded review sample |
| `sheet --out PATH` | writes the review sheet for the sample |
| `review ID --status S --note TEXT [--reviewer NAME]` | records the owner's review (`human-verified`, `disputed` or back to `draft`) |

References name the page's own text, so nothing is retyped:

| Reference | Text |
|---|---|
| `p12` | paragraph 12's first sentence |
| `p12s2` | its second sentence |
| `p12*` | the whole paragraph |

`--include-text TEXT` and `--exclude-text TEXT` add a literal quote; `check` still verifies it.

`draft` also takes these options:
- Metadata: `--title`, `--published`, `--modified`, `--author` (repeatable), `--language` and `--canonical`.
- Expectations: `--outcome document|denied|failed`, `--access STATE|none`, `--deny-reason REASON`, `--forbidden TEXT` (repeatable) and `--note`.

## `scripts/eval_fetch.py`

```
eval_fetch.py [--subset public|all] [--markdown PATH] [--json PATH] [--manifest PATH]
```

How it runs:
- It first runs the verbatim checker on each case's gold. A case whose gold fails is not scored.
- It replays every case that has a `fetch` operation, a fixture on this machine and a gold file. It uses the real fetcher, decoder, policy gate and processing, with the real clock, so rate-limit waits are real (a few seconds).
- The run writes to a temporary store. The independent provenance checker and the policy auditor then read that store.

What it reports:
- It prints a one-line summary.
- `--markdown` writes the full report:
  - the configuration and the invariants;
  - aggregates for all gold and for human-verified gold only;
  - the per-case table and the skipped cases.
- `--json` writes everything, including each case's lost sentences and kept boilerplate.

It exits 1 when an invariant fails:
- a provenance problem;
- a policy violation;
- extracted paywalled text, searched in every field of the document;
- a replay miss;
- gold that fails the verbatim check.

CI runs the same replay over the committed public cases (`tests/evaluation/test_replay_public.py`). It also checks every public case's gold against its fixture, and every public fixture's headers against the allowlist (`tests/evaluation/test_committed_data.py`).
