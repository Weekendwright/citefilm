# SPDX-License-Identifier: Apache-2.0
"""Word-by-word caption lines. Pure functions, no I/O.

Rules: a word is drawn from its spoken start + :data:`LAG`. A line holds at most ``max_words`` words and
:data:`MAX_CHARS` characters; a pause longer than :data:`MAX_GAP`, a sentence end or a new scene closes it. A line
clears :data:`LINGER` after its last word, or when the next line starts. Names (runs of capitalised words) stay on
one line when they fit.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass, field, replace

__all__ = ["LAG", "LINGER", "MAX_CHARS", "MAX_GAP", "MIN_SHOW", "CapLine", "CapWord", "early_words", "lines", "srt"]

LAG = 0.08
"""Seconds after the spoken start before a word is drawn."""
LINGER = 0.30
"""Seconds a finished line stays after its last word."""
MAX_GAP = 0.60
"""Seconds of silence that close a line."""
MAX_CHARS = 32
"""A line never grows wider than this many characters."""
MIN_SHOW = 0.25
"""Seconds the last word of a line stays visible at least."""
_SENTENCE_END = re.compile(r"[.!?…:;]['\")\]]*$")


@dataclass(frozen=True)
class CapWord:
    """A caption word on the film clock.

    Attributes:
        text: The written form.
        start: Spoken start (the later clock), in seconds.
        end: Spoken end, in seconds.
        scene: Index of the scene it belongs to.
    """

    text: str
    start: float
    end: float
    scene: int = 0

    @property
    def show(self) -> float:
        """When the word is drawn."""
        return round(self.start + LAG, 3)


@dataclass(frozen=True)
class CapLine:
    """One caption line: shown from ``show`` until ``hide``, its words appearing one by one."""

    show: float
    hide: float
    words: tuple[CapWord, ...] = field(default_factory=tuple)

    @property
    def text(self) -> str:
        """The whole line."""
        return " ".join(w.text for w in self.words)

    def shown(self, t: float) -> int:
        """Return how many words are visible at time ``t`` (0 = the line is not shown)."""
        if not self.show <= t < self.hide:
            return 0
        return sum(1 for w in self.words if t >= w.show)


def _width(words: Sequence[CapWord]) -> int:
    return len(" ".join(w.text for w in words))


def _name_pair(a: CapWord, b: CapWord, max_gap: float) -> bool:
    """Two capitalised words in a row with no punctuation or pause between them read as one name."""
    return (
        a.text[:1].isupper()
        and b.text[:1].isupper()
        and a.text[-1:].isalnum()
        and a.scene == b.scene
        and b.start - a.end <= max_gap
    )


def _breaks_before(cur: Sequence[CapWord], w: CapWord, max_words: int, max_gap: float, max_chars: int) -> bool:
    prev = cur[-1]
    return (
        len(cur) >= max_words
        or w.start - prev.end > max_gap
        or bool(_SENTENCE_END.search(prev.text))
        or w.scene != prev.scene
        or _width([*cur, w]) > max_chars
    )


def _name_run(words: Sequence[CapWord], i: int, max_gap: float) -> list[CapWord]:
    j = i
    while j + 1 < len(words) and _name_pair(words[j], words[j + 1], max_gap):
        j += 1
    return list(words[i : j + 1])


def lines(
    words: Sequence[CapWord],
    max_words: int = 4,
    *,
    max_gap: float = MAX_GAP,
    max_chars: int = MAX_CHARS,
    linger: float = LINGER,
    keep_names: bool = True,
) -> list[CapLine]:
    """Group caption words into lines (see the module docstring for the rules).

    Args:
        words: Caption words in spoken order.
        max_words: Words per line at most.
        max_gap: Seconds of silence that close a line.
        max_chars: Characters per line at most.
        linger: Seconds a line stays after its last word.
        keep_names: When a name would not fit on the current line, end the line before the name.

    Returns:
        Lines in order; they never overlap and never show a word before it is spoken.
    """
    groups: list[list[CapWord]] = []
    cur: list[CapWord] = []
    for i, w in enumerate(words):
        if cur:
            if _breaks_before(cur, w, max_words, max_gap, max_chars):
                groups.append(cur)
                cur = []
            elif keep_names and len(cur) >= 2 and not _name_pair(cur[-1], w, max_gap):
                run = _name_run(words, i, max_gap)
                fits_alone = len(run) <= max_words and _width(run) <= max_chars
                too_long_here = len(cur) + len(run) > max_words or _width(cur + run) > max_chars
                if len(run) >= 2 and fits_alone and too_long_here:
                    groups.append(cur)
                    cur = []
        cur.append(w)
    if cur:
        groups.append(cur)

    shows = [g[0].show for g in groups]
    out: list[CapLine] = []
    for i, g in enumerate(groups):
        last = g[-1]
        hide = last.end + linger
        if i + 1 < len(groups):
            hide = min(hide, shows[i + 1])
        hide = max(hide, last.show + MIN_SHOW)
        if i + 1 < len(groups):
            hide = min(hide, shows[i + 1])  # the minimum never overlaps the next line
        out.append(CapLine(shows[i], round(hide, 3), tuple(g)))
    return out


def shift(line: CapLine, offset: float, *, end: float | None = None) -> CapLine:
    """Return ``line`` moved by ``-offset`` seconds (to a scene's own clock), clipped at ``end`` if given."""
    hide = line.hide if end is None else min(line.hide, end)
    return replace(line, show=round(line.show - offset, 3), hide=round(hide - offset, 3))


def early_words(caps: Sequence[CapLine], truth: Sequence[float]) -> list[tuple[str, float]]:
    """Find words drawn before they are said.

    Args:
        caps: Caption lines.
        truth: Spoken starts, one per caption word, in order.

    Returns:
        ``[(word, seconds early)]``; empty when every word waits for the voice.

    Raises:
        ValueError: The word counts differ.
    """
    flat = [(ln, w) for ln in caps for w in ln.words]
    if len(flat) != len(truth):
        raise ValueError("early_words: word counts differ")
    bad: list[tuple[str, float]] = []
    for (ln, w), t in zip(flat, truth, strict=True):
        first_visible = max(w.show, ln.show)
        if first_visible < t - 1e-6:
            bad.append((w.text, round(t - first_visible, 3)))
    return bad


def _timestamp(x: float) -> str:
    ms = round(x * 1000)
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def srt(caps: Sequence[CapLine]) -> str:
    """Return SubRip captions, one cue per caption line, for players and upload sites."""
    return "\n".join(
        f"{i}\n{_timestamp(ln.show)} --> {_timestamp(ln.hide)}\n{ln.text}\n" for i, ln in enumerate(caps, 1)
    )
