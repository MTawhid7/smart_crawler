# Command line

The v1 command is `smart-crawler`. (The v0 prototype is still available as `smart-crawler-v0` until milestone 1E removes it.) Run it with `uv run smart-crawler …` from the repository, or as `.venv/bin/smart-crawler` after `uv sync`.

Live fetching needs `SMART_CRAWLER_CONTACT_URL`; see [configuration](configuration.md).

## `smart-crawler fetch`

```
smart-crawler fetch URL [--json] [--data-dir DIR]
```

Fetches one URL as a **user-initiated** request (see [the fetch pipeline](../concepts/fetch-pipeline.md#request-classes-and-the-loophole-guard)), stores the snapshot, the policy decision and the document, and prints the document.

| Option | Meaning |
|---|---|
| `URL` | an `http` or `https` URL |
| `--json` | print the full `Document` as JSON instead of Markdown |
| `--data-dir DIR` | store data in `DIR` instead of `SMART_CRAWLER_DATA_DIR` |

### Output

By default, YAML front matter with the document's provenance, followed by its Markdown:

```
---
url: https://en.wikipedia.org/wiki/Jupiter
canonical_url: https://en.wikipedia.org/wiki/Jupiter
title: Jupiter
fetched_at: 2026-11-30T12:00:00.123456+00:00
access: open
language: en
snapshot_id: 019acd7a1b2c3d4e5f60718293
document_id: 5c8e0b6a7d2f41e39a0c6b1d2e3f4a5b
---
# Jupiter
…
```

`access` says what the text reflects (`open`, `paywall-stripped`, `blocked`, …); see [access states](../concepts/data-model-and-provenance.md#access-states). Warnings, such as `truncated` or `blocked: cloudflare challenge (not bypassed)`, go to standard error.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | a document was returned, whatever its access state |
| 1 | an unexpected internal error (a bug); a one-line message goes to standard error |
| 2 | usage or configuration error (for example, no contact URL, or an invalid URL) |
| 3 | denied by policy; the reason (`ai-signal`, `unsafe-target`, …) is printed to standard error |
| 4 | the fetch failed (`network`, `timeout`, `too_large`, `too_many_redirects`, `bad_redirect`, `unsupported_encoding`) |
