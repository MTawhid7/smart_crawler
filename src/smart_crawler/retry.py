"""Reusable exponential backoff retry helper for transient network and API errors."""

import random
import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def with_retry(
    operation: Callable[[], T],
    *,
    max_attempts: int = 3,
    base_delay_seconds: float = 1.5,
    retry_exceptions: tuple[type[BaseException], ...] = (Exception,),
    on_retry: Callable[[int, BaseException, float], None] | None = None,
) -> T:
    """Execute operation(), retrying with exponential backoff on transient failures."""
    last_exc: BaseException | None = None

    for attempt in range(1, max_attempts + 1):
        try:
            return operation()
        except retry_exceptions as exc:
            last_exc = exc
            if attempt >= max_attempts:
                break
            delay = base_delay_seconds * (2 ** (attempt - 1)) + random.uniform(0.0, 0.4)
            if on_retry is not None:
                on_retry(attempt, exc, delay)
            time.sleep(delay)

    assert last_exc is not None
    raise last_exc
