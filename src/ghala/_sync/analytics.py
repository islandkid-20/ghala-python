# Generated from ghala/_async by scripts/generate_sync.py. Do not edit.
from __future__ import annotations

from datetime import date

from .._core import Request, Timeout
from ..types import Activity, Overview, Period, Usage, UsageCycle
from .transport import Transport


class Analytics:
    """How much you send, what arrives and what it costs.

    Days are counted in East Africa Time (+03:00).
    """

    __slots__ = ("_transport",)

    def __init__(self, transport: Transport) -> None:
        self._transport = transport

    def overview(
        self,
        *,
        channel: str | None = None,
        number: str | None = None,
        timeout: Timeout | None = None,
    ) -> Overview:
        """The headline numbers: messages, delivery, contacts, campaigns and spend."""
        params = {"channel": channel, "number": number}
        request = Request("GET", "/v1/overview", params=params, timeout=timeout)
        return Overview.from_dict(self._transport.request(request))

    def activity(
        self,
        *,
        period: Period | None = None,
        start: date | None = None,
        end: date | None = None,
        channel: str | None = None,
        number: str | None = None,
        timeout: Timeout | None = None,
    ) -> Activity:
        """Activity over a period, with a series and the change from the period before.

        Pass a ``period`` such as ``"last_30_days"``, or ``start`` and ``end``
        (both included, at most 731 days apart) for a range of your own.
        """
        if (start is None) != (end is None):
            raise ValueError("pass start and end together")
        if start is not None and period is not None:
            raise ValueError("pass either period or start and end, not both")
        params = {
            "period": period,
            "from": start,
            "to": end,
            "channel": channel,
            "number": number,
        }
        request = Request("GET", "/v1/analytics", params=params, timeout=timeout)
        return Activity.from_dict(self._transport.request(request))

    def usage(
        self,
        *,
        start: date | None = None,
        end: date | None = None,
        number: str | None = None,
        timeout: Timeout | None = None,
    ) -> Usage:
        """Metered messages per number and kind, sent and received.

        ``start`` is included and ``end`` is not; a date means midnight EAT and
        a timezone-aware datetime is used as given. Defaults to the last 30
        whole days, and spans at most 366 days. What you are charged is in
        ``wallet.ledger``.
        """
        params = {"from": start, "to": end, "number": number}
        request = Request("GET", "/v1/usage", params=params, timeout=timeout)
        return Usage.from_dict(self._transport.request(request))

    def cycle(self, *, timeout: Timeout | None = None) -> UsageCycle:
        """This billing cycle's usage against your plan's allowances."""
        request = Request("GET", "/v1/usage/cycle", timeout=timeout)
        return UsageCycle.from_dict(self._transport.request(request))
