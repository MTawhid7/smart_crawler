import pytest

from smart_crawler.domain.urls import InvalidUrl, host_of, normalize_url, origin, robots_url


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("HTTP://Example.ORG:80/a/./b/../c?x=1#frag", "http://example.org/a/c?x=1"),
        ("https://example.org", "https://example.org/"),
        ("https://example.org:8443/p", "https://example.org:8443/p"),
        ("https://example.org/%7euser/%2fx", "https://example.org/~user/%2Fx"),
        ("https://example.org/a b", "https://example.org/a%20b"),
        ("https://bücher.example/", "https://xn--bcher-kva.example/"),
        ("https://example.org/?", "https://example.org/"),
        ("https://example.org/p?b=2&a=1", "https://example.org/p?b=2&a=1"),
        ("https://[::1]:8080/", "https://[::1]:8080/"),
        ("  https://example.org/x  ", "https://example.org/x"),
    ],
)
def test_normalize_url(raw: str, expected: str) -> None:
    assert normalize_url(raw) == expected


@pytest.mark.parametrize(
    "bad",
    [
        "ftp://example.org/",
        "javascript:alert(1)",
        "mailto:a@example.org",
        "https:///nohost",
        "https://user:pw@example.org/",
        "",
    ],
)
def test_invalid_urls_are_rejected(bad: str) -> None:
    with pytest.raises(InvalidUrl):
        normalize_url(bad)


def test_origin_host_and_robots_url() -> None:
    assert origin("https://Example.org:443/a?b") == "https://example.org"
    assert origin("http://example.org:8080/x") == "http://example.org:8080"
    assert host_of("https://Example.org:8080/") == "example.org"
    assert robots_url("https://example.org/a/b?c") == "https://example.org/robots.txt"


def test_normalization_is_idempotent() -> None:
    url = "HTTPS://Example.org/a/../%7eb?q=1#x"
    assert normalize_url(normalize_url(url)) == normalize_url(url)


@pytest.mark.parametrize("bad", ["http://[x]/", "http://[::1/", "https://[evil/path"])
def test_malformed_bracketed_host_is_invalid(bad: str) -> None:
    with pytest.raises(InvalidUrl):
        normalize_url(bad)
