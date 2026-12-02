# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import json

import pytest
import yaml

from citefilm import __version__, cli
from citefilm.build import BuildReport
from citefilm.cli import ExitCode, main
from citefilm.doctor import Check
from citefilm.errors import DependencyError
from tests.conftest import EXAMPLE


def run(capsys, *argv):
    code = main(list(argv))
    out, err = capsys.readouterr()
    return code, out, err


def test_version_and_help(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--version"])
    assert e.value.code == 0
    assert capsys.readouterr().out.strip() == f"citefilm {__version__}"
    for cmd in ("build", "validate", "doctor", "speed", "agents", "schema"):
        with pytest.raises(SystemExit) as e:
            main([cmd, "--help"])
        assert e.value.code == 0
        assert "exit codes" in capsys.readouterr().out


def test_usage_error_exits_2(capsys):
    with pytest.raises(SystemExit) as e:
        main(["build"])
    assert e.value.code == 2


def test_validate_example(capsys):
    code, out, _ = run(capsys, "validate", str(EXAMPLE))
    assert code == ExitCode.OK
    assert "fact check: no problems found" in out
    code, out, _ = run(capsys, "check", "--json", str(EXAMPLE))
    data = json.loads(out)
    assert code == 0
    assert data["ok"]
    assert data["spec"]["slug"] == "mars-climate-orbiter"
    assert data["issues"] == []


def test_validate_invalid_spec(capsys, tmp_path, base):
    base["captions"] = {"style": "rainbow"}
    f = tmp_path / "s.yaml"
    f.write_text(yaml.safe_dump(base))
    code, _, err = run(capsys, "validate", str(f))
    assert code == ExitCode.INVALID
    assert "error: captions.style" in err
    assert "fix:" in err
    code, out, _ = run(capsys, "validate", "--json", str(f))
    data = json.loads(out)
    assert code == 2
    assert data["ok"] is False
    assert data["error"]["type"] == "SpecError"


def test_validate_fact_errors_exit_1(capsys, tmp_path, base):
    base["scenes"][0]["visual"]["value"] = 77
    f = tmp_path / "s.yaml"
    f.write_text(yaml.safe_dump(base))
    code, out, _ = run(capsys, "validate", str(f))
    assert code == ExitCode.PROBLEMS
    assert "'77'" in out


def test_agents_and_speed(capsys):
    code, out, _ = run(capsys, "agents", "--json", "--speed", "fast")
    assert code == 0
    assert json.loads(out)["agents"]["render-qa"] == "haiku"
    code, out, _ = run(capsys, "agents")
    assert "session model" in out
    code, out, _ = run(capsys, "speed", "best", "--json")
    data = json.loads(out)
    assert data["speed"] == "best"
    assert data["saved"].endswith("citefilm.yaml")
    assert data["render"]["crf"] == 14
    code, out, _ = run(capsys, "speed")
    assert out.startswith("speed: best")


def test_schema_command(capsys, tmp_path):
    code, out, _ = run(capsys, "schema")
    assert code == 0
    assert json.loads(out)["title"] == "citefilm spec"
    target = tmp_path / "s.json"
    assert run(capsys, "schema", "--output", str(target))[0] == 0
    assert json.loads(target.read_text())["$schema"].endswith("2020-12/schema")


def test_doctor_output(capsys, monkeypatch):
    rows = [
        Check("python", "ok", "3.12"),
        Check("ffmpeg", "missing", "not found", "brew install ffmpeg"),
        Check("espeak-ng", "optional", "not installed", "optional"),
    ]
    monkeypatch.setattr(cli.doctor, "checks", lambda settings: rows)
    code, out, _ = run(capsys, "doctor")
    assert code == ExitCode.PROBLEMS
    assert "XX  ffmpeg" in out
    assert "-> brew install ffmpeg" in out
    code, out, _ = run(capsys, "doctor", "--json")
    assert json.loads(out)["missing"] == ["ffmpeg"]
    monkeypatch.setattr(cli.doctor, "checks", lambda settings: rows[:1])
    assert run(capsys, "doctor", "-q")[0] == 0


def test_build_command(capsys, monkeypatch, tmp_path):
    seen = {}

    def fake_build(spec, **kw):
        seen.update(kw, spec=spec)
        return BuildReport(
            "T", "t", "fast", (2, 2), 30, 1.0, "off", 0.0, 0.0, problems=["too short"], outputs={"film": "out/t/t.mp4"}
        )

    monkeypatch.setattr(cli, "build", fake_build)
    code, out, _ = run(capsys, "build", str(EXAMPLE), "--only", "a, b", "--speed", "fast", "--out", str(tmp_path))
    assert code == ExitCode.PROBLEMS
    assert "problem: too short" in out
    assert "film: out/t/t.mp4" in out
    assert seen["only"] == ["a", "b"]
    assert seen["speed"] == "fast"
    assert seen["out_dir"] == tmp_path
    code, out, _ = run(capsys, "build", "--json", str(EXAMPLE))
    assert json.loads(out)["problems"] == ["too short"]


def test_tool_errors_exit_3(capsys, monkeypatch):
    def boom(spec, **kw):
        raise DependencyError("ffmpeg not found", hint="install FFmpeg")

    monkeypatch.setattr(cli, "build", boom)
    code, _, err = run(capsys, "build", str(EXAMPLE))
    assert code == ExitCode.TOOL
    assert "error: ffmpeg not found" in err
    assert "fix: install FFmpeg" in err


def test_interrupt_exits_130(capsys, monkeypatch):
    def stop(spec, **kw):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "build", stop)
    assert run(capsys, "build", str(EXAMPLE))[0] == ExitCode.INTERRUPTED


def test_bad_settings_exit_2(capsys, monkeypatch):
    monkeypatch.setenv("CITEFILM_SPEED", "turbo")
    code, _, err = run(capsys, "agents")
    assert code == ExitCode.INVALID
    assert "speed" in err


def test_usage_errors_follow_json(capsys):
    with pytest.raises(SystemExit) as e:
        main(["build", "--json", "--speed", "turbo", str(EXAMPLE)])
    assert e.value.code == 2
    data = json.loads(capsys.readouterr().out)
    assert data["ok"] is False
    assert data["error"]["type"] == "UsageError"
    assert "turbo" in data["error"]["message"]


def test_os_errors_exit_3_with_a_message(capsys, tmp_path):
    code, _, err = run(capsys, "schema", "--output", str(tmp_path / "missing" / "schema.json"))
    assert code == ExitCode.TOOL
    assert "error:" in err
    assert "missing" in err
    assert "Traceback" not in err


def test_fact_check_errors_stop_the_build_with_exit_1(capsys, tmp_path, base):
    base["scenes"][0]["visual"]["value"] = 77
    f = tmp_path / "s.yaml"
    f.write_text(yaml.safe_dump(base))
    code, _, err = run(capsys, "build", str(f))
    assert code == ExitCode.PROBLEMS
    assert "fact-check error" in err
    assert "--no-check" in err
