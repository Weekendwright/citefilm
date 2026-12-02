# SPDX-License-Identifier: Apache-2.0
"""Content-addressed cache helpers: a key covers every input, files are written atomically."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .jsontypes import JSONValue

__all__ = ["content_key", "hash_tree", "read_json", "write_json"]


def content_key(*parts: JSONValue, length: int = 20) -> str:
    """Return a stable hex key for JSON-serialisable parts (key order inside dicts does not matter)."""
    blob = json.dumps(parts, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:length]


def hash_tree(*folders_or_files: Path) -> str:
    """Return a hash of the names and bytes of every file under the given folders (and of the given files)."""
    h = hashlib.sha256()
    for root in folders_or_files:
        files = [root] if root.is_file() else sorted(p for p in root.rglob("*") if p.is_file())
        for f in files:
            if "__pycache__" in f.parts:
                continue
            rel = f.name if f == root else f.relative_to(root).as_posix()
            h.update(rel.encode("utf-8") + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


def read_json(path: Path) -> JSONValue | None:
    """Return the JSON in ``path``, or ``None`` when it is missing or unreadable."""
    try:
        data: JSONValue = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data


def write_json(path: Path, data: JSONValue) -> None:
    """Write JSON atomically (a reader never sees half a file)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    tmp.replace(path)
