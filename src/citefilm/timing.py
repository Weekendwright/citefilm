# SPDX-License-Identifier: Apache-2.0
"""Scene timeline and word clocks. Pure functions, no I/O.

A word's spoken start is the LATER of two clocks when both exist: the voice model's own token time (what it
generated) and a speech recogniser's word time on the finished audio (what a listener hears). So a caption may lag
a little, but it never leads the voice.
"""

from __future__ import annotations

import difflib
import re
from collections.abc import Sequence
from dataclasses import dataclass

from .markup import match_key

__all__ = [
    "Slot",
    "Span",
    "WordTime",
    "align",
    "clock",
    "fill_gaps",
    "join_number_pieces",
    "length_problem",
    "timeline",
    "unit_times",
    "voice_word_times",
]

Span = tuple[float, float]
"""(start, end) in seconds."""


@dataclass(frozen=True)
class WordTime:
    """A word with its start and end in seconds, as a voice model or a recogniser reports it."""

    word: str
    start: float
    end: float


@dataclass(frozen=True)
class Slot:
    """One scene on the film clock (seconds).

    Attributes:
        start: Scene start.
        voice: When its narration line starts.
        end: Scene end (= the next scene's start).
    """

    start: float
    voice: float
    end: float

    @property
    def duration(self) -> float:
        """Scene length in seconds."""
        return round(self.end - self.start, 6)


def timeline(
    durations: Sequence[float],
    pres: Sequence[float],
    posts: Sequence[float],
    holds: Sequence[float] | None = None,
    *,
    end_hold: float = 0.0,
    fps: int | None = None,
) -> list[Slot]:
    """Lay scenes back to back: each is pre-pause + spoken line + post-pause, at least ``hold`` long.

    Args:
        durations: Length of each narration line.
        pres: Silence before each line.
        posts: Silence after each line.
        holds: Minimum length of each scene (default none).
        end_hold: Extra seconds after the last line.
        fps: When given, every scene boundary lands on a frame, so scenes rendered one by one join without drift.

    Raises:
        ValueError: The lists differ in length or a line has no length.
    """
    holds = list(holds) if holds is not None else [0.0] * len(durations)
    if not len(durations) == len(pres) == len(posts) == len(holds):
        raise ValueError("timeline: the lists differ in length")
    out: list[Slot] = []
    t = 0.0
    for i, (d, a, b, h) in enumerate(zip(durations, pres, posts, holds, strict=True)):
        if d <= 0:
            raise ValueError(f"scene {i}: the spoken line has no length")
        tail = b + (end_hold if i == len(durations) - 1 else 0.0)
        end = max(t + a + d + tail, t + h)
        if fps:
            end = round(round(end * fps) / fps, 6)
            if end <= t:
                end = round(t + 1.0 / fps, 6)
        out.append(Slot(round(t, 6), round(t + a, 6), round(end, 6)))
        t = end
    return out


def align(spoken: Sequence[str], heard: Sequence[WordTime]) -> list[Span | None]:
    """Match each spoken word to a heard word.

    Matching compares :func:`~citefilm.markup.match_key` forms with difflib's matching blocks, so one missing or extra
    word never shifts the rest.

    Returns:
        For each spoken word, the (start, end) of its heard word, or ``None`` when it was not heard.
    """
    a = [match_key(w) for w in spoken]
    b = [match_key(h.word) for h in heard]
    out: list[Span | None] = [None] * len(spoken)
    for blk in difflib.SequenceMatcher(a=a, b=b, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            i, j = blk.a + k, blk.b + k
            if a[i]:
                out[i] = (heard[j].start, heard[j].end)
    return out


_NUMBER_PIECE = re.compile(r"^[.,]\d")


def join_number_pieces(heard: Sequence[WordTime]) -> list[WordTime]:
    """Join numbers a recogniser split into pieces back into one word.

    Some recognisers report "7,682" as "7" + ",682" and "1.77" as "1" + ".77".

    Example:
        >>> [w.word for w in join_number_pieces([WordTime("7", 0, 1), WordTime(",682", 1, 2), WordTime("L", 2, 3)])]
        ['7,682', 'L']
    """
    out: list[WordTime] = []
    for h in heard:
        word = h.word.strip()
        if out and _NUMBER_PIECE.match(word) and out[-1].word[-1:].isdigit():
            out[-1] = WordTime(out[-1].word + word, out[-1].start, h.end)
        else:
            out.append(WordTime(word, h.start, h.end))
    return out


def fill_gaps(times: Sequence[Span | None], lo: float, hi: float) -> list[Span]:
    """Give unmatched words times spread evenly between their matched neighbours.

    Args:
        times: Per word, a span or ``None``.
        lo: Start of the line (left bound for leading gaps).
        hi: End of the line (right bound for trailing gaps).
    """
    out: list[Span] = []
    n, i = len(times), 0
    while i < n:
        known = times[i]
        if known is not None:
            out.append(known)
            i += 1
            continue
        j = i
        while j < n and times[j] is None:
            j += 1
        left = out[-1][1] if out else lo
        right_span = times[j] if j < n else None
        right = right_span[0] if right_span is not None else hi
        step = max(0.0, right - left) / (j - i)
        out += [(left + step * k, left + step * (k + 1)) for k in range(j - i)]
        i = j
    return out


def unit_times(
    unit_sizes: Sequence[int], voice: Sequence[Span], heard: Sequence[Span | None] | None = None
) -> list[Span]:
    """Return the (start, end) of each caption unit from per-spoken-word clocks.

    Args:
        unit_sizes: Spoken words per caption unit.
        voice: Per spoken word, the voice model's span.
        heard: Per spoken word, the recogniser's span or ``None``.

    Returns:
        Per unit: start = the later of the two clocks' start of its first word (never early for either clock).

    Raises:
        ValueError: The word counts differ.
    """
    heard = list(heard) if heard is not None else [None] * len(voice)
    if sum(unit_sizes) != len(voice) or len(voice) != len(heard):
        raise ValueError("unit_times: word counts differ")
    out: list[Span] = []
    k = 0
    for n in unit_sizes:
        ks, ke = voice[k][0], voice[k + n - 1][1]
        hs, he = heard[k], heard[k + n - 1]
        s = max(ks, hs[0]) if hs else ks
        e = max(ke, he[1]) if he else ke
        out.append((round(s, 3), round(max(e, s + 0.05), 3)))
        k += n
    return out


def voice_word_times(spoken: Sequence[str], tokens: Sequence[WordTime], duration: float) -> list[Span]:
    """Return a span per spoken word from the voice model's tokens; gaps are filled evenly."""
    return fill_gaps(align(spoken, tokens), 0.0, duration)


def length_problem(total: float, lo: float, hi: float) -> str | None:
    """Describe a film length outside ``lo..hi`` seconds, or return ``None``."""
    if total < lo:
        return f"too short: {total:.1f} s < {lo:.0f} s"
    if total > hi:
        return f"too long: {total:.1f} s > {hi:.0f} s"
    return None


def clock(seconds: float) -> str:
    """Format a chapter time stamp.

    Example:
        >>> clock(0), clock(65.4), clock(3723)
        ('0:00', '1:05', '1:02:03')
    """
    h, rest = divmod(int(seconds), 3600)
    m, s = divmod(rest, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"
