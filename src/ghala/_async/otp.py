from __future__ import annotations

from collections.abc import Sequence
from datetime import datetime

from .._core import Request, Timeout, clean, new_idempotency_key
from ..types import Language, OTPChannel, OTPRequest, OTPSent, OTPStatus, OTPSummary, OTPVerified
from .pagination import AsyncPage
from .transport import AsyncTransport


class AsyncOTP:
    """One-time codes. Ghala makes, sends and checks them; you never store one."""

    __slots__ = ("_transport",)

    def __init__(self, transport: AsyncTransport) -> None:
        self._transport = transport

    async def send(
        self,
        *,
        identifier: str,
        channels: Sequence[OTPChannel] | None = None,
        purpose: str | None = None,
        ttl_seconds: int | None = None,
        sender_id: str | None = None,
        app_name: str | None = None,
        language: Language | None = None,
        country: str | None = None,
        idempotency_key: str | None = None,
        timeout: Timeout | None = None,
    ) -> OTPSent:
        """Send a code to a phone number.

        Use one ``idempotency_key`` per sign-in attempt and a new one for the
        next: reusing a key within 24 hours sends nothing new.
        """
        payload = {
            "identifier": identifier,
            "channels": _channels(channels),
            "purpose": purpose,
            "ttl_seconds": ttl_seconds,
            "sender_id": sender_id,
            "app_name": app_name,
            "language": language,
            "country": country,
        }
        request = Request(
            "POST",
            "/v1/otp",
            json=clean(payload),
            idempotency_key=new_idempotency_key(idempotency_key),
            timeout=timeout,
        )
        return OTPSent.from_dict(await self._transport.request(request))

    async def resend(
        self,
        *,
        otp_id: str | None = None,
        identifier: str | None = None,
        purpose: str | None = None,
        channels: Sequence[OTPChannel] | None = None,
        timeout: Timeout | None = None,
    ) -> OTPSent:
        """Send a new code for the open request.

        Give ``otp_id``, or ``identifier`` with the ``purpose`` it was sent with.
        Within 30 seconds this raises ``RateLimitError`` (``resend_too_soon``).
        """
        _require_target(otp_id, identifier)
        payload = {
            "otp_id": otp_id,
            "identifier": identifier,
            "purpose": purpose,
            "channels": _channels(channels),
        }
        request = Request("POST", "/v1/otp/resend", json=clean(payload), timeout=timeout)
        return OTPSent.from_dict(await self._transport.request(request))

    async def verify(
        self,
        *,
        code: str,
        otp_id: str | None = None,
        identifier: str | None = None,
        purpose: str | None = None,
        timeout: Timeout | None = None,
    ) -> OTPVerified:
        """Check the code a person typed.

        Raises ``InvalidCodeError`` when it is wrong, expired, used or unknown.
        A code verifies once, so this is never repeated after a lost answer.
        """
        _require_target(otp_id, identifier)
        if not isinstance(code, str):
            raise TypeError("code must be a string, so leading zeros are kept")
        payload = {"otp_id": otp_id, "identifier": identifier, "purpose": purpose, "code": code}
        request = Request("POST", "/v1/otp/verify", json=clean(payload), timeout=timeout)
        return OTPVerified.from_dict(await self._transport.request(request))

    async def link(self, *, timeout: Timeout | None = None) -> None:
        """Link the workspace to OTP without sending, so test codes go out."""
        await self._transport.request(Request("POST", "/v1/otp/link", timeout=timeout))

    async def list(
        self,
        *,
        status: OTPStatus | None = None,
        phone: str | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        test: bool | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        timeout: Timeout | None = None,
    ) -> AsyncPage[OTPRequest]:
        """List code requests, newest first. Never shows a code."""
        params = {
            "status": status,
            "phone": phone,
            "since": since,
            "until": until,
            "test": test,
            "limit": limit,
            "cursor": cursor,
        }
        request = Request("GET", "/v1/otp/requests", params=params, timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, OTPRequest)

    async def summary(
        self,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        test: bool | None = None,
        timeout: Timeout | None = None,
    ) -> OTPSummary:
        """Count codes by status, over the last 30 days by default."""
        params = {"since": since, "until": until, "test": test}
        request = Request("GET", "/v1/otp/summary", params=params, timeout=timeout)
        return OTPSummary.from_dict(await self._transport.request(request))


def _channels(channels: Sequence[OTPChannel] | None) -> list[OTPChannel] | None:
    if isinstance(channels, str):
        raise TypeError('channels must be a list, such as ["sms"]')
    return None if channels is None else list(channels)


def _require_target(otp_id: str | None, identifier: str | None) -> None:
    if not otp_id and not identifier:
        raise ValueError("give otp_id or identifier")
