"""Bounded retry support for transient LLM transport failures."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from backend.app.core.config import settings


T = TypeVar("T")
_TRANSIENT_STATUS_CODES = {408, 409, 425, 429, 500, 502, 503, 504}


def is_transient_llm_error(error: Exception) -> bool:
    """Return whether retrying a model call may reasonably succeed."""
    status_code = getattr(error, "status_code", None)
    if status_code in _TRANSIENT_STATUS_CODES:
        return True
    return isinstance(error, (TimeoutError, ConnectionError, asyncio.TimeoutError))


async def retry_llm_call(
    operation: Callable[[], Awaitable[T]],
    *,
    max_retries: int | None = None,
    base_delay_seconds: float | None = None,
) -> tuple[T, int]:
    """Execute ``operation`` with bounded exponential backoff.

    Invalid requests and malformed Structured Output requests are intentionally
    not retried: the caller can use its explicit compatibility fallback for
    those deterministic failures.
    """
    retries_allowed = settings.LLM_MAX_RETRIES if max_retries is None else max_retries
    base_delay = settings.LLM_RETRY_BASE_SECONDS if base_delay_seconds is None else base_delay_seconds
    retries = 0
    while True:
        try:
            return await operation(), retries
        except Exception as error:
            if not is_transient_llm_error(error) or retries >= retries_allowed:
                raise
            await asyncio.sleep(max(0.0, base_delay) * (2 ** retries))
            retries += 1
