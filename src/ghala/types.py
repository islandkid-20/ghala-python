"""Request and response types.

Money is an integer in minor units: ``2235`` is TZS 22.35. Statuses are plain
strings that compare equal to the enums here, so a value Ghala adds later never
breaks your code.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import Any, Literal, TypedDict

from ._model import Model

Channel = Literal["sms", "whatsapp", "instagram"]
OTPChannel = Literal["sms", "whatsapp", "voice"]
OTPStatus = Literal["pending", "verified", "expired", "locked", "cancelled"]
Language = Literal["en", "sw"]
MediaType = Literal["image", "video", "audio", "file"]
LedgerKind = Literal["topup", "reserve", "release", "charge"]


class MessageStatus(str, Enum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    EXPIRED = "expired"
    UNKNOWN = "unknown"
    RECEIVED = "received"


_FINAL = frozenset({"delivered", "read", "failed", "expired"})


class QuickReply(TypedDict):
    title: str
    payload: str


class _CardButtonBase(TypedDict):
    type: Literal["web_url", "postback"]
    title: str


class CardButton(_CardButtonBase, total=False):
    url: str
    payload: str


class _CardBase(TypedDict):
    title: str


class Card(_CardBase, total=False):
    subtitle: str
    image_url: str
    buttons: list[CardButton]


@dataclass(frozen=True, slots=True, kw_only=True)
class Failure(Model):
    """Why a message failed, in plain words. Branch on ``reason``."""

    reason: str
    message: str
    next: str
    retryable: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Tap(Model):
    """The button or list row an inbound message tapped."""

    id: str
    title: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class MessageContent(Model):
    type: str
    text: str = field(repr=False)


@dataclass(frozen=True, slots=True, kw_only=True)
class Message(Model):
    id: str
    phone: str
    body: str = field(repr=False)
    content: MessageContent | None = field(repr=False)
    parts: int
    sender_id: str | None
    from_: str | None = field(metadata={"key": "from"})
    channel: str
    campaign_id: str | None
    run_id: str | None
    provider_message_id: str | None
    request_id: str | None
    status: str
    error: str | None
    failure_reason: str | None
    failure: Failure | None
    tap: Tap | None
    price_minor: int
    submitted_at: datetime | None
    delivered_at: datetime | None
    read_at: datetime | None
    failed_at: datetime | None
    created_at: datetime | None
    test: bool
    sandbox: bool | None
    direction: str
    kind: str | None

    @property
    def is_final(self) -> bool:
        """Whether delivery is settled. ``delivered`` may still become ``read``."""
        return self.status in _FINAL


@dataclass(frozen=True, slots=True, kw_only=True)
class SendResult(Model):
    """The answer to an SMS or WhatsApp template send."""

    job_id: str
    status: str
    messages: tuple[Message, ...]
    invalid: tuple[str, ...]
    suppressed: tuple[str, ...]
    parts: int
    charged_minor: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ChannelMessage(Model):
    """A message as a conversation holds it."""

    id: str
    direction: str
    message_type: str
    content: str = field(repr=False)
    status: str
    error_message: str | None
    failure: Failure | None
    provider_message_id: str | None
    media_url: str | None = field(repr=False)
    media_mime_type: str | None
    sent_at: datetime | None
    delivered_at: datetime | None
    read_at: datetime | None
    failed_at: datetime | None
    template_name: str | None
    tap: Tap | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ChannelSendResult(Model):
    """The answer to a send made as a conversation reply, such as Instagram."""

    status: str
    channel: str
    messages: tuple[ChannelMessage, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Template(Model):
    name: str
    language: str
    display_name: str | None
    number_id: str | None
    phone_number_id: str | None
    from_: str | None = field(metadata={"key": "from"})
    category: str | None
    text: str | None
    params: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Sender(Model):
    channel: str
    id: str
    display: str
    ownership: str
    status: str
    usable_for: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class SenderID(Model):
    id: str
    label: str
    country_code: str
    status: str
    access: str
    use: tuple[str, ...]
    owned: bool
    purpose: str | None
    use_cases: tuple[str, ...]
    request_id: str | None
    provider_status: str | None
    compliance_missing: tuple[str, ...]
    rejection_reason: str | None
    info_needed: str | None
    approved_at: datetime | None
    expires_at: datetime | None
    created_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SenderIDDocument(Model):
    id: str
    doc_key: str | None
    file_name: str
    content_type: str | None
    created_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SenderIDNotice(Model):
    kind: str
    channels: tuple[str, ...]
    outcome: str
    queued_at: datetime | None
    sent_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SenderIDReply(Model):
    id: str
    question: str | None
    note: str | None
    changed: tuple[str, ...]
    created_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class SenderIDDetail(SenderID):
    documents: tuple[SenderIDDocument, ...]
    notices: tuple[SenderIDNotice, ...]
    replies: tuple[SenderIDReply, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class OTPChannelResult(Model):
    channel: str
    status: str
    code: str | None
    reason: str | None


@dataclass(frozen=True, slots=True, kw_only=True)
class OTPSent(Model):
    otp_id: str
    expires_at: datetime | None
    channels: tuple[OTPChannelResult, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class OTPVerified(Model):
    otp_id: str
    verified: bool
    purpose: str
    identifier: str
    channel: str
    verified_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class OTPRequest(Model):
    otp_id: str
    phone: str
    purpose: str
    status: str
    attempts: int
    test: bool
    channels: tuple[OTPChannelResult, ...]
    created_at: datetime | None
    verified_at: datetime | None
    expired_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class OTPSummary(Model):
    sent: int
    verified: int
    expired: int
    locked: int
    cancelled: int
    pending: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Balance(Model):
    currency: str
    balance_minor: int
    reserved_minor: int
    available_minor: int
    low: bool
    spendable_low: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Package(Model):
    service: str
    left: int
    price_minor: int


@dataclass(frozen=True, slots=True, kw_only=True)
class TopupGate(Model):
    held: bool
    min_minor: int


@dataclass(frozen=True, slots=True, kw_only=True)
class WalletSummary(Model):
    wallet: Balance
    rate_minor_per_part: int
    whatsapp_rate_minor: int
    shared_rate_minor_per_part: int | None
    sms_remaining: int | None
    packages: tuple[Package, ...]
    sms_free: bool
    whatsapp_free: bool
    topups_enabled: bool
    min_topup_minor: int
    topup_mode: str
    topup_gate: TopupGate | None


@dataclass(frozen=True, slots=True, kw_only=True)
class LedgerEntry(Model):
    id: str
    kind: str
    amount_minor: int
    balance_after_minor: int
    reserved_after_minor: int
    reference_type: str | None
    reference_id: str | None
    memo: str | None
    created_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class EventMessage(Model):
    """The ``data`` of a ``message.*`` webhook event."""

    id: str
    status: str
    channel: str
    to: str
    from_: str | None = field(metadata={"key": "from"})
    body: str | None = field(repr=False)
    campaign_id: str | None
    conversation_id: str | None
    error: str | None
    failure_reason: str | None
    read_at: datetime | None
    test: bool


def parse_send_result(data: Any) -> SendResult | ChannelSendResult:
    """Tell the API's two send answers apart."""
    if isinstance(data, dict) and "charged_minor" not in data and "channel" in data:
        return ChannelSendResult.from_dict(data)
    return SendResult.from_dict(data)
