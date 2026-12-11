"""Lightweight retry helper for transient Supabase/network errors."""

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")
TRANSIENT_EXCEPTIONS = (TimeoutError, ConnectionError, OSError)


def with_retry(fn: Callable[[], T], retries: int = 2, delay_sec: float = 0.2) -> T:
    """Execute fn() with bounded retries on transient network/timeout exceptions."""
    if retries < 0:
        raise ValueError("retries must be non-negative")
    last_exc: Exception | None = None
    for attempt in range(retries + 1):
        try:
            return fn()
        except TRANSIENT_EXCEPTIONS as exc:
            last_exc = exc
            if attempt < retries:
                time.sleep(delay_sec)
    assert last_exc is not None
    raise last_exc
