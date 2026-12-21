# ghala-python

Python SDK for the [Ghala](https://ghala.io) messaging API: SMS, WhatsApp, Instagram, one-time codes, contacts and analytics.

This is an independent project, not an official Ghala package.

- Sync and async clients with the same methods
- Retries that never send a message twice
- Typed responses and errors, one dependency (`httpx`)
- Python 3.10 and newer

## Install

```bash
pip install ghala-python
```

## Send an SMS

Set your key in `GHALA_API_KEY`, then:

```python
from ghala import Ghala

client = Ghala()

result = client.messages.send_sms(
    sender="ACME",
    to=["0712345678", "+255 754 000 111"],
    text="Your order is ready",
    idempotency_key="order-1042-ready",
)
for message in result.messages:
    print(message.id, message.status)
print("Not valid:", result.invalid)
```

Create one client and reuse it, so connections stay open. `sent` means the network took the message, not that it arrived: use [webhooks](#webhooks) or `client.messages.get(id)` to follow it.

> **Test keys can text real phones.** A `ghala_test_` key costs nothing, but its SMS may really be delivered. Use a number you own.

## Async

```python
from ghala import AsyncGhala

async with AsyncGhala() as client:
    await client.messages.send_sms(sender="ACME", to="0712345678", text="Habari")
```

`AsyncGhala` runs on `asyncio`.

## WhatsApp and Instagram

```python
client.messages.send_whatsapp_template(
    to="0712345678", template="order_update", params=["Amani", "1042"]
)

# Only within 24 hours of the customer's last message
client.messages.send_whatsapp_text(to="0712345678", text="Your order is ready")

client.messages.send_instagram_text(
    to="17841400123456789",
    text="Which size?",
    quick_replies=[{"title": "Small", "payload": "SIZE_S"}],
)
```

## One-time codes

```python
from ghala import InvalidCodeError

otp = client.otp.send(identifier="0712345678", channels=["sms"], purpose="login")

try:
    client.otp.verify(otp_id=otp.otp_id, code="482193")
except InvalidCodeError as error:
    print("Tries left:", error.attempts_left)
```

## Contacts and groups

```python
contact = client.contacts.upsert(phone="0712345678", name="Asha", attributes={"city": "Arusha"})

vip = client.groups.create(name="VIP")
client.groups.add_members(vip.id, contact_ids=[contact.id])

# A described group: its members are whoever matches the rules
client.groups.create(name="Arusha", rules={"attributes": {"city": ["Arusha"]}})

for person in client.contacts.list(attributes={"city": ["Arusha"]}, suppressed=False):
    print(person.id, person.name)
```

`upsert` merges into the contact with the same number, so it is safe to call on every sign-up. Import many at once, each row imported or refused on its own:

```python
result = client.contacts.import_many(
    [{"phone": "0712345678", "name": "Asha"}, {"phone": "0754000111"}],
    group_id=vip.id,
)
print(result.created, result.updated, result.failed)
for failure in result.failures:
    print(failure.line, failure.code, failure.error)

# Or a CSV file of up to 10,000 rows
from pathlib import Path

client.contacts.import_csv(Path("contacts.csv").read_bytes(), group_id=vip.id)
```

## Opt-outs

A suppressed number gets nothing from any send or campaign. Record opt-outs that reach you outside Ghala:

```python
client.suppressions.add("0712345678", reason="opt_out")
```

Lift one with `client.suppressions.remove(phone)` only when its owner asks to hear from you again.

## Analytics and spending

```python
overview = client.analytics.overview()
print(overview.messages_today, overview.delivered, overview.failed)

week = client.analytics.activity(period="last_7_days")
print(week.totals.messages, week.deltas.messages_pct)
for day in week.series:
    print(day.bucket, day.messages, day.spend_minor)

spending = client.wallet.spending()  # this month, in minor units
print(spending.spent_minor, spending.by_channel)
```

`analytics.usage()` counts metered messages per number, and `analytics.cycle()` shows this cycle against your plan. `messages.held()` lists SMS held for review: they are sent and charged only once approved.

## Lists

Iterating fetches further pages as you reach them. `data` holds one page.

```python
for message in client.messages.list(status="failed", limit=200):
    print(message.id, message.failure_reason)
```

With `AsyncGhala`, await the list and then use `async for`.

## Webhooks

Pass the raw request body, before any JSON parsing. With FastAPI:

```python
import os
from fastapi import FastAPI, HTTPException, Request
from ghala import Webhook, WebhookVerificationError

app = FastAPI()
webhook = Webhook(os.environ["GHALA_WEBHOOK_SECRET"])


@app.post("/webhooks/ghala")
async def ghala_events(request: Request) -> dict[str, bool]:
    try:
        event = webhook.parse(await request.body(), request.headers)
    except WebhookVerificationError:
        raise HTTPException(401)
    if event.message:
        print(event.delivery_id, event.message.id, event.message.status)
    return {"ok": True}
```

Events can repeat and arrive out of order. Drop duplicates by `delivery_id`, and go by the message's `status`.

## API key scopes

Give each key only the scopes it uses. A missing one raises `PermissionDeniedError` with the code `insufficient_scope`.

| Methods | Scope |
|---|---|
| `messages.send_*` | `messages:send` |
| `messages.get`, `messages.list`, `messages.templates`, `messages.held`, `senders.list` | `messages:read` |
| `analytics.*` | `messages:read` |
| `contacts.list`, `contacts.get`, `contacts.labels`, `groups.list`, `groups.get`, `suppressions.list` | `contacts:read` |
| other `contacts.*`, `groups.*` and `suppressions.*` methods | `contacts:write` |
| `otp.send`, `otp.resend`, `otp.link` | `otp:send` |
| `otp.verify` | `otp:verify` |
| `otp.list`, `otp.summary` | `otp:read` |
| `sender_ids.list`, `sender_ids.get` | `sender_ids:read` |
| `wallet.get`, `wallet.ledger`, `wallet.spending` | `wallet:read` |

Verifying webhooks needs no API key, only the endpoint's `whsec_` secret.

## Errors

Every error derives from `GhalaError`. Branch on `code`; the wording can change.

| Error | When |
|---|---|
| `BadRequestError` | 400; `field` names the input |
| `AuthenticationError` | 401 |
| `InsufficientFundsError` | 402; nothing was sent |
| `PermissionDeniedError` | 403; a missing scope or unapproved sender ID |
| `NotFoundError` | 404 |
| `ConflictError` | 409, such as `outside_messaging_window` |
| `InvalidCodeError` | a wrong or expired one-time code |
| `RateLimitError` | 429; see `retry_after` |
| `ServerError` | 5xx |
| `APITimeoutError`, `APIConnectionError` | no answer arrived |

After a timeout, or a `ServerError` with the code `provider_unavailable`, a message may still have gone out. To try again safely, pass the same key: `idempotency_key=error.idempotency_key`. Ghala keeps keys for 24 hours.

## Retries and timeouts

The client retries twice by default, and only when repeating is safe: reads, sends with an idempotency key, and the writes Ghala documents as idempotent (`groups.add_members`, `suppressions.add`). One-time code checks and resends, and other writes such as `contacts.upsert` or `groups.create`, are not repeated once they may have reached Ghala.

```python
from ghala import Ghala, RetryPolicy

client = Ghala(timeout=10, retry=RetryPolicy(max_retries=4))
```

For a proxy, HTTP/2 or a larger pool, pass your own `httpx.Client` as `http_client`.

## Other endpoints

Call anything this version does not cover, such as campaigns or conversations, with `client.request`:

```python
client.request("GET", "/v1/campaigns", params={"limit": 50})
```

## Contributing

Contributions are welcome. [CONTRIBUTING.md](https://github.com/islandkid-20/ghala-python/blob/main/CONTRIBUTING.md) covers setup, tests and how to add an endpoint, and [SECURITY.md](https://github.com/islandkid-20/ghala-python/blob/main/SECURITY.md) covers the security checks.

## License

MIT
