"""Generate ``ghala._sync`` from ``ghala._async``.

Run it after changing the async package. ``--check`` fails when the generated
code is out of date, which CI uses.
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "src" / "ghala"
HEADER = "# Generated from ghala/_async by scripts/generate_sync.py. Do not edit.\n"
RULES = [
    (r"``ghala\._sync`` is generated from this package\.", "Generated from ``ghala._async``."),
    (r"The asynchronous client", "The synchronous client"),
    (r"\basync (def|for|with)\b", r"\1"),
    (r"\bawait ", ""),
    (r"\b__a(enter|exit|iter)__\b", r"__\1__"),
    (r"\baclose\b", "close"),
    (r"\bimport asyncio\b", "import time"),
    (r"\basyncio\.sleep\b", "time.sleep"),
    (r"\bAsync(?=[A-Z])", ""),
]


def generate(source: str) -> str:
    for pattern, replacement in RULES:
        source = re.sub(pattern, replacement, source)
    return HEADER + source


def tidy(code: str, name: str) -> str:
    for command in (["check", "--fix", "--quiet", "--select", "I"], ["format", "--quiet"]):
        code = subprocess.run(
            [sys.executable, "-m", "ruff", *command, "--stdin-filename", name, "-"],
            input=code,
            capture_output=True,
            text=True,
            check=True,
            cwd=PACKAGE.parent.parent,
        ).stdout
    return code


def main() -> int:
    check = "--check" in sys.argv[1:]
    target = PACKAGE / "_sync"
    target.mkdir(exist_ok=True)
    stale = []
    sources = sorted((PACKAGE / "_async").glob("*.py"))
    for source in sources:
        output = target / source.name
        code = tidy(generate(source.read_text(encoding="utf-8")), str(output))
        if output.exists() and output.read_text(encoding="utf-8") == code:
            continue
        stale.append(source.name)
        if not check:
            output.write_text(code, encoding="utf-8")
    extra = {path.name for path in target.glob("*.py")} - {path.name for path in sources}
    if check and (stale or extra):
        print("Out of date:", *stale, *sorted(extra))
        print("Run: python scripts/generate_sync.py")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
