from __future__ import annotations

import hashlib
import hmac
import json
import time
from typing import Any

import pytest

from ghala import Webhook, WebhookVerificationError

SECRET = "whsec_test"
BODY = json.dumps(
    {
        "event": "message.received",
        "occurred_at": "2026-08-06T09:14:22.104Z",
        "data": {"id": "m1", "status": "received", "from": "255700000009", "body": "Habari"},
    }
).encode()


def headers(body: bytes = BODY, secret: str = SECRET, at: int | None = None) -> dict[str, str]:
    stamp = str(int(time.time()) if at is None else at)
    digest = hmac.new(secret.encode(), stamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return {
        "X-Ghala-Timestamp": stamp,
        "X-Ghala-Signature": f"sha256={digest}",
        "X-Ghala-Delivery": "d1",
    }


def test_parse() -> None:
    event = Webhook(SECRET).parse(BODY, headers())
    assert (event.event, event.delivery_id) == ("message.received", "d1")
    assert event.occurred_at is not None
    assert event.message is not None
    assert (event.message.from_, event.message.body) == ("255700000009", "Habari")


def test_known_signature(monkeypatch: pytest.MonkeyPatch) -> None:
    # Computed apart from the SDK: printf '1764352602.{}' | openssl dgst -sha256 -hmac whsec_test
    monkeypatch.setattr("ghala.webhooks.time.time", lambda: 1764352602)
    known = "sha256=4fa14ba6415c6886eebc7eae2de23314183c225c7ff6352dcc831381ab2a5a01"
    Webhook(SECRET).verify(b"{}", {"x-ghala-timestamp": "1764352602", "x-ghala-signature": known})


def test_other_events_have_no_message() -> None:
    body = b'{"event": "wallet.topped_up", "data": {"amount_minor": 5}}'
    event = Webhook(SECRET).parse(body, headers(body))
    assert event.message is None
    assert event.data == {"amount_minor": 5}


def test_secret_rotation() -> None:
    Webhook(["whsec_new", SECRET]).verify(BODY, headers())


@pytest.mark.parametrize(
    "bad",
    [
        {},
        headers(secret="whsec_other"),
        headers(at=int(time.time()) - 301),
        headers(at=int(time.time()) + 400),
        {**headers(), "X-Ghala-Signature": ""},
        {**headers(), "X-Ghala-Signature": "sha256=é"},
        {**headers(), "X-Ghala-Timestamp": "²"},
        {**headers(), "X-Ghala-Timestamp": "9" * 5000},
    ],
)
def test_rejects(bad: dict[str, str]) -> None:
    with pytest.raises(WebhookVerificationError):
        Webhook(SECRET).parse(BODY, bad)


def test_rejects_a_changed_body() -> None:
    with pytest.raises(WebhookVerificationError, match="match"):
        Webhook(SECRET).verify(BODY + b" ", headers())


@pytest.mark.parametrize("body", [b"nope", b"[]", b'{"event": 1}', b"\xff"])
def test_rejects_signed_nonsense(body: bytes) -> None:
    with pytest.raises(WebhookVerificationError):
        Webhook(SECRET).parse(body, headers(body))


def test_misuse() -> None:
    text: Any = BODY.decode()
    with pytest.raises(TypeError, match="raw"):
        Webhook(SECRET).verify(text, headers())
    empty: tuple[str | list[str], ...] = ("", [])
    for secret in empty:
        with pytest.raises(ValueError, match="secret"):
            Webhook(secret)
    with pytest.raises(ValueError, match="tolerance"):
        Webhook(SECRET, tolerance=0)
