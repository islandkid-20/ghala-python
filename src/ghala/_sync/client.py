# Generated from ghala/_async by scripts/generate_sync.py. Do not edit.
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
from .account import SenderIDs, Senders, Wallet
from .analytics import Analytics
from .contacts import Contacts, Groups, Suppressions
from .messages import Messages
from .otp import OTP
from .transport import Transport


class Ghala:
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
        http_client: httpx.Client | None = None,
    ) -> None:
        self._config = Config.create(api_key, base_url, timeout, retry)
        self._transport = Transport(self._config, http_client)
        self.messages = Messages(self._transport)
        self.otp = OTP(self._transport)
        self.senders = Senders(self._transport)
        self.sender_ids = SenderIDs(self._transport)
        self.wallet = Wallet(self._transport)
        self.contacts = Contacts(self._transport)
        self.groups = Groups(self._transport)
        self.suppressions = Suppressions(self._transport)
        self.analytics = Analytics(self._transport)

    @property
    def is_test(self) -> bool:
        """Whether the key is a test key. Test sends can still reach real phones."""
        return self._config.api_key.startswith("ghala_test_")

    def request(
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
        return self._transport.request(Request(method.upper(), path, params, json, key, timeout))

    def close(self) -> None:
        """Close the connections this client opened."""
        self._transport.close()

    def __enter__(self) -> Ghala:
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"<{type(self).__name__} base_url={self._config.base_url!r} test={self.is_test}>"
