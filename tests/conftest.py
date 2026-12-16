from __future__ import annotations

import asyncio
import inspect
import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from ghala import AsyncGhala, Ghala, RetryPolicy

Handler = Callable[[httpx.Request], httpx.Response]
KEY = "ghala_test_example_secret"


class Server:
    """Plays queued answers and records the requests. Nothing leaves the process."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.answers: list[httpx.Response | Exception] = []

    def add(
        self, status: int = 200, body: Any = None, headers: dict[str, str] | None = None
    ) -> None:
        self.answers.append(httpx.Response(status, json=body, headers=headers))

    def fail(self, error: Exception) -> None:
        self.answers.append(error)

    def error(self, status: int, code: str, *, headers: Any = None, **extra: Any) -> None:
        detail = {"code": code, "reason": f"about {code}", "request_id": "req_1", **extra}
        self.add(status, {"code": code, "message": "top", "error": detail}, headers)

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    @property
    def last(self) -> httpx.Request:
        return self.requests[-1]

    @property
    def sent(self) -> Any:
        return json.loads(self.last.content)


class Client:
    """Runs the same test against the sync or the async client."""

    def __init__(self, server: Server, kind: str) -> None:
        self.server = server
        self.kind = kind

    def __call__(self, use: Callable[[Any], Any], **options: Any) -> Any:
        options.setdefault("retry", RetryPolicy(initial_delay=0))
        transport = httpx.MockTransport(self.server)
        if self.kind == "sync":
            with httpx.Client(transport=transport) as http:
                return use(Ghala(KEY, http_client=http, **options))

        async def run() -> Any:
            async with httpx.AsyncClient(transport=transport) as http:
                result = use(AsyncGhala(KEY, http_client=http, **options))
                return await result if inspect.isawaitable(result) else result

        return asyncio.run(run())


@pytest.fixture
def server() -> Server:
    return Server()


@pytest.fixture(params=["sync", "async"])
def call(request: pytest.FixtureRequest, server: Server) -> Client:
    return Client(server, request.param)


@pytest.fixture(autouse=True)
def sleeps(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    waits: list[float] = []

    async def asleep(delay: float) -> None:
        waits.append(delay)

    monkeypatch.setattr("ghala._sync.transport.time.sleep", waits.append)
    monkeypatch.setattr("ghala._async.transport.asyncio.sleep", asleep)
    monkeypatch.delenv("GHALA_API_KEY", raising=False)
    return waits
