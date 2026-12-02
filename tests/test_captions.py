# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from citefilm import captions
from citefilm.captions import CapWord


def ws(*items: tuple[str, float, float], scene: int = 0) -> list[CapWord]:
    return [CapWord(t, s, e, scene) for t, s, e in items]


def test_lines_break_on_max_words_sentence_end_and_scene():
    words = ws(("One", 0.0, 0.2), ("two", 0.2, 0.4), ("three.", 0.4, 0.6), ("Four", 0.7, 0.9), ("five", 0.9, 1.1))
    words.append(CapWord("six", 1.1, 1.3, scene=1))
    caps = captions.lines(words, max_words=4)
    assert [ln.text for ln in caps] == ["One two three.", "Four five", "six"]


def test_lines_break_on_long_pause_and_width():
    caps = captions.lines(ws(("a", 0, 0.1), ("b", 1.0, 1.1)))
    assert len(caps) == 2
    caps = captions.lines(ws(("abcdefghijklmnop", 0, 0.1), ("qrstuvwxyzabcdefg", 0.1, 0.2)))
    assert len(caps) == 2


def test_lines_keep_names_together():
    words = ws(
        ("at", 0.0, 0.1),
        ("the", 0.1, 0.2),
        ("Jet", 0.2, 0.3),
        ("Propulsion", 0.3, 0.6),
        ("Laboratory", 0.6, 0.9),
        ("in", 0.9, 1.0),
    )
    caps = captions.lines(words, max_words=4)
    assert [ln.text for ln in caps] == ["at the", "Jet Propulsion Laboratory in"]
    plain = captions.lines(words, max_words=4, keep_names=False)
    assert plain[0].text == "at the Jet Propulsion"


def test_shown_counts_words():
    caps = captions.lines(ws(("Hello", 0.0, 0.5), ("there.", 0.5, 1.0)))
    ln = caps[0]
    assert ln.shown(0.0) == 0
    assert ln.shown(captions.LAG + 0.01) == 1
    assert ln.shown(0.6) == 2
    assert ln.shown(99) == 0


def test_shift_to_scene_clock():
    ln = captions.lines(ws(("Hello", 10.0, 10.5)))[0]
    moved = captions.shift(ln, 10.0, end=10.4)
    assert moved.show == pytest.approx(captions.LAG)
    assert moved.hide == pytest.approx(0.4)


def test_early_words_detects_a_caption_ahead_of_the_voice():
    caps = captions.lines(ws(("a", 0.0, 0.2), ("b", 0.3, 0.5)))
    assert captions.early_words(caps, [0.0, 0.3]) == []
    assert captions.early_words(caps, [0.0, 0.6]) == [("b", 0.22)]
    with pytest.raises(ValueError, match="counts"):
        captions.early_words(caps, [0.0])


def test_srt():
    text = captions.srt(captions.lines(ws(("Hello", 0.0, 0.5), ("there.", 0.5, 1.0))))
    assert text == "1\n00:00:00,080 --> 00:00:01,300\nHello there.\n"


letters = st.text(alphabet="abcdefghijKLMNOP.,", min_size=1, max_size=12)


@st.composite
def spoken_words(draw: st.DrawFn) -> list[CapWord]:
    n = draw(st.integers(1, 40))
    t, scene, out = 0.0, 0, []
    for _ in range(n):
        t += draw(st.floats(0.01, 1.2))
        length = draw(st.floats(0.05, 0.8))
        scene += draw(st.sampled_from([0, 0, 0, 1]))
        out.append(CapWord(draw(letters), round(t, 3), round(t + length, 3), scene))
        t += length
    return out


@given(spoken_words(), st.integers(1, 8))
def test_caption_lines_properties(words, max_words):
    caps = captions.lines(words, max_words=max_words)
    flat = [w for ln in caps for w in ln.words]
    assert flat == words  # every word once, in order
    assert captions.early_words(caps, [w.start for w in words]) == []  # never ahead of the voice
    for ln in caps:
        assert 1 <= len(ln.words) <= max_words
        assert len({w.scene for w in ln.words}) == 1  # a line never spans two scenes
        assert len(ln.words) == 1 or len(ln.text) <= captions.MAX_CHARS
        assert ln.show == ln.words[0].show
        assert ln.hide >= ln.show
    for a, b in pairwise(caps):
        assert a.hide <= b.show  # lines never overlap
    assert captions.srt(caps).count(" --> ") == len(caps)
