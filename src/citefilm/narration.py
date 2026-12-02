# SPDX-License-Identifier: Apache-2.0
"""The default narrator and aligner: speech models in worker processes, with every result cached on disk.

Each worker (``workers/*.py``) runs as its own process with ``python -I``, so the speech stack can live in a
separate virtual environment (the ``voice_python`` / ``words_python`` settings). A narration line is cached by
(model, backend, voice, speed, language, text, worker code), so editing one scene only re-voices that scene.
"""

from __future__ import annotations

import json
import logging
import subprocess
import sys
import time
import wave
from collections.abc import Sequence
from pathlib import Path

from .backends import VoicedLine
from .cache import content_key, hash_tree, read_json, write_json
from .envs import child_env
from .errors import DependencyError, ToolError
from .jsontypes import JSONObject, JSONValue
from .names import PROJECT_NAME
from .timing import WordTime

__all__ = ["WorkerAligner", "WorkerNarrator", "narration_track", "run_worker"]

log = logging.getLogger(__name__)
WORKERS = Path(__file__).resolve().parent / "workers"


def _worker_env() -> dict[str, str]:
    # an allowlist: model caches and accelerator settings pass, credentials for anything else never do
    return child_env(
        prefixes=("HF_", "HUGGINGFACE_", "TRANSFORMERS_", "TORCH_", "PYTORCH_", "CUDA_", "MLX_", "OMP_", "MKL_"),
        extra={"HF_HUB_DISABLE_TELEMETRY": "1", "TOKENIZERS_PARALLELISM": "false", "DO_NOT_TRACK": "1"},
    )


def run_worker(python: Path | None, script: str, job: JSONObject, timeout: float) -> JSONObject:
    """Run a worker script with a JSON job on stdin and return its JSON answer (the last stdout line).

    Raises:
        DependencyError: The Python cannot be started.
        ToolError: The worker failed, gave no answer, or took longer than ``timeout`` seconds.
    """
    cmd = [str(python or sys.executable), "-I", str(WORKERS / script)]
    try:
        p = subprocess.run(
            cmd, input=json.dumps(job), capture_output=True, text=True, timeout=timeout, env=_worker_env(), check=False
        )
    except FileNotFoundError:
        raise DependencyError(f"cannot run {cmd[0]!r}", hint="check the voice_python / words_python setting") from None
    except subprocess.TimeoutExpired:
        raise ToolError(f"{script} took longer than {timeout:.0f} s") from None
    answer: JSONValue = None
    for line in reversed(p.stdout.splitlines()):
        if line.startswith("{"):
            try:
                answer = json.loads(line)
            except ValueError:
                answer = None
            break
    if not isinstance(answer, dict) or answer.get("ok") is not True:
        err = answer.get("error") if isinstance(answer, dict) else None
        detail = str(err or p.stderr[-600:].strip() or "no answer")
        hint = (
            f"run `{PROJECT_NAME} doctor` to see which speech backend is missing"
            if "No module" in detail or "no voice backend" in detail or "no recogniser" in detail
            else None
        )
        raise ToolError(f"{script} failed: {detail}", hint=hint)
    return answer


def _word_times(raw: JSONValue) -> tuple[WordTime, ...]:
    if not isinstance(raw, list):
        return ()
    out: list[WordTime] = []
    for item in raw:
        if isinstance(item, dict):
            w, s, e = item.get("w"), item.get("s"), item.get("e")
            if isinstance(s, (int, float)) and isinstance(e, (int, float)):
                out.append(WordTime(str(w or ""), float(s), float(e)))
    return tuple(out)


class WorkerNarrator:
    """Kokoro-82M through ``workers/voice_worker.py`` (MLX on Apple Silicon, PyTorch elsewhere)."""

    def __init__(
        self, cache: Path, *, backend: str = "auto", python: Path | None = None, model: str | None = None
    ) -> None:
        self.folder = cache / "voice"
        self.backend = backend
        self.python = python
        self.model = model

    def speak(self, texts: Sequence[str], *, voice: str, speed: float, lang: str) -> list[VoicedLine]:
        """Speak each text, from the cache when possible."""
        self.folder.mkdir(parents=True, exist_ok=True)
        code = hash_tree(WORKERS / "voice_worker.py")
        keys = [
            content_key("kokoro-82m", self.backend, self.model, voice, round(speed, 3), lang, t, code) for t in texts
        ]
        todo = [
            (i, t)
            for i, (t, k) in enumerate(zip(texts, keys, strict=True))
            if not ((self.folder / f"{k}.wav").is_file() and (self.folder / f"{k}.json").is_file())
        ]
        if todo:
            job: JSONObject = {
                "backend": self.backend,
                "model": self.model,
                "voice": voice,
                "speed": speed,
                "lang": lang,
                "lines": [{"text": t, "out": str((self.folder / f"{keys[i]}.wav").resolve())} for i, t in todo],
            }
            t0 = time.monotonic()
            answer = run_worker(self.python, "voice_worker.py", job, timeout=max(600.0, 30.0 * len(todo)))
            lines = answer.get("lines")
            if not isinstance(lines, list) or len(lines) != len(todo):
                raise ToolError("voice_worker.py answered with the wrong number of lines")
            for (i, _), line in zip(todo, lines, strict=True):
                if not isinstance(line, dict):
                    raise ToolError("voice_worker.py answered with a malformed line")
                write_json(
                    self.folder / f"{keys[i]}.json",
                    {
                        "dur": line.get("dur"),
                        "sr": line.get("sr"),
                        "words": line.get("words"),
                        "backend": answer.get("backend"),
                    },
                )
            log.info("voice: %d line(s) with %s in %.1fs", len(todo), answer.get("backend"), time.monotonic() - t0)
        return [self._line(t, k) for t, k in zip(texts, keys, strict=True)]

    def _line(self, text: str, key: str) -> VoicedLine:
        meta = read_json(self.folder / f"{key}.json")
        if not isinstance(meta, dict):
            raise ToolError(f"voice cache entry {key} is unreadable", hint=f"delete {self.folder} and build again")
        dur, sr = meta.get("dur"), meta.get("sr")
        if not isinstance(dur, (int, float)) or not isinstance(sr, int):
            raise ToolError(f"voice cache entry {key} is incomplete", hint=f"delete {self.folder} and build again")
        return VoicedLine(self.folder / f"{key}.wav", float(dur), sr, _word_times(meta.get("words")), text)


class WorkerAligner:
    """A Whisper recogniser through ``workers/words_worker.py`` (mlx-whisper or faster-whisper)."""

    def __init__(
        self,
        cache: Path,
        *,
        backend: str = "auto",
        python: Path | None = None,
        model: str | None = None,
        language: str = "en",
    ) -> None:
        self.folder = cache / "words"
        self.backend = backend
        self.python = python
        self.model = model
        self.language = language

    def hear(self, wavs: Sequence[Path]) -> list[list[WordTime]]:
        """Return the heard words per file, from the cache when possible."""
        self.folder.mkdir(parents=True, exist_ok=True)
        code = hash_tree(WORKERS / "words_worker.py")
        # voice files are named by their own content key, so the name identifies the audio
        keys = [content_key("words", self.backend, self.model, self.language, w.name, code) for w in wavs]
        todo = [w for w, k in zip(wavs, keys, strict=True) if not (self.folder / f"{k}.json").is_file()]
        if todo:
            t0 = time.monotonic()
            job: JSONObject = {
                "backend": self.backend,
                "model": self.model,
                "language": self.language,
                "wavs": [str(w.resolve()) for w in todo],
            }
            answer = run_worker(self.python, "words_worker.py", job, timeout=max(600.0, 60.0 * len(todo)))
            files = answer.get("files")
            by_wav = (
                {str(f.get("wav")): f.get("words") for f in files if isinstance(f, dict)}
                if isinstance(files, list)
                else {}
            )
            for w, k in zip(wavs, keys, strict=True):
                if w in todo:
                    heard = by_wav.get(str(w.resolve()))
                    if not isinstance(heard, list):
                        raise ToolError(f"words_worker.py gave no word times for {w.name}")
                    write_json(self.folder / f"{k}.json", heard)
            log.info("word clock: %d file(s) with %s in %.1fs", len(todo), answer.get("backend"), time.monotonic() - t0)
        return [list(_word_times(read_json(self.folder / f"{k}.json"))) for k in keys]


def narration_track(lines: Sequence[VoicedLine], starts: Sequence[float], total: float, out: Path) -> Path:
    """Write one mono WAV with each line placed at its start time (silence elsewhere).

    Raises:
        ToolError: The lines have different sample rates or are not 16-bit mono.
    """
    rates = {ln.sample_rate for ln in lines}
    if len(rates) != 1:
        raise ToolError(f"narration lines have mixed sample rates {sorted(rates)}")
    sr = rates.pop()
    buf = bytearray(round(total * sr) * 2)
    for ln, t0 in zip(lines, starts, strict=True):
        with wave.open(str(ln.wav), "rb") as w:
            if w.getsampwidth() != 2 or w.getnchannels() != 1:
                raise ToolError(f"{ln.wav}: expected 16-bit mono audio")
            data = w.readframes(w.getnframes())
        at = round(t0 * sr) * 2
        end = min(len(buf), at + len(data))
        buf[at:end] = data[: end - at]
    out.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(buf))
    return out
