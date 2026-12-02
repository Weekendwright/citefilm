# SPDX-License-Identifier: Apache-2.0
"""Narration markup: ``{written|spoken}``.

A scene's ``say`` line is shown in the captions and read by the voice. Inline markup shows one thing and lets the
voice say another: ``"a factor of {4.45|four point four five}."`` shows ``4.45.`` while the voice reads
``four point four five.``. Punctuation glued to the braces belongs to both sides.

Pure functions, no I/O.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import SpecError

__all__ = ["Unit", "display_text", "match_key", "norm", "parse_say", "tts_text"]

_TOKEN = re.compile(r"\S*\{[^{}]*\}\S*|\S+")
_BRACE = re.compile(r"^(\S*?)\{([^{}|]*)\|([^{}]*)\}(\S*)$")
_NOT_ALNUM = re.compile(r"[^a-z0-9]")
_TRE = re.compile(r"(?<=[a-z])tre(s?)$")


@dataclass(frozen=True)
class Unit:
    """One caption word and the word(s) the voice says for it.

    Attributes:
        display: The written form, shown in the captions.
        spoken: The words the voice reads for it (one or more).
    """

    display: str
    spoken: tuple[str, ...]


def parse_say(text: str) -> list[Unit]:
    """Split a narration line into caption units.

    Args:
        text: Narration with optional ``{written|spoken}`` markup.

    Returns:
        One unit per caption word; plain words are both shown and spoken.

    Raises:
        SpecError: The line is empty or the markup is malformed.

    Example:
        >>> [u.display for u in parse_say("In {1999|nineteen ninety-nine}.")]
        ['In', '1999.']
    """
    if not text.strip():
        raise SpecError("empty narration line", hint="write the words the voice should say in `say`")
    units: list[Unit] = []
    for tok in _TOKEN.findall(text):
        if "{" not in tok and "}" not in tok:
            units.append(Unit(tok, (tok,)))
            continue
        m = _BRACE.match(tok)
        if not m:
            raise SpecError(f"bad markup {tok!r}", hint="write {written|spoken}, e.g. {4.45|four point four five}")
        pre, written, spoken, post = m.groups()
        written, words = written.strip(), spoken.split()
        if not written or not words:
            raise SpecError(f"bad markup {tok!r}: both the written and the spoken side must be set")
        words[0] = pre + words[0]
        words[-1] = words[-1] + post
        units.append(Unit(pre + written + post, tuple(words)))
    return units


def tts_text(units: list[Unit]) -> str:
    """Return what the voice reads for these units."""
    return " ".join(w for u in units for w in u.spoken)


def display_text(units: list[Unit]) -> str:
    """Return what the captions show for these units."""
    return " ".join(u.display for u in units)


def norm(word: str) -> str:
    """Return the comparable form of a word: lowercase letters and digits only.

    Example:
        >>> norm("Mars,"), norm("it's")
        ('mars', 'its')
    """
    return _NOT_ALNUM.sub("", word.lower())


def match_key(word: str) -> str:
    """Return the form used to match a caption word with a heard word: :func:`norm`, spelling-neutral.

    A recogniser writes American spellings, so British "-tre" endings compare as "-ter".

    Example:
        >>> match_key("litres."), match_key("Kilometres"), match_key("centre")
        ('liters', 'kilometers', 'center')
    """
    return _TRE.sub(r"ter\1", norm(word))
