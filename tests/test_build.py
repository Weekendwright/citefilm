# SPDX-License-Identifier: Apache-2.0
"""The build: the pure timing plan with made-up voice output, golden side files, and a full build with fake
backends (FFmpeg does the real joining)."""

from __future__ import annotations

import json

import pytest

from citefilm.assemble import chapters_text
from citefilm.build import build
from citefilm.captions import LAG, srt
from citefilm.config import load_settings
from citefilm.errors import FactCheckError, SpecError, ToolError
from citefilm.ffmpeg import probe
from citefilm.markup import parse_say
from citefilm.plan import caption_sync, heard_spans, plan, reading_end, scene_payload, script_md, still_time
from citefilm.spec import load_spec, parse_spec
from citefilm.timing import WordTime
from tests.conftest import EXAMPLE, FakeAligner, FakeNarrator, FakeRenderer, fake_voiced, needs_ffmpeg


def heard_late(voiced, delay=0.04):
    return [[WordTime(w.word, w.start + delay, w.end + delay) for w in v.words] for v in voiced]


def test_plan_times_and_chapters():
    spec = load_spec(EXAMPLE)
    p = plan(spec, fake_voiced(spec), None, fps=30)
    assert len(p.slots) == len(spec.scenes)
    assert p.chapters[0] == (0.0, spec.scenes[0].chapter)
    assert len(p.words) == spec.words
    assert p.total == p.slots[-1].end


def test_second_clock_delays_but_never_advances_captions():
    spec = load_spec(EXAMPLE)
    voiced = fake_voiced(spec)
    p1, p2 = plan(spec, voiced, None, fps=30), plan(spec, voiced, heard_late(voiced), fps=30)
    for a, b in zip(p1.words, p2.words, strict=True):
        assert b.start >= a.start - 1e-9


def test_scene_payload_is_scene_local():
    spec = load_spec(EXAMPLE)
    p = plan(spec, fake_voiced(spec), None, fps=30)
    for i, sc in enumerate(spec.scenes):
        pay = scene_payload(spec, i, p)
        dur = p.slots[i].duration
        for ln in pay["captions"]:
            assert 0 <= ln["show"] <= ln["hide"] <= dur + 1e-6
            assert all(0 <= w["show"] <= dur for w in ln["words"])
        stack = [pay["visual"]]
        while stack:  # every anchor became seconds inside the scene
            node = stack.pop()
            if isinstance(node, dict):
                for k, v in node.items():
                    if k == "at" or k.endswith("_at"):
                        assert isinstance(v, float), (sc.id, k, v)
                        assert 0 <= v <= dur + 30, (sc.id, k, v)
                    else:
                        stack.append(v)
            elif isinstance(node, list):
                stack.extend(node)
    last = scene_payload(spec, len(spec.scenes) - 1, p)
    assert last["fade_out"]
    assert last["sources"][0]["url"].startswith("https://")
    assert scene_payload(spec, 0, p)["transition"] == "cut"


def test_golden_side_files(golden):
    spec = load_spec(EXAMPLE)
    voiced = fake_voiced(spec)
    p = plan(spec, voiced, heard_late(voiced), fps=30)
    golden("mars-climate-orbiter.srt", srt(p.captions))
    golden("mars-climate-orbiter.chapters.txt", chapters_text(p.chapters))
    golden("mars-climate-orbiter.script.md", script_md(spec, p))


@needs_ffmpeg
def test_full_build_with_fake_backends(base, tmp_path, narrator):
    renderer = FakeRenderer()
    report = build(
        parse_spec(base),
        out_dir=tmp_path / "out",
        settings=load_settings(),
        narrator=narrator,
        aligner=FakeAligner(narrator.spoken),
        renderer=renderer,
        speed="balanced",
    )
    assert report.problems == []
    assert report.captions["heard_words"] == "10/10"
    assert report.captions["unheard"] == []
    assert report.captions["lag_ms"]["min"] >= LAG * 1000 - 1  # never drawn before it is heard
    film = tmp_path / "out" / "test-film.mp4"
    info = probe(film)
    assert info.has_audio
    assert (info.width, info.height) == (320, 180)
    assert abs(info.duration - report.duration_s) < 0.1
    for name in ("captions.srt", "chapters.txt", "sources.md", "script.md", "contact.jpg", "build.json"):
        assert (tmp_path / "out" / name).is_file(), name
    saved = json.loads((tmp_path / "out" / "build.json").read_text())
    assert saved["outputs"]["film"] == str(film)
    assert report.word_clock == "voice model + recogniser"
    assert [j.type for j in renderer.jobs] == ["card", "sources"]


@needs_ffmpeg
def test_build_only_some_scenes(base, tmp_path, narrator):
    report = build(
        parse_spec(base),
        out_dir=tmp_path / "out",
        narrator=narrator,
        renderer=FakeRenderer(),
        only=["two"],
        words="off",
        speed="fast",
    )
    assert [s["id"] for s in report.scenes] == ["two"]
    assert report.size == (160, 90)  # fast = half size
    assert (tmp_path / "out" / "scenes" / "01-two.mp4").is_file()
    assert not (tmp_path / "out" / "test-film.mp4").exists()


def test_build_rejects_unknown_scene_ids(base, tmp_path, narrator):
    with pytest.raises(SpecError, match="nope"):
        build(parse_spec(base), out_dir=tmp_path, narrator=narrator, renderer=FakeRenderer(), only=["nope"])


@needs_ffmpeg
def test_word_clock_auto_falls_back_required_fails(base, tmp_path):
    spec = parse_spec(base)
    ok = build(
        spec,
        out_dir=tmp_path / "a",
        narrator=FakeNarrator(tmp_path / "v"),
        aligner=FakeAligner(fail=True),
        renderer=FakeRenderer(),
        words="auto",
        only=["one"],
    )
    assert ok.word_clock.startswith("voice model only (recogniser not installed")
    with pytest.raises(ToolError, match="recogniser"):
        build(
            spec,
            out_dir=tmp_path / "b",
            narrator=FakeNarrator(tmp_path / "v"),
            aligner=FakeAligner(fail=True),
            renderer=FakeRenderer(),
            words="required",
            only=["one"],
        )


def test_contact_frames_come_after_the_last_reveal():
    spec = load_spec(EXAMPLE)
    p = plan(spec, fake_voiced(spec), None, fps=30)
    for i, slot in enumerate(p.slots):
        t = still_time(spec, i, p)
        assert slot.start <= t <= slot.end - 0.2 + 1e-3  # times are rounded to milliseconds
    factor = next(i for i, sc in enumerate(spec.scenes) if sc.id == "factor")
    count_at = scene_payload(spec, factor, p)["visual"]["count_at"]
    assert (
        still_time(spec, factor, p)
        >= p.slots[factor].start + min(count_at + 2.0, p.slots[factor].duration - 0.2) - 1e-3
    )


def test_quote_cards_are_shot_after_the_last_word_lights_up():
    quote = {"type": "card", "style": "quote", "text": "one two three four five", "at": 1.0}
    assert reading_end(quote) == pytest.approx(1.0 + 0.3 + 4 * 0.16 + 0.3)
    assert reading_end({**quote, "read": 0.5, "at": None}) == pytest.approx(0.15 + 0.3 + 4 * 0.5 + 0.3)
    assert reading_end({"type": "card", "style": "fact", "text": "a b c"}) == 0.0
    assert reading_end("not a visual") == 0.0


def test_build_stops_on_fact_check_errors(base, tmp_path, narrator):
    base["scenes"][0]["visual"]["value"] = 77
    spec = parse_spec(base)
    with pytest.raises(FactCheckError, match="'77'") as e:
        build(spec, out_dir=tmp_path, narrator=narrator, renderer=FakeRenderer())
    assert "--no-check" in (e.value.hint or "")
    assert narrator.calls == 0  # stopped before any work


def test_caption_sync_reports_unheard_words():
    spec = load_spec(EXAMPLE)
    voiced = fake_voiced(spec)
    heard = heard_late(voiced)
    heard[0] = heard[0][1:]  # the recogniser missed the first word
    sync = caption_sync(spec, heard, plan(spec, voiced, heard, fps=30))
    total = spec.words
    assert sync["heard_words"] == f"{total - 1}/{total}"
    assert sync["unheard"] == ["On"]
    assert caption_sync(spec, None, plan(spec, voiced, None, fps=30))["lag_ms"] is None


def test_numbers_heard_as_digits_still_match():
    units = parse_say("It came {49|forty nine} seconds early.")
    heard = [
        WordTime("It", 0.0, 0.1),
        WordTime("came", 0.1, 0.3),
        WordTime("49", 0.3, 0.8),
        WordTime("seconds", 0.8, 1.2),
        WordTime("early.", 1.2, 1.5),
    ]
    spans = heard_spans(units, heard)
    assert spans[2] == (0.3, 0.8)  # "forty nine" was written "49" by the recogniser
    assert spans[3] is None  # the second spoken word of the number has no time of its own
    assert spans[4] == (0.8, 1.2)


def test_numbers_split_by_the_recogniser_still_match():
    units = parse_say("The sticks showed {7,682|seven thousand six hundred eighty-two} litres.")
    heard = [
        WordTime(w, i * 0.4, i * 0.4 + 0.3) for i, w in enumerate(["The", "sticks", "showed", "7", ",682", "liters."])
    ]
    spans = heard_spans(units, heard)
    assert spans[0] is not None
    assert spans[3] == pytest.approx((1.2, 1.9))  # "7" + ",682", heard as one word
    assert spans[-1] == pytest.approx((2.0, 2.3))  # "litres." heard as "liters."
