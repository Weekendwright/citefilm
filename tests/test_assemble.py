# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import pytest

from citefilm.assemble import chapters_ffmeta, chapters_text, concat, music_file, sources_md
from citefilm.backends import RenderSettings, SceneJob
from citefilm.errors import SpecError
from citefilm.ffmpeg import probe
from citefilm.spec import load_spec
from tests.conftest import EXAMPLE, FakeRenderer, needs_ffmpeg


def test_chapters_ffmeta_escapes_and_ends_at_the_next_chapter():
    text = chapters_ffmeta([(0.0, "Start; =here"), (12.5, "End")], 20.0, "A #1 film")
    assert "title=A \\#1 film" in text
    assert r"START=0" + "\n" + r"END=12500" + "\n" + r"title=Start\; \=here" in text
    assert text.rstrip().endswith("START=12500\nEND=20000\ntitle=End")


def test_chapters_text():
    assert chapters_text([(0.0, "A"), (75.2, "B")]) == "0:00 A\n1:15 B\n"


def test_music_must_stay_in_the_spec_folder(tmp_path):
    spec = tmp_path / "film" / "spec.yaml"
    spec.parent.mkdir()
    (spec.parent / "bed.mp3").write_bytes(b"x")
    (tmp_path / "outside.mp3").write_bytes(b"x")
    assert music_file("bed.mp3", spec) == (spec.parent / "bed.mp3").resolve()
    for bad, msg in (
        ("../outside.mp3", "outside"),
        (str(tmp_path / "outside.mp3"), "outside"),
        ("bed.txt", "supported"),
        ("gone.mp3", "not found"),
    ):
        with pytest.raises(SpecError, match=msg):
            music_file(bad, spec)


def test_sources_md_lists_quotes_under_their_source():
    text = sources_md(load_spec(EXAMPLE))
    assert text.startswith("# Sources: ")
    assert "- **Mars Climate Orbiter Mishap Investigation Board: Phase I Report** (NASA, 1999-11-10)." in text
    assert '"underestimated the effect on the spacecraft trajectory by a factor of 4.45' in text
    assert ", p. 16" in text


@needs_ffmpeg
def test_concat_handles_quotes_in_paths(tmp_path):
    folder = tmp_path / "it's here"
    jobs = [
        SceneJob(
            id=f"s{i}",
            type="card",
            payload={},
            duration=0.5,
            width=64,
            height=36,
            fps=10,
            out=folder / f"{i}.mp4",
            settings=RenderSettings(28, "draft", gpu=False),
        )
        for i in range(2)
    ]
    FakeRenderer().render(jobs)
    out = concat([j.out for j in jobs], folder / "joined.mp4")
    assert abs(probe(out).duration - 1.0) < 0.15
