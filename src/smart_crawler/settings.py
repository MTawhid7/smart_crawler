"""Settings for Smart Crawler v1, read from the environment.

The only required setting for live fetching is the contact URL that goes into
the bot's user agent: site operators use it to find out who is crawling them.
It must be a public https URL (the project's repository), never an email.
"""

from __future__ import annotations

import importlib.metadata
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

BOT_TOKEN = "SmartCrawler"
CONTACT_URL_KEY = "SMART_CRAWLER_CONTACT_URL"
DATA_DIR_KEY = "SMART_CRAWLER_DATA_DIR"
DEFAULT_DATA_DIR = Path("data/store")


class ConfigError(Exception):
    """The configuration does not allow the requested operation."""


def validate_contact_url(url: str) -> str:
    """Return the contact URL if it is an https URL with a host and no '@'."""
    candidate = url.strip()
    if "@" in candidate:
        raise ConfigError(
            f"{CONTACT_URL_KEY} must be a URL such as the project's repository, "
            "never an email address"
        )
    parts = urlsplit(candidate)
    if parts.scheme != "https" or not parts.hostname:
        raise ConfigError(f"{CONTACT_URL_KEY} must be an https:// URL, got {candidate!r}")
    return candidate


@dataclass(frozen=True)
class Settings:
    contact_url: str | None
    data_dir: Path = DEFAULT_DATA_DIR

    @classmethod
    def from_env(cls, env: Mapping[str, str]) -> Settings:
        raw_contact = env.get(CONTACT_URL_KEY, "").strip()
        contact = validate_contact_url(raw_contact) if raw_contact else None
        raw_dir = env.get(DATA_DIR_KEY, "").strip()
        return cls(contact_url=contact, data_dir=Path(raw_dir) if raw_dir else DEFAULT_DATA_DIR)


def package_version() -> str:
    return importlib.metadata.version("smart-crawler")


def user_agent(settings: Settings) -> str:
    """Return the honest bot identity, refusing to build one without a contact URL."""
    if not settings.contact_url:
        raise ConfigError(
            f"live fetching needs {CONTACT_URL_KEY} (the project's repository URL) "
            "so that site operators can identify the crawler"
        )
    contact = validate_contact_url(settings.contact_url)
    return f"{BOT_TOKEN}/{package_version()} (+{contact})"
