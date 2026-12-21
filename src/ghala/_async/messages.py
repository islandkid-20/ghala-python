from __future__ import annotations

from collections.abc import Iterable, Sequence
from datetime import datetime
from typing import Any, Literal

from .._core import Request, Timeout, clean, new_idempotency_key, path_segment, recipients
from ..types import (
    Card,
    Channel,
    ChannelSendResult,
    HeldMessage,
    HeldStatus,
    MediaType,
    Message,
    MessageStatus,
    QuickReply,
    SendResult,
    Template,
    parse_send_result,
)
from .pagination import AsyncPage
from .transport import AsyncTransport


class AsyncMessages:
    """Send messages and follow them.

    Every send carries an idempotency key, generated unless you pass one, so the
    client's own retries never send twice. Pass a key tied to the thing you are
    sending for, such as ``order-1042-ready``, to make your retries safe as well.
    """

    __slots__ = ("_transport",)

    def __init__(self, transport: AsyncTransport) -> None:
        self._transport = transport

    async def send_sms(
        self,
        *,
        sender: str,
        to: str | Iterable[str],
        text: str,
        idempotency_key: str | None = None,
        timeout: Timeout | None = None,
    ) -> SendResult:
        """Send one text to up to 1,000 numbers.

        ``sender`` is a sender ID approved for your workspace. Numbers that will
        not parse come back in ``invalid``; suppressed ones in ``suppressed``.
        """
        payload = {
            "channel": "sms",
            "from": sender,
            "to": recipients(to),
            "type": "text",
            "text": text,
        }
        return SendResult.from_dict(await self._send(payload, idempotency_key, timeout))

    async def send_whatsapp_template(
        self,
        *,
        to: str | Iterable[str],
        template: str,
        params: Sequence[str] | None = None,
        language: str | None = None,
        sender: str | None = None,
        idempotency_key: str | None = None,
        timeout: Timeout | None = None,
    ) -> SendResult:
        """Send an approved template to up to 1,000 numbers.

        ``params`` fill the template's placeholders in order. ``sender`` is only
        needed when more than one of your numbers has the template.
        """
        if isinstance(params, str):
            raise TypeError("params must be a list of strings, not one string")
        payload = {
            "channel": "whatsapp",
            "from": sender,
            "to": recipients(to),
            "type": "template",
            "template": clean(
                {
                    "name": template,
                    "language": language,
                    "params": None if params is None else list(params),
                }
            ),
        }
        return SendResult.from_dict(await self._send(payload, idempotency_key, timeout))

    async def send_whatsapp_text(
        self,
        *,
        to: str,
        text: str,
        sender: str | None = None,
        idempotency_key: str | None = None,
        timeout: Timeout | None = None,
    ) -> SendResult | ChannelSendResult:
        """Send free text to a customer who wrote in the last 24 hours.

        Outside that window this raises ``ConflictError`` with the code
        ``outside_messaging_window``; send a template instead.
        """
        payload = {
            "channel": "whatsapp",
            "from": sender,
            "to": [to],
            "type": "text",
            "text": text,
        }
        return parse_send_result(await self._send(payload, idempotency_key, timeout))

    async def send_instagram_text(
        self,
        *,
        to: str,
        text: str,
        quick_replies: Sequence[QuickReply] | None = None,
        idempotency_key: str | None = None,
        timeout: Timeout | None = None,
    ) -> SendResult | ChannelSendResult:
        """Send text, with up to 13 quick replies, to a person who wrote first.

        ``to`` is their Instagram-scoped id. Instagram has no test mode.
        """
        payload = {
            "type": "quick_replies" if quick_replies else "text",
            "text": text,
            "quick_replies": list(quick_replies) if quick_replies else None,
        }
        return await self._send_instagram(to, payload, idempotency_key, timeout)

    async def send_instagram_media(
        self,
        *,
        to: str,
        type: MediaType,
        url: str,
        idempotency_key: str | None = None,
        timeout: Timeout | None = None,
    ) -> SendResult | ChannelSendResult:
        """Send an image, video, audio clip or file from an https link."""
        return await self._send_instagram(to, {"type": type, "url": url}, idempotency_key, timeout)

    async def send_instagram_cards(
        self,
        *,
        to: str,
        cards: Sequence[Card],
        idempotency_key: str | None = None,
        timeout: Timeout | None = None,
    ) -> SendResult | ChannelSendResult:
        """Send 1 to 10 cards."""
        payload = {"type": "cards", "cards": list(cards)}
        return await self._send_instagram(to, payload, idempotency_key, timeout)

    async def send_instagram_reaction(
        self,
        *,
        to: str,
        message_id: str,
        emoji: str,
        idempotency_key: str | None = None,
        timeout: Timeout | None = None,
    ) -> SendResult | ChannelSendResult:
        """React to a message. An empty ``emoji`` takes the reaction away."""
        payload = {"type": "reaction", "message_id": message_id, "emoji": emoji}
        return await self._send_instagram(to, payload, idempotency_key, timeout)

    async def get(self, message_id: str, *, timeout: Timeout | None = None) -> Message:
        """Get one message, with its latest status."""
        path = f"/v1/messages/{path_segment(message_id)}"
        return Message.from_dict(
            await self._transport.request(Request("GET", path, timeout=timeout))
        )

    async def list(
        self,
        *,
        status: MessageStatus | str | None = None,
        channel: Channel | None = None,
        phone: str | None = None,
        number: str | None = None,
        campaign_id: str | None = None,
        request_id: str | None = None,
        direction: Literal["outbound", "inbound"] | None = None,
        kind: Literal["otp"] | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        test: bool | None = None,
        sandbox: Literal["exclude", "include", "only"] | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        timeout: Timeout | None = None,
    ) -> AsyncPage[Message]:
        """List messages. ``limit`` is the page size, up to 200."""
        params = {
            "status": status.value if isinstance(status, MessageStatus) else status,
            "channel": channel,
            "phone": phone,
            "number": number,
            "campaign_id": campaign_id,
            "request_id": request_id,
            "direction": direction,
            "kind": kind,
            "since": since,
            "until": until,
            "test": test,
            "sandbox": sandbox,
            "limit": limit,
            "cursor": cursor,
        }
        request = Request("GET", "/v1/messages", params=params, timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, Message)

    async def templates(self, *, timeout: Timeout | None = None) -> AsyncPage[Template]:
        """The WhatsApp templates a send may name."""
        request = Request("GET", "/v1/messages/templates", timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, Template)

    async def held(
        self,
        *,
        status: HeldStatus | None = None,
        campaign_id: str | None = None,
        limit: int | None = None,
        timeout: Timeout | None = None,
    ) -> AsyncPage[HeldMessage]:
        """SMS held for review by Ghala, newest first, with the reasons.

        A held message is sent and charged only once approved; a rejected one
        never is. ``status`` defaults to the ones still held; ``"ALL"`` lists every one.
        """
        params = {"status": status, "campaign_id": campaign_id, "limit": limit}
        request = Request("GET", "/v1/messages/held", params=params, timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, HeldMessage)

    async def _send_instagram(
        self,
        to: str,
        payload: dict[str, Any],
        idempotency_key: str | None,
        timeout: Timeout | None,
    ) -> SendResult | ChannelSendResult:
        body = {"channel": "instagram", "to": [to], **payload}
        return parse_send_result(await self._send(body, idempotency_key, timeout))

    async def _send(
        self, payload: dict[str, Any], idempotency_key: str | None, timeout: Timeout | None
    ) -> Any:
        return await self._transport.request(
            Request(
                "POST",
                "/v1/messages",
                json=clean(payload),
                idempotency_key=new_idempotency_key(idempotency_key),
                timeout=timeout,
            )
        )
