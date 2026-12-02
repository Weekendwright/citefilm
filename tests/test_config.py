# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from pathlib import Path

import pytest

from factfilm.config import load_settings, project_file, save_project_setting, user_file
from factfilm.errors import ConfigError


def test_defaults():
    s = load_settings()
    assert s.speed == "balanced"
    assert 1 <= s.workers <= 4
    assert s.voice_python is None


def test_layers_in_order(monkeypatch, isolated):
    user_file().parent.mkdir(parents=True)
    user_file().write_text("speed: best\nworkers: 2\nchrome: ~/chrome\n")
    assert load_settings().speed == "best"
    assert load_settings().chrome == Path("~/chrome").expanduser()
    project_file().write_text("speed: fast\n")
    assert load_settings().speed == "fast"
    monkeypatch.setenv("FACTFILM_SPEED", "balanced")
    assert load_settings().speed == "balanced"
    assert load_settings(speed="best", workers=None).speed == "best"  # flags win; None = not given
    monkeypatch.setenv("FACTFILM_WORKERS", "3")
    assert load_settings().workers == 3


def test_project_file_cannot_point_at_programs(isolated, caplog):
    project_file().write_text("speed: fast\nvoice_python: /tmp/evil\nchrome: /tmp/evil\nwords_model: x/y\n")
    with caplog.at_level("WARNING"):
        s = load_settings()
    assert "ignored chrome, voice_python, words_model" in caplog.text
    assert s.speed == "fast"
    assert s.voice_python is None
    assert s.chrome is None
    assert s.words_model is None
    with pytest.raises(ConfigError, match="voice_python"):
        save_project_setting("voice_python", "/tmp/evil")


def test_invalid_values_name_the_setting_and_its_origin(monkeypatch):
    monkeypatch.setenv("FACTFILM_WORKERS", "99")
    with pytest.raises(ConfigError, match="`workers` from environment"):
        load_settings()


def test_unreadable_files(isolated):
    project_file().write_text("speed: [fast\n")
    with pytest.raises(ConfigError, match="cannot read"):
        load_settings()
    project_file().write_text("- fast\n")
    with pytest.raises(ConfigError, match="mapping"):
        load_settings()
    project_file().write_text("")
    assert load_settings().speed == "balanced"


def test_save_keeps_other_keys(isolated):
    project_file().write_text("workers: 2\n")
    path = save_project_setting("speed", "best")
    assert path == project_file()
    assert "workers: 2" in path.read_text()
    assert "speed: best" in path.read_text()


def test_typos_in_settings_files_are_errors(isolated):
    user_file().parent.mkdir(parents=True)
    user_file().write_text("sped: fast\n")
    with pytest.raises(ConfigError, match="unknown setting"):
        load_settings()
    user_file().write_text("")
    project_file().write_text("wokers: 2\n")
    with pytest.raises(ConfigError, match="wokers"):
        load_settings()
