# SPDX-License-Identifier: Apache-2.0
"""The pure part of a build: from voiced lines (and heard word times) to a timed plan.

Scene slots, caption words and lines, chapters, each scene's page data, the contact-sheet frame times, the caption
sync measure and ``script.md``. No I/O: :mod:`citefilm.build` feeds it and writes the results.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .anchors import TimedWord, iter_at_values, resolve_tree
from .backends import VoicedLine
from .captions import CapLine, CapWord, lines, shift
from .jsontypes import JSONObject, JSONValue
from .markup import Unit, display_text, match_key
from .spec import Spec
from .timing import (
    Slot,
    Span,
    WordTime,
    align,
    clock,
    join_number_pieces,
    timeline,
    unit_times,
    voice_word_times,
)

__all__ = ["Plan", "caption_sync", "heard_spans", "plan", "scene_payload", "script_md", "still_time", "word_clocks"]

Chapter = tuple[float, str]


@dataclass(frozen=True)
class Plan:
    """Everything timed: scene slots, caption words and lines, chapters, total length (seconds)."""

    slots: list[Slot]
    words: list[CapWord]
    captions: list[CapLine]
    chapters: list[Chapter]
    total: float


def heard_spans(units: Sequence[Unit], heard: Sequence[WordTime]) -> list[Span | None]:
    """Per spoken word, the span the recogniser heard it at, or ``None``.

    Words are matched as spoken first. A caption unit with no match is then looked for in its written form, because a
    recogniser writes "forty-nine" as "49": the first written word must appear among the heard words that are not
    matched yet, after the previous match.
    """
    heard = join_number_pieces(heard)
    spoken = [w for u in units for w in u.spoken]
    spans = align(spoken, heard)
    taken = {s for s in spans if s is not None}
    k, after = 0, float("-inf")
    for u in units:
        n = len(u.spoken)
        mine = spans[k : k + n]
        if any(s is not None for s in mine):
            after = max(s[0] for s in mine if s is not None)
        elif (written := u.display.split()) and (key := match_key(written[0])):
            hit = next(
                (h for h in heard if match_key(h.word) == key and h.start >= after and (h.start, h.end) not in taken),
                None,
            )
            if hit is not None:
                spans[k] = (hit.start, hit.end)
                taken.add((hit.start, hit.end))
                after = hit.start
        k += n
    return spans


def word_clocks(
    spec: Spec, voiced: Sequence[VoicedLine], heard: Sequence[Sequence[WordTime]] | None
) -> list[list[Span]]:
    """Return, per scene, the span of every caption unit relative to the start of its narration line."""
    out: list[list[Span]] = []
    for i, sc in enumerate(spec.scenes):
        spoken = sc.spoken_words
        voice = voice_word_times(spoken, voiced[i].words, voiced[i].duration)
        listener = heard_spans(sc.units, heard[i]) if heard is not None else None
        out.append(unit_times([len(u.spoken) for u in sc.units], voice, listener))
    return out


def plan(spec: Spec, voiced: Sequence[VoicedLine], heard: Sequence[Sequence[WordTime]] | None, fps: int) -> Plan:
    """Time the whole film from the voiced lines (and, when given, the heard word times)."""
    times = word_clocks(spec, voiced, heard)
    slots = timeline(
        [v.duration for v in voiced],
        [s.pre for s in spec.scenes],
        [s.post for s in spec.scenes],
        [s.hold for s in spec.scenes],
        end_hold=spec.end_hold,
        fps=fps,
    )
    words = [
        CapWord(u.display, slots[i].voice + a, slots[i].voice + b, scene=i)
        for i, sc in enumerate(spec.scenes)
        for u, (a, b) in zip(sc.units, times[i], strict=True)
    ]
    caps = lines(words, max_words=spec.captions.max_words)
    chapters = [(slots[i].start, sc.chapter) for i, sc in enumerate(spec.scenes) if sc.chapter]
    return Plan(slots, words, caps, chapters, slots[-1].end)


def scene_payload(spec: Spec, i: int, p: Plan) -> JSONObject:
    """Return the data for scene ``i``'s page, on the scene's own clock (``window.FF`` in the template)."""
    sc, slot = spec.scenes[i], p.slots[i]
    timed = [TimedWord(w.text, w.start) for w in p.words if w.scene == i]
    captions: list[JSONValue] = [
        {
            "show": ln.show,
            "hide": ln.hide,
            "words": [{"text": w.text, "show": round(w.show - slot.start, 3)} for w in ln.words],
        }
        for ln in (shift(c, slot.start, end=slot.end) for c in p.captions if c.words[0].scene == i)
    ]
    chapter_n = sum(1 for s in spec.scenes[: i + 1] if s.chapter)
    sources: list[JSONValue] = (
        [{"title": s.title, "publisher": s.publisher, "date": s.date, "url": s.url} for s in spec.sources]
        if sc.visual.type == "sources"
        else []
    )
    return {
        "visual": resolve_tree(sc.visual_data, slot.start, timed),
        "theme": spec.theme.model_dump(),
        "captions": captions,
        "captions_style": spec.captions.style,
        "captions_position": spec.captions.position,
        "chapter": {"n": chapter_n, "title": sc.chapter} if sc.chapter else None,
        "transition": "cut" if i == 0 else "fade",
        "fade_out": i == len(spec.scenes) - 1,
        "sources": sources,
        "title": spec.title,
    }


STILL_AFTER_REVEAL = 2.0
"""Seconds after a scene's last reveal at which its contact-sheet frame is taken (a count or fade has finished)."""


QUOTE_START, QUOTE_READ = 0.15, 0.16
"""A quote card's defaults in ``templates/cards/cards.js``: when it appears, and seconds per word as it is read."""


def reading_end(visual: JSONValue) -> float:
    """Return when a quote card's last word has lit up, in scene seconds (0 for any other visual).

    The card lights its words one by one from ``at + 0.3``, one every ``read`` seconds, each over 0.3 s.
    """
    if not isinstance(visual, dict) or visual.get("type") != "card" or visual.get("style") != "quote":
        return 0.0
    at, read, text = visual.get("at"), visual.get("read"), visual.get("text")
    start = float(at) if isinstance(at, (int, float)) else QUOTE_START
    per = float(read) if isinstance(read, (int, float)) else QUOTE_READ
    words = len(str(text or "").split())
    return start + 0.3 + max(0, words - 1) * per + 0.3


def still_time(spec: Spec, i: int, p: Plan) -> float:
    """Return the film time of scene ``i``'s contact-sheet frame: after its last reveal, inside the scene."""
    slot = p.slots[i]
    visual = scene_payload(spec, i, p)["visual"]
    reveals = [float(v) for _, v in iter_at_values(visual) if isinstance(v, (int, float))]
    reveals.append(reading_end(visual))
    t = max(max(reveals, default=0.0) + STILL_AFTER_REVEAL, slot.duration / 2)
    return round(slot.start + max(0.0, min(t, slot.duration - 0.2)), 3)


def caption_sync(spec: Spec, heard: Sequence[Sequence[WordTime]] | None, p: Plan) -> JSONObject:
    """Measure the captions against what a listener hears (the recogniser's clock).

    Returns:
        ``heard_words`` ("matched/total" caption words), ``lag_ms`` (median and maximum time from hearing a word to
        drawing it) and ``unheard`` (caption words the recogniser did not hear: listen to those). All ``None`` without
        a recogniser.
    """
    if heard is None:
        return {"heard_words": None, "lag_ms": None, "unheard": []}
    lags: list[float] = []
    unheard: list[JSONValue] = []
    words = iter(p.words)
    for i, sc in enumerate(spec.scenes):
        listener = heard_spans(sc.units, heard[i])
        k = 0
        for u in sc.units:
            w = next(words)
            span = listener[k]
            k += len(u.spoken)
            if span is None:
                unheard.append(u.display)
            else:
                lags.append(w.show - (p.slots[i].voice + span[0]))
    lag_ms: JSONValue = None
    if lags:
        ordered = sorted(lags)
        lag_ms = {
            "median": round(ordered[len(ordered) // 2] * 1000),
            "max": round(ordered[-1] * 1000),
            "min": round(ordered[0] * 1000),
        }
    return {"heard_words": f"{len(lags)}/{len(lags) + len(unheard)}", "lag_ms": lag_ms, "unheard": unheard[:30]}


def script_md(spec: Spec, p: Plan) -> str:
    """Return ``script.md``: the narration, scene by scene, with time stamps and cited facts."""
    out = [f"# {spec.title}", ""]
    for i, sc in enumerate(spec.scenes):
        if sc.chapter:
            out += [f"## {sc.chapter}", ""]
        cite = f"  _(facts: {', '.join(sc.cite)})_" if sc.cite else ""
        out += [f"**{clock(p.slots[i].start)} {sc.id}**: {display_text(sc.units)}{cite}", ""]
    return "\n".join(out)
