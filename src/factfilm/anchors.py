# SPDX-License-Identifier: Apache-2.0
"""``at`` values: seconds, or ``"@word"`` anchors that follow the voice.

Every ``at`` field and every field ending in ``_at`` (``count_at``, ``note_at``...) takes seconds after the scene
start, or an anchor: ``"@factor"`` (when the first caption word starting with "factor" is spoken), ``"@mars#2"``
(its second occurrence) or ``"@factor+0.5"`` (with an offset). Anchors match the written side of the markup and
ignore case and punctuation.

Pure functions, no I/O.
"""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from .errors import SpecError
from .jsontypes import JSONValue
from .markup import norm

__all__ = ["ANCHOR_PATTERN", "Anchor", "TimedWord", "is_at_key", "iter_at_values", "parse_anchor", "resolve_tree"]

ANCHOR_PATTERN = r"^@([^@+\-#\s]+)(?:#(\d+))?([+\-]\d+(?:\.\d+)?)?$"
_AT = re.compile(ANCHOR_PATTERN)


@dataclass(frozen=True)
class Anchor:
    """A parsed ``"@word#n+offset"`` anchor.

    Attributes:
        word: Normalised word prefix to look for.
        nth: Which occurrence (1 = the first).
        offset: Seconds added to the word's start.
    """

    word: str
    nth: int = 1
    offset: float = 0.0


@dataclass(frozen=True)
class TimedWord:
    """A caption word with its spoken start on the film clock (seconds)."""

    text: str
    start: float


def is_at_key(key: str) -> bool:
    """Return whether a field name holds an ``at`` value (``at`` or ``*_at``)."""
    return key == "at" or key.endswith("_at")


def parse_anchor(value: str) -> Anchor:
    """Parse an anchor string.

    Raises:
        SpecError: The string is not a valid anchor.

    Example:
        >>> parse_anchor("@mars#2+0.5")
        Anchor(word='mars', nth=2, offset=0.5)
    """
    m = _AT.match(value.strip())
    if not m or not norm(m.group(1)):
        raise SpecError(f"bad anchor {value!r}", hint="use seconds, or '@word', '@word#2', '@word+0.5'")
    return Anchor(norm(m.group(1)), int(m.group(2) or 1), float(m.group(3) or 0.0))


def iter_at_values(node: JSONValue, path: str = "") -> Iterator[tuple[str, JSONValue]]:
    """Yield ``(path, value)`` for every ``at`` / ``*_at`` value inside a visual block."""
    if isinstance(node, dict):
        for k, v in node.items():
            p = f"{path}.{k}" if path else k
            if is_at_key(k) and not isinstance(v, (dict, list)):
                yield p, v
            else:
                yield from iter_at_values(v, p)
    elif isinstance(node, list):
        for j, v in enumerate(node):
            yield from iter_at_values(v, f"{path}[{j}]")


def matches(anchor: Anchor, words: Sequence[str]) -> int:
    """Return how many of ``words`` (caption words) the anchor's word prefix matches."""
    return sum(1 for w in words if norm(w).startswith(anchor.word))


def resolve_at(value: JSONValue, scene_start: float, words: Sequence[TimedWord]) -> float:
    """Turn an ``at`` value into seconds after the scene start.

    Args:
        value: Seconds, an anchor string, or ``None`` (= 0).
        scene_start: The scene's start on the film clock.
        words: The scene's caption words with their spoken starts on the film clock.

    Raises:
        SpecError: An anchor matches no word, or the value is neither seconds nor an anchor.
    """
    if value is None:
        return 0.0
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise SpecError(f"bad `at` value {value!r}", hint="use seconds or '@word'")
    if not isinstance(value, str):
        return round(float(value), 3)
    anchor = parse_anchor(value)
    nth = anchor.nth
    for w in words:
        if norm(w.text).startswith(anchor.word):
            nth -= 1
            if nth == 0:
                return round(max(0.0, w.start - scene_start + anchor.offset), 3)
    raise SpecError(f"anchor {value!r}: no word starting with {anchor.word!r} in this scene")


def resolve_tree(node: JSONValue, scene_start: float, words: Sequence[TimedWord]) -> JSONValue:
    """Return a copy of a visual block with every ``at`` value turned into seconds after the scene start."""
    if isinstance(node, dict):
        return {
            k: resolve_at(v, scene_start, words)
            if is_at_key(k) and not isinstance(v, (dict, list))
            else resolve_tree(v, scene_start, words)
            for k, v in node.items()
        }
    if isinstance(node, list):
        return [resolve_tree(v, scene_start, words) for v in node]
    return node
