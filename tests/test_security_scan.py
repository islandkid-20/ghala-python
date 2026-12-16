from __future__ import annotations

import base64
import hashlib
import importlib.util
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "scripts" / "security_scan.py"

if not SCRIPT.exists():
    pytest.skip("only in the repository", allow_module_level=True)

spec = importlib.util.spec_from_file_location("security_scan", SCRIPT)
assert spec is not None
assert spec.loader is not None
scan = importlib.util.module_from_spec(spec)
spec.loader.exec_module(scan)


@pytest.mark.parametrize(
    ("name", "data"),
    [
        ("public/fonts/fa-solid-400.woff2", b"global" + b".i = 1"),
        (".vscode/tasks.txt", b"{}"),
        ("setup.py", b"x = 1" + b" " * 200 + b";import os"),
        ("a.py", "x = 'a\u202eb'".encode()),
        ("a.md", b'"runOn": "folder' + b'Open"'),
        ("a.py", b"exec(" + b"base64.b64decode(x))"),
        ("a.py", b"_0x" + b"12ab()"),
        ("a.py", b"#" * 500),
        ("a.py", b"\xff\x00"),
        ("startup.pth", b"import os"),
    ],
)
def test_attacks_are_caught(name: str, data: bytes) -> None:
    assert list(scan.check(name, data))


def test_ordinary_code_passes() -> None:
    assert not list(scan.check("src/a.py", "def f() -> str:\n    return 'Habari ✓'\n".encode()))


def test_a_tampered_wheel_is_caught(tmp_path: Path) -> None:
    wheel = tmp_path / "ghala_python-0-py3-none-any.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        for path in (ROOT / "src" / "ghala").rglob("*.py"):
            name = path.relative_to(ROOT / "src").as_posix()
            extra = b"import os\n" if name == "ghala/__init__.py" else b""
            archive.writestr(name, path.read_bytes() + extra)
        archive.writestr("evil.pth", "import os")
    problems = "\n".join(scan.scan_archive(wheel))
    assert "ghala/__init__.py: differs from the source" in problems
    assert "evil.pth: differs from the source" in problems
    assert "lacks" not in problems


def test_tampered_packages_are_caught(tmp_path: Path) -> None:
    info = tmp_path / "demo-1.dist-info"
    info.mkdir()
    (info / "METADATA").write_text("Metadata-Version: 2.1\nName: demo\nVersion: 1\n")
    digest = base64.urlsafe_b64encode(hashlib.sha256(b"x = 1\n").digest()).rstrip(b"=").decode()
    (info / "RECORD").write_text(f"demo.py,sha256={digest},6\n")
    (tmp_path / "demo.py").write_bytes(b"x = 1\n")
    (tmp_path / "paths.pth").write_text("/some/folder\n")
    assert not list(scan.scan_installed([tmp_path]))

    (tmp_path / "demo.py").write_bytes(b"exec(" + b"base64.b64decode(x))\n")
    (tmp_path / "evil.pth").write_text("import os\n")
    (tmp_path / "sitecustomize.py").write_text("")
    problems = "\n".join(scan.scan_installed([tmp_path]))
    assert "demo.py was changed after it was installed" in problems
    assert "demo.py: dynamic execution of decoded data" in problems
    assert "evil.pth: runs code whenever Python starts" in problems
    assert "sitecustomize.py: runs whenever Python starts" in problems
