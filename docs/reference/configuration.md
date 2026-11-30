# Configuration

Smart Crawler v1 reads its settings from environment variables. The [command line](cli.md) also loads a `.env` file from the current directory; variables already set in the environment take precedence.

## v1 keys

| Key | Required | Default | Meaning |
|---|---|---|---|
| `SMART_CRAWLER_CONTACT_URL` | for live fetching | none | The URL in the bot's user agent, `SmartCrawler/<version> (+<contact URL>)`, so site operators can see who is crawling them. Use the project's repository URL. It must start with `https://` and must not contain `@`: it is never an email address. Without it, live fetching refuses to start. |
| `SMART_CRAWLER_DATA_DIR` | no | `data/store` | Where snapshots, documents and policy decisions are stored: a SQLite database plus a directory of compressed blobs. |

## Fixed limits

These are fixed in milestone 1A. They will become configurable when a use case needs it.

| Limit | Value |
|---|---|
| page body cap (after decompression) | 10 MiB |
| content codings accepted | `gzip` or `deflate`, one per response |
| robots.txt parse cap | 500 KiB (truncated, not rejected) |
| redirects followed for pages | 10 |
| redirects followed for robots.txt | 5; more means "unavailable" |
| connect / read / total timeouts | 10 s / 30 s / 60 s |
| robots.txt cache TTL | 24 h (300 s for "unreachable") |
| minimum interval between requests to one host | 1.0 s |
| largest crawl-delay honored | 30 s; longer means autonomous requests are denied |
| loophole guard | more than 10 user-initiated requests to one host within 600 s are treated as autonomous |

The reasons for each are in [the fetch pipeline](../concepts/fetch-pipeline.md).

## v0 keys

The v0 prototype's keys (Gemini API key, model and Chrome Canary path) are documented in [`.env.example`](../../.env.example).
