from __future__ import annotations

import asyncio
import inspect
import logging
from typing import Any

import httpx
import pytest

from ghala import AsyncGhala, Ghala, GhalaError

from .conftest import KEY, Client, Server


def test_key_comes_from_the_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    with pytest.raises(GhalaError, match="GHALA_API_KEY"):
        Ghala()
    monkeypatch.setenv("GHALA_API_KEY", f" {KEY}\n")
    with Ghala() as client:
        assert client.is_test
        assert "secret" not in repr(client)
        assert "secret" not in repr(client._config)
    assert not Ghala("ghala_live_x").is_test


@pytest.mark.parametrize("key", ["", "two words", "clé", "a\nb"])
def test_bad_keys(key: str) -> None:
    with pytest.raises(GhalaError):
        Ghala(key)


def test_base_url_must_protect_the_key() -> None:
    for url in ("http://api.ghala.io", "ftp://x", "api.ghala.io", "http://localhost.evil.tz"):
        with pytest.raises(GhalaError, match="https"):
            Ghala(KEY, base_url=url)
    Ghala(KEY, base_url="http://localhost:8000/")


def test_closing() -> None:
    client = Ghala(KEY)
    http = client._transport._client
    client.close()
    assert http.is_closed

    async def run() -> None:
        async with AsyncGhala(KEY) as owned:
            pass
        assert owned._transport._client.is_closed
        async with httpx.AsyncClient() as shared:
            async with AsyncGhala(KEY, http_client=shared):
                pass
            assert not shared.is_closed

    asyncio.run(run())


def test_timeouts(call: Client, server: Server) -> None:
    server.add(200, {})
    call(lambda c: c.wallet.get(timeout=3))
    assert server.last.extensions["timeout"]["read"] == 3
    server.add(200, {})
    call(lambda c: c.wallet.get())
    assert server.last.extensions["timeout"] == {"connect": 5, "read": 30, "write": 30, "pool": 30}


def test_logs_hold_no_secrets(
    call: Client, server: Server, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.DEBUG, logger="ghala")
    server.fail(httpx.ConnectError("down"))
    server.add(200, {"data": []})
    call(lambda c: c.messages.list(phone="255712345678"))
    text = "\n".join(record.getMessage() for record in caplog.records if record.name == "ghala")
    assert "GET /v1/messages: ConnectError, retry 1 of 2" in text
    assert "255712345678" not in text
    assert "secret" not in text


def test_pagination_walks_every_page(server: Server) -> None:
    pages = [
        {"data": [{"id": "1"}, {"id": "2"}], "next_cursor": "c2", "has_more": True},
        {"data": [], "next_cursor": "c3", "has_more": True},
        {"data": [{"id": "3"}], "has_more": False},
    ]

    def load() -> None:
        for page in pages:
            server.add(200, page)

    load()
    with httpx.Client(transport=httpx.MockTransport(server)) as http:
        page = Ghala(KEY, http_client=http).messages.list(limit=2)
        assert repr(page) == "<Page items=2 has_more=True>"
        assert len(server.requests) == 1
        assert [message.id for message in page] == ["1", "2", "3"]
    assert dict(server.last.url.params) == {"limit": "2", "cursor": "c3"}

    async def run() -> list[str]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(server)) as http:
            page = await AsyncGhala(KEY, http_client=http).messages.list(limit=2)
            return [message.id async for message in page]

    load()
    assert asyncio.run(run()) == ["1", "2", "3"]


def test_pagination_stops_on_a_repeated_cursor(server: Server) -> None:
    for _ in range(2):
        server.add(200, {"data": [{"id": "1"}], "next_cursor": "same"})
    with httpx.Client(transport=httpx.MockTransport(server)) as http:
        assert len(list(Ghala(KEY, http_client=http).messages.list())) == 2


def test_both_clients_offer_the_same_methods() -> None:
    def surface(client: Any) -> dict[str, list[str]]:
        return {
            f"{name}.{method}": list(inspect.signature(function).parameters)
            for name in ("messages", "otp", "senders", "sender_ids", "wallet")
            for method, function in inspect.getmembers(getattr(client, name), callable)
            if not method.startswith("_")
        }

    assert surface(Ghala(KEY)) == surface(AsyncGhala(KEY))
