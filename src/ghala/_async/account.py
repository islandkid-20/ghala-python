from __future__ import annotations

from datetime import datetime

from .._core import Request, Timeout, path_segment
from ..types import (
    Channel,
    LedgerEntry,
    LedgerKind,
    Sender,
    SenderID,
    SenderIDDetail,
    Spending,
    WalletSummary,
)
from .pagination import AsyncPage
from .transport import AsyncTransport


class AsyncSenders:
    """Everything the workspace may send from, on every channel."""

    __slots__ = ("_transport",)

    def __init__(self, transport: AsyncTransport) -> None:
        self._transport = transport

    async def list(
        self, *, channel: Channel | None = None, timeout: Timeout | None = None
    ) -> AsyncPage[Sender]:
        request = Request("GET", "/v1/senders", params={"channel": channel}, timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, Sender)


class AsyncSenderIDs:
    """The names your SMS come from."""

    __slots__ = ("_transport",)

    def __init__(self, transport: AsyncTransport) -> None:
        self._transport = transport

    async def list(self, *, timeout: Timeout | None = None) -> AsyncPage[SenderID]:
        request = Request("GET", "/v1/sender-ids", timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, SenderID)

    async def get(self, sender_id: str, *, timeout: Timeout | None = None) -> SenderIDDetail:
        """One sender ID by its ``id``, with documents, notices and replies."""
        path = f"/v1/sender-ids/{path_segment(sender_id)}"
        body = await self._transport.request(Request("GET", path, timeout=timeout))
        return SenderIDDetail.from_dict(body)


class AsyncWallet:
    """The prepaid balance every channel draws from."""

    __slots__ = ("_transport",)

    def __init__(self, transport: AsyncTransport) -> None:
        self._transport = transport

    async def get(self, *, timeout: Timeout | None = None) -> WalletSummary:
        """The balance and what it buys."""
        body = await self._transport.request(Request("GET", "/v1/wallet", timeout=timeout))
        return WalletSummary.from_dict(body)

    async def ledger(
        self,
        *,
        kind: LedgerKind | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        timeout: Timeout | None = None,
    ) -> AsyncPage[LedgerEntry]:
        """Every movement, newest first."""
        params = {"kind": kind, "since": since, "until": until, "limit": limit, "cursor": cursor}
        request = Request("GET", "/v1/wallet/ledger", params=params, timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, LedgerEntry)

    async def spending(
        self,
        *,
        since: datetime | None = None,
        until: datetime | None = None,
        timeout: Timeout | None = None,
    ) -> Spending:
        """Spend per channel and top-ups. Defaults to this month; at most a year."""
        params = {"since": since, "until": until}
        request = Request("GET", "/v1/wallet/spending", params=params, timeout=timeout)
        return Spending.from_dict(await self._transport.request(request))
