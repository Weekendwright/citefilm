# SPDX-License-Identifier: Apache-2.0
"""The three swappable backends of a build, as small protocols, and the data they exchange.

* :class:`Narrator` speaks narration lines (default: Kokoro in a worker process, :mod:`citefilm.narration`).
* :class:`Aligner` hears word times in finished audio (default: a Whisper recogniser in a worker process).
* :class:`SceneRenderer` turns scene jobs into video files (default: HyperFrames, :mod:`citefilm.render`).

Tests and other tools can pass their own implementations to :func:`citefilm.build.build`.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from .jsontypes import JSONObject
from .speed import Quality
from .timing import WordTime

__all__ = [
    "Aligner",
    "Narrator",
    "RenderSettings",
    "SceneJob",
    "SceneRenderer",
    "SceneResult",
    "SceneType",
    "VoicedLine",
]

SceneType = Literal["card", "map", "rebuild3d", "sources"]


@dataclass(frozen=True)
class VoicedLine:
    """One spoken narration line.

    Attributes:
        wav: A 16-bit mono WAV file.
        duration: Its length in seconds.
        sample_rate: Samples per second.
        words: Word times as the voice model generated them, relative to the start of the file.
        text: The text that was spoken.
    """

    wav: Path
    duration: float
    sample_rate: int
    words: tuple[WordTime, ...]
    text: str


class Narrator(Protocol):
    """Speaks narration lines."""

    def speak(self, texts: Sequence[str], *, voice: str, speed: float, lang: str) -> list[VoicedLine]:
        """Return one voiced line per text, in order."""
        ...


class Aligner(Protocol):
    """Hears word times in finished narration (the second word clock)."""

    def hear(self, wavs: Sequence[Path]) -> list[list[WordTime]]:
        """Return the heard words of each file, in order."""
        ...


@dataclass(frozen=True)
class RenderSettings:
    """Encoder settings of one scene render; part of the scene's cache key."""

    crf: int
    quality: Quality
    gpu: bool


@dataclass(frozen=True)
class SceneJob:
    """Everything needed to render one scene.

    Attributes:
        id: The scene id.
        type: The scene type, which picks the template.
        payload: Data for the scene page (becomes ``window.FF``): the visual with every ``at`` in seconds,
            the scene's captions, theme and chapter.
        duration: Scene length in seconds.
        width: Picture width in pixels.
        height: Picture height in pixels.
        fps: Frames per second.
        out: Where the finished scene video goes.
        settings: Encoder settings.
    """

    id: str
    type: SceneType
    payload: JSONObject
    duration: float
    width: int
    height: int
    fps: int
    out: Path
    settings: RenderSettings


@dataclass(frozen=True)
class SceneResult:
    """How one scene render went."""

    id: str
    key: str
    cached: bool
    wall_s: float
    render_fps: float | None = None


class SceneRenderer(Protocol):
    """Renders scene jobs to video files."""

    def render(self, jobs: Sequence[SceneJob]) -> list[SceneResult]:
        """Render every job (or take it from a cache); results come back in the order of ``jobs``."""
        ...
