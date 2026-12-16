# Security

Report a vulnerability privately with **Report a vulnerability** on the repository's Security tab. Please do not open a public issue.

## Checks

| When | What runs |
|---|---|
| Every commit | hidden malware scan, gitleaks, Ruff security rules, zizmor; a package audit when dependencies change |
| Every pull request, push to `main`, and weekly | the above, gitleaks over the whole history, package audits, a scan of installed packages, CodeQL |
| Every release | all of the above, then a check that the packages match the source exactly |

Commit hooks can be skipped, so CI repeats them. Turn the hooks on with `pre-commit install`.

## Python packages

- The SDK needs one package, `httpx`.
- Development and release tools are locked in `requirements-dev.txt` to exact versions and hashes. They install from wheels only, so no package's setup script runs.
- Locked versions are at least 7 days old when chosen. Most hijacked releases are found and removed sooner.
- `pip-audit` reads the OSV database, which lists malicious releases as well as vulnerable ones. Its default source misses releases PyPI has removed.
- `python scripts/audit_lock.py` gives `pip-audit` every locked version, including those meant for another Python or system.
- `python scripts/security_scan.py --installed` finds packages changed after installing, and code that runs whenever Python starts.

To update the lock, with [uv](https://docs.astral.sh/uv/) 0.9.17 or newer:

```bash
uv pip compile pyproject.toml --extra dev --universal --python-version 3.10 \
  --generate-hashes --no-header --upgrade --exclude-newer "7 days" -o requirements-dev.txt
```

Releases use PyPI trusted publishing, so no upload token exists.
