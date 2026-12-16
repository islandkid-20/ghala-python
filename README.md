# ghala-python

Python SDK for the [Ghala](https://ghala.io) messaging API: SMS, WhatsApp, Instagram and one-time codes.

This is an independent project, not an official Ghala package.

- Sync and async clients with the same methods
- Retries that never send a message twice
- Typed responses and errors, one dependency (`httpx`)
- Python 3.10 and newer

## Install

Not on PyPI yet. From a copy of this repository:

```bash
pip install .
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
| `messages.get`, `messages.list`, `messages.templates`, `senders.list` | `messages:read` |
| `otp.send`, `otp.resend`, `otp.link` | `otp:send` |
| `otp.verify` | `otp:verify` |
| `otp.list`, `otp.summary` | `otp:read` |
| `sender_ids.list`, `sender_ids.get` | `sender_ids:read` |
| `wallet.get`, `wallet.ledger` | `wallet:read` |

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

The client retries twice by default, and only when repeating is safe. One-time code checks and resends are not repeated once they may have reached Ghala.

```python
from ghala import Ghala, RetryPolicy

client = Ghala(timeout=10, retry=RetryPolicy(max_retries=4))
```

For a proxy, HTTP/2 or a larger pool, pass your own `httpx.Client` as `http_client`.

## Other endpoints

Call anything this version does not cover, such as contacts or campaigns, with `client.request`:

```python
client.request("GET", "/v1/contacts", params={"limit": 50})
```

## Development

Edit `src/ghala/_async`; the sync client is generated from it.

```bash
pip install --require-hashes --only-binary :all: -r requirements-dev.txt
pip install --no-deps --no-build-isolation -e .
pre-commit install
python scripts/generate_sync.py
ruff format . && ruff check . && mypy && pytest --cov
```

Tests never use the network. See [SECURITY.md](SECURITY.md) for the security checks.

## License

MIT
