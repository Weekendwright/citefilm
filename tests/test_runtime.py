# SPDX-License-Identifier: Apache-2.0
"""`citefilm runtime install`, with a stand-in npm (no network)."""

from __future__ import annotations

import json
import shutil
import stat

import pytest

from citefilm import runtime
from citefilm.cli import main
from citefilm.config import Settings
from citefilm.errors import DependencyError, ToolError
from citefilm.render import find_hyperframes, find_three

FAKE_NPM = """#!/bin/sh
[ -f package-lock.json ] || exit 9
mkdir -p node_modules/hyperframes/bin node_modules/three/build
echo '{"version": "0.9.19"}' > node_modules/hyperframes/package.json
echo '' > node_modules/hyperframes/bin/hyperframes.mjs
echo '' > node_modules/three/build/three.module.js
echo "$@" > npm-args.txt
"""


@pytest.fixture
def fake_npm(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    npm = bin_dir / "npm"
    npm.write_text(FAKE_NPM)
    npm.chmod(npm.stat().st_mode | stat.S_IEXEC)
    real = shutil.which
    monkeypatch.setattr(runtime.shutil, "which", lambda name: str(npm) if name == "npm" else real(name))
    return npm


def test_default_folder_follows_xdg(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert runtime.runtime_dir(Settings()) == tmp_path / "data" / "citefilm" / "runtime"
    assert runtime.runtime_dir(Settings(runtime=tmp_path / "rt")) == tmp_path / "rt"


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_install_then_found(fake_npm, tmp_path):
    settings = Settings(runtime=tmp_path / "rt")
    assert not runtime.is_current(settings)
    folder = runtime.install(settings, browser=False)
    assert (folder / "npm-args.txt").read_text().split() == ["ci", "--ignore-scripts", "--no-audit", "--no-fund"]
    assert runtime.is_current(settings)
    assert find_hyperframes(settings)[-1] == str(folder / "node_modules" / "hyperframes" / "bin" / "hyperframes.mjs")
    assert find_three(settings) == folder / "node_modules" / "three"
    (folder / "package-lock.json").write_text("{}")  # a newer package ships a newer lock: reinstall needed
    assert not runtime.is_current(settings)


def test_install_failures(fake_npm, tmp_path, monkeypatch):
    fake_npm.write_text("#!/bin/sh\necho 'registry unreachable' >&2\nexit 1\n")
    with pytest.raises(ToolError, match="registry unreachable"):
        runtime.install(Settings(runtime=tmp_path / "rt"), browser=False)
    monkeypatch.setattr(runtime.shutil, "which", lambda name: None)
    with pytest.raises(DependencyError, match="npm not found"):
        runtime.install(Settings(runtime=tmp_path / "rt"))


def test_cli(fake_npm, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("CITEFILM_RUNTIME", str(tmp_path / "rt"))
    assert main(["runtime", "--json"]) == 0
    assert json.loads(capsys.readouterr().out) == {"path": str(tmp_path / "rt"), "current": False}
    assert main(["runtime", "install", "--no-browser"]) == 0
    assert "installed" in capsys.readouterr().out
