# The fetch pipeline

How Smart Crawler gets a page: who it says it is, what it refuses to contact, which rules it obeys, and what it records. The decisions behind it are [ADR 0006](../decisions/0006-tiered-fetching.md) (tiered fetching), [ADR 0008](../decisions/0008-crawler-etiquette.md) (etiquette) and [ADR 0016](../decisions/0016-ai-usage-signal-interpretation.md) (AI-usage signals). The code is in `src/smart_crawler/policy/` and `src/smart_crawler/fetch/`.

```
URL ─► normalize ─► policy gate ─────────────────────► HTTP fetcher ─► snapshot
                    │ request class (loophole guard)    │ network guard (DNS, then peer)
                    │ robots.txt (autonomous only)      │ redirects: each hop back through
                    │ AI-usage signals (always)         │   the network guard and the gate
                    │ decision recorded                 │ size and time limits
                    │ rate limit / crawl-delay wait
```

## Identity

Every request, robots.txt included, carries the user agent `SmartCrawler/<version> (+<contact URL>)`. The contact URL is the project's repository, so a site operator who sees the bot in their logs can find out what it is and how to reach its maintainers. Without a configured contact URL, live fetching refuses to start ([configuration](../reference/configuration.md)). It is never a personal email address.

## The network guard

A crawler that fetches URLs it was given, or found in pages, can be tricked into requesting internal addresses: `http://169.254.169.254/` (cloud metadata), `http://localhost:8080/admin`, a private network. This is server-side request forgery (SSRF). The guard allows only globally routable unicast addresses, and checks at three points:

1. **Before connecting:** every address the host name resolves to must be public. One private address in the answer is enough to refuse.
2. **The moment the connection opens**, before TLS and before a single byte of the request is sent: the address actually connected to must be public. DNS can answer differently the second time it is asked (DNS rebinding), so the first check alone is not enough. Checking only after the response arrives would be too late: the request, with its path and query, would already have been delivered to the internal address.
3. **After the response headers arrive**, as a backstop. If the connected address cannot be determined, the request **fails closed**.

Every redirect hop goes through both checks again, so a public page cannot redirect the crawler into a private network. The HTTP client also ignores proxy settings from the environment, since through a proxy the "connected address" would be the proxy's.

## HTTP fetching (tier 1)

The fetcher follows redirects itself, at most 10, instead of letting the HTTP library do it. Each hop is resolved against the current URL, normalized, restricted to `http`/`https`, checked by the network guard, and offered to the policy gate before it is requested. The body is read as a stream and stopped at a size cap, measured **after decompression**. Smart Crawler decompresses the body itself, at most 64 KiB per step, checking the cap after every step. HTTP libraries typically inflate a whole network chunk at once, and stack one decoder per listed coding. That would let a "gzip bomb", a small compressed response that expands to gigabytes, exhaust memory before any check runs: a few hundred bytes of `Content-Encoding: gzip, gzip` can inflate to hundreds of megabytes. Requests ask for `gzip, deflate` only, and a response with any other coding, or with more than one, is refused (`unsupported_encoding`). A total time limit stops a server that sends one byte every few seconds forever.

The browser tier (Playwright) arrives in milestone 1C, and the interactive agent tier in Phase 5.

## robots.txt

robots.txt is handled as RFC 9309 specifies:

| robots.txt response | Meaning | Autonomous requests |
|---|---|---|
| 2xx | parsed (at most the first 500 KiB) | follow its rules |
| 4xx (except 429), or more than 5 redirects | unavailable | no restrictions |
| 5xx, 429, network error, timeout | unreachable | denied, retried after 5 minutes |

A 429 ("too many requests") on robots.txt is read as unreachable, not as "no robots.txt": the site is asking us to slow down, and an unrestricted crawl would do the opposite.

Rules are matched for our product token, `SmartCrawler`, or for `*` when no group names us. Groups addressed to other bots (`GPTBot`, `ClaudeBot`, …) do not apply to us; that is the "RFC-only" choice of ADR 0008. Parsed files are cached per origin for 24 hours. Every robots.txt response is stored as a snapshot, so each robots decision can be traced to the exact file that produced it.

## AI-usage signals

Publishers can state how their content may be used by AI systems: Cloudflare's Content Signals (`Content-Signal: ai-input=no`) and the IETF aipref vocabulary (`Content-Usage: ai-use=n`). Everything Smart Crawler fetches is fed to LLM applications, so a "no" for `ai-input` or `ai-use` **denies the request for every request class**, including one-off user requests that skip robots.txt rules. For that reason robots.txt is fetched for every origin, even when its rules will not be applied. Signals the site addresses to everyone (`*`) apply to us unless our own group states its own. A signal rule scoped to a path matches the way `Allow`/`Disallow` rules do, `*` and `$` wildcards included. [ADR 0016](../decisions/0016-ai-usage-signal-interpretation.md) explains this reading of two standards that are still drafts.

## Request classes and the loophole guard

| Class | What it is | robots.txt rules |
|---|---|---|
| **user-initiated** | a one-off fetch of a URL the caller supplied (`fetch`) | not applied, as for a person's browser |
| **autonomous** | anything the system discovered or scheduled | applied |

The class is decided by the operation, never by a caller flag. But a caller could still turn one-off fetches into a crawl by calling `fetch()` in a loop. The **loophole guard** prevents this: after **10 user-initiated requests to one host within 10 minutes**, further requests to that host are treated as autonomous, so robots.txt applies to them. Redirect hops continue the request they belong to: they keep its class and do not count toward the limit. The count comes from the stored policy decisions, not from memory, so it holds across processes: running `smart-crawler fetch` in a shell loop is counted exactly like calling `fetch()` in a loop.

## Rate limits and crawl-delay

Requests to the same host start at least **1 second** apart, across processes too: an allowed decision is stored with the time its request started, and every process reads the latest one before starting another request to that host. For autonomous requests, a robots.txt `Crawl-delay` lengthens that interval. A site that asks for more than **30 seconds** between requests is not crawled autonomously at all, rather than slowed to a crawl. Its wish is respected, not partly ignored.

## Processing

A stored snapshot becomes a [document](data-model-and-provenance.md#document) in `src/smart_crawler/process/`. The checks run in a fixed order, and the first that applies decides the outcome:

| Check | Outcome |
|---|---|
| status 402 (pay-per-crawl) | `blocked`: never paid around |
| a bot-protection challenge page | `blocked`: never solved |
| any other HTTP error | `http-error`: no text |
| a `Content-Usage: ai-use=n` response header | `ai-use-withheld`: no text ([ADR 0016](../decisions/0016-ai-usage-signal-interpretation.md)) |
| HTML (declared, or sniffed when the type is missing) | processed, possibly `paywall-stripped` or `paywall-withheld` |
| plain text | paragraphs |
| anything else | `unsupported` (PDFs arrive in milestone 1C) |

**Challenges are detected, not solved.** A challenge interstitial ("Just a moment...") is not content: storing it as the page would be wrong, and getting past it would be circumventing bot protection. Detection is deliberately narrow, using a vendor's header, a vendor's interstitial title, or a vendor's script domain; generic phrases count only on an error status. An article about CAPTCHAs is not a challenge.

**The paywall rule.** Publishers mark paywalled content with schema.org `isAccessibleForFree: false`, and the paywalled sections with `hasPart` + `cssSelector`. That text is often in the HTML, hidden by JavaScript. Extracting it would circumvent the paywall, so the rule fails closed:
- The declaration is read from JSON-LD and from microdata, and `false` may be written as a boolean, a string or a schema.org URL.
- If every declared section can be located exactly, those sections are removed before extraction (`paywall-stripped`).
- If a page is marked not free without naming its sections, or names them with a selector that cannot be applied to static HTML (invalid, or a user-action pseudo-class such as `:hover`), no text is extracted (`paywall-withheld`); metadata is kept.
- On any paywalled page, the JSON-LD scripts are removed before extraction, because extractors fall back to their `articleBody` field. The full-text fields (`articleBody`, `reviewBody`, `text`) are also removed from the structured data the document carries.

**HTML.**
- **Encoding.** The text is decoded in the order browsers use: byte-order mark, then the `Content-Type` charset, then a `<meta>` charset. Labels are read as the WHATWG Encoding Standard defines them, as browsers do. `iso-8859-1` and `us-ascii` mean windows-1252, `shift_jis` means cp932, a `<meta>` claiming UTF-16 means UTF-8, and a label that is not a text encoding (`base64`, `rot13`, …) is ignored. Without a usable declaration, UTF-8 if the bytes are valid UTF-8, else windows-1252.
- **Main content.** trafilatura finds it and returns it as XML. Smart Crawler renders that XML to Markdown itself, for three reasons: every block's character span is known exactly; there are no emphasis markers (`**`) to break verbatim quote matching; and whitespace inside code blocks is kept.
- **Structured data.** JSON-LD is parsed one script at a time, so one broken script does not hide the others. Microdata and OpenGraph come from extruct. Items nested more than 64 levels deep are dropped with the warning `jsonld-too-deep`: no real page needs that depth, and it would exhaust recursion downstream. Unpaired surrogate escapes are replaced, so every document can be stored.
- **Metadata.** Only what the page states is recorded. A page without a canonical link has no canonical URL, rather than its fetched URL presented as one.
- **Language.** Detected from the text when there are at least 200 characters of it; otherwise taken from `<html lang>`, and the document records which.

## End to end

What `Acquirer.fetch(url)` (and `smart-crawler fetch URL`) does, in order:

1. **Normalize** the URL; refuse anything that is not `http`/`https`, or carries credentials.
2. **Authorize** it as a user-initiated request. The gate fetches robots.txt for the origin if not cached (and stores it as a snapshot), checks AI-usage signals, applies the loophole guard, records the decision, and waits for the host's rate limit. A denial raises `PolicyDenied`; nothing else happens.
3. **Fetch** it. The network guard checks the target before and after connecting. Each redirect hop is checked again and authorized by the gate as part of the same request.
4. **Store the snapshot**: the body as a blob, then the record, which points to the decision that allowed the final URL.
5. **Build the document** from the stored snapshot (processing, above) and store it.
6. **Return the document.** Its id is derived from the snapshot, so it can always be traced back.

A request stopped by the network guard is recorded as a denied decision (`unsafe-target`) and raised as `PolicyDenied`. A network failure or timeout raises `FetchFailed`; nothing is stored, because nothing was received.

## Every decision is recorded

Before any page request, the gate stores a [policy decision](data-model-and-provenance.md#policydecision): allowed or denied, the reason, the robots verdict and the signals seen. Requests stopped by the network guard are recorded as denials (`unsafe-target`). Together with the snapshots, these records make the invariant "0 policy violations" something an auditor can check, not something we merely claim.
