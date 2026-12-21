from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from ghala import APIConnectionError, ConflictError, ServerError
from ghala.types import ImportRow

from .conftest import Client, Server

CONTACT: dict[str, Any] = {
    "id": "c1",
    "phone": "255712345678",
    "name": "Asha",
    "attributes": {"city": "Arusha"},
    "identities": [
        {"id": "i1", "channel": "whatsapp", "address": "255712345678", "created_at": None}
    ],
    "suppression": None,
    "opt_in_source": "api",
    "created_at": "2026-12-01T08:00:00Z",
    "updated_at": "2026-12-01T08:00:00Z",
}
GROUP: dict[str, Any] = {
    "id": "g1",
    "name": "Arusha",
    "rules": {"attributes": {"city": ["Arusha"]}, "channels": ["sms"]},
    "contact_count": 12,
    "created_at": "2026-12-01T08:00:00Z",
}


def query(server: Server) -> dict[str, list[str]]:
    return parse_qs(urlsplit(str(server.last.url)).query)


def test_contacts_list_filters(call: Client, server: Server) -> None:
    server.add(200, {"data": [CONTACT], "next_cursor": "n2"})
    page = call(
        lambda c: c.contacts.list(
            search="Asha",
            suppressed=False,
            attributes={"city": ["Arusha", "Moshi"]},
            since=datetime(2026, 12, 1, tzinfo=timezone.utc),
            limit=50,
        )
    )
    contact = page.data[0]
    assert (contact.name, contact.attributes["city"], contact.is_suppressed) == (
        "Asha",
        "Arusha",
        False,
    )
    assert contact.identities[0].channel == "whatsapp"
    assert page.next_cursor == "n2"
    sent = query(server)
    assert sent["suppressed"] == ["false"]
    assert json.loads(sent["attributes"][0]) == {"city": ["Arusha", "Moshi"]}
    assert sent["since"] == ["2026-12-01T00:00:00Z"]
    assert "group_id" not in sent
    assert "255712345678" not in repr(contact)  # phone numbers stay out of logs


def test_contacts_attributes_reject_a_plain_string(call: Client, server: Server) -> None:
    with pytest.raises(TypeError, match="list of strings"):
        call(lambda c: c.contacts.list(attributes={"city": "Arusha"}))
    assert server.requests == []


def test_contact_upsert_replace_get_delete(call: Client, server: Server) -> None:
    server.add(201, CONTACT)
    contact = call(
        lambda c: c.contacts.upsert(
            phone="0712345678", name="Asha", attributes={"city": "Arusha"}, group_ids=["g1"]
        )
    )
    assert contact.id == "c1"
    assert (server.last.method, server.last.url.path) == ("POST", "/v1/contacts")
    assert server.sent == {
        "phone": "0712345678",
        "name": "Asha",
        "attributes": {"city": "Arusha"},
        "group_ids": ["g1"],
    }

    server.add(200, {**CONTACT, "name": None})
    replaced = call(lambda c: c.contacts.replace("c1", phone="0712345678"))
    assert replaced.name is None
    assert (server.last.method, server.last.url.path) == ("PUT", "/v1/contacts/c1")
    assert server.sent == {"phone": "0712345678"}

    server.add(200, CONTACT)
    assert call(lambda c: c.contacts.get("c/1")).id == "c1"
    assert server.last.url.raw_path == b"/v1/contacts/c%2F1"

    server.add(204)
    assert call(lambda c: c.contacts.delete("c1")) is None
    assert server.last.method == "DELETE"


def test_contact_writes_are_not_repeated(call: Client, server: Server) -> None:
    server.add(503, {"code": "unavailable"})
    with pytest.raises(ServerError):
        call(lambda c: c.contacts.upsert(phone="0712345678"))
    assert len(server.requests) == 1


def test_import_many(call: Client, server: Server) -> None:
    result_body = {
        "created": 1,
        "updated": 0,
        "added_to_group": 1,
        "failed": 1,
        "failures": [{"line": 2, "phone": "12", "code": "invalid_phone", "error": "too short"}],
    }
    server.add(207, result_body)
    rows: list[ImportRow] = [{"phone": "0712345678", "name": "Asha"}, {"phone": "12"}]
    result = call(lambda c: c.contacts.import_many(rows, group_id="g1"))
    assert (result.created, result.failed, result.failures[0].code) == (1, 1, "invalid_phone")
    assert server.sent == {"group_id": "g1", "contacts": rows}


def test_import_many_limits(call: Client, server: Server) -> None:
    with pytest.raises(ValueError, match="at least one"):
        call(lambda c: c.contacts.import_many([]))
    with pytest.raises(ValueError, match="10,000"):
        call(lambda c: c.contacts.import_many([{"phone": "1"}] * 10_001))
    assert server.requests == []


def test_import_csv(call: Client, server: Server) -> None:
    server.add(200, {"created": 2, "updated": 0, "added_to_group": 2, "failed": 0, "failures": []})
    result = call(lambda c: c.contacts.import_csv("phone,name\n0712345678,Asha\n", group_id="g1"))
    assert result.created == 2
    assert server.last.headers["Content-Type"] == "text/csv"
    assert server.last.content == b"phone,name\n0712345678,Asha\n"
    assert query(server) == {"group_id": ["g1"]}
    with pytest.raises(ValueError, match="empty"):
        call(lambda c: c.contacts.import_csv(b""))


def test_labels(call: Client, server: Server) -> None:
    server.add(200, {"data": [{"key": "city", "value": "Arusha", "contacts": 12}]})
    label = call(lambda c: c.contacts.labels()).data[0]
    assert (label.key, label.value, label.contacts) == ("city", "Arusha", 12)


def test_groups(call: Client, server: Server) -> None:
    server.add(200, {"data": [GROUP]})
    group = call(lambda c: c.groups.list()).data[0]
    assert (group.contact_count, group.is_described, group.rules.channels) == (12, True, ("sms",))

    server.add(201, {**GROUP, "rules": None})
    created = call(lambda c: c.groups.create(name="VIP", description="Best customers"))
    assert created.is_described is False
    assert server.sent == {"name": "VIP", "description": "Best customers"}

    server.add(200, GROUP)
    call(lambda c: c.groups.update("g1", rules={"attributes": {"city": ["Arusha"]}}))
    assert (server.last.method, server.sent) == (
        "PATCH",
        {"rules": {"attributes": {"city": ["Arusha"]}}},
    )

    server.add(200, GROUP)
    assert call(lambda c: c.groups.get("g1")).name == "Arusha"

    server.add(204)
    call(lambda c: c.groups.delete("g1"))
    assert (server.last.method, server.last.url.path) == ("DELETE", "/v1/groups/g1")


def test_group_update_needs_a_change(call: Client, server: Server) -> None:
    with pytest.raises(ValueError, match="at least one"):
        call(lambda c: c.groups.update("g1"))
    assert server.requests == []


def test_group_create_is_not_repeated(call: Client, server: Server) -> None:
    server.fail(httpx.ReadTimeout("slow"))
    with pytest.raises(APIConnectionError):
        call(lambda c: c.groups.create(name="VIP"))
    assert len(server.requests) == 1


def test_group_members(call: Client, server: Server) -> None:
    server.add(200, {"added": 1, "invalid": ["0799000000"]})
    added = call(lambda c: c.groups.add_members("g1", contact_ids=["c1"], phones=["0799000000"]))
    assert (added.added, added.invalid) == (1, ("0799000000",))
    assert server.sent == {"contact_ids": ["c1"], "phones": ["0799000000"]}

    server.add(200, {"removed": 2})
    assert call(lambda c: c.groups.remove_members("g1", contact_ids=["c1", "c2"])) == 2
    assert (server.last.method, server.sent) == ("DELETE", {"contact_ids": ["c1", "c2"]})

    server.add(200, {"moved": 1})
    assert call(lambda c: c.groups.move_members("g1", to="g2", contact_ids=["c1"])) == 1
    assert (server.last.url.path, server.sent) == (
        "/v1/groups/g1/members/move",
        {"to": "g2", "contact_ids": ["c1"]},
    )

    server.add(200, {"moved": "many"})
    assert call(lambda c: c.groups.move_members("g1", to="g2", contact_ids=["c1"])) == 0

    server.add(204)
    call(lambda c: c.groups.remove_member("g1", "c1"))
    assert server.last.url.path == "/v1/groups/g1/members/c1"


def test_group_members_validation(call: Client, server: Server) -> None:
    with pytest.raises(ValueError, match="contact_ids, phones"):
        call(lambda c: c.groups.add_members("g1"))
    with pytest.raises(TypeError, match="list of strings"):
        call(lambda c: c.groups.add_members("g1", contact_ids="c1"))
    assert server.requests == []


def test_adding_members_is_repeated_because_it_is_idempotent(call: Client, server: Server) -> None:
    server.add(503, {"code": "unavailable"})
    server.add(200, {"added": 1, "invalid": []})
    assert call(lambda c: c.groups.add_members("g1", contact_ids=["c1"])).added == 1
    assert len(server.requests) == 2


def test_move_conflict(call: Client, server: Server) -> None:
    server.error(409, "invalid_state")
    with pytest.raises(ConflictError):
        call(lambda c: c.groups.move_members("g1", to="g2", contact_ids=["c1"]))


def test_suppressions(call: Client, server: Server) -> None:
    server.add(
        200,
        {
            "data": [
                {
                    "phone": "255712345678",
                    "reason": "opt_out",
                    "source": "inbound",
                    "created_at": "2026-12-01T08:00:00Z",
                }
            ]
        },
    )
    item = call(lambda c: c.suppressions.list(limit=10)).data[0]
    assert (item.reason, item.source) == ("opt_out", "inbound")
    assert "255712345678" not in repr(item)

    server.add(503, {"code": "unavailable"})
    server.add(200, {"phone": "255712345678", "suppressed": True})
    assert call(lambda c: c.suppressions.add("0712345678", reason="manual")).suppressed is True
    assert server.sent == {"phone": "0712345678", "reason": "manual"}
    assert len(server.requests) == 3  # the list, then the add twice

    server.add(204)
    call(lambda c: c.suppressions.remove("0712345678"))
    assert (server.last.method, server.sent) == ("DELETE", {"phone": "0712345678"})


def test_held_messages(call: Client, server: Server) -> None:
    server.add(
        200,
        {
            "data": [
                {
                    "id": "h1",
                    "kind": "SEND",
                    "campaign_id": None,
                    "sender_id": "ACME",
                    "body": "Promo",
                    "recipient_count": 300,
                    "status": "HELD",
                    "reasons": ["new sender"],
                    "refused": False,
                    "decided_at": None,
                    "created_at": "2026-12-01T08:00:00Z",
                }
            ]
        },
    )
    held = call(lambda c: c.messages.held(status="ALL", limit=5)).data[0]
    assert (held.status, held.recipient_count, held.reasons) == ("HELD", 300, ("new sender",))
    assert "Promo" not in repr(held)
    assert query(server) == {"status": ["ALL"], "limit": ["5"]}


def test_wallet_spending(call: Client, server: Server) -> None:
    server.add(
        200,
        {
            "since": "2026-12-01T00:00:00+03:00",
            "until": "2026-12-21T10:00:00+03:00",
            "spent_minor": 150000,
            "by_channel": {"sms": 100000, "whatsapp": 50000},
            "topped_up_minor": 200000,
        },
    )
    spending = call(lambda c: c.wallet.spending(since=datetime(2026, 12, 1, tzinfo=timezone.utc)))
    assert (spending.spent_minor, spending.by_channel["sms"]) == (150000, 100000)
    assert query(server) == {"since": ["2026-12-01T00:00:00Z"]}


def test_analytics(call: Client, server: Server) -> None:
    server.add(
        200,
        {
            "messages_total": 10,
            "messages_today": 2,
            "delivered": 8,
            "failed": 1,
            "contacts": 40,
            "active_campaigns": 1,
            "spend_minor": 20000,
            "repeated_failure": {"code": 30008, "sends": 5, "since": "2026-12-20T08:00:00Z"},
        },
    )
    overview = call(lambda c: c.analytics.overview(channel="sms"))
    assert (overview.delivered, overview.repeated_failure.sends) == (8, 5)

    totals = {
        "messages": 7,
        "delivered": 6,
        "failed": 1,
        "parts": 7,
        "spend_minor": 14000,
        "new_contacts": 3,
    }
    server.add(
        200,
        {
            "range": {
                "period": "last_7_days",
                "from": "2026-12-14",
                "to": "2026-12-20",
                "previous_from": None,
                "previous_to": None,
                "granularity": "day",
                "tz": "Africa/Dar_es_Salaam",
            },
            "totals": totals,
            "previous": None,
            "deltas": {"messages_pct": None},
            "series": [{**totals, "bucket": "2026-12-14"}],
            "breakdowns": {"messages_by_status": {"delivered": 6}, "messages_by_source": {}},
        },
    )
    activity = call(
        lambda c: c.analytics.activity(start=date(2026, 12, 14), end=date(2026, 12, 20))
    )
    assert (activity.range.from_, activity.totals.messages, activity.previous) == (
        "2026-12-14",
        7,
        None,
    )
    assert activity.series[0].bucket == "2026-12-14"
    assert query(server) == {"from": ["2026-12-14"], "to": ["2026-12-20"]}

    server.add(
        200,
        {
            "from": "2026-11-21T00:00:00+03:00",
            "to": "2026-12-21T00:00:00+03:00",
            "totals": [
                {
                    "kind": "sms",
                    "direction": "outbound",
                    "billable": True,
                    "messages": 7,
                    "external": 7,
                    "units": 7,
                    "charged_minor": 14000,
                }
            ],
            "numbers": [{"number": "ACME", "totals": []}],
        },
    )
    usage = call(lambda c: c.analytics.usage(number="ACME"))
    assert (usage.totals[0].units, usage.numbers[0].number, usage.number) == (7, "ACME", None)

    server.add(
        200,
        {
            "plan": {"id": "p1", "name": "Growth", "cycle_days": 30},
            "start": "2026-12-01T00:00:00+03:00",
            "end": "2026-12-31T00:00:00+03:00",
            "lines": [{"key": "sms", "used": 120, "allowance": 1000}],
            "numbers": [],
        },
    )
    cycle = call(lambda c: c.analytics.cycle())
    assert (cycle.plan.cycle_days, cycle.lines[0].allowance) == (30, 1000)


def test_activity_range_validation(call: Client, server: Server) -> None:
    with pytest.raises(ValueError, match="together"):
        call(lambda c: c.analytics.activity(start=date(2026, 12, 1)))
    with pytest.raises(ValueError, match="not both"):
        call(
            lambda c: c.analytics.activity(
                period="today", start=date(2026, 12, 1), end=date(2026, 12, 2)
            )
        )
    assert server.requests == []
