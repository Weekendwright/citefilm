# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from itertools import pairwise

import pytest
from hypothesis import given
from hypothesis import strategies as st

from citefilm import timing
from citefilm.timing import WordTime


def test_timeline_back_to_back_and_frame_aligned():
    slots = timing.timeline([2.0, 3.01], [0.2, 0.2], [0.4, 0.4], end_hold=1.0, fps=30)
    assert slots[0].start == 0.0
    assert slots[0].voice == 0.2
    assert slots[1].start == slots[0].end
    assert slots[-1].end == pytest.approx(round((2.6 + 3.61 + 1.0) * 30) / 30)


def test_timeline_hold_is_a_minimum():
    assert timing.timeline([1.0], [0.0], [0.0], [5.0])[0].end == 5.0


def test_timeline_rejects_bad_input():
    with pytest.raises(ValueError, match="differ"):
        timing.timeline([1.0], [0.0, 0.0], [0.0])
    with pytest.raises(ValueError, match="no length"):
        timing.timeline([0.0], [0.0], [0.0])


durations = st.lists(st.floats(0.05, 20), min_size=1, max_size=12)


@given(durations, st.data(), st.sampled_from([12, 24, 25, 30, 60]))
def test_timeline_properties(durs, data, fps):
    n = len(durs)
    pres = data.draw(st.lists(st.floats(0, 3), min_size=n, max_size=n))
    posts = data.draw(st.lists(st.floats(0, 4), min_size=n, max_size=n))
    holds = data.draw(st.lists(st.floats(0, 30), min_size=n, max_size=n))
    slots = timing.timeline(durs, pres, posts, holds, end_hold=1.0, fps=fps)
    assert slots[0].start == 0.0
    for a, b in pairwise(slots):
        assert a.end == b.start  # back to back, no gap, no overlap
    for s, d, pre, hold in zip(slots, durs, pres, holds, strict=True):
        assert abs(s.end * fps - round(s.end * fps)) < 1e-3  # every boundary on a frame
        assert s.duration > 0
        assert s.voice == pytest.approx(s.start + pre, abs=1e-5)
        assert s.end >= s.voice + d - 0.5 / fps - 1e-6  # the line fits (to the nearest frame)
        assert s.duration >= hold - 0.5 / fps - 1e-6


def test_align_survives_missing_and_extra_words():
    spoken = ["the", "orbiter", "was", "lost"]
    heard = [
        WordTime("the", 0.0, 0.2),
        WordTime("uh", 0.2, 0.3),
        WordTime("Orbiter,", 0.3, 0.8),
        WordTime("lost", 1.0, 1.3),
    ]
    out = timing.align(spoken, heard)
    assert out == [(0.0, 0.2), (0.3, 0.8), None, (1.0, 1.3)]
    assert timing.fill_gaps(out, 0.0, 1.5)[2] == (0.8, 1.0)


def test_fill_gaps_edges():
    assert timing.fill_gaps([None, None], 0.0, 1.0) == [(0.0, 0.5), (0.5, 1.0)]
    assert timing.fill_gaps([], 0.0, 1.0) == []


word = st.text(alphabet="abcdefg", min_size=1, max_size=6)


@given(st.lists(word, min_size=1, max_size=30), st.floats(0.05, 1.0))
def test_align_finds_every_word_heard_exactly(spoken, step):
    heard = [WordTime(w, i * step, i * step + step * 0.9) for i, w in enumerate(spoken)]
    assert timing.align(spoken, heard) == [(h.start, h.end) for h in heard]


@given(st.lists(st.one_of(st.none(), st.floats(0.01, 5)), min_size=1, max_size=30))
def test_fill_gaps_keeps_known_spans_and_order(raw):
    t, times = 0.0, []
    for x in raw:  # known spans in order, never overlapping (as a voice model reports them)
        if x is None:
            times.append(None)
        else:
            times.append((t, t + x))
            t += x + 0.01
    out = timing.fill_gaps(times, 0.0, t + 1.0)
    assert len(out) == len(times)
    for known, o in zip(times, out, strict=True):
        if known is not None:
            assert o == known
    starts = [s for s, _ in out]
    assert starts == sorted(starts)


def test_unit_times_take_the_later_clock():
    voice = [(0.0, 0.2), (0.25, 0.5), (0.5, 0.9)]
    heard = [(0.05, 0.2), (0.2, 0.55), None]
    out = timing.unit_times([1, 2], voice, heard)
    assert out[0] == (0.05, 0.2)
    assert out[1] == (0.25, 0.9)
    with pytest.raises(ValueError, match="counts"):
        timing.unit_times([2, 2], voice)


@given(
    st.lists(
        st.tuples(st.floats(0, 0.5), st.floats(0, 0.5), st.booleans(), st.floats(-0.2, 0.2)), min_size=1, max_size=20
    ),
    st.data(),
)
def test_unit_times_never_lead_either_clock(raw, data):
    t, voice, heard = 0.0, [], []
    for gap, length, has_heard, skew in raw:
        t += gap
        voice.append((t, t + length))
        heard.append((max(0.0, t + skew), t + length + skew) if has_heard else None)
        t += length
    sizes: list[int] = []
    left = len(voice)
    while left:
        n = data.draw(st.integers(1, left))
        sizes.append(n)
        left -= n
    out = timing.unit_times(sizes, voice, heard)
    k = 0
    for n, (s, e) in zip(sizes, out, strict=True):
        assert s >= round(voice[k][0], 3) - 1e-9
        h = heard[k]
        if h is not None:
            assert s >= round(h[0], 3) - 1e-9
        assert e > s
        k += n


def test_voice_word_times_fills_unmatched_tokens():
    tokens = [WordTime("Mars", 0.1, 0.4), WordTime("orbit", 0.9, 1.2)]
    assert timing.voice_word_times(["Mars", "climate", "orbit"], tokens, 1.5) == [(0.1, 0.4), (0.4, 0.9), (0.9, 1.2)]


def test_length_problem_and_clock():
    assert timing.length_problem(10, 20, 90) == "too short: 10.0 s < 20 s"
    assert timing.length_problem(100, 20, 90) == "too long: 100.0 s > 90 s"
    assert timing.length_problem(50, 20, 90) is None
    assert (timing.clock(0), timing.clock(65.4), timing.clock(3723)) == ("0:00", "1:05", "1:02:03")


def test_split_numbers_from_a_recogniser_are_joined():
    heard = [
        WordTime("7", 0.0, 0.3),
        WordTime(" ,682", 0.3, 0.6),
        WordTime("litres", 0.6, 0.9),
        WordTime("1", 1.0, 1.1),
        WordTime(".77", 1.1, 1.4),
        WordTime(".", 1.4, 1.5),
    ]
    joined = timing.join_number_pieces(heard)
    assert [w.word for w in joined] == ["7,682", "litres", "1.77", "."]
    assert (joined[0].start, joined[0].end) == (0.0, 0.6)


def test_british_and_american_spellings_align():
    heard = [WordTime("7,682", 0.0, 0.6), WordTime("liters", 0.6, 0.9)]
    assert timing.align(["7,682", "litres."], heard) == [(0.0, 0.6), (0.6, 0.9)]
