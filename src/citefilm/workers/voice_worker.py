# SPDX-License-Identifier: Apache-2.0
"""Kokoro text-to-speech worker.

Runs as its own process (``python -I voice_worker.py``), so the voice stack can live in a separate virtual
environment from the rest of the tool. Imports nothing from the package.

Job (JSON on stdin)::

    {
        "backend": "auto|mlx|kokoro",
        "model": null,
        "voice": "af_heart",
        "speed": 1.0,
        "lang": "a",
        "lines": [{"text": "...", "out": "/abs/path/line00.wav"}, ...],
    }

Answer (the last stdout line, JSON)::

    {
        "ok": true,
        "backend": "mlx",
        "secs": 4.2,
        "lines": [{"out": "...", "dur": 2.4, "sr": 24000, "words": [{"w": "Mars", "s": 0.12, "e": 0.41}, ...]}],
    }

or ``{"ok": false, "error": "..."}``.

Backends: ``mlx`` = mlx-audio on Apple Silicon (mlx-community/Kokoro-82M-bf16); ``kokoro`` = the ``kokoro``
package on PyTorch: CPU, CUDA or Apple MPS (hexgrad/Kokoro-82M). Both use the Kokoro-82M voice (Apache-2.0) and
return per-word times from the model itself.
"""

from __future__ import annotations

import importlib.util
import json
import platform
import sys
import time
import wave
from collections.abc import Callable, Iterable
from typing import Any

Job = dict[str, Any]
Pipeline = Callable[..., Iterable[Any]]


def pick_backend(name: str) -> str:
    """Return the backend to use: the one asked for, or the best one installed."""
    if name in ("mlx", "kokoro"):
        return name
    if sys.platform == "darwin" and platform.machine() == "arm64" and importlib.util.find_spec("mlx_audio"):
        return "mlx"
    if importlib.util.find_spec("kokoro"):
        return "kokoro"
    if importlib.util.find_spec("mlx_audio"):
        return "mlx"
    raise RuntimeError("no voice backend: install `mlx-audio` (Apple Silicon) or `kokoro` (any computer)")


def write_wav(path: str, audio: Any, sr: int) -> None:
    """Write float audio in -1..1 as a 16-bit mono WAV."""
    import numpy as np

    a = (np.clip(np.asarray(audio, dtype="float32").reshape(-1), -1.0, 1.0) * 32767).astype("<i2")
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(a.tobytes())


def _tokens(res: object, offset: float) -> list[dict[str, object]]:
    out: list[dict[str, object]] = []
    for tk in getattr(res, "tokens", None) or []:
        s, e = getattr(tk, "start_ts", None), getattr(tk, "end_ts", None)
        text = getattr(tk, "text", "") or ""
        if s is None or e is None or not any(ch.isalnum() for ch in text):
            continue
        out.append({"w": text, "s": round(offset + float(s), 3), "e": round(offset + float(e), 3)})
    return out


def _pipeline(backend: str, job: Job) -> tuple[Pipeline, int]:
    lang = job.get("lang", "a")
    if backend == "mlx":
        from mlx_audio.tts.utils import load_model

        model = load_model(job.get("model") or "mlx-community/Kokoro-82M-bf16")
        sr = int(getattr(model, "sample_rate", 24000) or 24000)
        return model._get_pipeline(lang), sr
    from kokoro import KPipeline

    return KPipeline(lang_code=lang, repo_id=job.get("model") or "hexgrad/Kokoro-82M"), 24000


def run(job: Job) -> dict[str, object]:
    """Speak every line of the job and write the WAV files."""
    import numpy as np

    t0 = time.time()
    backend = pick_backend(job.get("backend", "auto"))
    pipe, sr = _pipeline(backend, job)
    out: list[dict[str, object]] = []
    for line in job["lines"]:
        chunks, words, offset = [], [], 0.0
        for res in pipe(line["text"], voice=job.get("voice", "af_heart"), speed=float(job.get("speed", 1.0))):
            audio = getattr(res, "audio", None)
            if audio is None:
                continue
            if hasattr(audio, "detach"):
                audio = audio.detach().cpu().numpy()
            a = np.asarray(audio, dtype="float32").reshape(-1)
            words += _tokens(res, offset)
            chunks.append(a)
            offset += len(a) / sr
        if not chunks:
            raise RuntimeError(f"no audio for {line['text'][:60]!r}")
        audio = np.concatenate(chunks)
        write_wav(line["out"], audio, sr)
        out.append({"out": line["out"], "dur": round(len(audio) / sr, 3), "sr": sr, "words": words})
    return {"ok": True, "backend": backend, "secs": round(time.time() - t0, 2), "lines": out}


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
