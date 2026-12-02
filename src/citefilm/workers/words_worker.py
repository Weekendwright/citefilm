# SPDX-License-Identifier: Apache-2.0
"""Speech-recogniser worker: word start/end times heard in finished narration (the second word clock).

Runs as its own process (``python -I words_worker.py``) and imports nothing from the package.

Job (JSON on stdin): ``{"backend": "auto|mlx|faster-whisper", "model": null, "language": "en", "wavs": [...]}``.
Answer (last stdout line): ``{"ok": true, "backend": "...", "files": [{"wav": "...", "words": [{"w", "s", "e"}]}]}``.

Backends: ``mlx`` = mlx-whisper on Apple Silicon (default model mlx-community/whisper-large-v3-turbo);
``faster-whisper`` = CTranslate2 on CPU or CUDA (default model small.en; int8 on CPU).
"""

from __future__ import annotations

import importlib.util
import json
import platform
import sys
import time
import wave
from typing import Any

Job = dict[str, Any]
Words = list[dict[str, object]]

WHISPER_RATE = 16_000  # Hz: what Whisper models listen at
PCM16 = 2  # bytes per sample in the WAV files the voice worker writes


def read_wav_16k(path: str) -> Any:
    """Return mono float32 samples at 16 kHz from a 16-bit PCM WAV file (what the voice worker writes).

    Decoding here keeps faster-whisper away from its own PyAV file decoding, whose ``av.open`` arguments change
    between PyAV releases.

    Args:
        path: The WAV file.

    Returns:
        A one-dimensional float32 NumPy array in [-1, 1].

    Raises:
        ValueError: The file is not 16-bit PCM.
    """
    import numpy as np

    with wave.open(path, "rb") as w:
        rate, channels, width = w.getframerate(), w.getnchannels(), w.getsampwidth()
        raw = w.readframes(w.getnframes())
    if width != PCM16:
        msg = f"{path}: expected 16-bit PCM, got {8 * width}-bit samples"
        raise ValueError(msg)
    audio = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1)
    if rate != WHISPER_RATE and audio.size:
        n_out = audio.size * WHISPER_RATE // rate
        audio = np.interp(np.arange(n_out) / WHISPER_RATE, np.arange(audio.size) / rate, audio).astype(np.float32)
    return audio


def pick_backend(name: str) -> str:
    """Return the backend to use: the one asked for, or the best one installed."""
    if name in ("mlx", "faster-whisper"):
        return name
    if sys.platform == "darwin" and platform.machine() == "arm64" and importlib.util.find_spec("mlx_whisper"):
        return "mlx"
    if importlib.util.find_spec("faster_whisper"):
        return "faster-whisper"
    if importlib.util.find_spec("mlx_whisper"):
        return "mlx"
    raise RuntimeError("no recogniser: install `mlx-whisper` (Apple Silicon) or `faster-whisper` (any computer)")


def _mlx(job: Job) -> list[dict[str, object]]:
    import mlx_whisper

    out: list[dict[str, object]] = []
    for wav in job["wavs"]:
        data = mlx_whisper.transcribe(
            wav,
            path_or_hf_repo=job.get("model") or "mlx-community/whisper-large-v3-turbo",
            language=job.get("language") or "en",
            word_timestamps=True,
            condition_on_previous_text=False,
        )
        words: Words = [
            {"w": str(w.get("word", "")).strip(), "s": float(w["start"]), "e": float(w["end"])}
            for seg in data.get("segments") or []
            for w in seg.get("words") or []
            if str(w.get("word", "")).strip()
        ]
        out.append({"wav": wav, "words": words})
    return out


def _faster(job: Job) -> list[dict[str, object]]:
    from faster_whisper import WhisperModel

    try:
        model = WhisperModel(job.get("model") or "small.en", device="auto", compute_type="auto")
    except ValueError:
        model = WhisperModel(job.get("model") or "small.en", device="cpu", compute_type="int8")
    out: list[dict[str, object]] = []
    for wav in job["wavs"]:
        try:
            audio: Any = read_wav_16k(wav)
        except (ValueError, EOFError, wave.Error):
            audio = wav  # not plain 16-bit PCM: let faster-whisper decode the file itself
        segs, _ = model.transcribe(
            audio,
            language=job.get("language") or "en",
            word_timestamps=True,
            condition_on_previous_text=False,
            vad_filter=False,
        )
        words: Words = [
            {"w": w.word.strip(), "s": float(w.start), "e": float(w.end)}
            for s in segs
            for w in (s.words or [])
            if w.word.strip()
        ]
        out.append({"wav": wav, "words": words})
    return out


def run(job: Job) -> dict[str, object]:
    """Transcribe every file of the job with word times."""
    t0 = time.time()
    backend = pick_backend(job.get("backend", "auto"))
    files = _mlx(job) if backend == "mlx" else _faster(job)
    return {"ok": True, "backend": backend, "secs": round(time.time() - t0, 2), "files": files}


def main() -> None:
    """Read a job from stdin and print the answer as the last stdout line."""
    try:
        ans = run(json.loads(sys.stdin.read()))
    except Exception as e:  # the caller reports the error
        ans = {"ok": False, "error": f"{type(e).__name__}: {e}"[:800]}
    sys.stdout.write("\n" + json.dumps(ans) + "\n")
    sys.stdout.flush()


if __name__ == "__main__":
    main()
