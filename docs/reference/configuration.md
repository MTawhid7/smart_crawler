# Configuration

Smart Crawler v1 reads its settings from environment variables.

## v1 keys

| Key | Required | Default | Meaning |
|---|---|---|---|
| `SMART_CRAWLER_CONTACT_URL` | for live fetching | none | The URL in the bot's user agent, `SmartCrawler/<version> (+<contact URL>)`, so site operators can see who is crawling them. Use the project's repository URL. It must start with `https://` and must not contain `@`: it is never an email address. Without it, live fetching refuses to start. |
| `SMART_CRAWLER_DATA_DIR` | no | `data/store` | Where snapshots, documents and policy decisions are stored: a SQLite database plus a directory of compressed blobs. |

## v0 keys

The v0 prototype's keys (Gemini API key, model and Chrome Canary path) are documented in [`.env.example`](../../.env.example).
