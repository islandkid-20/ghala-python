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
SuppressionReason = Literal["opt_out", "manual"]
OptInSource = Literal["api", "form"]
HeldStatus = Literal["HELD", "SENT", "FAILED", "REJECTED", "ALL"]
Period = Literal[
    "today",
    "last_7_days",
    "last_30_days",
    "last_90_days",
    "this_month",
    "last_month",
    "this_year",
    "all_time",
]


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


class _ImportRowBase(TypedDict):
    phone: str


class ImportRow(_ImportRowBase, total=False):
    """One contact for ``contacts.import_many``."""

    name: str
    email: str
    attributes: dict[str, str]
    group_ids: list[str]


class GroupRules(TypedDict, total=False):
    """Who belongs to a described group. Every rule given must match."""

    attributes: dict[str, list[str]]
    channels: list[str]
    opt_in_sources: list[str]
    added_within_days: int
    active_within_days: int
    inactive_for_days: int


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactIdentity(Model):
    """An address the contact is reachable at on one channel."""

    id: str
    channel: str
    address: str = field(repr=False)
    display: str | None
    created_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Contact(Model):
    id: str
    phone: str = field(repr=False)
    name: str | None = field(repr=False)
    email: str | None = field(repr=False)
    attributes: dict[str, Any] = field(repr=False)
    suppression: str | None
    """``opt_out`` or ``manual`` when the number may not be messaged."""
    identities: tuple[ContactIdentity, ...] = field(repr=False)
    opted_in_at: datetime | None
    opt_in_source: str | None
    created_at: datetime | None
    updated_at: datetime | None

    @property
    def is_suppressed(self) -> bool:
        return self.suppression is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportFailure(Model):
    line: int
    phone: str | None = field(repr=False)
    code: str
    error: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ImportResult(Model):
    """Each row is imported or refused on its own; refusals are in ``failures``."""

    created: int
    updated: int
    added_to_group: int
    failed: int
    failures: tuple[ImportFailure, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class ContactLabel(Model):
    """An attribute name and value in use, with how many contacts carry it."""

    key: str
    value: str
    contacts: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Rules(Model):
    attributes: dict[str, Any] | None
    channels: tuple[str, ...]
    opt_in_sources: tuple[str, ...]
    added_within_days: int | None
    active_within_days: int | None
    inactive_for_days: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Group(Model):
    """A hand-picked group of contacts, or a described one (``rules`` set)."""

    id: str
    name: str
    description: str | None
    rules: Rules | None
    contact_count: int
    created_at: datetime | None

    @property
    def is_described(self) -> bool:
        """Whether membership follows ``rules`` rather than being hand-picked."""
        return self.rules is not None


@dataclass(frozen=True, slots=True, kw_only=True)
class MembersAdded(Model):
    added: int
    invalid: tuple[str, ...]
    """Phone numbers that matched no contact."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Suppression(Model):
    phone: str = field(repr=False)
    reason: str
    source: str
    created_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Suppressed(Model):
    phone: str = field(repr=False)
    suppressed: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldMessage(Model):
    """An SMS held for review. Sent and charged only once approved."""

    id: str
    kind: str
    campaign_id: str | None
    sender_id: str
    body: str = field(repr=False)
    recipient_count: int
    status: str
    reasons: tuple[str, ...]
    refused: bool
    decided_at: datetime | None
    created_at: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Spending(Model):
    """Spend per channel and top-ups over a window, in minor units."""

    since: datetime | None
    until: datetime | None
    spent_minor: int
    by_channel: dict[str, int]
    topped_up_minor: int


@dataclass(frozen=True, slots=True, kw_only=True)
class RepeatedFailure(Model):
    code: int
    sends: int
    since: datetime | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Overview(Model):
    """The dashboard header numbers."""

    messages_total: int
    messages_today: int
    delivered: int
    failed: int
    contacts: int
    active_campaigns: int
    spend_minor: int
    repeated_failure: RepeatedFailure | None


@dataclass(frozen=True, slots=True, kw_only=True)
class AnalyticsRange(Model):
    period: str
    from_: str = field(metadata={"key": "from"})
    to: str
    previous_from: str | None
    previous_to: str | None
    granularity: str
    tz: str


@dataclass(frozen=True, slots=True, kw_only=True)
class ActivityTotals(Model):
    messages: int
    delivered: int
    failed: int
    parts: int
    spend_minor: int
    new_contacts: int
    sandbox_sends: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ActivityBucket(ActivityTotals):
    bucket: str
    """The first day of the bucket, as ``YYYY-MM-DD``."""


@dataclass(frozen=True, slots=True, kw_only=True)
class ActivityDeltas(Model):
    """Percent change against the window before; None when it had nothing."""

    messages_pct: float | None
    delivered_pct: float | None
    failed_pct: float | None
    spend_pct: float | None
    new_contacts_pct: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Activity(Model):
    """Activity over a period. Days are counted in East Africa Time."""

    range: AnalyticsRange
    totals: ActivityTotals
    previous: ActivityTotals | None
    deltas: ActivityDeltas
    series: tuple[ActivityBucket, ...]
    breakdowns: dict[str, Any]


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageLine(Model):
    kind: str
    direction: str
    billable: bool | None
    messages: int
    external: int
    units: int
    charged_minor: int


@dataclass(frozen=True, slots=True, kw_only=True)
class NumberUsage(Model):
    number: str
    totals: tuple[UsageLine, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Usage(Model):
    """Metered messages per number. Test sends are left out."""

    from_: datetime | None = field(metadata={"key": "from"})
    to: datetime | None
    number: str | None
    totals: tuple[UsageLine, ...]
    numbers: tuple[NumberUsage, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Plan(Model):
    id: str
    name: str
    cycle_days: int


@dataclass(frozen=True, slots=True, kw_only=True)
class CycleLine(Model):
    key: str
    used: int | None
    allowance: int | None


@dataclass(frozen=True, slots=True, kw_only=True)
class NumberCycle(Model):
    number: str
    lines: tuple[CycleLine, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class UsageCycle(Model):
    """This cycle's usage against the plan's allowances. Counted, never enforced."""

    plan: Plan | None
    start: datetime | None
    end: datetime | None
    lines: tuple[CycleLine, ...]
    numbers: tuple[NumberCycle, ...]


def parse_send_result(data: Any) -> SendResult | ChannelSendResult:
    """Tell the API's two send answers apart."""
    if isinstance(data, dict) and "charged_minor" not in data and "channel" in data:
        return ChannelSendResult.from_dict(data)
    return SendResult.from_dict(data)
