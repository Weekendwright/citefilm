# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from citefilm.anchors import Anchor, TimedWord, iter_at_values, parse_anchor, resolve_at, resolve_tree
from citefilm.errors import SpecError
from citefilm.markup import display_text, norm, parse_say, tts_text


def test_markup_written_and_spoken():
    units = parse_say("a factor of {4.45.|four point four five.} Done")
    assert display_text(units) == "a factor of 4.45. Done"
    assert tts_text(units) == "a factor of four point four five. Done"
    assert units[3].spoken == ("four", "point", "four", "five.")


def test_markup_glued_punctuation():
    units = parse_say("({1999|nineteen ninety-nine}),")
    assert units[0].display == "(1999),"
    assert units[0].spoken == ("(nineteen", "ninety-nine),")


@pytest.mark.parametrize("bad", ["{4.45}", "{|four}", "{4.45|}", "", "   ", "a {b|c"])
def test_markup_errors(bad):
    with pytest.raises(SpecError):
        parse_say(bad)


words = st.lists(st.text(alphabet="abcdefghijklmnopqrstuvwxyz.,'", min_size=1, max_size=8), min_size=1, max_size=20)


@given(words)
def test_plain_words_are_shown_and_spoken(ws):
    line = " ".join(ws)
    units = parse_say(line)
    assert display_text(units) == tts_text(units) == line


@given(st.integers(0, 99999), words)
def test_markup_keeps_caption_and_voice_word_counts(n, tail):
    units = parse_say(f"{{{n}|number {n}}} " + " ".join(tail))
    assert len(units) == len(tail) + 1
    assert sum(len(u.spoken) for u in units) == len(tail) + 2


def test_norm():
    assert norm("Mars,") == "mars"
    assert norm("it’s") == "its"
    assert norm("4.45.") == "445"


@pytest.mark.parametrize(
    ("text", "anchor"),
    [
        ("@factor", Anchor("factor", 1, 0.0)),
        ("@Mars#2", Anchor("mars", 2, 0.0)),
        ("@4.45+0.5", Anchor("445", 1, 0.5)),
        ("@end-0.25", Anchor("end", 1, -0.25)),
    ],
)
def test_parse_anchor(text, anchor):
    assert parse_anchor(text) == anchor


@pytest.mark.parametrize("bad", ["factor", "@", "@@x", "@a#b", "@x+", "@..."])
def test_parse_anchor_rejects(bad):
    with pytest.raises(SpecError):
        parse_anchor(bad)


WS = [TimedWord("Mars", 1.0), TimedWord("orbit", 1.5), TimedWord("of", 2.0), TimedWord("Mars.", 2.2)]


def test_resolve_at_forms():
    assert resolve_at(2.5, 0.5, WS) == 2.5
    assert resolve_at(None, 0.5, WS) == 0.0
    assert resolve_at("@orbit", 0.5, WS) == 1.0
    assert resolve_at("@mars#2", 0.5, WS) == 1.7
    assert resolve_at("@orbit+0.25", 0.5, WS) == 1.25
    assert resolve_at("@mars-5", 0.5, WS) == 0.0  # never before the scene starts
    with pytest.raises(SpecError, match="no word"):
        resolve_at("@venus", 0.5, WS)
    with pytest.raises(SpecError):
        resolve_at(True, 0.5, WS)


def test_resolve_tree_handles_at_and_underscore_at():
    tree = {"count_at": "@orbit", "items": [{"text": "x", "at": "@orbit+1"}], "value": 4.45, "label_at": 0.5}
    assert resolve_tree(tree, 1.0, WS) == {
        "count_at": 0.5,
        "items": [{"text": "x", "at": 1.5}],
        "value": 4.45,
        "label_at": 0.5,
    }


def test_iter_at_values_paths():
    tree = {"at": 1, "items": [{"at": "@x"}], "draw": {"at": 2, "dur": 3}, "count_at": "@y"}
    assert dict(iter_at_values(tree)) == {"at": 1, "items[0].at": "@x", "draw.at": 2, "count_at": "@y"}
