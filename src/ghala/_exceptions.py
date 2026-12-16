"""Every exception the SDK raises. All of them derive from :class:`GhalaError`."""

from __future__ import annotations

from typing import Any


def _rebuild(cls: type[GhalaError], args: tuple[Any, ...], state: dict[str, Any]) -> GhalaError:
    error = cls.__new__(cls, *args)
    error.args = args
    error.__dict__.update(state)
    return error


class GhalaError(Exception):
    """Base class of every error raised by this package."""

    def __reduce__(self) -> tuple[Any, ...]:
        # Task queues such as Celery pickle exceptions; keyword-only
        # constructors would otherwise break on the way back.
        return _rebuild, (type(self), self.args, self.__dict__.copy())


class WebhookVerificationError(GhalaError):
    """A webhook request is not authentic, is too old, or is malformed."""


class APIError(GhalaError):
    """A request did not produce a usable answer.

    ``idempotency_key`` is the key the failed request carried, including one the
    SDK generated. Reuse it to repeat a send without sending it twice.
    """

    def __init__(self, message: str, *, idempotency_key: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.idempotency_key = idempotency_key


class APIConnectionError(APIError):
    """No answer was received. A send may still have reached Ghala."""


class APITimeoutError(APIConnectionError):
    """The request timed out. A send may still have reached Ghala."""


class APIResponseError(APIError):
    """Ghala reported success with a body that could not be read.

    The operation did happen, so do not repeat a send with a new key.
    """


class APIStatusError(APIError):
    """Ghala answered with an error. Branch on :attr:`code`, never on the text."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        code: str | None = None,
        type: str | None = None,
        field: str | None = None,
        resource: str | None = None,
        retryable: bool | None = None,
        retry_after: float | None = None,
        request_id: str | None = None,
        idempotency_key: str | None = None,
        body: Any = None,
    ) -> None:
        super().__init__(message, idempotency_key=idempotency_key)
        self.status_code = status_code
        self.code = code
        self.type = type
        self.field = field
        self.resource = resource
        self.retryable = retryable
        self.retry_after = retry_after
        self.request_id = request_id
        self.body = body

    def __str__(self) -> str:
        details = [f"HTTP {self.status_code}"]
        if self.code:
            details.append(self.code)
        if self.field:
            details.append(f"field={self.field}")
        if self.request_id:
            details.append(f"request_id={self.request_id}")
        return f"{self.message} ({', '.join(details)})"


class BadRequestError(APIStatusError):
    """400: the request is wrong; ``field`` names the input."""


class AuthenticationError(APIStatusError):
    """401: the API key is missing, unknown, revoked or expired."""


class InsufficientFundsError(APIStatusError):
    """402: the wallet cannot cover the send. Nothing was sent."""


class PermissionDeniedError(APIStatusError):
    """403: the key lacks a scope, or the action is not allowed."""


class NotFoundError(APIStatusError):
    """404: ``resource`` says what was missing."""


class ConflictError(APIStatusError):
    """409: a state or idempotency conflict, or a closed messaging window."""


class UnprocessableEntityError(APIStatusError):
    """422: the request was understood but refused."""


class InvalidCodeError(UnprocessableEntityError):
    """422 ``invalid_code``: a one-time code is wrong, expired, used or unknown."""

    @property
    def attempts_left(self) -> int | None:
        """Tries remaining, while the code is still open."""
        value = self.body.get("attempts_left") if isinstance(self.body, dict) else None
        return value if isinstance(value, int) else None


class RateLimitError(APIStatusError):
    """429: wait ``retry_after`` seconds."""


class ServerError(APIStatusError):
    """5xx: Ghala or a network failed.

    After ``provider_unavailable`` a message may still have gone out: look it up
    before sending again with a new idempotency key.
    """


_BY_STATUS: dict[int, type[APIStatusError]] = {
    400: BadRequestError,
    401: AuthenticationError,
    402: InsufficientFundsError,
    403: PermissionDeniedError,
    404: NotFoundError,
    409: ConflictError,
    422: UnprocessableEntityError,
    429: RateLimitError,
}


def status_error_class(status_code: int, code: str | None) -> type[APIStatusError]:
    if code == "invalid_code":
        return InvalidCodeError
    if status_code >= 500:
        return ServerError
    return _BY_STATUS.get(status_code, APIStatusError)
