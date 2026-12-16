"""Check that webhook requests came from Ghala, and read them."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from ._exceptions import WebhookVerificationError
from ._model import Model
from .types import EventMessage

DEFAULT_TOLERANCE = 300


@dataclass(frozen=True, slots=True, kw_only=True)
class WebhookEvent(Model):
    """A verified event.

    Ghala may deliver an event more than once and in any order. Drop duplicates
    by ``delivery_id`` and go by the message's ``status``.
    """

    event: str
    occurred_at: datetime | None
    data: Any
    delivery_id: str | None = None

    @property
    def message(self) -> EventMessage | None:
        """The message, for a ``message.*`` event."""
        if not isinstance(self.event, str) or not self.event.startswith("message."):
            return None
        return EventMessage.from_dict(self.data)


class Webhook:
    """Verifies deliveries to one endpoint.

    Pass several secrets while you replace one. Keep the ``whsec_`` prefix.
    """

    __slots__ = ("_secrets", "_tolerance")

    def __init__(self, secret: str | Iterable[str], *, tolerance: int = DEFAULT_TOLERANCE) -> None:
        secrets = [secret] if isinstance(secret, str) else list(secret)
        if not secrets or not all(secrets):
            raise ValueError("a webhook secret must not be empty")
        if tolerance <= 0:
            raise ValueError("tolerance must be more than 0 seconds")
        self._secrets = tuple(item.encode() for item in secrets)
        self._tolerance = tolerance

    def verify(self, body: bytes, headers: Mapping[str, str]) -> None:
        """Raise :class:`WebhookVerificationError` unless the request is authentic.

        ``body`` must be the exact bytes received, before any JSON parsing.
        """
        if not isinstance(body, (bytes, bytearray)):
            raise TypeError("body must be the raw request bytes, not parsed or decoded text")
        self._verify(bytes(body), _lower(headers))

    def parse(self, body: bytes, headers: Mapping[str, str]) -> WebhookEvent:
        """Verify a request and return its event."""
        self.verify(body, headers)
        try:
            data = json.loads(body)
        except ValueError as exc:
            raise WebhookVerificationError("the webhook body is not JSON") from exc
        if not isinstance(data, dict) or not isinstance(data.get("event"), str):
            raise WebhookVerificationError("the webhook body is not a Ghala event")
        delivery_id = _lower(headers).get("x-ghala-delivery")
        return WebhookEvent.from_dict({**data, "delivery_id": delivery_id})

    def _verify(self, body: bytes, headers: dict[str, str]) -> None:
        sent_at = headers.get("x-ghala-timestamp", "")
        signature = headers.get("x-ghala-signature", "").encode("utf-8", "replace")
        if not (sent_at.isascii() and sent_at.isdigit() and len(sent_at) <= 12) or not signature:
            raise WebhookVerificationError("the Ghala signature headers are missing or malformed")
        if abs(time.time() - int(sent_at)) > self._tolerance:
            raise WebhookVerificationError("the webhook timestamp is outside the tolerance")
        signed = sent_at.encode() + b"." + body
        matched = False
        for secret in self._secrets:
            expected = b"sha256=" + hmac.new(secret, signed, hashlib.sha256).hexdigest().encode()
            matched |= hmac.compare_digest(expected, signature)
        if not matched:
            raise WebhookVerificationError("the webhook signature does not match")


def _lower(headers: Mapping[str, str]) -> dict[str, str]:
    return {str(key).lower(): value for key, value in headers.items()}
