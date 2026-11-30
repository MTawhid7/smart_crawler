import pytest

from smart_crawler.domain import AiSignals
from smart_crawler.policy.signals import combine, parse_content_signal, parse_content_usage


def test_parse_content_signal() -> None:
    assert parse_content_signal("search=yes, ai-input=no, ai-train=no") == {
        "search": True,
        "ai-input": False,
        "ai-train": False,
    }
    assert parse_content_signal("AI-Input=No") == {"ai-input": False}
    assert parse_content_signal("ai-input=maybe") == {}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("train-ai=n", {"train-ai": False}),
        ("train-ai=y, search=n", {"train-ai": True, "search": False}),
        ('train-ai=y, train-ai, search=n, search="n"', {}),
        ("train-ai;allow=n, train-ai=y", {"train-ai": True}),
        ("Train-AI=n", {}),
        ('ai-use=n;note="a, b", search=y', {"ai-use": False, "search": True}),
        ("", {}),
    ],
)
def test_parse_content_usage(value: str, expected: dict[str, bool]) -> None:
    assert parse_content_usage(value) == expected


def test_combine_is_most_restrictive() -> None:
    allowed = AiSignals(content_usage={"ai-use": True}, sources=["a"])
    denied = AiSignals(content_usage={"ai-use": False}, sources=["b"])
    combined = combine(allowed, denied)
    assert combined.content_usage == {"ai-use": False}
    assert combined.sources == ["a", "b"]


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("ai-use=n, x=(a b)", {"ai-use": False}),
        ('ai-use=n, x=("s" 1 ?0);p=1', {"ai-use": False}),
        ('ai-use=n, label=%"caf%c3%a9"', {"ai-use": False}),
        ("ai-use=n, x=()", {"ai-use": False}),
        ("ai-use=n, x=(a", {}),
    ],
)
def test_parse_content_usage_valid_structured_values(value: str, expected: dict[str, bool]) -> None:
    assert parse_content_usage(value) == expected
