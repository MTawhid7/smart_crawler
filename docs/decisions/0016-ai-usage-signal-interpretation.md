# 0016. Interpreting AI-usage signals

## Status

Accepted (2026-11-30). Proposed in the [Phase 1A plan](../plans/2026-11-30-phase-1a-fetch-spine.md), approved by the project owner with that plan.

## Context

[ADR 0008](0008-crawler-etiquette.md) commits Smart Crawler to honoring explicit AI-usage signals on every request, whether or not robots.txt rules apply to it. Two signal formats are in use, and neither is a standard yet ([web standards research](../research/web-standards-and-etiquette.md)):

- **Content Signals** (Cloudflare; individual Internet-Draft draft-romm-aipref-contentsignals-00). robots.txt lines such as `Content-Signal: search=yes, ai-input=no, ai-train=no`, placed inside user-agent groups. `ai-input` covers feeding content into AI models at answer time: retrieval-augmented generation, grounding.
- **IETF AI Preferences (aipref).**
  - The vocabulary (draft-ietf-aipref-vocab-08) defines the categories `train-ai`, `ai-use` (using an asset as input to a generative AI model) and `search`. A statement of preference is a Structured Fields dictionary such as `train-ai=n, ai-use=y`.
  - The attachment draft (draft-ietf-aipref-attach-05) carries the statement in a robots.txt `Content-Usage` rule, which may be scoped to a path, and in a `Content-Usage` HTTP response header.
  - Conflicting statements resolve to the most restrictive one.

The drafts leave three things for us to decide: which categories bind us, which robots.txt group's signals apply to us, and what to do with a header we only see after fetching.

## Decision

- **Categories that bind us.** Every Smart Crawler job feeds content to LLM applications. So Content Signals' `ai-input` and aipref's `ai-use` bind us. `ai-train`, `train-ai` and `search` do not: we never train models and do not build a search index for others.
- **robots.txt signals** come from the group RFC 9309 selects for our product token, or `*` when there is none. If that group carries no signal lines of a type (Content-Signal or Content-Usage), the `*` group's lines of that type apply.
- **Path scoping.** A rule's path matches the way robots.txt `Allow`/`Disallow` paths do (RFC 9309 §2.2.2, `*` and `$` included), as attach-05 §3.1 requires; the longest matching path wins. A rule without a path applies to every path. *(Amended 2026-11-30 after the Phase 1A review: first implemented as a plain prefix match, which ignored wildcard rules.)*
- **Conflicts** resolve to the most restrictive value (vocabulary §5.1). Unknown or malformed values mean "no preference stated".
- **Timing.**
  - A `no` or `n` for our categories in robots.txt **denies the request before it is made**, for user-initiated and autonomous requests alike.
  - A `Content-Usage: ai-use=n` response header can only be seen after fetching. The page's text is then **withheld**: the document has access state `ai-use-withheld` and no text. The snapshot is kept as the record of what was seen and why.

## Consequences

- The `*` fallback can withhold more than the narrowest reading of the drafts requires. We accept that: it errs toward the publisher.
- Every policy decision records the signals and where they came from, so a stricter or looser reading can be audited and changed in one place.
- Both drafts may change. This ADR is revisited when either becomes an RFC.

## Alternatives considered

- **Apply only our own group's signals.** This is the strictest reading of RFC 9309's group selection. Rejected: a site that adds a group just for us, say to set a crawl-delay, would silently lose its site-wide AI preference.
- **Ignore the `Content-Usage` header until it is standardized.** Rejected: it is an explicit statement by the publisher, and ADR 0008 honors explicit signals.

## Sources

- draft-ietf-aipref-vocab: https://datatracker.ietf.org/doc/draft-ietf-aipref-vocab/ (accessed 2026-11-30)
- draft-ietf-aipref-attach: https://datatracker.ietf.org/doc/draft-ietf-aipref-attach/ (accessed 2026-11-30)
- draft-romm-aipref-contentsignals: https://datatracker.ietf.org/doc/draft-romm-aipref-contentsignals/ (accessed 2026-11-30)
