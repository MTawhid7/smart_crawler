from pathlib import Path

from smart_crawler.process.challenge import detect_challenge

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "html"


def test_cloudflare_header() -> None:
    assert detect_challenge(403, [("cf-mitigated", "challenge")], "<html></html>") == "cloudflare"


def test_cloudflare_title() -> None:
    body = (FIXTURES / "challenge.html").read_text(encoding="utf-8")
    assert detect_challenge(503, [], body) == "cloudflare"


def test_datadome_marker() -> None:
    body = '<html><script src="https://ct.captcha-delivery.com/c.js"></script></html>'
    assert detect_challenge(403, [], body) == "datadome"


def test_article_mentioning_captcha_is_not_blocked() -> None:
    body = (
        "<html><head><title>How CAPTCHAs work</title></head><body><article>"
        "<p>A CAPTCHA asks you to verify you are a human before you continue.</p>"
        "</article></body></html>"
    )
    assert detect_challenge(200, [], body) is None
