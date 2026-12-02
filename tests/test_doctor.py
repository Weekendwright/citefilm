# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from factfilm import doctor
from factfilm.config import Settings


def test_checks_cover_every_dependency():
    results = doctor.checks(Settings())
    names = [c.name for c in results]
    for expected in (
        "python",
        "ffmpeg",
        "ffprobe",
        "node",
        "hyperframes",
        "chrome",
        "three.js",
        "voice (Kokoro)",
        "word clock (recogniser)",
        "espeak-ng",
        "fonts",
    ):
        assert expected in names
    assert all(c.status in ("ok", "missing", "optional") for c in results)
    assert all(c.fix for c in results if c.status == "missing")  # every missing piece says how to install it
    assert next(c for c in results if c.name == "fonts").status == "ok"


def test_nothing_installed(monkeypatch, tmp_path):
    monkeypatch.setattr(doctor.shutil, "which", lambda name: None)
    monkeypatch.setattr("factfilm.render.shutil.which", lambda name: None)
    settings = Settings(runtime=tmp_path, voice_python=tmp_path / "nope", words_python=tmp_path / "nope")
    results = doctor.checks(settings)
    assert set(doctor.missing(results)) == {
        "ffmpeg",
        "ffprobe",
        "node",
        "hyperframes",
        "chrome",
        "three.js",
        "voice (Kokoro)",
    }
    status = {c.name: c.status for c in results}
    assert status["word clock (recogniser)"] == "optional"
    assert status["espeak-ng"] == "optional"


def test_configured_chrome_must_exist(tmp_path):
    results = {c.name: c for c in doctor.checks(Settings(chrome=tmp_path / "no-chrome"))}
    if results["hyperframes"].status == "ok":
        assert results["chrome"].status == "missing"
        assert "setting" in results["chrome"].fix
