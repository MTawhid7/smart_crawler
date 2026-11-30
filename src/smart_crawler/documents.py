"""PDF detection and polite downloading for multimodal document reading."""

import re
import time
from pathlib import Path
from urllib.parse import urlparse

import requests

MAX_PDF_BYTES = 20 * 1024 * 1024  # 20 MB safety cap


def is_pdf_url(url: str, content_type: str | None = None) -> bool:
    """Return True if a URL or HTTP Content-Type points to a PDF document."""
    if content_type and "application/pdf" in content_type.lower():
        return True
    path = urlparse(url).path.lower()
    return path.endswith(".pdf")


def safe_pdf_filename(url: str) -> str:
    """Derive a safe local .pdf filename from a URL."""
    raw_name = Path(urlparse(url).path).stem or "document"
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", raw_name.lower()).strip("_")
    return f"{slug[:80] or 'document'}.pdf"


def download_pdf(
    url: str,
    docs_dir: Path,
    delay_seconds: float = 1.0,
    max_bytes: int = MAX_PDF_BYTES,
) -> Path:
    """Download a PDF into docs_dir (reusing cached file if already present)."""
    docs_dir.mkdir(parents=True, exist_ok=True)
    target_path = docs_dir / safe_pdf_filename(url)
    if target_path.exists():
        return target_path

    headers = {"User-Agent": "SmartCrawlerLearningBot/0.1 (educational)"}
    response = requests.get(url, headers=headers, timeout=30)
    response.raise_for_status()

    if len(response.content) > max_bytes:
        raise ValueError(
            f"PDF exceeds {max_bytes // (1024 * 1024)} MB limit: {len(response.content)} bytes"
        )

    target_path.write_bytes(response.content)
    time.sleep(delay_seconds)
    return target_path
