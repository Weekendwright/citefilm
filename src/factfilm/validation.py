# SPDX-License-Identifier: Apache-2.0
"""Short ``where: what`` lines from pydantic's validation errors, with scene ids instead of list indexes."""

from __future__ import annotations

from pydantic import ValidationError
from pydantic_core import ErrorDetails

__all__ = ["MAX_ERRORS", "format_errors"]

MAX_ERRORS = 8


def _where(loc: tuple[int | str, ...], data: object) -> str:
    """Readable location such as ``scene factor.visual.value``. Discriminator tags in the path are skipped."""
    parts: list[str] = []
    node = data
    for key in loc:
        if (
            isinstance(node, dict)
            and isinstance(key, str)
            and key not in node
            and key in (node.get("type"), node.get("style"), node.get("kind"))
        ):
            continue  # a discriminated union's tag, not a key of the data
        child = _child(node, key)
        if isinstance(key, int):
            sid = child.get("id") if isinstance(child, dict) and parts == ["scenes"] else None
            if sid:
                parts[-1] = f"scene {sid}"
            elif parts:
                parts[-1] += f"[{key}]"
            else:
                parts.append(f"[{key}]")
        else:
            parts.append(key)
        node = child
    return ".".join(parts) or "spec"


def _child(node: object, key: int | str) -> object:
    if isinstance(node, dict):
        return node.get(key)
    if isinstance(node, list) and isinstance(key, int) and 0 <= key < len(node):
        return node[key]
    return None


def _message(err: ErrorDetails) -> str:
    msg = err["msg"].removeprefix("Value error, ")
    if err["type"] == "extra_forbidden":
        return "unknown field (check the spelling; docs/spec.md lists every field)"
    if err["type"] == "union_tag_invalid":
        ctx = err.get("ctx") or {}
        field = str(ctx.get("discriminator", "tag")).strip("'")
        return f"{field} {ctx.get('tag')!r}: one of {ctx.get('expected_tags')}"
    return msg


def format_errors(exc: ValidationError, data: object) -> str:
    """Turn pydantic's errors into short ``where: what`` lines."""
    errs = exc.errors(include_url=False)
    lines = [f"{_where(tuple(e['loc']), data)}: {_message(e)}" for e in errs[:MAX_ERRORS]]
    if len(errs) > MAX_ERRORS:
        lines.append(f"... and {len(errs) - MAX_ERRORS} more")
    return "\n".join(lines)
