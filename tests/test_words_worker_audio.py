# SPDX-License-Identifier: Apache-2.0
"""The recogniser worker reads the voice worker's WAV files itself (no PyAV): rate, channels and level."""

from __future__ import annotations

import importlib.util
import wave
from pathlib import Path
from types import ModuleType

import pytest

pytestmark = pytest.mark.speech  # runs in CI's speech job, where the speech extras bring numpy
np = pytest.importorskip("numpy")  # numpy comes with the speech extras; the fast test run may not have it

WORKER = Path(__file__).resolve().parents[1] / "src" / "citefilm" / "workers" / "words_worker.py"


def _worker() -> ModuleType:
    spec = importlib.util.spec_from_file_location("words_worker_under_test", WORKER)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _write(path: Path, samples: object, rate: int, channels: int) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.asarray(samples).astype("<i2").tobytes())


def test_reads_24k_stereo_as_16k_mono(tmp_path: Path) -> None:
    rate, secs = 24_000, 0.5
    t = np.arange(int(rate * secs)) / rate
    tone = (0.5 * 32767 * np.sin(2 * np.pi * 440 * t)).astype(np.int16)
    _write(tmp_path / "a.wav", np.stack([tone, tone], axis=1).reshape(-1), rate, 2)
    audio = _worker().read_wav_16k(str(tmp_path / "a.wav"))
    assert audio.dtype == np.float32
    assert audio.ndim == 1
    assert audio.size == int(16_000 * secs)
    assert 0.45 < float(np.abs(audio).max()) <= 0.51


def test_rejects_non_16_bit(tmp_path: Path) -> None:
    with wave.open(str(tmp_path / "b.wav"), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(1)
        w.setframerate(16_000)
        w.writeframes(bytes(100))
    with pytest.raises(ValueError, match="16-bit"):
        _worker().read_wav_16k(str(tmp_path / "b.wav"))
