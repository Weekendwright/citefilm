# SPDX-License-Identifier: Apache-2.0
"""The real speech workers: Kokoro speaks a line and the recogniser hears it back (``-m speech``).

Needs a speech extra (``uv sync --extra kokoro --extra whisper`` on Linux, ``--extra mlx`` on Apple Silicon) or the
``voice_python`` / ``words_python`` settings; the first run downloads the models.
"""

from __future__ import annotations

import pytest

from citefilm.config import load_settings
from citefilm.narration import WorkerAligner, WorkerNarrator

pytestmark = pytest.mark.speech


def test_kokoro_speaks_with_word_times(tmp_path):
    settings = load_settings()
    narrator = WorkerNarrator(tmp_path, backend=settings.voice_backend, python=settings.voice_python)
    line = narrator.speak(
        ["The orbiter arrived at Mars in nineteen ninety-nine."], voice="af_heart", speed=1.0, lang="a"
    )[0]
    assert 1.5 < line.duration < 8.0
    assert line.sample_rate == 24000
    assert len(line.words) >= 6
    starts = [w.start for w in line.words]
    assert starts == sorted(starts)
    assert line.words[-1].end <= line.duration + 0.05


def test_recogniser_hears_the_line(tmp_path):
    settings = load_settings()
    narrator = WorkerNarrator(tmp_path, backend=settings.voice_backend, python=settings.voice_python)
    line = narrator.speak(["The orbiter arrived at Mars."], voice="af_heart", speed=1.0, lang="a")[0]
    heard = WorkerAligner(
        tmp_path, backend=settings.words_backend, python=settings.words_python, model=settings.words_model
    ).hear([line.wav])[0]
    words = {w.word.strip(".,").lower() for w in heard}
    assert {"orbiter", "mars"} <= words
