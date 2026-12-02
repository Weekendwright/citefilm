# SPDX-License-Identifier: Apache-2.0
"""Shared fixtures: the example spec, a minimal spec, isolated settings, and fake backends (no speech model,
no browser)."""

from __future__ import annotations

import copy
import os
import shutil
import subprocess
import wave
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pytest

from citefilm.backends import SceneJob, SceneResult, VoicedLine
from citefilm.errors import ToolError
from citefilm.names import ENV_PREFIX
from citefilm.timing import WordTime

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "mars-climate-orbiter" / "spec.yaml"
GOLDEN = Path(__file__).resolve().parent / "golden"
HAVE_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
needs_ffmpeg = pytest.mark.skipif(not HAVE_FFMPEG, reason="needs FFmpeg on PATH")

BASE: dict[str, Any] = {
    "title": "Test film",
    "slug": "test-film",
    "length": {"min": 5, "max": 60},
    "video": {"width": 320, "height": 180, "fps": 30},
    "sources": [{"id": "s1", "title": "A report", "url": "https://example.org/report.pdf"}],
    "facts": [{"id": "f1", "claim": "It was 42 m long.", "source": "s1", "quote": "42 m long"}],
    "scenes": [
        {
            "id": "one",
            "chapter": "Start",
            "say": "It was {42|forty-two} metres long.",
            "cite": ["f1"],
            "visual": {"type": "card", "style": "number", "value": 42, "label": "metres", "count_at": "@42"},
        },
        {"id": "two", "say": "That is all for now.", "visual": {"type": "sources"}},
    ],
}


@pytest.fixture
def base() -> dict[str, Any]:
    """A fresh copy of a minimal valid spec."""
    return copy.deepcopy(BASE)


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, request: pytest.FixtureRequest) -> Path:
    """Every test runs in its own folder with no settings files and no project environment variables.

    Real renders and speech tests (``-m render``, ``-m speech``) keep the environment variables, so a machine can
    point them at its runtime and speech environments.
    """
    if not any(request.node.get_closest_marker(m) for m in ("render", "speech")):
        for key in list(os.environ):
            if key.startswith(ENV_PREFIX + "_") and key != f"{ENV_PREFIX}_PRIVATE_TERMS":
                monkeypatch.delenv(key)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    return work


def silent_wav(path: Path, seconds: float, sr: int = 24000) -> None:
    """Write a silent 16-bit mono WAV."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(b"\0\0" * round(seconds * sr))


class FakeNarrator:
    """Speaks every word in ``rate`` seconds and writes silent audio."""

    def __init__(self, folder: Path, rate: float = 0.32) -> None:
        self.folder = folder
        self.rate = rate
        self.calls = 0
        self.spoken: dict[str, tuple[WordTime, ...]] = {}  # wav name -> word times (what FakeAligner hears)

    def speak(self, texts: Sequence[str], *, voice: str, speed: float, lang: str) -> list[VoicedLine]:
        self.calls += 1
        out: list[VoicedLine] = []
        for n, text in enumerate(texts):
            words = text.split()
            tokens = tuple(
                WordTime(w.strip(".,"), round(i * self.rate, 3), round((i + 0.9) * self.rate, 3))
                for i, w in enumerate(words)
            )
            dur = round(len(words) * self.rate + 0.1, 3)
            wav = self.folder / f"line{n:02d}.wav"
            silent_wav(wav, dur)
            self.spoken[wav.name] = tokens
            out.append(VoicedLine(wav, dur, 24000, tokens, text))
        return out


class FakeAligner:
    """Hears every word a little later than the voice model says (a listener's clock)."""

    def __init__(
        self, narrator_lines: dict[str, tuple[WordTime, ...]] | None = None, delay: float = 0.04, fail: bool = False
    ) -> None:
        self.lines = narrator_lines if narrator_lines is not None else {}
        self.delay = delay
        self.fail = fail

    def hear(self, wavs: Sequence[Path]) -> list[list[WordTime]]:
        if self.fail:
            raise ToolError("recogniser not installed")
        return [
            [WordTime(w.word, w.start + self.delay, w.end + self.delay) for w in self.lines.get(p.name, ())]
            for p in wavs
        ]


class FakeRenderer:
    """Writes a black clip of the right size and length per scene (needs FFmpeg)."""

    def __init__(self) -> None:
        self.jobs: list[SceneJob] = []

    def render(self, jobs: Sequence[SceneJob]) -> list[SceneResult]:
        self.jobs += jobs
        for j in jobs:
            j.out.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loglevel",
                    "error",
                    "-f",
                    "lavfi",
                    "-i",
                    f"color=c=black:s={j.width}x{j.height}:r={j.fps}:d={j.duration:.4f}",
                    "-c:v",
                    "libx264",
                    "-preset",
                    "ultrafast",
                    "-pix_fmt",
                    "yuv420p",
                    str(j.out),
                ],
                check=True,
            )
        return [SceneResult(j.id, "fake", cached=False, wall_s=0.0) for j in jobs]


def fake_voiced(spec: Any, rate: float = 0.32) -> list[VoicedLine]:
    """Voiced lines for a spec without writing audio (for the pure planning functions)."""
    out = []
    for sc in spec.scenes:
        words = sc.spoken_words
        tokens = tuple(
            WordTime(w.strip(".,"), round(i * rate, 3), round((i + 0.9) * rate, 3)) for i, w in enumerate(words)
        )
        out.append(VoicedLine(Path(f"{sc.id}.wav"), round(len(words) * rate + 0.1, 3), 24000, tokens, ""))
    return out


@pytest.fixture
def narrator(tmp_path: Path) -> FakeNarrator:
    return FakeNarrator(tmp_path / "voice")


@pytest.fixture
def golden() -> Any:
    """Compare text with a file in tests/golden/ (``UPDATE_GOLDEN=1`` rewrites the files)."""

    def check(name: str, text: str) -> None:
        path = GOLDEN / name
        if os.environ.get("UPDATE_GOLDEN") == "1":
            path.write_text(text, encoding="utf-8")
        assert path.is_file(), f"missing golden file {path}; run with UPDATE_GOLDEN=1"
        assert text == path.read_text(encoding="utf-8"), f"{name} changed; review, then run with UPDATE_GOLDEN=1"

    return check
