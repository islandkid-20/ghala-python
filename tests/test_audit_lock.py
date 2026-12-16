from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "scripts" / "audit_lock.py"

if not SCRIPT.exists():
    pytest.skip("only in the repository", allow_module_level=True)

spec = importlib.util.spec_from_file_location("audit_lock", SCRIPT)
assert spec is not None
assert spec.loader is not None
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def test_every_version_is_checked_whatever_python_it_is_for() -> None:
    lock = """\
filelock==4.1.0 ; python_full_version < '3.11' \\
    --hash=sha256:aa
    # via virtualenv
filelock==4.3.3 ; python_full_version >= '3.11' \\
    --hash=sha256:bb
h11==0.16.0 \\
    --hash=sha256:cc
"""
    assert audit.batches(lock) == [["filelock==4.1.0", "h11==0.16.0"], ["filelock==4.3.3"]]


def test_a_line_it_cannot_check_is_an_error() -> None:
    with pytest.raises(ValueError, match="not an exact version"):
        audit.batches("h11>=0.16\n")


def test_an_empty_lock_fails(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    lock = tmp_path / "requirements-dev.txt"
    lock.write_text("")
    monkeypatch.setattr(audit, "LOCK", lock)
    assert audit.main() == 1
