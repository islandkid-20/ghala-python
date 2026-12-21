"""Request building, error parsing and retry rules shared by both clients.

Nothing here performs I/O, so the sync and async clients cannot disagree.
"""

from __future__ import annotations

import logging
import os
import platform
import random
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from ._exceptions import (
    APIConnectionError,
    APIResponseError,
    APIStatusError,
    APITimeoutError,
    GhalaError,
    status_error_class,
)
from ._version import __version__

logger = logging.getLogger("ghala")
logger.addHandler(logging.NullHandler())

DEFAULT_BASE_URL = "https://api.ghala.io"
DEFAULT_TIMEOUT = httpx.Timeout(30.0, connect=5.0)
DEFAULT_LIMITS = httpx.Limits(
    max_connections=100, max_keepalive_connections=20, keepalive_expiry=30.0
)
MAX_RECIPIENTS = 1000
USER_AGENT = f"ghala-python/{__version__} python/{platform.python_version()}"

Timeout = float | httpx.Timeout

# Failures that happen before any byte of the request is written.
_NEVER_SENT = (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """How the client repeats requests that are safe to repeat.

    A ``Retry-After`` longer than ``max_retry_after`` is raised straight away
    rather than blocking the caller.
    """

    max_retries: int = 2
    initial_delay: float = 0.5
    max_delay: float = 8.0
    max_retry_after: float = 60.0

    def __post_init__(self) -> None:
        if self.max_retries < 0:
            raise ValueError("max_retries must be 0 or more")
        if min(self.initial_delay, self.max_delay, self.max_retry_after) < 0:
            raise ValueError("retry delays must be 0 or more")

    def backoff(self, attempt: int) -> float:
        # Jitter keeps many workers from retrying in step.
        delay = min(self.max_delay, self.initial_delay * 2.0 ** min(attempt, 30))
        return delay * random.uniform(0.5, 1.0)  # noqa: S311


@dataclass(frozen=True, slots=True)
class Request:
    method: str
    path: str
    params: Mapping[str, Any] | None = None
    json: Any = None
    idempotency_key: str | None = None
    timeout: Timeout | None = None
    # Ghala documents the endpoint as idempotent: a repeat changes nothing more.
    idempotent: bool = False
    # A non-JSON body, such as a CSV file, sent as-is with this content type.
    content: bytes | None = None
    content_type: str | None = None

    @property
    def repeatable(self) -> bool:
        """Whether repeating it cannot have a second effect."""
        return self.method == "GET" or self.idempotent or self.idempotency_key is not None


@dataclass(frozen=True, slots=True)
class Config:
    api_key: str = field(repr=False)
    base_url: str
    timeout: Timeout
    retry: RetryPolicy

    @classmethod
    def create(
        cls,
        api_key: str | None,
        base_url: str | None,
        timeout: Timeout,
        retry: RetryPolicy | None,
    ) -> Config:
        key = (api_key if api_key is not None else os.environ.get("GHALA_API_KEY", "")).strip()
        if not key:
            raise GhalaError("No API key. Pass api_key=... or set GHALA_API_KEY.")
        if not key.isascii() or not key.isprintable() or " " in key:
            raise GhalaError("The API key contains characters that a key never has.")
        url = (base_url or DEFAULT_BASE_URL).rstrip("/")
        parts = urlsplit(url)
        local = parts.hostname in {"localhost", "127.0.0.1", "::1"}
        if not parts.hostname or not (
            parts.scheme == "https" or (parts.scheme == "http" and local)
        ):
            raise GhalaError("base_url must be an https:// address, so the key stays private.")
        return cls(api_key=key, base_url=url, timeout=timeout, retry=retry or RetryPolicy())


def request_arguments(config: Config, request: Request) -> dict[str, Any]:
    """Arguments for ``httpx.Client.request``."""
    headers = {
        "Authorization": f"Bearer {config.api_key}",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if request.idempotency_key is not None:
        headers["Idempotency-Key"] = request.idempotency_key
    arguments: dict[str, Any] = {
        "method": request.method,
        "url": config.base_url + request.path,
        "headers": headers,
        "timeout": config.timeout if request.timeout is None else request.timeout,
        "follow_redirects": False,
    }
    if request.params:
        arguments["params"] = clean(request.params)
    if request.json is not None:
        arguments["json"] = request.json
    if request.content is not None:
        headers["Content-Type"] = request.content_type or "application/octet-stream"
        arguments["content"] = request.content
    return arguments


def decode(response: httpx.Response, request: Request) -> Any:
    if response.status_code == 204 or not response.content:
        return None
    try:
        return response.json()
    except ValueError as exc:
        raise APIResponseError(
            f"Ghala answered HTTP {response.status_code} with a body that is not JSON",
            idempotency_key=request.idempotency_key,
        ) from exc


def connection_error(exc: httpx.RequestError, request: Request) -> APIConnectionError:
    cls = APITimeoutError if isinstance(exc, httpx.TimeoutException) else APIConnectionError
    what = "timed out" if cls is APITimeoutError else "failed"
    return cls(
        f"{request.method} {request.path} {what}: {type(exc).__name__}",
        idempotency_key=request.idempotency_key,
    )


def status_error(response: httpx.Response, request: Request) -> APIStatusError:
    try:
        body: Any = response.json()
    except ValueError:
        body = None
    top: dict[str, Any] = body if isinstance(body, dict) else {}
    nested = top.get("error")
    detail: dict[str, Any] = nested if isinstance(nested, dict) else {}
    code = _text(detail.get("code")) or _text(top.get("code"))
    retryable = detail.get("retryable", top.get("retryable"))
    message = (
        _text(detail.get("reason"))
        or _text(top.get("message"))
        or response.reason_phrase
        or "Request failed"
    )
    return status_error_class(response.status_code, code)(
        message,
        status_code=response.status_code,
        code=code,
        type=_text(detail.get("type")),
        field=_text(detail.get("field")),
        resource=_text(detail.get("resource")),
        retryable=retryable if isinstance(retryable, bool) else None,
        retry_after=_retry_after(response.headers.get("Retry-After"), top.get("retry_after")),
        request_id=_text(detail.get("request_id")) or response.headers.get("X-Request-Id"),
        idempotency_key=request.idempotency_key,
        body=body,
    )


def delay_after_exception(
    policy: RetryPolicy, request: Request, attempt: int, exc: httpx.RequestError
) -> float | None:
    """Seconds to wait before repeating, or None to give up."""
    if attempt >= policy.max_retries or not isinstance(exc, httpx.TransportError):
        return None
    if isinstance(exc, httpx.UnsupportedProtocol):
        return None
    if request.repeatable or isinstance(exc, _NEVER_SENT):
        return policy.backoff(attempt)
    return None


def delay_after_response(
    policy: RetryPolicy,
    request: Request,
    attempt: int,
    response: httpx.Response,
    error: APIStatusError,
) -> float | None:
    """Seconds to wait before repeating, or None to give up."""
    if attempt >= policy.max_retries:
        return None
    if response.headers.get("Idempotency-Replayed", "").lower() == "true":
        return None  # The stored answer will not change.
    status = error.status_code
    if status == 429:
        # Other 429s (OTP limits, sandbox caps) are for the caller to handle:
        # waiting them out here would hang a sign-in page.
        retry = error.code in (None, "rate_limited")
    elif status == 409:
        retry = error.code == "idempotency_in_progress" and request.repeatable
    elif status >= 500:
        retry = request.repeatable and error.retryable is not False
    else:
        retry = False
    if not retry:
        return None
    if error.retry_after is None:
        return policy.backoff(attempt)
    return error.retry_after if error.retry_after <= policy.max_retry_after else None


def new_idempotency_key(key: str | None) -> str:
    if key is None:
        return str(uuid.uuid4())
    if not 1 <= len(key) <= 255 or not all("!" <= char <= "~" for char in key):
        raise ValueError("idempotency_key must be 1 to 255 visible ASCII characters")
    return key


def recipients(to: str | Iterable[str]) -> list[str]:
    numbers = [to] if isinstance(to, str) else list(to)
    if not numbers:
        raise ValueError("to must name at least one recipient")
    if len(numbers) > MAX_RECIPIENTS:
        raise ValueError(f"to takes at most {MAX_RECIPIENTS} recipients per send")
    return numbers


def path_segment(value: str) -> str:
    if not value or value in {".", ".."}:
        raise ValueError("an id must not be empty")
    return quote(value, safe="")


def clean(values: Mapping[str, Any]) -> dict[str, Any]:
    """Drop unset values and format datetimes and dates (query strings and JSON)."""
    return {key: _query_value(value) for key, value in values.items() if value is not None}


def _query_value(value: Any) -> Any:
    if isinstance(value, datetime):
        return timestamp(value)
    if isinstance(value, date):
        return value.isoformat()
    return value


def timestamp(value: datetime) -> str:
    if value.tzinfo is None:
        raise ValueError("datetimes must be timezone-aware, such as datetime.now(timezone.utc)")
    return value.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value else None


def _retry_after(header: str | None, body: Any) -> float | None:
    if header:
        if header.strip().isdecimal():
            return float(header)
        try:
            when = parsedate_to_datetime(header)
        except ValueError:
            pass
        else:
            if when.tzinfo is None:
                when = when.replace(tzinfo=timezone.utc)
            return max(0.0, (when - datetime.now(timezone.utc)).total_seconds())
    if isinstance(body, (int, float)) and not isinstance(body, bool) and body >= 0:
        return float(body)
    return None
