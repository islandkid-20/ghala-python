from __future__ import annotations

import pickle
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from typing import Any

import httpx
import pytest

import ghala
from ghala import RetryPolicy

from .conftest import Client, Server

SENT = {"status": "sent", "messages": [], "charged_minor": 0}


def send(client: Any) -> Any:
    return client.messages.send_sms(sender="A", to="1", text="x")


def verify(client: Any) -> Any:
    return client.otp.verify(otp_id="o1", code="123456")


def get(client: Any) -> Any:
    return client.wallet.get()


@pytest.mark.parametrize(
    ("status", "code", "cls"),
    [
        (400, "missing_field", ghala.BadRequestError),
        (401, "unauthorized", ghala.AuthenticationError),
        (402, "insufficient_funds", ghala.InsufficientFundsError),
        (403, "insufficient_scope", ghala.PermissionDeniedError),
        (404, "not_found", ghala.NotFoundError),
        (409, "outside_messaging_window", ghala.ConflictError),
        (413, "too_large", ghala.APIStatusError),
        (422, "other", ghala.UnprocessableEntityError),
        (429, "sandbox_cap_reached", ghala.RateLimitError),
        (302, "moved", ghala.APIStatusError),
    ],
)
def test_errors_map_and_are_not_retried(
    call: Client, server: Server, status: int, code: str, cls: type[ghala.APIStatusError]
) -> None:
    server.error(status, code, field="to", retryable=False)
    with pytest.raises(cls) as caught:
        call(send)
    error = caught.value
    assert type(error) is cls
    assert (error.status_code, error.code, error.field) == (status, code, "to")
    assert error.request_id == "req_1"
    assert error.idempotency_key == server.last.headers["Idempotency-Key"]
    assert str(error) == f"about {code} (HTTP {status}, {code}, field=to, request_id=req_1)"
    assert len(server.requests) == 1


def test_invalid_code(call: Client, server: Server) -> None:
    server.add(422, {"code": "invalid_code", "error": {}, "attempts_left": 4})
    with pytest.raises(ghala.InvalidCodeError) as caught:
        call(verify)
    assert caught.value.attempts_left == 4


def test_errors_survive_pickling(call: Client, server: Server) -> None:
    server.error(402, "insufficient_funds")
    with pytest.raises(ghala.InsufficientFundsError) as caught:
        call(send)
    copy = pickle.loads(pickle.dumps(caught.value))  # noqa: S301
    assert type(copy) is ghala.InsufficientFundsError
    assert (str(copy), copy.code) == (str(caught.value), "insufficient_funds")


def test_errors_without_json(call: Client, server: Server) -> None:
    server.answers = [httpx.Response(502, text="<html>") for _ in range(3)]
    with pytest.raises(ghala.ServerError, match=r"Bad Gateway \(HTTP 502\)"):
        call(get)
    assert len(server.requests) == 3


@pytest.mark.parametrize(
    "failure",
    [httpx.ReadTimeout("slow"), httpx.ConnectError("down"), httpx.RemoteProtocolError("cut")],
)
def test_a_retried_send_keeps_its_key(call: Client, server: Server, failure: Exception) -> None:
    server.fail(failure)
    server.add(201, SENT)
    call(send)
    keys = {request.headers["Idempotency-Key"] for request in server.requests}
    assert (len(server.requests), len(keys)) == (2, 1)


def test_timeout_reports_the_key(call: Client, server: Server) -> None:
    for _ in range(3):
        server.fail(httpx.ReadTimeout("slow"))
    with pytest.raises(ghala.APITimeoutError) as caught:
        call(send)
    assert caught.value.idempotency_key == server.last.headers["Idempotency-Key"]


def test_a_code_check_is_not_repeated_once_sent(call: Client, server: Server) -> None:
    server.fail(httpx.ReadTimeout("slow"))
    with pytest.raises(ghala.APITimeoutError):
        call(verify)
    server.error(503, "unavailable", retryable=True)
    with pytest.raises(ghala.ServerError):
        call(verify)
    assert len(server.requests) == 2


def test_a_code_check_is_repeated_when_it_never_left(call: Client, server: Server) -> None:
    server.fail(httpx.ConnectError("down"))
    server.error(429, "rate_limited", retryable=True)
    server.add(200, {"verified": True})
    assert call(verify).verified


def test_retry_after_is_honoured(call: Client, server: Server, sleeps: list[float]) -> None:
    server.error(429, "rate_limited", headers={"Retry-After": "7"})
    server.add(200, {})
    call(get)
    assert sleeps == [7.0]


def test_long_waits_are_left_to_the_caller(
    call: Client, server: Server, sleeps: list[float]
) -> None:
    server.error(429, "rate_limited", headers={"Retry-After": "3600"})
    with pytest.raises(ghala.RateLimitError) as caught:
        call(get)
    assert caught.value.retry_after == 3600
    assert not sleeps


def test_retry_after_other_forms(call: Client, server: Server) -> None:
    soon = format_datetime(datetime.now(timezone.utc) + timedelta(hours=2), usegmt=True)
    cases: list[tuple[dict[str, str], dict[str, Any], float, float]] = [
        ({"Retry-After": soon}, {}, 7100, 7200),
        ({"Retry-After": "garbage"}, {"retry_after": 9}, 9, 9),
    ]
    for headers, body, low, high in cases:
        server.add(429, {"code": "resend_too_soon", **body}, headers)
        with pytest.raises(ghala.RateLimitError) as caught:
            call(verify)
        wait = caught.value.retry_after
        assert wait is not None
        assert low <= wait <= high

    server.add(429, {"code": "resend_too_soon", "retry_after": True})
    with pytest.raises(ghala.RateLimitError) as caught:
        call(verify)
    assert caught.value.retry_after is None


def test_replayed_failures_are_final(call: Client, server: Server) -> None:
    server.error(503, "provider_unavailable", retryable=True)
    server.error(
        503, "provider_unavailable", retryable=True, headers={"Idempotency-Replayed": "true"}
    )
    with pytest.raises(ghala.ServerError):
        call(send)
    assert len(server.requests) == 2


def test_a_send_in_progress_is_waited_for(call: Client, server: Server) -> None:
    server.error(409, "idempotency_in_progress", retryable=True)
    server.add(201, SENT)
    call(send)
    assert len(server.requests) == 2


def test_refused_by_the_network_is_not_retried(call: Client, server: Server) -> None:
    server.error(502, "provider_rejected", retryable=False)
    with pytest.raises(ghala.ServerError):
        call(send)
    assert len(server.requests) == 1


def test_retries_can_be_turned_off(call: Client, server: Server) -> None:
    server.fail(httpx.ConnectError("down"))
    with pytest.raises(ghala.APIConnectionError):
        call(get, retry=RetryPolicy(max_retries=0))


def test_unusual_transport_failures(call: Client, server: Server) -> None:
    for error in (httpx.UnsupportedProtocol("x"), httpx.DecodingError("x")):
        server.fail(error)
        with pytest.raises(ghala.APIConnectionError):
            call(get)


def test_success_without_json(call: Client, server: Server) -> None:
    server.answers = [httpx.Response(201, text="OK")]
    with pytest.raises(ghala.APIResponseError) as caught:
        call(send)
    assert caught.value.idempotency_key
    assert len(server.requests) == 1


def test_backoff_grows_and_is_capped() -> None:
    policy = RetryPolicy(initial_delay=1, max_delay=4)
    for attempt, ceiling in enumerate((1, 2, 4, 4)):
        assert ceiling / 2 <= policy.backoff(attempt) <= ceiling
    assert policy.backoff(10_000) <= 4


@pytest.mark.parametrize("options", [{"max_retries": -1}, {"max_delay": -1}])
def test_retry_policy_is_checked(options: dict[str, Any]) -> None:
    with pytest.raises(ValueError, match="or more"):
        RetryPolicy(**options)
