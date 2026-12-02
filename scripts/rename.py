#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Rename the whole project in one go: package folder, CLI command, plugin, environment variables, docs, README.

    python scripts/rename.py NEWNAME        (or scripts/rename.sh NEWNAME)

NEWNAME: a-z and 0-9, starting with a letter, 2-31 characters. Every text file that mentions the old name is
rewritten (lowercase, Capitalised and UPPERCASE forms) and every file or folder whose name contains it is moved.
Run it on a clean checkout, then review with ``git diff --stat``, run ``uv lock`` and the tests.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = re.compile(r"^[a-z][a-z0-9]{1,30}$")
SKIP_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        "__pycache__",
        ".venv",
        "venv",
        "out",
        "build",
        "dist",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".hypothesis",
        ".uv-cache",
    }
)
_CURRENT = re.compile(r'^PROJECT_NAME = "([a-z][a-z0-9]*)"$', re.MULTILINE)


@dataclass(frozen=True)
class Result:
    """What a rename changed."""

    old: str
    new: str
    files_changed: int
    paths_moved: int


def current_name(root: Path) -> str:
    """Return the project name from ``src/<name>/names.py``.

    Raises:
        SystemExit: No names.py with a ``PROJECT_NAME`` line.
    """
    for names in sorted((root / "src").glob("*/names.py")):
        m = _CURRENT.search(names.read_text(encoding="utf-8"))
        if m:
            return m.group(1)
    raise SystemExit(f"cannot find PROJECT_NAME in {root}/src/*/names.py")


def walk(root: Path) -> Iterator[Path]:
    """Yield every file and folder below ``root``, skipping dependency, cache and build folders."""
    for p in sorted(root.iterdir()):
        if p.name in SKIP_DIRS or p.name.endswith(".egg-info"):
            continue
        yield p
        if p.is_dir() and not p.is_symlink():
            yield from walk(p)


def rewrite(text: str, old: str, new: str) -> str:
    """Replace the UPPERCASE, Capitalised and lowercase forms of ``old`` with the same forms of ``new``."""
    for a, b in ((old.upper(), new.upper()), (old.capitalize(), new.capitalize()), (old, new)):
        text = text.replace(a, b)
    return text


def rename(root: Path, new: str) -> Result:
    """Rename the project at ``root`` to ``new``.

    Raises:
        ValueError: ``new`` is not a valid name.
    """
    if not NAME.fullmatch(new):
        raise ValueError(f"{new!r}: use a-z and 0-9, starting with a letter, 2-31 characters")
    old = current_name(root)
    if old == new:
        return Result(old, new, 0, 0)
    paths = list(walk(root))
    changed = 0
    for f in paths:
        if not f.is_file() or f.is_symlink():
            continue
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue  # binary (fonts, images)
        updated = rewrite(text, old, new)
        if updated != text:
            f.write_text(updated, encoding="utf-8")
            changed += 1
    moved = 0
    for p in sorted((p for p in paths if old in p.name), key=lambda p: len(p.parts), reverse=True):
        p.rename(p.with_name(p.name.replace(old, new)))
        moved += 1
    return Result(old, new, changed, moved)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``rename.py NEWNAME``. Exit code 2 for a bad name."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 1 or not NAME.fullmatch(args[0]):
        sys.stderr.write("usage: rename.py NEWNAME   (a-z and 0-9, starting with a letter, 2-31 characters)\n")
        return 2
    r = rename(ROOT, args[0])
    if r.old == r.new:
        print(f"already named {r.new}")
        return 0
    print(f"renamed {r.old} -> {r.new}: {r.files_changed} file(s) rewritten, {r.paths_moved} path(s) moved")
    print(f"next: uv lock && uv sync (the CLI is now '{r.new}')")
    print("      uv run ruff check --fix .   (a new name can change the sorted import order)")
    print("      make check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
