"""Build the PyPI page from README.md followed by CHANGELOG.md.

PyPI shows only the package description, so the changelog is appended to it
here: CHANGELOG.md stays the one place to write it, and every release's page
lists what changed. Needs nothing beyond hatchling itself.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from hatchling.metadata.plugin.interface import MetadataHookInterface

_HEADING = re.compile(r"^(#{1,5}) ")


class ChangelogReadmeHook(MetadataHookInterface):
    PLUGIN_NAME = "custom"

    def update(self, metadata: dict[str, Any]) -> None:
        root = Path(self.root)
        readme = (root / "README.md").read_text(encoding="utf-8").rstrip()
        changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8").strip()
        changelog = _demote_headings(changelog)
        metadata["readme"] = {
            "content-type": "text/markdown",
            "text": f"{readme}\n\n{changelog}\n",
        }


def _demote_headings(text: str) -> str:
    """One level down, so "# Changelog" sits under the README's own title.

    Lines inside fenced code blocks are left alone.
    """
    lines, fenced = [], False
    for line in text.splitlines():
        if line.lstrip().startswith("```"):
            fenced = not fenced
        lines.append(line if fenced else _HEADING.sub(r"#\1 ", line))
    return "\n".join(lines)
