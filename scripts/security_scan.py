"""Refuse files that can hide malware in this repository or its releases.

This repository holds readable text only, so anything else is suspect: a "font"
that is really JavaScript, an editor task that runs when a folder is opened, or
code pushed off-screen by spaces. Secret and vulnerability scanning are done by
gitleaks, pip-audit and CodeQL.

    python scripts/security_scan.py            # every file git tracks or would add
    python scripts/security_scan.py FILE ...   # only these (pre-commit)
    python scripts/security_scan.py --dist dist  # built packages, against the source
    python scripts/security_scan.py --installed  # every package in this environment
"""

from __future__ import annotations

import base64
import hashlib
import importlib.metadata
import re
import site
import subprocess
import sys
import tarfile
import zipfile
from collections.abc import Iterator
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
MAX_LINE = 400

TEXT_SUFFIXES = {".cfg", ".md", ".py", ".toml", ".txt", ".typed", ".yaml", ".yml"}
TEXT_NAMES = {".gitignore", "LICENSE", "METADATA", "PKG-INFO", "RECORD", "WHEEL"}
# These can run code as soon as a folder is opened or Python starts.
AUTORUN = {".devcontainer", ".idea", ".vscode", "sitecustomize.py", "usercustomize.py"}

PATTERNS = {
    "code hidden behind a long run of spaces": re.compile(r"[ \t]{80,}\S"),
    "invisible or text-reversing characters": re.compile(
        "[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff]"
    ),
    "obfuscated JavaScript": re.compile(r"_0x[0-9a-f]{4,}|global\s*(?:\.i|\[.{1,6}\])\s*="),
    "a task that runs when a folder is opened": re.compile("folder" + "Open"),
    "a known malware marker": re.compile(
        "A9-" + "4565-2|A11-" + "-#|temp_(?:auto|interactive)_push"
    ),
    "dynamic execution of decoded data": re.compile(
        r"\b(?:exec|eval)\s*\(\s*(?:compile|__import__|base64|bytes|codecs|marshal|zlib)\b"
    ),
}


def check(name: str, data: bytes) -> Iterator[str]:
    path = PurePosixPath(name)
    if AUTORUN.intersection(path.parts):
        yield "can run code automatically"
    if path.suffix not in TEXT_SUFFIXES and path.name not in TEXT_NAMES:
        yield f"unexpected file type {path.suffix or path.name!r}"
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        yield "is not text"
        return
    if "\0" in text:
        yield "is not text"
    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > MAX_LINE:
            yield f"line {number}: longer than {MAX_LINE} characters"
        for reason, pattern in PATTERNS.items():
            if pattern.search(line):
                yield f"line {number}: {reason}"


def repository_files() -> list[str]:
    command = ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"]
    output = subprocess.run(command, cwd=ROOT, check=True, capture_output=True).stdout
    return [name for name in output.decode().split("\0") if name]


def scan_files(names: list[str]) -> Iterator[str]:
    for name in names:
        path = ROOT / name
        if path.is_symlink():
            yield f"{name}: is a symbolic link"
        elif path.is_file():
            for problem in check(name, path.read_bytes()):
                yield f"{name}: {problem}"


def archive_members(archive: Path) -> Iterator[tuple[str, bytes | None]]:
    """Each member's name and content; None for links and devices."""
    if archive.suffix == ".whl":
        with zipfile.ZipFile(archive) as wheel:
            for name in wheel.namelist():
                yield name, wheel.read(name)
        return
    with tarfile.open(archive) as sdist:
        for member in sdist:
            if member.isdir():
                continue
            stream = sdist.extractfile(member) if member.isreg() else None
            yield member.name.partition("/")[2], stream.read() if stream else None


def source_of(name: str, *, wheel: bool) -> Path | None:
    """The repository file a packaged file must equal; None for build metadata."""
    if wheel:
        if name.startswith("ghala/"):
            return ROOT / "src" / name
        directory = PurePosixPath(name).parts[0]
        return None if directory.endswith(".dist-info") else ROOT / name
    return None if name == "PKG-INFO" else ROOT / name


def scan_archive(archive: Path) -> Iterator[str]:
    wheel = archive.suffix == ".whl"
    packaged = set()
    for name, data in archive_members(archive):
        label = f"{archive.name}/{name}"
        packaged.add(name)
        if data is None or name.startswith("/") or ".." in PurePosixPath(name).parts:
            yield f"{label}: unsafe archive entry"
            continue
        source = source_of(name, wheel=wheel)
        if source is not None:
            if not source.is_file() or source.read_bytes() != data:
                yield f"{label}: differs from the source"
            for problem in check(name, data):
                yield f"{label}: {problem}"
    prefix = "" if wheel else "src/"
    for path in (ROOT / "src" / "ghala").rglob("*.py"):
        name = prefix + path.relative_to(ROOT / "src").as_posix()
        if name not in packaged:
            yield f"{archive.name}: lacks {name}"


def scan_dist(directory: Path) -> Iterator[str]:
    archives = sorted(path for path in directory.iterdir() if path.name != ".gitignore")
    kinds = sorted("whl" if path.suffix == ".whl" else "sdist" for path in archives)
    if kinds != ["sdist", "whl"] or not all(p.name.endswith((".whl", ".tar.gz")) for p in archives):
        yield f"{directory}: expected exactly one wheel and one .tar.gz"
        return
    for archive in archives:
        yield from scan_archive(archive)


# Start-up files that well-known tools install. Anything else that runs code on
# start-up has to be looked at and added here by hand.
KNOWN_PTH = {"a1_coverage.pth", "distutils-precedence.pth"}


def installed_directories() -> list[Path]:
    return [path for path in map(Path, site.getsitepackages()) if path.is_dir()]


def scan_installed(directories: list[Path]) -> Iterator[str]:
    """Look for start-up code, files changed after installing, and known malware."""
    for directory in directories:
        for path in sorted(directory.iterdir()):
            if path.name in AUTORUN:
                yield f"{path.name}: runs whenever Python starts"
            if path.suffix == ".pth" and path.name not in KNOWN_PTH:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
                if any(line.startswith(("import ", "import\t")) for line in lines):
                    yield f"{path.name}: runs code whenever Python starts"
    for package in importlib.metadata.distributions(path=[str(path) for path in directories]):
        name = package.metadata["Name"]
        for file in package.files or []:
            path = Path(str(package.locate_file(file)))
            if file.hash is None or file.hash.mode != "sha256" or not path.is_file():
                continue
            data = path.read_bytes()
            digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode()
            if digest != file.hash.value:
                yield f"{name}: {file} was changed after it was installed"
            if path.suffix == ".py":
                text = data.decode("utf-8", errors="replace")
                for reason in ("a known malware marker", "dynamic execution of decoded data"):
                    if PATTERNS[reason].search(text):
                        yield f"{name}: {file}: {reason}"


def main(arguments: list[str]) -> int:
    if arguments[:1] == ["--dist"]:
        problems = list(scan_dist(Path(arguments[1])))
    elif arguments == ["--installed"]:
        problems = list(scan_installed(installed_directories()))
    else:
        problems = list(scan_files(arguments or repository_files()))
    for problem in problems:
        print(problem)
    print(f"Security scan: {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
