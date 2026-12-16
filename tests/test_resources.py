from __future__ import annotations

from datetime import datetime, timedelta, timezone
from functools import partial
from typing import Any

import pytest

from ghala import MessageStatus
from ghala.types import ChannelSendResult, SendResult

from .conftest import KEY, Client, Server

MESSAGE: dict[str, Any] = {
    "id": "m1",
    "phone": "255712345678",
    "body": "Habari",
    "content": {"type": "text", "text": "Habari"},
    "parts": 1,
    "from": "ACME",
    "channel": "sms",
    "status": "sent",
    "price_minor": 2000,
    "submitted_at": "2026-11-30T09:15:01Z",
    "delivered_at": None,
    "created_at": "2026-11-30T09:15:00.1234567Z",
    "test": False,
    "direction": "outbound",
}
SENT: dict[str, Any] = {
    "job_id": "job_1",
    "status": "sent",
    "messages": [MESSAGE],
    "invalid": ["12"],
    "suppressed": [],
    "parts": 1,
    "charged_minor": 2000,
}
CHANNEL_SENT = {
    "status": "sent",
    "channel": "instagram",
    "messages": [{"id": "c1", "content": "Hi", "status": "sent", "direction": "outbound"}],
}


def _on_messages(send: Any, client: Any) -> Any:
    return send(client.messages)


def _get(message_id: str, client: Any) -> Any:
    return client.messages.get(message_id)


def test_send_sms(call: Client, server: Server) -> None:
    server.add(201, SENT)
    result = call(
        lambda c: c.messages.send_sms(
            sender="ACME", to="0712345678", text="Habari", idempotency_key="order-1"
        )
    )
    assert server.last.method == "POST"
    assert str(server.last.url) == "https://api.ghala.io/v1/messages"
    assert server.last.headers["Authorization"] == f"Bearer {KEY}"
    assert server.last.headers["Idempotency-Key"] == "order-1"
    assert server.last.headers["User-Agent"].startswith("ghala-python/")
    assert server.sent == {
        "channel": "sms",
        "from": "ACME",
        "to": ["0712345678"],
        "type": "text",
        "text": "Habari",
    }
    assert isinstance(result, SendResult)
    assert result.invalid == ("12",)
    message = result.messages[0]
    assert message.from_ == "ACME"
    assert message.status == MessageStatus.SENT
    assert not message.is_final
    assert message.content is not None
    assert message.content.text == "Habari"
    assert message.created_at == datetime(2026, 11, 30, 9, 15, 0, 123456, tzinfo=timezone.utc)


def test_message_text_stays_out_of_repr(call: Client, server: Server) -> None:
    server.add(201, SENT)
    result = call(lambda c: c.messages.send_sms(sender="A", to=["1"], text="x"))
    assert "Habari" not in repr(result)


def test_sends_get_distinct_generated_keys(call: Client, server: Server) -> None:
    for _ in range(2):
        server.add(201, SENT)
        call(lambda c: c.messages.send_sms(sender="A", to=["1"], text="x"))
    first, second = (request.headers["Idempotency-Key"] for request in server.requests)
    assert first != second


def test_recipients_take_any_iterable(call: Client, server: Server) -> None:
    server.add(201, SENT)
    call(lambda c: c.messages.send_sms(sender="A", to=(n for n in ("1", "2")), text="x"))
    assert server.sent["to"] == ["1", "2"]


@pytest.mark.parametrize("to", [[], ["1"] * 1001])
def test_recipient_count_is_checked_before_sending(
    call: Client, server: Server, to: list[str]
) -> None:
    with pytest.raises(ValueError, match="recipient"):
        call(lambda c: c.messages.send_sms(sender="A", to=to, text="x"))
    assert not server.requests


@pytest.mark.parametrize("key", ["", "has space", "x" * 256, "clé"])
def test_bad_idempotency_keys(call: Client, server: Server, key: str) -> None:
    with pytest.raises(ValueError, match="idempotency_key"):
        call(lambda c: c.messages.send_sms(sender="A", to="1", text="x", idempotency_key=key))
    assert not server.requests


def test_whatsapp_template(call: Client, server: Server) -> None:
    server.add(201, SENT)
    call(
        lambda c: c.messages.send_whatsapp_template(
            to="0712345678", template="order_update", params=("Amani", "1042")
        )
    )
    assert server.sent == {
        "channel": "whatsapp",
        "to": ["0712345678"],
        "type": "template",
        "template": {"name": "order_update", "params": ["Amani", "1042"]},
    }
    with pytest.raises(TypeError, match="params"):
        call(lambda c: c.messages.send_whatsapp_template(to="1", template="t", params="Amani"))


@pytest.mark.parametrize(("body", "kind"), [(SENT, SendResult), (CHANNEL_SENT, ChannelSendResult)])
def test_whatsapp_text_reads_either_answer(
    call: Client, server: Server, body: Any, kind: type
) -> None:
    server.add(201, body)
    result = call(lambda c: c.messages.send_whatsapp_text(to="0712345678", text="Hi"))
    assert isinstance(result, kind)
    assert result.messages[0].status == "sent"  # type: ignore[attr-defined]


def test_instagram(call: Client, server: Server) -> None:
    replies = [{"title": "Small", "payload": "S"}]
    cards = [{"title": "Shoes"}]
    cases: list[tuple[Any, dict[str, Any]]] = [
        (lambda m: m.send_instagram_text(to="9", text="Hi"), {"type": "text", "text": "Hi"}),
        (
            lambda m: m.send_instagram_text(to="9", text="Size?", quick_replies=replies),
            {"type": "quick_replies", "text": "Size?", "quick_replies": replies},
        ),
        (
            lambda m: m.send_instagram_media(to="9", type="image", url="https://x.tz/a.png"),
            {"type": "image", "url": "https://x.tz/a.png"},
        ),
        (
            lambda m: m.send_instagram_cards(to="9", cards=cards),
            {"type": "cards", "cards": cards},
        ),
        (
            lambda m: m.send_instagram_reaction(to="9", message_id="m", emoji=""),
            {"type": "reaction", "message_id": "m", "emoji": ""},
        ),
    ]
    for send, expected in cases:
        server.add(201, CHANNEL_SENT)
        result = call(partial(_on_messages, send))
        assert isinstance(result, ChannelSendResult)
        assert server.sent == {"channel": "instagram", "to": ["9"], **expected}


def test_get_message_escapes_the_id(call: Client, server: Server) -> None:
    server.add(200, {**MESSAGE, "status": "delivered"})
    assert call(lambda c: c.messages.get("a/../b?x")).is_final
    assert server.last.url.raw_path == b"/v1/messages/a%2F..%2Fb%3Fx"
    for bad in ("", ".."):
        with pytest.raises(ValueError, match="id"):
            call(partial(_get, bad))


def test_list_filters(call: Client, server: Server) -> None:
    server.add(200, {"data": [], "has_more": False})
    east_africa = timezone(timedelta(hours=3))
    call(
        lambda c: c.messages.list(
            status=MessageStatus.FAILED,
            since=datetime(2026, 12, 1, 3, tzinfo=east_africa),
            test=True,
            limit=10,
        )
    )
    assert dict(server.last.url.params) == {
        "status": "failed",
        "since": "2026-12-01T00:00:00Z",
        "test": "true",
        "limit": "10",
    }
    with pytest.raises(ValueError, match="timezone"):
        call(lambda c: c.messages.list(since=datetime(2026, 12, 1)))


def test_otp(call: Client, server: Server) -> None:
    sent = {
        "otp_id": "o1",
        "expires_at": "2026-11-28T18:00:53.685841Z",
        "channels": [{"channel": "sms", "status": "queued"}],
    }
    server.add(201, sent)
    otp = call(lambda c: c.otp.send(identifier="0712345678", channels=["sms"], purpose="login"))
    assert otp.channels[0].status == "queued"
    assert server.sent == {"identifier": "0712345678", "channels": ["sms"], "purpose": "login"}
    assert "Idempotency-Key" in server.last.headers

    server.add(201, sent)
    call(lambda c: c.otp.resend(otp_id="o1"))
    assert server.sent == {"otp_id": "o1"}
    assert "Idempotency-Key" not in server.last.headers

    server.add(200, {"otp_id": "o1", "verified": True})
    assert call(lambda c: c.otp.verify(otp_id="o1", code="012345")).verified is True
    assert server.sent == {"otp_id": "o1", "code": "012345"}

    server.add(204)
    assert call(lambda c: c.otp.link()) is None

    server.add(200, {"data": [{"otp_id": "o1", "attempts": 2}], "has_more": False})
    assert call(lambda c: c.otp.list(status="pending")).data[0].attempts == 2

    server.add(200, {"sent": 3, "verified": 2})
    assert call(lambda c: c.otp.summary()).sent == 3


def test_otp_arguments_are_checked(call: Client, server: Server) -> None:
    with pytest.raises(ValueError, match="otp_id or identifier"):
        call(lambda c: c.otp.verify(code="123456"))
    with pytest.raises(TypeError, match="string"):
        call(lambda c: c.otp.verify(otp_id="o1", code=123456))
    with pytest.raises(TypeError, match="list"):
        call(lambda c: c.otp.send(identifier="1", channels="sms"))
    assert not server.requests


def test_account(call: Client, server: Server) -> None:
    server.add(200, {"data": [{"id": "ACME", "usable_for": ["otp"]}]})
    assert call(lambda c: c.senders.list(channel="sms")).data[0].usable_for == ("otp",)

    server.add(200, {"data": [{"id": "s1", "label": "ACME"}]})
    assert call(lambda c: c.sender_ids.list()).data[0].label == "ACME"

    server.add(200, {"id": "s1", "label": "ACME", "documents": [{"file_name": "a.pdf"}]})
    detail = call(lambda c: c.sender_ids.get("s1"))
    assert (detail.label, detail.documents[0].file_name, detail.notices) == ("ACME", "a.pdf", ())

    server.add(200, {"wallet": {"currency": "TZS", "available_minor": 500}, "sms_remaining": None})
    wallet = call(lambda c: c.wallet.get())
    assert (wallet.wallet.available_minor, wallet.sms_remaining) == (500, None)

    server.add(200, {"data": [{"kind": "charge", "amount_minor": -2000}]})
    assert call(lambda c: c.wallet.ledger(kind="charge")).data[0].amount_minor == -2000

    server.add(200, {"data": [{"name": "order_update", "params": 2}]})
    assert call(lambda c: c.messages.templates()).data[0].params == 2


def test_raw_request(call: Client, server: Server) -> None:
    server.add(200, {"data": []})
    assert call(lambda c: c.request("get", "/v1/contacts", params={"limit": 1})) == {"data": []}
    assert str(server.last.url) == "https://api.ghala.io/v1/contacts?limit=1"
    with pytest.raises(ValueError, match="path"):
        call(lambda c: c.request("GET", "https://evil.example/"))


def test_unexpected_shapes_never_raise(call: Client, server: Server) -> None:
    surprising: list[Any] = [
        {},
        [],
        {"messages": "no", "charged_minor": 1},
        {"messages": [{"status": "teleported", "created_at": "soon", "content": 3}], "new": 1},
    ]
    for body in surprising:
        server.add(201, body)
        result = call(lambda c: c.messages.send_sms(sender="A", to="1", text="x"))
        assert isinstance(result, SendResult)
    assert result.messages[0].status == "teleported"
    assert result.messages[0].created_at is None
    assert result.raw["new"] == 1
