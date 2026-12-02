# SPDX-License-Identifier: Apache-2.0
"""The worker-backed narrator and aligner, with stand-in workers (no speech model needed)."""

from __future__ import annotations

import sys
import wave

import pytest

from citefilm import narration
from citefilm.backends import VoicedLine
from citefilm.errors import DependencyError, ToolError
from citefilm.narration import WorkerAligner, WorkerNarrator, narration_track, run_worker
from citefilm.timing import WordTime
from tests.conftest import silent_wav

VOICE = """
import json, sys, wave
job = json.loads(sys.stdin.read())
if job["voice"] == "af_fail":
    print(json.dumps({"ok": False, "error": "RuntimeError: no voice backend: install it"}))
    sys.exit(0)
out = []
for line in job["lines"]:
    words = line["text"].split()
    with wave.open(line["out"], "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(b"\\0\\0" * 2400 * len(words))
    out.append({"out": line["out"], "dur": 0.1 * len(words), "sr": 24000,
                "words": [{"w": x, "s": 0.1 * i, "e": 0.1 * i + 0.09} for i, x in enumerate(words)]})
print("model loaded")
print(json.dumps({"ok": True, "backend": "fake", "lines": out}))
"""
WORDS = """
import json, sys
job = json.loads(sys.stdin.read())
print(json.dumps({"ok": True, "backend": "fake",
                  "files": [{"wav": w, "words": [{"w": "hello", "s": 0.05, "e": 0.2}]} for w in job["wavs"]]}))
"""


@pytest.fixture
def workers(tmp_path, monkeypatch):
    folder = tmp_path / "workers"
    folder.mkdir()
    (folder / "voice_worker.py").write_text(VOICE)
    (folder / "words_worker.py").write_text(WORDS)
    monkeypatch.setattr(narration, "WORKERS", folder)
    return folder


def no_worker(*args, **kwargs):
    raise AssertionError("a cache hit must not run the worker")


def test_narrator_speaks_and_caches(workers, tmp_path, monkeypatch):
    n = WorkerNarrator(tmp_path / "cache")
    lines = n.speak(["hello there world", "one"], voice="af_heart", speed=1.0, lang="a")
    assert [ln.duration for ln in lines] == pytest.approx([0.3, 0.1])
    assert lines[0].words[1] == WordTime("there", 0.1, 0.19)
    assert lines[0].wav.is_file()
    assert lines[0].sample_rate == 24000
    monkeypatch.setattr(narration, "run_worker", no_worker)
    again = n.speak(["hello there world", "one"], voice="af_heart", speed=1.0, lang="a")
    assert again == lines


def test_cache_key_includes_the_voice_and_the_worker_code(workers, tmp_path):
    n = WorkerNarrator(tmp_path / "cache")
    a = n.speak(["hello"], voice="af_heart", speed=1.0, lang="a")[0]
    b = n.speak(["hello"], voice="am_adam", speed=1.0, lang="a")[0]
    assert a.wav != b.wav
    (workers / "voice_worker.py").write_text(VOICE + "\n# changed\n")
    assert n.speak(["hello"], voice="af_heart", speed=1.0, lang="a")[0].wav != a.wav


def test_worker_errors(workers, tmp_path):
    with pytest.raises(ToolError, match="no voice backend") as e:
        WorkerNarrator(tmp_path / "c").speak(["x"], voice="af_fail", speed=1.0, lang="a")
    assert "doctor" in (e.value.hint or "")
    (workers / "voice_worker.py").write_text("print('no json here')")
    with pytest.raises(ToolError, match="no answer"):
        WorkerNarrator(tmp_path / "d").speak(["x"], voice="af_heart", speed=1.0, lang="a")
    (workers / "voice_worker.py").write_text("import time; time.sleep(5)")
    with pytest.raises(ToolError, match="longer than"):
        run_worker(None, "voice_worker.py", {}, timeout=0.5)
    with pytest.raises(DependencyError, match="cannot run"):
        run_worker(tmp_path / "no-python", "voice_worker.py", {}, timeout=5)


def test_aligner_hears_and_caches(workers, tmp_path, monkeypatch):
    wav = tmp_path / "abc.wav"
    silent_wav(wav, 0.2)
    a = WorkerAligner(tmp_path / "cache")
    assert a.hear([wav]) == [[WordTime("hello", 0.05, 0.2)]]
    monkeypatch.setattr(narration, "run_worker", no_worker)
    assert a.hear([wav]) == [[WordTime("hello", 0.05, 0.2)]]


def test_aligner_needs_an_answer_for_every_file(workers, tmp_path):
    (workers / "words_worker.py").write_text("import json; print(json.dumps({'ok': True, 'files': []}))")
    wav = tmp_path / "abc.wav"
    silent_wav(wav, 0.2)
    with pytest.raises(ToolError, match=r"no word times for abc\.wav"):
        WorkerAligner(tmp_path / "cache").hear([wav])


def test_worker_environment_is_an_allowlist(workers, tmp_path, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("HF_HOME", str(tmp_path / "hf"))
    (workers / "voice_worker.py").write_text(
        "import json, os; print(json.dumps({'ok': True, 'env': sorted(os.environ)}))"
    )
    env = run_worker(None, "voice_worker.py", {}, timeout=10)["env"]
    assert "ANTHROPIC_API_KEY" not in env
    assert "HF_HOME" in env


def test_worker_runs_isolated(tmp_path, workers):
    (workers / "voice_worker.py").write_text(
        "import json, sys; print(json.dumps({'ok': True, 'isolated': sys.flags.isolated}))"
    )
    assert run_worker(None, "voice_worker.py", {}, timeout=10)["isolated"] == 1
    assert sys.executable


def test_narration_track_places_lines(tmp_path):
    a, b = tmp_path / "a.wav", tmp_path / "b.wav"
    silent_wav(a, 0.5, sr=8000)
    silent_wav(b, 0.5, sr=8000)
    lines = [VoicedLine(a, 0.5, 8000, (), "a"), VoicedLine(b, 0.5, 8000, (), "b")]
    out = narration_track(lines, [0.1, 1.0], 2.0, tmp_path / "n" / "track.wav")
    with wave.open(str(out)) as w:
        assert w.getframerate() == 8000
        assert w.getnframes() == 16000
    with pytest.raises(ToolError, match="mixed sample rates"):
        narration_track([lines[0], VoicedLine(b, 0.5, 24000, (), "b")], [0, 1], 2, tmp_path / "x.wav")
