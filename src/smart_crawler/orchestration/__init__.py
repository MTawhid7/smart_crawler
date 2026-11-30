"""Orchestration: the Acquirer API and the errors callers handle."""

from smart_crawler.domain import InvalidUrl
from smart_crawler.orchestration.acquirer import Acquirer, FetchFailed
from smart_crawler.policy.gate import PolicyDenied
from smart_crawler.settings import ConfigError

__all__ = ["Acquirer", "ConfigError", "FetchFailed", "InvalidUrl", "PolicyDenied"]
