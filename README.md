# Smart Crawler — Intelligent Browser-Driven Web Crawler

A generic, beginner-friendly web crawler powered by **Google Chrome Canary (Playwright)** and **Gemini 4 Hydrogen (`gemini-4-hydrogen`)**.

Instead of writing fragile site-specific HTML parsers, you give the crawler a **starting URL** and a **plain-English prompt**. It renders modern JavaScript websites in a real browser, decides whether to scroll, click, or navigate, extracts grounded structured data (with verbatim evidence quotes), downloads high-resolution images, and stores everything in **JSON** and **SQLite**.

---

## 1. Project Structure

```text
Crawler/
├── .env                           # Your private GEMINI_API_KEY & Chrome Canary path (gitignored)
├── .env.example                   # Template for environment variables
├── pyproject.toml                 # Dependencies (playwright, google-genai, python-dotenv, requests)
├── README.md                      # Main guide (you are here)
├── docs/
│   └── CONCEPTS.md                # Beginner-friendly explanation of how the crawler works
├── src/smart_crawler/
│   ├── config.py                  # Loads .env & configures polite crawling defaults
│   ├── browser.py                 # Chrome Canary + Playwright controller & live DOM snapshots
│   ├── agent.py                   # Gemini 4 Hydrogen decision & anti-hallucination extraction layer
│   ├── crawler.py                 # Step loop, image downloader, JSON & SQLite storage
│   └── main.py                    # CLI & interactive prompt entry point
├── tests/
│   └── test_smart_crawler.py      # Automated unit tests
└── data/smart_crawl/              # Crawl outputs (gitignored), e.g. nasa_planets/
    ├── results.json               # Structured JSON with evidence quotes & metadata
    ├── results.db                 # SQLite database (extracted_items table)
    └── images/                    # Downloaded high-resolution images
```

---

## 2. Setup

1. Install dependencies:
   ```bash
   uv sync
   ```
2. Get a free Gemini API key from [Google AI Studio](https://aistudio.google.com/apikey) and paste it into `.env`:
   ```dotenv
   GEMINI_API_KEY=your_actual_key_here
   GEMINI_MODEL=gemini-4-hydrogen
   CHROME_CANARY_PATH=/Applications/Google Chrome Canary.app/Contents/MacOS/Google Chrome Canary
   ```

---

## 3. Where & How to Enter Your Prompt

You can run the crawler in **two ways**:

### Option A: Interactive Prompt (easiest)
Run with no arguments and type your URL and prompt when asked:
```bash
.venv/bin/smart-crawler
```
It will ask:
```text
Starting URL (e.g. https://science.nasa.gov/solar-system/planets/):
Prompt / Goal (what data do you want to collect?):
```

### Option B: Command-Line Arguments (repeatable)
Pass the URL, `--goal` prompt, and an organized `--output-dir` directly:
```bash
.venv/bin/smart-crawler "https://science.nasa.gov/solar-system/planets/" \
  --goal "Find the 8 major planets of the Solar System (Mercury through Neptune), extract each planet's name, short description, and a high-resolution image URL, and stop once you have them." \
  --max-steps 5 \
  --delay 2.0 \
  --output-dir data/smart_crawl/nasa_planets
```

### Useful Flags
- `--headless`: Run Chrome Canary invisibly in the background (by default, the browser window opens so you can watch it work).
- `--max-steps N`: Maximum browser/LLM steps before stopping (default: `6`).
- `--delay SECONDS`: Polite wait time between actions (default: `2.0`).
- `--skip-images`: Skip downloading images.
- `--output-dir PATH`: Save results into a specific folder (e.g., `data/smart_crawl/my_site`).

---

## 4. Exploring Stored Results

After a crawl finishes, check your output folder (e.g., `data/smart_crawl/nasa_planets/`):
- `results.json` — Contains `start_url`, `goal`, `crawled_at_utc`, and all extracted `items` with `evidence_quote` and `local_image_paths`.
- `results.db` — Query with SQLite:
  ```bash
  sqlite3 data/smart_crawl/nasa_planets/results.db "SELECT title, source_url FROM extracted_items;"
  ```
- `images/` — Downloaded high-resolution images.

---

## 5. Running Tests

```bash
.venv/bin/pytest -v
```
