from __future__ import annotations

import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import datetime

from .._core import Request, Timeout, clean, path_segment
from ..types import (
    Contact,
    ContactLabel,
    Group,
    GroupRules,
    ImportResult,
    ImportRow,
    MembersAdded,
    OptInSource,
    Suppressed,
    Suppression,
    SuppressionReason,
)
from .pagination import AsyncPage
from .transport import AsyncTransport

MAX_IMPORT_ROWS = 10_000


def _ids(name: str, values: Iterable[str] | None) -> list[str] | None:
    if values is None:
        return None
    if isinstance(values, str):
        raise TypeError(f"{name} must be a list of strings, not one string")
    return list(values)


def _contact_body(
    phone: str,
    name: str | None,
    email: str | None,
    attributes: Mapping[str, str] | None,
    group_ids: Iterable[str] | None,
    opt_in_source: OptInSource | None,
) -> dict[str, object]:
    return clean(
        {
            "phone": phone,
            "name": name,
            "email": email,
            "attributes": None if attributes is None else dict(attributes),
            "group_ids": _ids("group_ids", group_ids),
            "opt_in_source": opt_in_source,
        }
    )


class AsyncContacts:
    """The people you message, one per phone number."""

    __slots__ = ("_transport",)

    def __init__(self, transport: AsyncTransport) -> None:
        self._transport = transport

    async def list(
        self,
        *,
        search: str | None = None,
        group_id: str | None = None,
        suppressed: bool | None = None,
        attributes: Mapping[str, Sequence[str]] | None = None,
        since: datetime | None = None,
        until: datetime | None = None,
        limit: int | None = None,
        cursor: str | None = None,
        timeout: Timeout | None = None,
    ) -> AsyncPage[Contact]:
        """Contacts, filtered by part of a name or number, group or attributes.

        ``attributes`` matches any listed value per name, such as
        ``{"city": ["Arusha", "Moshi"]}``. ``suppressed=False`` keeps only the
        numbers that can be messaged.
        """
        params = {
            "search": search,
            "group_id": group_id,
            "suppressed": suppressed,
            "attributes": None
            if attributes is None
            else json.dumps({key: _ids(key, values) for key, values in attributes.items()}),
            "since": since,
            "until": until,
            "limit": limit,
            "cursor": cursor,
        }
        request = Request("GET", "/v1/contacts", params=params, timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, Contact)

    async def get(self, contact_id: str, *, timeout: Timeout | None = None) -> Contact:
        path = f"/v1/contacts/{path_segment(contact_id)}"
        return Contact.from_dict(
            await self._transport.request(Request("GET", path, timeout=timeout))
        )

    async def upsert(
        self,
        *,
        phone: str,
        name: str | None = None,
        email: str | None = None,
        attributes: Mapping[str, str] | None = None,
        group_ids: Iterable[str] | None = None,
        opt_in_source: OptInSource | None = None,
        timeout: Timeout | None = None,
    ) -> Contact:
        """Create a contact, or merge into the one with the same number.

        Attributes merge with the ones stored. Every group in ``group_ids``
        must exist, or nothing is written.
        """
        body = _contact_body(phone, name, email, attributes, group_ids, opt_in_source)
        request = Request("POST", "/v1/contacts", json=body, timeout=timeout)
        return Contact.from_dict(await self._transport.request(request))

    async def replace(
        self,
        contact_id: str,
        *,
        phone: str,
        name: str | None = None,
        email: str | None = None,
        attributes: Mapping[str, str] | None = None,
        group_ids: Iterable[str] | None = None,
        opt_in_source: OptInSource | None = None,
        timeout: Timeout | None = None,
    ) -> Contact:
        """Replace a contact whole, number included.

        A name or email left out is cleared, and ``attributes`` becomes the
        whole set. ``group_ids`` adds to those groups and removes from none.
        """
        body = _contact_body(phone, name, email, attributes, group_ids, opt_in_source)
        path = f"/v1/contacts/{path_segment(contact_id)}"
        request = Request("PUT", path, json=body, timeout=timeout)
        return Contact.from_dict(await self._transport.request(request))

    async def delete(self, contact_id: str, *, timeout: Timeout | None = None) -> None:
        """Delete a contact. A suppression on their number stays in place."""
        path = f"/v1/contacts/{path_segment(contact_id)}"
        await self._transport.request(Request("DELETE", path, timeout=timeout))

    async def import_many(
        self,
        contacts: Iterable[ImportRow],
        *,
        group_id: str | None = None,
        timeout: Timeout | None = None,
    ) -> ImportResult:
        """Create or update up to 10,000 contacts in one call.

        Each row is imported or refused on its own: check ``failed`` and
        ``failures``. ``group_id`` adds every row to that group.
        """
        rows = [dict(row) for row in contacts]
        if not rows:
            raise ValueError("contacts must hold at least one row")
        if len(rows) > MAX_IMPORT_ROWS:
            raise ValueError(f"contacts takes at most {MAX_IMPORT_ROWS:,} rows per import")
        body = clean({"group_id": group_id, "contacts": rows})
        request = Request("POST", "/v1/contacts/import", json=body, timeout=timeout)
        return ImportResult.from_dict(await self._transport.request(request))

    async def import_csv(
        self,
        csv: bytes | str,
        *,
        group_id: str | None = None,
        timeout: Timeout | None = None,
    ) -> ImportResult:
        """Import a CSV file of up to 10,000 rows and 16 MiB.

        Pass the file's bytes, such as ``Path("contacts.csv").read_bytes()``.
        Each row is imported or refused on its own.
        """
        content = csv.encode("utf-8") if isinstance(csv, str) else bytes(csv)
        if not content:
            raise ValueError("csv must not be empty")
        request = Request(
            "POST",
            "/v1/contacts/import",
            params={"group_id": group_id},
            content=content,
            content_type="text/csv",
            timeout=timeout,
        )
        return ImportResult.from_dict(await self._transport.request(request))

    async def labels(self, *, timeout: Timeout | None = None) -> AsyncPage[ContactLabel]:
        """Every attribute name and value in use, with how many contacts carry each."""
        request = Request("GET", "/v1/contacts/labels", timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, ContactLabel)


class AsyncGroups:
    """Groups of contacts to send to: hand-picked, or described by rules."""

    __slots__ = ("_transport",)

    def __init__(self, transport: AsyncTransport) -> None:
        self._transport = transport

    async def list(self, *, timeout: Timeout | None = None) -> AsyncPage[Group]:
        """Every group, with how many contacts each holds."""
        request = Request("GET", "/v1/groups", timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, Group)

    async def get(self, group_id: str, *, timeout: Timeout | None = None) -> Group:
        path = f"/v1/groups/{path_segment(group_id)}"
        return Group.from_dict(await self._transport.request(Request("GET", path, timeout=timeout)))

    async def create(
        self,
        *,
        name: str,
        description: str | None = None,
        rules: GroupRules | None = None,
        timeout: Timeout | None = None,
    ) -> Group:
        """Create a group. With ``rules`` its members are whoever matches them."""
        body = clean(
            {
                "name": name,
                "description": description,
                "rules": None if rules is None else dict(rules),
            }
        )
        request = Request("POST", "/v1/groups", json=body, timeout=timeout)
        return Group.from_dict(await self._transport.request(request))

    async def update(
        self,
        group_id: str,
        *,
        name: str | None = None,
        description: str | None = None,
        rules: GroupRules | None = None,
        timeout: Timeout | None = None,
    ) -> Group:
        """Change only what is passed. ``rules`` replaces a described group's rules whole."""
        body = clean(
            {
                "name": name,
                "description": description,
                "rules": None if rules is None else dict(rules),
            }
        )
        if not body:
            raise ValueError("pass at least one of name, description or rules")
        path = f"/v1/groups/{path_segment(group_id)}"
        request = Request("PATCH", path, json=body, timeout=timeout)
        return Group.from_dict(await self._transport.request(request))

    async def delete(self, group_id: str, *, timeout: Timeout | None = None) -> None:
        """Delete a group. Its contacts stay."""
        path = f"/v1/groups/{path_segment(group_id)}"
        await self._transport.request(Request("DELETE", path, timeout=timeout))

    async def add_members(
        self,
        group_id: str,
        *,
        contact_ids: Iterable[str] | None = None,
        phones: Iterable[str] | None = None,
        timeout: Timeout | None = None,
    ) -> MembersAdded:
        """Add contacts by id or by number. Adding twice changes nothing.

        ``phones`` only finds contacts that already exist; numbers that match
        none come back in ``invalid``. Create contacts with ``contacts.upsert``.
        """
        body = clean(
            {"contact_ids": _ids("contact_ids", contact_ids), "phones": _ids("phones", phones)}
        )
        if not body:
            raise ValueError("pass contact_ids, phones or both")
        path = f"/v1/groups/{path_segment(group_id)}/members"
        request = Request("POST", path, json=body, timeout=timeout, idempotent=True)
        return MembersAdded.from_dict(await self._transport.request(request))

    async def remove_members(
        self, group_id: str, *, contact_ids: Iterable[str], timeout: Timeout | None = None
    ) -> int:
        """Take contacts out of a hand-picked group. Returns how many were removed."""
        body = {"contact_ids": _ids("contact_ids", contact_ids)}
        path = f"/v1/groups/{path_segment(group_id)}/members"
        body_out = await self._transport.request(
            Request("DELETE", path, json=body, timeout=timeout)
        )
        return _count(body_out, "removed")

    async def remove_member(
        self, group_id: str, contact_id: str, *, timeout: Timeout | None = None
    ) -> None:
        path = f"/v1/groups/{path_segment(group_id)}/members/{path_segment(contact_id)}"
        await self._transport.request(Request("DELETE", path, timeout=timeout))

    async def move_members(
        self,
        group_id: str,
        *,
        to: str,
        contact_ids: Iterable[str],
        timeout: Timeout | None = None,
    ) -> int:
        """Move contacts from this group to ``to`` in one step. Returns how many moved.

        Both groups must be hand-picked. Contacts not in this group stay as they are.
        """
        body = {"to": to, "contact_ids": _ids("contact_ids", contact_ids)}
        path = f"/v1/groups/{path_segment(group_id)}/members/move"
        body_out = await self._transport.request(Request("POST", path, json=body, timeout=timeout))
        return _count(body_out, "moved")


class AsyncSuppressions:
    """Numbers that may not be messaged by any path."""

    __slots__ = ("_transport",)

    def __init__(self, transport: AsyncTransport) -> None:
        self._transport = transport

    async def list(
        self,
        *,
        limit: int | None = None,
        cursor: str | None = None,
        timeout: Timeout | None = None,
    ) -> AsyncPage[Suppression]:
        params = {"limit": limit, "cursor": cursor}
        request = Request("GET", "/v1/suppressions", params=params, timeout=timeout)
        return await AsyncPage.fetch(self._transport, request, Suppression)

    async def add(
        self,
        phone: str,
        *,
        reason: SuppressionReason | None = None,
        timeout: Timeout | None = None,
    ) -> Suppressed:
        """Stop messages to a number. Adding twice keeps the first reason."""
        body = clean({"phone": phone, "reason": reason})
        request = Request("POST", "/v1/suppressions", json=body, timeout=timeout, idempotent=True)
        return Suppressed.from_dict(await self._transport.request(request))

    async def remove(self, phone: str, *, timeout: Timeout | None = None) -> None:
        """Let a number be messaged again.

        Only when its owner asked to hear from you again: an opt-out is theirs to lift.
        """
        request = Request("DELETE", "/v1/suppressions", json={"phone": phone}, timeout=timeout)
        await self._transport.request(request)


def _count(body: object, key: str) -> int:
    value = body.get(key) if isinstance(body, dict) else None
    return value if isinstance(value, int) and not isinstance(value, bool) else 0
