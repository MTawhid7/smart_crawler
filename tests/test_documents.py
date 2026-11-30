"""Unit tests for PDF detection, safe filenames, and document path storage."""

import sqlite3
from pathlib import Path

from smart_crawler.crawler import _save_results
from smart_crawler.documents import is_pdf_url, safe_pdf_filename


def test_is_pdf_url() -> None:
    assert is_pdf_url("https://arxiv.org/pdf/1706.03762.pdf") is True
    assert is_pdf_url("https://example.com/report?download=1", "application/pdf") is True
    assert is_pdf_url("https://example.com/article.html", "text/html") is False


def test_safe_pdf_filename() -> None:
    assert safe_pdf_filename("https://example.com/papers/Attention Is All You Need.PDF") == (
        "attention_is_all_you_need.pdf"
    )
    assert safe_pdf_filename("https://example.com/") == "document.pdf"


def test_save_results_stores_local_document_path(tmp_path: Path) -> None:
    items = [
        {
            "title": "Transformer Paper",
            "summary": "Introduces self-attention.",
            "fields": {"year": 2017},
            "image_urls": [],
            "local_image_paths": [],
            "local_document_path": "data/smart_crawl/documents/paper.pdf",
            "source_url": "https://example.com/paper.pdf",
            "evidence_quote": "We propose a new simple network architecture, the Transformer.",
        }
    ]
    _, db_path = _save_results("https://example.com/paper.pdf", "Summarize paper", items, tmp_path)
    with sqlite3.connect(db_path) as conn:
        doc_path = conn.execute("SELECT local_document_path FROM extracted_items").fetchone()[0]
    assert doc_path == "data/smart_crawl/documents/paper.pdf"
