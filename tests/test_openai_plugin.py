# SPDX-License-Identifier: Apache-2.0
"""The package for OpenAI's plugin directory: scripts/build_openai_plugin.py and scripts/openai_plugin_check.py."""

from __future__ import annotations

import json
import re
import shutil
import struct
import sys
import zipfile

import pytest
from scripts import build_openai_plugin as bop
from scripts import openai_plugin_check as opc

from tests.conftest import ROOT

PLUGIN_DIR = ROOT / "plugin"
CLAUDE = json.loads((PLUGIN_DIR / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
AGENTS = sorted(p.stem for p in (PLUGIN_DIR / "agents").glob("*.md"))
CLAUDE_SKILLS = sorted(p.parent.name for p in (PLUGIN_DIR / "skills").glob("*/SKILL.md"))
SKILLS = sorted(AGENTS + CLAUDE_SKILLS)


@pytest.fixture(scope="module")
def built():
    return bop.build_files()


@pytest.fixture
def files(built):
    return dict(built)


def manifest_of(files):
    return json.loads(files[opc.MANIFEST])


def with_manifest(files, change):
    manifest = manifest_of(files)
    change(manifest)
    return {**files, opc.MANIFEST: json.dumps(manifest).encode()}


def png(width, height):
    return opc.PNG + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", width, height) + bytes(5)


def skill_names(files):
    return sorted(m.group(1) for p in files if (m := opc.SKILL.fullmatch(p)))


# ── the build ──────────────────────────────────────────────────────────────────────────────────────────────────
def test_the_build_passes_its_own_checks(files):
    assert opc.check_package(files) == []


def test_every_agent_becomes_a_skill_and_no_claude_file_is_left(files):
    assert skill_names(files) == SKILLS
    assert set(files) == {
        opc.MANIFEST,
        bop.ICON_PATH,
        "README.md",
        "LICENSE",
        *(f"skills/{s}/SKILL.md" for s in SKILLS),
    }


@pytest.mark.parametrize("name", AGENTS)
def test_an_agent_skill_keeps_its_description_and_drops_tools_and_model(files, name):
    agent, _ = opc.split_front_matter((PLUGIN_DIR / "agents" / f"{name}.md").read_text(encoding="utf-8"), name)
    meta, body = opc.split_front_matter(files[f"skills/{name}/SKILL.md"].decode(), name)
    assert meta == {"name": name, "description": agent["description"]}
    assert body.strip()


def test_skills_lose_host_only_front_matter(files):
    meta, _ = opc.split_front_matter(files["skills/make-explainer/SKILL.md"].decode(), "make-explainer")
    assert set(meta) == {"name", "description"}  # no argument-hint


def test_skills_run_the_step_skills_instead_of_starting_agents(files):
    text = files["skills/make-explainer/SKILL.md"].decode()
    for step in ("researcher", "scriptwriter", "scene-planner"):
        assert f"(the `{step}` skill)" in text
    assert "agents --json" not in text
    assert "the `render-qa` skill's report" in text
    fact_check = files["skills/fact-check/SKILL.md"].decode()
    assert "Follow it with the spec's `sources` and `facts`, and for every fact:" in fact_check


def test_speed_modes_describe_the_render_only(files):
    text = files["skills/render/SKILL.md"].decode()
    assert "- **fast**: a half-size draft render" in text
    assert "- **balanced** (default): full size;" in text
    assert "- **best**: full size;" in text


def test_the_readme_drops_the_claude_install_steps(files):
    text = files["README.md"].decode()
    assert text.startswith("# citefilm video plugin\n")
    assert "## Install the plugin" not in text
    assert "/plugin install" not in text
    assert "## Before you use it" in text


def test_the_manifest_takes_its_identity_from_the_claude_manifest(files):
    manifest = manifest_of(files)
    for key in ("name", "version", "author", "homepage", "repository", "license", "keywords"):
        assert manifest[key] == CLAUDE[key]
    assert manifest["description"].startswith("Sourced explainer videos: ")
    assert manifest["interface"]["displayName"] == CLAUDE["displayName"]
    assert manifest["requires_local_executor"] is True
    assert files[bop.ICON_PATH] == bop.ICON.read_bytes()
    assert manifest["interface"]["logo"] == manifest["interface"]["composerIcon"] == f"./{bop.ICON_PATH}"


def test_the_build_leaves_the_claude_plugin_untouched():
    before = {p: p.read_bytes() for p in PLUGIN_DIR.rglob("*") if p.is_file()}
    bop.build_files()
    assert {p: p.read_bytes() for p in PLUGIN_DIR.rglob("*") if p.is_file()} == before


def test_the_zip_is_reproducible_and_reads_back(files, tmp_path):
    first, second = tmp_path / "a.zip", tmp_path / "b.zip"
    bop.write_zip(files, first)
    bop.write_zip(files, second)
    assert first.read_bytes() == second.read_bytes()
    assert opc.read_zip(first) == (files, [])


def test_read_zip_accepts_one_top_folder(files, tmp_path):
    archive = tmp_path / "nested.zip"
    bop.write_zip({f"citefilm-video/{p}": data for p, data in files.items()}, archive)
    assert opc.read_zip(archive) == (files, [])


def test_read_zip_reports_unsafe_member_paths(tmp_path):
    archive = tmp_path / "bad.zip"
    with zipfile.ZipFile(archive, "w") as z:
        z.writestr("../outside.md", "x")
        z.writestr("a\\b.md", "x")
    _, problems = opc.read_zip(archive)
    assert len(problems) == 2


def test_words_match_across_line_wrapping():
    assert re.search(bop.words("one two three"), "one\n   two three")
    assert not re.search(bop.words("one two"), "one-two")


def test_a_stale_rewrite_rule_stops_the_build():
    with pytest.raises(bop.BuildError, match="no longer matches"):
        bop.rewrite({"README.md": b"text"}, [bop.Rewrite("README.md", "Claude Code", "your assistant")])


@pytest.fixture
def plugin_copy(tmp_path):
    copy = tmp_path / "plugin"
    shutil.copytree(PLUGIN_DIR, copy)
    return copy


def test_an_unknown_plugin_file_stops_the_build(plugin_copy):
    (plugin_copy / "hooks").mkdir()
    (plugin_copy / "hooks" / "hooks.json").write_text("{}", encoding="utf-8")
    with pytest.raises(bop.BuildError, match=r"hooks/hooks\.json"):
        bop.build_files(plugin_copy)


def test_a_missing_manifest_stops_the_build(plugin_copy):
    (plugin_copy / ".claude-plugin" / "plugin.json").unlink()
    with pytest.raises(bop.BuildError, match=r"plugin\.json is missing"):
        bop.build_files(plugin_copy)


def test_an_agent_without_front_matter_stops_the_build(plugin_copy):
    (plugin_copy / "agents" / "researcher.md").write_text("no front matter\n", encoding="utf-8")
    with pytest.raises(bop.BuildError, match="front matter"):
        bop.build_files(plugin_copy)


# ── the checks ─────────────────────────────────────────────────────────────────────────────────────────────────
def _set(path, value):
    def change(manifest):
        target = manifest
        *parents, key = path.split(".")
        for p in parents:
            target = target[p]
        target[key] = value

    return change


def _drop(key):
    return lambda manifest: manifest.pop(key)


MANIFEST_CASES = {
    "interface.displayName": _set("interface.displayName", "x" * 31),
    "must fit on one line": _set("interface.shortDescription", "two\nlines"),
    "interface.category": _set("interface.category", "Video"),
    "interface.capabilities": _set("interface.capabilities", ["x"] * 21),
    "interface.websiteURL": _set("interface.websiteURL", "http://example.org"),
    "at most 3 different prompts": _set("interface.defaultPrompt", ["a", "b", "c", "d"]),
    "without '@'": _set("interface.defaultPrompt", "Ask @someone"),
    "interface.brandColor": _set("interface.brandColor", "#FFFF66"),
    "needs a './' path": _set("interface.logo", "assets/icon.png"),
    "is not in the package": _set("interface.composerIcon", "./assets/none.png"),
    "name: lowercase": _set("name", "Citefilm_Video"),
    "version: needs": _set("version", "1.0"),
    "description: needs": _set("description", ""),
    "author.name": _set("author", {"url": "https://example.org"}),
    "author.url": _set("author", {"name": "A", "url": "http://example.org"}),
    "keywords: at most 25": _set("keywords", ["k"] * 26),
    "skills: must be": _set("skills", "./tools/"),
    "requires_local_executor": _drop("requires_local_executor"),
    "hooks: not supported": _set("hooks", "./hooks/hooks.json"),
    "interface: missing": _drop("interface"),
    "a host product's name": _set("description", "Sourced explainer videos with Claude Code."),
    "an em dash": _set("interface.longDescription", "Sourced \N{EM DASH} and cited."),
}


@pytest.mark.parametrize(("problem", "change"), MANIFEST_CASES.items(), ids=list(MANIFEST_CASES))
def test_the_checker_finds_manifest_problems(files, problem, change):
    assert any(problem in p for p in opc.check_package(with_manifest(files, change)))


def _skill(files, name, text):
    return {**files, f"skills/{name}/SKILL.md": text.encode()}


FILE_CASES = {
    "agents/researcher.md: not supported": lambda f: {**f, "agents/researcher.md": b"x"},
    "hooks/hooks.json: not supported": lambda f: {**f, "hooks/hooks.json": b"{}"},
    "front matter must hold only": lambda f: _skill(f, "render", "---\nname: render\ndescription: d\nmodel: x\n---\nb"),
    "name must equal the folder name": lambda f: _skill(f, "render", "---\nname: other\ndescription: d\n---\nb"),
    "description needs": lambda f: _skill(f, "render", "---\nname: render\ndescription: ''\n---\nb"),
    "empty body": lambda f: _skill(f, "render", "---\nname: render\ndescription: d\n---\n\n"),
    "needs YAML front matter": lambda f: _skill(f, "render", "no front matter"),
    "not valid YAML": lambda f: _skill(f, "render", "---\nname: [\n---\nbody"),
    "which is not in the package": lambda f: _skill(
        f, "render", "---\nname: render\ndescription: d\n---\nThe `x` skill"
    ),
    "a host product's name": lambda f: {**f, "README.md": b"Use it in Claude Code."},
    "a model name": lambda f: {**f, "README.md": f"Pick {opc.MODEL_ALIASES[0]}.".encode()},
    "helper agents": lambda f: {**f, "README.md": b"Helper agents do it."},
    "a host tool name": lambda f: {**f, "README.md": b"Read it with the Read tool."},
    "a host variable": lambda f: {**f, "README.md": b"Run it on $ARGUMENTS."},
    "it must be square": lambda f: {**f, bop.ICON_PATH: png(64, 32)},
    "it must be square, 48": lambda f: {**f, bop.ICON_PATH: png(32, 32)},
    "is not a PNG": lambda f: {**f, bop.ICON_PATH: b"GIF89a" + bytes(30)},
    "at least one skills/NAME/SKILL.md": lambda f: {p: d for p, d in f.items() if not p.startswith("skills/")},
    f"{opc.MANIFEST}: missing": lambda f: {p: d for p, d in f.items() if p != opc.MANIFEST},
    "not valid JSON": lambda f: {**f, opc.MANIFEST: b"{"},
    "must hold a JSON object": lambda f: {**f, opc.MANIFEST: b"[]"},
}


@pytest.mark.parametrize(("problem", "change"), FILE_CASES.items(), ids=list(FILE_CASES))
def test_the_checker_finds_package_problems(files, problem, change):
    assert any(problem in p for p in opc.check_package(change(files)))


def test_the_brand_colour_has_enough_contrast():
    assert opc._contrast_with_white(bop.LISTING["brandColor"]) >= 2
    assert opc._contrast_with_white("#FFFFFF") == pytest.approx(1)


# ── command line ───────────────────────────────────────────────────────────────────────────────────────────────
def test_main_builds_and_checks_a_zip(tmp_path, capsys):
    archive = tmp_path / "out" / "plugin.zip"
    assert bop.main(["--output", str(archive)]) == 0
    assert f"{len(SKILLS)} skills" in capsys.readouterr().out
    assert bop.main(["--check", str(archive)]) == 0


def test_main_reports_problems_with_exit_code_1(files, tmp_path, capsys):
    archive = tmp_path / "bad.zip"
    bop.write_zip(with_manifest(files, _drop("interface")), archive)
    assert bop.main(["--check", str(archive)]) == 1
    assert "problem: interface: missing" in capsys.readouterr().err


def test_main_exits_2_when_it_cannot_read_or_build(tmp_path, monkeypatch, capsys):
    not_a_zip = tmp_path / "plugin.zip"
    not_a_zip.write_text("text", encoding="utf-8")
    assert bop.main(["--check", str(not_a_zip)]) == 2

    def broken():
        raise bop.BuildError("broken build")

    monkeypatch.setattr(bop, "build_files", broken)
    assert bop.main(["--output", str(tmp_path / "x.zip")]) == 2
    assert "error: broken build" in capsys.readouterr().err


# ── Codex ──────────────────────────────────────────────────────────────────────────────────────────────────────
FAKE_CODEX = """\
import os, pathlib, sys
here = pathlib.Path.cwd().resolve()
mode_file = pathlib.Path(__file__).with_name("mode")
mode = mode_file.read_text() if mode_file.exists() else ""
if not all(pathlib.Path(os.environ[v]).resolve().is_relative_to(here) for v in ("CODEX_HOME", "HOME")):
    sys.exit(3)
if sys.argv[1:3] == ["plugin", "add"] and mode == "fail":
    sys.exit(1)
if sys.argv[1:3] == ["debug", "prompt-input"]:
    for plugin in (here / "marketplace" / "plugins").iterdir():
        for skill in sorted((plugin / "skills").iterdir())[1 if mode == "skip" else 0 :]:
            print(f"- {plugin.name}:{skill.name}: a skill (file: {skill}/SKILL.md)")
"""


@pytest.fixture
def fake_codex(tmp_path, monkeypatch):
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    codex = bin_dir / "codex"
    codex.write_text(f"#!{sys.executable}\n{FAKE_CODEX}", encoding="utf-8")
    codex.chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_dir), prepend=":")
    return codex


def test_try_codex_compares_the_listed_skills(fake_codex, tmp_path, capsys):
    assert bop.main(["--output", str(tmp_path / "p.zip"), "--try-codex"]) == 0
    assert f"codex lists {len(SKILLS)} skills" in capsys.readouterr().out


def test_try_codex_fails_when_a_skill_is_missing(fake_codex, tmp_path, capsys):
    fake_codex.with_name("mode").write_text("skip", encoding="utf-8")
    assert bop.main(["--output", str(tmp_path / "p.zip"), "--try-codex"]) == 1
    assert "problem: codex lists" in capsys.readouterr().err


def test_try_codex_reports_a_failed_command(fake_codex, tmp_path, capsys):
    fake_codex.with_name("mode").write_text("fail", encoding="utf-8")
    assert bop.main(["--output", str(tmp_path / "p.zip"), "--try-codex"]) == 2
    assert "codex plugin add failed" in capsys.readouterr().err


def test_try_codex_needs_the_codex_cli(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(bop.shutil, "which", lambda _: None)
    assert bop.main(["--output", str(tmp_path / "p.zip"), "--try-codex"]) == 2
    assert "needs the codex CLI" in capsys.readouterr().err


@pytest.mark.skipif(not shutil.which("codex"), reason="needs the codex CLI")
def test_the_real_codex_lists_every_skill(files, tmp_path):
    assert bop.codex_skills(files, str(shutil.which("codex")), tmp_path) == SKILLS
