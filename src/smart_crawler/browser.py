"""Playwright browser controller using local Google Chrome Canary."""

import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

from playwright.sync_api import Browser, BrowserContext, Page, Playwright, Route, sync_playwright

from smart_crawler.config import SmartCrawlerConfig
from smart_crawler.extractor import html_to_markdown
from smart_crawler.retry import with_retry

# Attribute added temporarily during snapshotting so the LLM can click by numeric ID.
_ELEMENT_ID_ATTR = "data-smart-crawler-id"


@dataclass
class InteractiveElement:
    """A visible link or button on the page that the crawler can click."""

    element_id: int
    tag: str
    text: str
    href: str | None


@dataclass
class PageImage:
    """An image discovered in the rendered DOM, including high-res candidates."""

    alt: str
    src: str
    high_res_candidate: str | None
    width: int
    height: int


@dataclass
class PageSnapshot:
    """Compact, grounded representation of the current browser page for the LLM."""

    url: str
    title: str
    scroll_y: int
    scroll_height: int
    viewport_height: int
    visible_text: str
    interactive_elements: list[InteractiveElement]
    images: list[PageImage]

    @property
    def can_scroll_more(self) -> bool:
        return (self.scroll_y + self.viewport_height) < (self.scroll_height - 20)


class BrowserController:
    """Manages a Chrome Canary browser session with gentle, polite defaults."""

    def __init__(self, config: SmartCrawlerConfig) -> None:
        self.config = config
        self._playwright: Playwright | None = None
        self._browser: Browser | None = None
        self._context: BrowserContext | None = None
        self._page: Page | None = None
        self._robots_cache: dict[str, RobotFileParser | None] = {}

    def __enter__(self) -> "BrowserController":
        if not self.config.chrome_executable_path.exists():
            raise FileNotFoundError(
                f"Chrome Canary not found at {self.config.chrome_executable_path}. "
                "Update CHROME_CANARY_PATH in .env."
            )
        self._playwright = sync_playwright().start()
        self._browser = self._playwright.chromium.launch(
            executable_path=str(self.config.chrome_executable_path),
            headless=self.config.headless,
        )
        self._context = self._browser.new_context(
            viewport={"width": 1280, "height": 900},
            user_agent=(
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
            ),
        )
        self._page = self._context.new_page()
        self._page.set_default_timeout(self.config.navigation_timeout_ms)
        if self.config.block_heavy_resources:
            self._page.route("**/*", self._handle_route)
        return self

    @staticmethod
    def _handle_route(route: Route) -> None:
        """Skip heavy font and media streams so pages load faster and gently."""
        if route.request.resource_type in {"font", "media"}:
            route.abort()
        else:
            route.continue_()

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self._context:
            self._context.close()
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()

    @property
    def page(self) -> Page:
        if self._page is None:
            raise RuntimeError("BrowserController must be used inside a 'with' block.")
        return self._page

    def is_allowed_by_robots(self, url: str) -> bool:
        """Check robots.txt once per origin when respect_robots_txt is enabled."""
        if not self.config.respect_robots_txt:
            return True
        parsed = urlparse(url)
        origin = f"{parsed.scheme}://{parsed.netloc}"
        if origin not in self._robots_cache:
            rp = RobotFileParser()
            rp.set_url(f"{origin}/robots.txt")
            try:
                rp.read()
                self._robots_cache[origin] = rp
            except Exception:
                # If robots.txt cannot be fetched, fail open rather than crashing.
                self._robots_cache[origin] = None
        cached = self._robots_cache[origin]
        return True if cached is None else cached.can_fetch("*", url)

    def goto(self, url: str) -> None:
        """Navigate gently to a URL and wait for initial rendering."""
        if not self.is_allowed_by_robots(url):
            raise PermissionError(f"Blocked by robots.txt: {url}")
        with_retry(
            lambda: self.page.goto(url, wait_until="domcontentloaded"),
            max_attempts=2,
            base_delay_seconds=1.5,
        )
        self._wait_gently()

    def scroll_down(self) -> None:
        """Scroll down by ~80% of the viewport height to trigger lazy-loaded content."""
        self.page.evaluate("window.scrollBy({ top: window.innerHeight * 0.8, behavior: 'smooth' })")
        self._wait_gently()

    def click_element(self, element_id: int) -> None:
        """Click an interactive element previously indexed by snapshot()."""
        locator = self.page.locator(f"[{_ELEMENT_ID_ATTR}='{element_id}']").first
        locator.scroll_into_view_if_needed()
        locator.click()
        self._wait_gently()

    def _wait_gently(self) -> None:
        """Give JavaScript a moment to settle and respect the politeness delay."""
        try:
            self.page.wait_for_load_state("networkidle", timeout=4_000)
        except Exception:
            pass
        time.sleep(self.config.politeness_delay_seconds)

    def snapshot(self, max_text_chars: int = 24_000, max_elements: int = 60) -> PageSnapshot:
        """Capture clean Markdown content, clickable elements, and image candidates from the live DOM."""
        raw = self.page.evaluate(
            """({ attrName, maxElements }) => {
                // Clean up previous IDs
                document.querySelectorAll('[' + attrName + ']').forEach(el => el.removeAttribute(attrName));

                const mainContainer = document.querySelector('main, article') || document.body;
                const mainHtml = mainContainer ? mainContainer.outerHTML : '';

                const isVisible = (el) => {
                    const rect = el.getBoundingClientRect();
                    return rect.width > 0 && rect.height > 0;
                };

                const elements = [];
                const candidates = document.querySelectorAll('a[href], button, [role="button"]');
                let nextId = 0;
                for (const el of candidates) {
                    if (elements.length >= maxElements) break;
                    if (!isVisible(el)) continue;
                    const label = (el.innerText || el.getAttribute('aria-label') || el.getAttribute('title') || '')
                        .replace(/\\s+/g, ' ').trim();
                    if (!label) continue;
                    el.setAttribute(attrName, String(nextId));
                    elements.push({
                        element_id: nextId,
                        tag: el.tagName.toLowerCase(),
                        text: label.slice(0, 100),
                        href: el.tagName.toLowerCase() === 'a' ? el.getAttribute('href') : null,
                    });
                    nextId++;
                }

                const parseLargestSrcset = (srcset) => {
                    if (!srcset) return null;
                    let bestUrl = null;
                    let bestScore = -1;
                    for (const part of srcset.split(',')) {
                        const tokens = part.trim().split(/\\s+/);
                        if (!tokens[0]) continue;
                        const descriptor = tokens[1] || '1x';
                        const score = parseFloat(descriptor) || 1;
                        if (score > bestScore) {
                            bestScore = score;
                            bestUrl = tokens[0];
                        }
                    }
                    return bestUrl;
                };

                const images = [];
                for (const img of document.querySelectorAll('img')) {
                    if (images.length >= 40) break;
                    if (!isVisible(img)) continue;
                    const src = img.currentSrc || img.getAttribute('src') || img.getAttribute('data-src');
                    if (!src) continue;
                    const parentLink = img.closest('a[href]');
                    const srcsetBest = parseLargestSrcset(img.getAttribute('srcset'));
                    const highResCandidate = srcsetBest || (parentLink ? parentLink.getAttribute('href') : null);
                    images.push({
                        alt: (img.getAttribute('alt') || '').trim().slice(0, 120),
                        src,
                        high_res_candidate: highResCandidate,
                        width: Math.round(img.naturalWidth || img.width || 0),
                        height: Math.round(img.naturalHeight || img.height || 0),
                    });
                }

                return {
                    url: window.location.href,
                    title: document.title || '',
                    scroll_y: Math.round(window.scrollY),
                    scroll_height: Math.round(document.documentElement.scrollHeight),
                    viewport_height: Math.round(window.innerHeight),
                    main_html: mainHtml,
                    interactive_elements: elements,
                    images,
                };
            }""",
            {
                "attrName": _ELEMENT_ID_ATTR,
                "maxElements": max_elements,
            },
        )

        visible_text = html_to_markdown(raw["main_html"], max_chars=max_text_chars)

        base_url = raw["url"]
        elements = [
            InteractiveElement(
                element_id=item["element_id"],
                tag=item["tag"],
                text=item["text"],
                href=urljoin(base_url, item["href"]) if item["href"] else None,
            )
            for item in raw["interactive_elements"]
        ]
        images = [
            PageImage(
                alt=item["alt"],
                src=urljoin(base_url, item["src"]),
                high_res_candidate=(
                    urljoin(base_url, item["high_res_candidate"])
                    if item["high_res_candidate"]
                    else None
                ),
                width=item["width"],
                height=item["height"],
            )
            for item in raw["images"]
        ]

        return PageSnapshot(
            url=base_url,
            title=raw["title"],
            scroll_y=raw["scroll_y"],
            scroll_height=raw["scroll_height"],
            viewport_height=raw["viewport_height"],
            visible_text=visible_text,
            interactive_elements=elements,
            images=images,
        )
