from __future__ import annotations

import asyncio
from typing import Any

import httpx

from .._core import (
    DEFAULT_LIMITS,
    Config,
    Request,
    connection_error,
    decode,
    delay_after_exception,
    delay_after_response,
    logger,
    request_arguments,
    status_error,
)


class AsyncTransport:
    """Sends requests over one pooled HTTP client and applies the retry rules."""

    __slots__ = ("_client", "_config", "_owns_client")

    def __init__(self, config: Config, http_client: httpx.AsyncClient | None) -> None:
        self._config = config
        self._owns_client = http_client is None
        self._client = http_client or httpx.AsyncClient(limits=DEFAULT_LIMITS)

    async def request(self, request: Request) -> Any:
        policy = self._config.retry
        arguments = request_arguments(self._config, request)
        attempt = 0
        while True:
            try:
                response = await self._client.request(**arguments)
            except httpx.RequestError as exc:
                delay = delay_after_exception(policy, request, attempt, exc)
                if delay is None:
                    raise connection_error(exc, request) from exc
                outcome = type(exc).__name__
            else:
                if response.is_success:
                    return decode(response, request)
                error = status_error(response, request)
                delay = delay_after_response(policy, request, attempt, response, error)
                if delay is None:
                    raise error
                outcome = f"HTTP {error.status_code} {error.code or ''}".rstrip()
            attempt += 1
            logger.debug(
                "%s %s: %s, retry %d of %d in %.2fs",
                request.method,
                request.path,
                outcome,
                attempt,
                policy.max_retries,
                delay,
            )
            await asyncio.sleep(delay)

    async def aclose(self) -> None:
        if self._owns_client:
            await self._client.aclose()
