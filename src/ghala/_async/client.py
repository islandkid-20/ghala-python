from __future__ import annotations

from collections.abc import Mapping
from types import TracebackType
from typing import Any

import httpx

from .._core import (
    DEFAULT_TIMEOUT,
    Config,
    Request,
    RetryPolicy,
    Timeout,
    new_idempotency_key,
)
from .account import AsyncSenderIDs, AsyncSenders, AsyncWallet
from .analytics import AsyncAnalytics
from .contacts import AsyncContacts, AsyncGroups, AsyncSuppressions
from .messages import AsyncMessages
from .otp import AsyncOTP
from .transport import AsyncTransport


class AsyncGhala:
    """Client for the Ghala API.

    Create one and reuse it: it keeps connections open between calls. The key
    comes from ``api_key`` or the ``GHALA_API_KEY`` environment variable.

    Pass ``http_client`` to configure proxies, HTTP/2 or the connection pool
    yourself; you then close it yourself too.
    """

    def __init__(
        self,
        api_key: str | None = None,
        *,
        base_url: str | None = None,
        timeout: Timeout = DEFAULT_TIMEOUT,
        retry: RetryPolicy | None = None,
        http_client: httpx.AsyncClient | None = None,
    ) -> None:
        self._config = Config.create(api_key, base_url, timeout, retry)
        self._transport = AsyncTransport(self._config, http_client)
        self.messages = AsyncMessages(self._transport)
        self.otp = AsyncOTP(self._transport)
        self.senders = AsyncSenders(self._transport)
        self.sender_ids = AsyncSenderIDs(self._transport)
        self.wallet = AsyncWallet(self._transport)
        self.contacts = AsyncContacts(self._transport)
        self.groups = AsyncGroups(self._transport)
        self.suppressions = AsyncSuppressions(self._transport)
        self.analytics = AsyncAnalytics(self._transport)

    @property
    def is_test(self) -> bool:
        """Whether the key is a test key. Test sends can still reach real phones."""
        return self._config.api_key.startswith("ghala_test_")

    async def request(
        self,
        method: str,
        path: str,
        *,
        params: Mapping[str, Any] | None = None,
        json: Any = None,
        idempotency_key: str | None = None,
        timeout: Timeout | None = None,
    ) -> Any:
        """Call an endpoint this version has no method for; returns parsed JSON.

        Pass ``idempotency_key`` only to endpoints that document it: it also
        tells the client that the request is safe to repeat.
        """
        if not path.startswith("/"):
            raise ValueError("path must start with /, such as /v1/contacts")
        key = None if idempotency_key is None else new_idempotency_key(idempotency_key)
        return await self._transport.request(
            Request(method.upper(), path, params, json, key, timeout)
        )

    async def aclose(self) -> None:
        """Close the connections this client opened."""
        await self._transport.aclose()

    async def __aenter__(self) -> AsyncGhala:
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.aclose()

    def __repr__(self) -> str:
        return f"<{type(self).__name__} base_url={self._config.base_url!r} test={self.is_test}>"
