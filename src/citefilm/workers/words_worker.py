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
from typing import Any

Job = dict[str, Any]
Words = list[dict[str, object]]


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
        segs, _ = model.transcribe(
            wav,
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
