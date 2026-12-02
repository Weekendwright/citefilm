# SPDX-License-Identifier: Apache-2.0
"""Mechanical fact checks: every number a viewer reads must be backed by a cited fact with a source.

This catches the boring mistakes: a year on a card that no source mentions, a fact with no quote, a source nothing
cites. It does not judge whether a quote really says what the claim says; the ``fact-check`` skill does that by
reading the sources.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from typing import Literal

from .jsontypes import JSONObject, JSONValue
from .markup import display_text
from .spec import Fact, Spec

__all__ = ["Issue", "Level", "check", "displayed", "errors", "numbers_in", "report", "shown_strings"]

Level = Literal["error", "warning", "note"]
_ORDER: dict[Level, int] = {"error": 0, "warning": 1, "note": 2}
SHOWN_KEYS = frozenset(
    {
        "text",
        "sub",
        "title",
        "label",
        "value",
        "prefix",
        "suffix",
        "kicker",
        "note",
        "items",
        "source",
        "left",
        "right",
        "heading",
        "name",
        "from",
    }
)
"""Keys inside a visual block whose values are text a viewer reads."""
_NOT_SHOWN = frozenset(
    {
        "at",
        "camera",
        "pos",
        "look",
        "points",
        "point",
        "to",
        "center",
        "color",
        "kind",
        "id",
        "style",
        "type",
        "anchor",
    }
)
_NUM = re.compile(r"(?<![\w.])[-+]?\$?(?:(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d+))?|\.(\d+))")
"""A number: ``22,300``, ``4.45``, or a bare decimal like ``.8`` (which reads as ``0.8``)."""


@dataclass(frozen=True)
class Issue:
    """One finding of the fact check.

    Attributes:
        level: ``error`` (must be fixed), ``warning`` or ``note``.
        where: What it is about, e.g. ``scene factor``.
        message: What is wrong and how to fix it.
    """

    level: Level
    where: str
    message: str

    def __str__(self) -> str:
        return f"{self.level:7s} {self.where}: {self.message}"


def _canonical(whole: str, frac: str | None) -> str:
    """One spelling per value: ``4.50`` and ``4.5`` are the same number, ``22,300.00`` is ``22300``."""
    frac = (frac or "").rstrip("0")
    return whole.lstrip("0") or "0" if not frac else f"{whole.lstrip('0') or '0'}.{frac}"


def numbers_in(text: str) -> set[str]:
    """Return the numbers in a text as a reader sees them, in one canonical spelling each.

    Thousands separators and trailing decimal zeros are dropped, and a bare decimal reads with its zero (``.8`` is
    ``0.8``, as many reports write it). Single digits without a decimal part are skipped: counting words like
    "2 teams" would drown the report.

    Example:
        >>> sorted(numbers_in("$1,250.50 and 226km, 7 days, 09:04, about .8"))
        ['0.8', '1250.5', '226', '4', '9']
    """
    out: set[str] = set()
    for m in _NUM.finditer(text):
        if m.group(3) is not None:
            whole, frac = "0", m.group(3)
        else:
            whole, frac = m.group(1).replace(",", ""), m.group(2)
        if frac is None and len(whole) < 2:
            continue
        out.add(_canonical(whole, frac))
    return out


def shown_strings(node: JSONValue, key: str | None = None) -> list[str]:
    """Return every string a viewer reads inside a visual block (values of :data:`SHOWN_KEYS`)."""
    if isinstance(node, dict):
        return [
            s
            for k, v in node.items()
            if k not in _NOT_SHOWN and not (k == "from" and isinstance(v, list))
            for s in shown_strings(v, k)
        ]
    if isinstance(node, list):
        return [s for v in node for s in shown_strings(v, key)]
    if key in SHOWN_KEYS and isinstance(node, (str, int, float)) and not isinstance(node, bool):
        return [str(node)]
    return []


def _fixed(value: JSONValue, decimals: JSONValue) -> JSONValue:
    if isinstance(value, (int, float)) and not isinstance(value, bool) and isinstance(decimals, int):
        return f"{value:,.{decimals}f}"
    return value


def _readout(readout: JSONValue) -> JSONValue:
    if not isinstance(readout, dict) or not isinstance(steps := readout.get("steps"), list):
        return readout
    dec = readout.get("decimals", 0)  # a readout shows whole numbers unless told otherwise
    fixed: list[JSONValue] = [
        {**st, "value": _fixed(st.get("value"), dec)} if isinstance(st, dict) else st for st in steps
    ]
    return {**readout, "steps": fixed}


def displayed(visual: JSONObject) -> JSONObject:
    """Return the visual block with numbers as the templates draw them (rounded to their ``decimals``)."""
    out = dict(visual)
    if out.get("style") == "number":
        out["value"] = _fixed(out.get("value"), out.get("decimals"))
        out["from"] = _fixed(out.get("from"), out.get("decimals"))
    readouts = out.get("readouts")
    if isinstance(readouts, list):
        out["readouts"] = [_readout(r) for r in readouts]
    return out


def _quotes(facts: Iterable[Fact | None]) -> str:
    return " ".join(f.quote or "" for f in facts if f is not None)


def _scene_issues(spec: Spec) -> list[Issue]:
    issues: list[Issue] = []
    for sc in spec.scenes:
        if sc.visual.type == "sources":
            continue
        shown = [display_text(sc.units), sc.chapter or "", *shown_strings(displayed(sc.visual_data))]
        nums = set().union(*(numbers_in(t) for t in shown))
        if not nums:
            continue
        where = f"scene {sc.id}"
        if not sc.cite:
            issues += [
                Issue(
                    "error",
                    where,
                    f"shows {n!r} and cites no fact; add `cite: [fact id]` for the fact whose quote contains it",
                )
                for n in sorted(nums)
            ]
            continue
        cited = [spec.fact(i) for i in sc.cite]
        quoted = numbers_in(_quotes(cited))
        claimed = numbers_in(" ".join(f.claim for f in cited if f is not None))
        for n in sorted(nums - quoted):
            why = (
                "is in a cited claim but in no cited quote; quote the source's words that contain it"
                if n in claimed
                else f"is in none of the quotes of its cited facts ({', '.join(sc.cite)})"
            )
            issues.append(Issue("error", where, f"shows {n!r}, which {why}"))
    return issues


def check(spec: Spec) -> list[Issue]:
    """Run the mechanical fact checks on a validated spec.

    Every number written with digits that a viewer reads (narration, chapter titles, on-screen text, card and readout
    values as drawn) must appear in the quote of a fact the scene cites. Sources themselves are not opened.

    Returns:
        Issues, errors first. A spec with no ``error`` issue may be rendered.
    """
    issues: list[Issue] = []
    if not spec.sources:
        issues.append(Issue("error", "sources", "no sources: every film needs at least one"))
    issues += [
        Issue("error", f"fact {f.id}", "no `quote`: copy the source's exact words that support the claim")
        for f in spec.facts
        if not (f.quote or "").strip()
    ]
    cited_sources = {f.source for f in spec.facts}
    issues += [
        Issue("note", f"source {s.id}", "no fact uses this source") for s in spec.sources if s.id not in cited_sources
    ]
    used = {c for sc in spec.scenes for c in sc.cite}
    issues += [Issue("note", f"fact {f.id}", "no scene cites this fact") for f in spec.facts if f.id not in used]
    issues += _scene_issues(spec)
    return sorted(issues, key=lambda i: _ORDER[i.level])


def errors(issues: Iterable[Issue]) -> list[Issue]:
    """Return only the ``error`` issues."""
    return [i for i in issues if i.level == "error"]


def report(issues: Iterable[Issue]) -> str:
    """Return the issues as text lines with a summary line."""
    items = list(issues)
    if not items:
        return "fact check: no problems found"
    n_err = sum(1 for i in items if i.level == "error")
    return "\n".join([*map(str, items), f"fact check: {n_err} error(s), {len(items) - n_err} other"])
