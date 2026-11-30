import importlib.metadata
from pathlib import Path

import pytest

from smart_crawler.settings import ConfigError, Settings, user_agent, validate_contact_url

CONTACT = "https://github.com/example-org/smart-crawler"


def test_user_agent_format() -> None:
    ua = user_agent(Settings(contact_url=CONTACT))
    assert ua == f"SmartCrawler/{importlib.metadata.version('smart-crawler')} (+{CONTACT})"


def test_missing_contact_url_refuses() -> None:
    with pytest.raises(ConfigError, match="SMART_CRAWLER_CONTACT_URL"):
        user_agent(Settings(contact_url=None))


def test_blank_env_value_is_missing() -> None:
    assert Settings.from_env({"SMART_CRAWLER_CONTACT_URL": "  "}).contact_url is None


@pytest.mark.parametrize(
    "bad",
    [
        "mailto:someone@example.com",
        "someone@example.com",
        "https://user@example.com/",
        "http://github.com/example-org/x",
        "github.com/x",
    ],
)
def test_rejects_unsuitable_contact_urls(bad: str) -> None:
    with pytest.raises(ConfigError):
        validate_contact_url(bad)


def test_from_env_validates_contact_url() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"SMART_CRAWLER_CONTACT_URL": "someone@example.com"})


def test_data_dir_default_and_override() -> None:
    assert Settings.from_env({}).data_dir == Path("data/store")
    assert Settings.from_env({"SMART_CRAWLER_DATA_DIR": "x/y"}).data_dir == Path("x/y")
