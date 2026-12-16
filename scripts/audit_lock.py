"""Check every locked version for malicious or vulnerable releases.

pip-audit skips versions meant for another Python or system, so run alone it
misses them. This passes it every version in the lock.
"""

from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

LOCK = Path(__file__).resolve().parent.parent / "requirements-dev.txt"
PIN = re.compile(r"^([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?==([^\s;\\]+)")


def batches(lock: str) -> list[list[str]]:
    """Split the pins so that no batch names a package twice, which pip-audit rejects."""
    versions: dict[str, list[str]] = {}
    for line in lock.splitlines():
        if not line.strip() or line[0] in " #":
            continue
        pin = PIN.match(line)
        if pin is None:
            raise ValueError(f"not an exact version: {line}")
        found = versions.setdefault(pin[1].lower(), [])
        if pin[2] not in found:
            found.append(pin[2])
    count = max(map(len, versions.values()), default=0)
    return [
        [f"{name}=={found[i]}" for name, found in versions.items() if i < len(found)]
        for i in range(count)
    ]


def main() -> int:
    pins = batches(LOCK.read_text(encoding="utf-8"))
    if not pins:
        print(f"{LOCK.name} has no versions to check", file=sys.stderr)
        return 1
    failed = False
    with tempfile.TemporaryDirectory() as folder:
        for batch in pins:
            path = Path(folder, "requirements.txt")
            path.write_text("\n".join(batch) + "\n", encoding="utf-8")
            command = [sys.executable, "-m", "pip_audit", "-s", "osv"]
            command += ["--disable-pip", "--no-deps", "-r", str(path)]
            failed |= subprocess.run(command, check=False).returncode != 0
    print(f"Checked {sum(map(len, pins))} locked versions")
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
