# Contributing

Thank you for helping. Bug reports, documentation fixes and new endpoints are all welcome.

For anything larger than a small fix, open an issue first so we can agree on the approach before you spend time on it. Report security problems privately, as [SECURITY.md](SECURITY.md) describes.

## Set up

You need Python 3.11 or newer and git. The SDK also runs on Python 3.10, which CI tests, but the commit hooks do not.

```bash
git clone https://github.com/YOUR-USERNAME/ghala-python.git
cd ghala-python
python -m venv .venv
source .venv/bin/activate   # Windows: .venv\Scripts\activate
python -m pip install --require-hashes --only-binary :all: -r requirements-dev.txt
python -m pip install --no-deps --no-build-isolation -e .
pre-commit install
```

You do not need a Ghala account: the tests use fake answers and never touch the network.

## Make a change

1. Create a branch from `main`.
2. Edit the async code in `src/ghala/_async`. **Never edit `src/ghala/_sync`**: it is generated.
3. Run `python scripts/generate_sync.py` to update the sync client.
4. Add tests. A test that uses the `call` fixture runs against both clients.
5. Run every check:

   ```bash
   ruff format . && ruff check . && mypy && pytest --cov
   ```

6. Add a line to `CHANGELOG.md` if users will notice the change.
7. Open a pull request that says what changed and why.

## Where things are

| Path | Holds |
|---|---|
| `src/ghala/_async` | clients, resources, paging and transport |
| `src/ghala/_core.py` | request building, errors and retry rules, with no I/O |
| `src/ghala/types.py` | request and response types |
| `src/ghala/webhooks.py` | webhook verification |
| `scripts` | sync generator and security scanner |

## Add an endpoint

Take names and types from Ghala's [OpenAPI description](https://docs.ghala.io/openapi.yaml), and link the page you used in the pull request. Then keep to these rules:

- **Never send twice.** Pass an idempotency key only when Ghala documents one for that endpoint. Without a key, a write is not repeated once it may have arrived, unless Ghala documents the endpoint as idempotent: then mark the request `idempotent=True`.
- **Record the change** under the next version in `CHANGELOG.md`. It is shown on the PyPI page, so write it for the people using the package.
- **Never fail on a response's shape.** The message may already be sent and charged. Mark a field that can be missing as `| None`.
- **Keep private data out.** Use `repr=False` for message text, and never log keys, codes, phone numbers or bodies.
- **Document the scope** the method needs in the README table.

## Dependencies

The SDK depends on `httpx` alone, and a new runtime dependency needs a strong reason. [SECURITY.md](SECURITY.md) explains how to update the locked development tools.

The security scan accepts text files only, and refuses editor folders such as `.vscode`. Keep those out of your commits.

## Never commit secrets

Do not put real API keys, webhook secrets, phone numbers or customer messages in code, tests, issues or pull requests. If a key does leak, revoke it in the Ghala dashboard straight away: deleting the commit is not enough.

A test key can text real phones, so use only your own number when you try something for real.

## Be kind

Be respectful and assume good intentions. Maintainers may remove comments or block people who harass others.

## License

By contributing, you agree that your work is released under the [MIT License](LICENSE).
