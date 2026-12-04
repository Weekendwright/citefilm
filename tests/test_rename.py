# SPDX-License-Identifier: Apache-2.0
"""scripts/rename.py (and rename.sh) rename the package, CLI, plugin, environment variables and docs in one go."""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys

import pytest
from scripts import rename as rename_mod

from citefilm.names import PROJECT_NAME
from tests.conftest import ROOT

IGNORE = shutil.ignore_patterns(
    ".git",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    ".mypy_cache",
    ".hypothesis",
    "*.egg-info",
    "out",
    "dist",
    "build",
    ".venv",
    "venv",
    "uv.lock",
)


@pytest.fixture
def copy(tmp_path):
    dst = tmp_path / "repo"
    shutil.copytree(ROOT, dst, ignore=IGNORE)
    return dst


def leftovers(root):
    left = []
    for f in root.rglob("*"):
        if f.is_file():
            if PROJECT_NAME in f.as_posix().removeprefix(root.as_posix()):
                left.append(str(f.relative_to(root)))
            try:
                if re.search(PROJECT_NAME, f.read_text(encoding="utf-8"), re.IGNORECASE):
                    left.append(f"{f.relative_to(root)} (content)")
            except UnicodeDecodeError:
                continue
    return left


def test_rename_everything(copy):
    result = rename_mod.rename(copy, "docuclip")
    assert result.old == PROJECT_NAME
    assert result.files_changed > 20
    assert result.paths_moved >= 1
    assert leftovers(copy) == []
    assert 'PROJECT_NAME = "docuclip"' in (copy / "src" / "docuclip" / "names.py").read_text()
    assert json.loads((copy / "plugin" / ".claude-plugin" / "plugin.json").read_text())["name"] == "docuclip-video"
    assert 'docuclip = "docuclip.cli:main"' in (copy / "pyproject.toml").read_text()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("PYTHONPATH", "CITEFILM_"))}
    env["PYTHONPATH"] = str(copy / "src")
    out = subprocess.run(
        [sys.executable, "-m", "docuclip", "--version"], capture_output=True, text=True, cwd=copy, env=env, check=False
    )
    assert out.returncode == 0, out.stderr
    assert out.stdout.strip() == "docuclip 0.1.0"
    out = subprocess.run(
        [sys.executable, "-m", "docuclip", "agents", "--json"],
        capture_output=True,
        text=True,
        cwd=copy,
        env={**env, "DOCUCLIP_SPEED": "fast"},
        check=False,
    )
    assert json.loads(out.stdout)["speed"] == "fast"
    assert rename_mod.rename(copy, "docuclip").files_changed == 0  # renaming to the same name is a no-op


@pytest.mark.skipif(not shutil.which("bash"), reason="needs bash")
def test_shell_wrapper(copy):
    p = subprocess.run(
        ["bash", str(copy / "scripts" / "rename.sh"), "kinefact"], capture_output=True, text=True, check=False
    )
    assert p.returncode == 0, p.stderr
    assert "renamed citefilm -> kinefact" in p.stdout
    assert (copy / "src" / "kinefact" / "cli.py").is_file()


@pytest.mark.parametrize("bad", ["", "Bad", "9lives", "with-dash", "a", "x" * 40])
def test_rename_rejects_bad_names(bad, capsys):
    assert rename_mod.main([bad]) == 2
    with pytest.raises(ValueError, match="a-z"):
        rename_mod.rename(ROOT, bad)


def test_main_reports(copy, monkeypatch, capsys):
    monkeypatch.setattr(rename_mod, "ROOT", copy)
    assert rename_mod.main(["citecast"]) == 0
    assert "renamed citefilm -> citecast" in capsys.readouterr().out
    assert rename_mod.main(["citecast"]) == 0
    assert "already named" in capsys.readouterr().out
    assert rename_mod.main([]) == 2


def test_current_name_needs_names_py(tmp_path):
    with pytest.raises(SystemExit, match="PROJECT_NAME"):
        rename_mod.current_name(tmp_path)
