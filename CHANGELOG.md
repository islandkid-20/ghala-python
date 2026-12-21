# Changelog

This project follows [Semantic Versioning](https://semver.org).

## 0.2.0 (2026-12-21)

New:

- **Contacts**: `contacts.list` (search, group, attribute and opt-out filters), `get`, `upsert`, `replace`, `delete`, `labels`, and bulk import with `import_many` (up to 10,000 rows) or `import_csv`.
- **Groups**: hand-picked or described by rules. `groups.list`, `get`, `create`, `update`, `delete`, and `add_members`, `remove_members`, `remove_member`, `move_members`.
- **Opt-outs**: `suppressions.list`, `add` and `remove`.
- **Analytics**: `analytics.overview`, `activity` (a period or your own dates, with a series and the change from the period before), `usage` per number, and `cycle` against your plan.
- `messages.held` lists SMS held for review, and `wallet.spending` shows spend per channel and top-ups.

Changed:

- `groups.add_members` and `suppressions.add` are retried after a connection failure or server error, because Ghala documents them as idempotent. Other new writes are not repeated once they may have arrived.
- Dates (`datetime.date`) are accepted wherever the API takes a day, such as `analytics.activity(start=..., end=...)`.
- The PyPI page now ends with this changelog.

No breaking changes: code written for 0.1.0 works unchanged.

## 0.1.0 (2026-12-16)

- `Ghala` and `AsyncGhala` clients with pooled connections and safe retries.
- Messages: SMS, WhatsApp templates and text, Instagram, history and templates.
- One-time codes: send, resend, verify, list and summary.
- Senders, sender IDs, wallet and ledger.
- Webhook signature verification.
