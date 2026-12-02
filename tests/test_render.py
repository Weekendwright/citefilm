# SPDX-License-Identifier: Apache-2.0
"""Scene pages and the HyperFrames renderer: page assembly for every scene type (always), JavaScript syntax (when
Node.js is installed), the render cache with a stand-in engine, and real one-second renders (``-m render``)."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from factfilm.backends import RenderSettings, SceneJob
from factfilm.config import Settings, load_settings
from factfilm.errors import DependencyError, ToolError
from factfilm.ffmpeg import probe
from factfilm.pages import TEMPLATES, THREE_FILES, assemble_page, remote_reference, template_dir
from factfilm.render import HyperFramesRenderer, find_hyperframes, find_three, hyperframes_env, use_gpu

SCENES = {
    "card": {"type": "card", "style": "number", "value": 4.45, "prefix": "x", "label": "times", "count_at": 0.2},
    "sources": {"type": "sources"},
    "map": {
        "type": "map",
        "camera": [{"at": 0, "center": [0, 20], "zoom": 1.5}],
        "highlight": [{"country": "FRA", "at": 0.1}],
        "markers": [{"point": [2.35, 48.86], "label": "Paris", "at": 0.2}],
        "routes": [{"from": [2.35, 48.86], "to": [-0.13, 51.5], "at": 0.1, "dur": 0.6}],
    },
    "rebuild3d": {
        "type": "rebuild3d",
        "note": "Not to scale",
        "objects": [
            {"kind": "stars", "count": 100},
            {"id": "p", "kind": "planet", "radius": 5, "atmosphere": {"thickness": 0.5}},
            {"id": "path", "kind": "path", "points": [[-10, 0, 0], [7, 0, 0]], "draw": {"at": 0}},
            {
                "id": "craft",
                "kind": "probe",
                "follow": {"path": "path", "keys": [{"at": 0, "u": 0}, {"at": 1, "u": 1}]},
            },
        ],
        "camera": [{"at": 0, "pos": [0, 4, 25], "look": [0, 0, 0]}],
        "tags": [{"anchor": "craft", "text": "Probe", "at": 0.1}],
        "readouts": [{"label": "Speed", "steps": [{"at": 0, "value": 1}, {"at": 0.3, "value": 9}]}],
    },
}
CAPTIONS = [{"show": 0.1, "hide": 0.9, "words": [{"text": "Hello", "show": 0.1}, {"text": "world.", "show": 0.4}]}]
DRAFT = RenderSettings(crf=28, quality="draft", gpu=False)


def job(kind, tmp_path, *, settings=DRAFT, value=None, dur=1.0):
    visual = dict(SCENES[kind], **({"value": value} if value is not None else {}))
    payload = {
        "visual": visual,
        "theme": {"bg": "#0B1020", "ink": "#F4F1EA", "accent": "#FF6A3D", "second": "#4FD1FF"},
        "captions": CAPTIONS,
        "captions_style": "pill",
        "captions_position": "bottom",
        "chapter": {"n": 1, "title": "Test"},
        "transition": "fade",
        "fade_out": False,
        "sources": [{"title": "A </script> report", "publisher": "Agency", "url": "https://example.org/r"}],
        "title": "Test",
    }
    return SceneJob(
        id=kind,
        type=kind,
        payload=payload,
        duration=dur,
        width=320,
        height=180,
        fps=30,
        out=tmp_path / "out" / f"{kind}.mp4",
        settings=settings,
    )


@pytest.fixture
def three(tmp_path) -> Path:
    """A stand-in three.js folder with the files a 3D page needs (contents don't matter here)."""
    root = tmp_path / "three"
    for rel in THREE_FILES:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text('{"version": "0.0.1"}' if rel == "package.json" else "// stub\n")
    return root


@pytest.mark.parametrize("kind", list(SCENES))
def test_assemble_builds_an_offline_page(kind, tmp_path, three):
    page = assemble_page(job(kind, tmp_path), tmp_path / "page", three if kind == "rebuild3d" else None)
    html = (page / "index.html").read_text(encoding="utf-8")
    assert "window.FF = {" in html
    assert "/*FF_DATA*/" not in html
    assert "__DURATION__" not in html
    assert 'data-duration="1.0000"' in html
    assert "A \\u003c/script> report" in html  # data can never close or comment out the script tag
    assert (page / "common" / "ff.js").is_file()
    assert (page / "common" / "fonts" / "Anton-Regular.ttf").is_file()
    assert (page / "vendor" / "three" / "build" / "three.module.js").is_file() == (kind == "rebuild3d")


def test_placeholders_in_spec_text_stay_as_written(tmp_path):
    j = job("card", tmp_path)
    j.payload["title"] = "__WIDTH__ x __HEIGHT__"
    html = (assemble_page(j, tmp_path / "page", None) / "index.html").read_text(encoding="utf-8")
    assert '"title":"__WIDTH__ x __HEIGHT__"' in html


def test_3d_needs_three(tmp_path, three):
    with pytest.raises(DependencyError, match="three"):
        assemble_page(job("rebuild3d", tmp_path), tmp_path / "page", None)
    (three / "build" / "three.core.js").unlink()
    with pytest.raises(DependencyError, match=r"three\.core\.js"):
        assemble_page(job("rebuild3d", tmp_path), tmp_path / "page", three)


@pytest.mark.parametrize(
    "snippet",
    [
        'fetch("https://example.org/track")',
        "<script src='//cdn.example.org/x.js'></script>",
        "@import 'https://fonts.example.org/a.css';",
        "url(https://example.org/a.png)",
        'import x from "https://esm.example.org/x.js";',
        "import('https://esm.example.org/y.js')",
    ],
)
def test_remote_references_are_rejected(snippet, tmp_path, monkeypatch):
    assert remote_reference(snippet)
    tpl = tmp_path / "tpl"
    shutil.copytree(TEMPLATES, tpl)
    (tpl / "cards" / "evil.js").write_text(snippet)
    with pytest.raises(ToolError, match="network"):
        assemble_page(job("card", tmp_path), tmp_path / "page", None, templates=tpl)


def test_shipped_templates_are_offline():
    for f in TEMPLATES.rglob("*"):
        if f.suffix in (".html", ".js", ".css"):
            assert remote_reference(f.read_text(encoding="utf-8")) is None, f


def test_missing_template(tmp_path):
    with pytest.raises(ToolError, match="no template"):
        template_dir("map", tmp_path)


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_templates_parse_as_javascript(tmp_path):
    for f in sorted(TEMPLATES.rglob("*.js")):
        target = tmp_path / (f.stem + (".mjs" if f.parent.name == "rebuild3d" else ".cjs"))
        shutil.copy2(f, target)
        p = subprocess.run(["node", "--check", str(target)], capture_output=True, text=True, check=False)
        assert p.returncode == 0, f"{f.name}: {p.stderr[-400:]}"


# ── the renderer, with a stand-in engine ──────────────────────────────────────────────────────────────────────
FAKE_ENGINE = """
import sys, time
args = sys.argv[1:]
if "slow" in open(args[1] + "/index.html").read():
    time.sleep(5)
if "broken" in open(args[1] + "/index.html").read():
    sys.stderr.write("chrome crashed")
    sys.exit(4)
open(args[args.index("-o") + 1], "wb").write(b"video")
"""


@pytest.fixture
def renderer(tmp_path, three) -> HyperFramesRenderer:
    engine = tmp_path / "engine.py"
    engine.write_text(FAKE_ENGINE)
    r = HyperFramesRenderer(Settings(workers=2, three=three), tmp_path / "cache")
    r._engine = [sys.executable, str(engine)]
    return r


def test_render_then_cache(renderer, tmp_path):
    jobs = [job(k, tmp_path) for k in SCENES]
    first = renderer.render(jobs)
    assert [r.id for r in first] == list(SCENES)
    assert not any(r.cached for r in first)
    assert all(j.out.read_bytes() == b"video" for j in jobs)
    again = renderer.render([job(k, tmp_path) for k in SCENES])
    assert all(r.cached for r in again)


def test_cache_key_covers_every_input(renderer, tmp_path, three):
    base = renderer.job_key(job("card", tmp_path))
    assert renderer.job_key(job("card", tmp_path)) == base
    assert renderer.job_key(job("card", tmp_path, value=5)) != base
    assert renderer.job_key(job("card", tmp_path, settings=RenderSettings(14, "high", False))) != base
    assert renderer.job_key(job("card", tmp_path, dur=2.0)) != base
    k3 = renderer.job_key(job("rebuild3d", tmp_path))
    (three / "package.json").write_text('{"version": "0.0.2"}')
    assert renderer.job_key(job("rebuild3d", tmp_path)) != k3


def test_render_failures_are_collected(renderer, tmp_path):
    bad = job("card", tmp_path)
    bad.payload["title"] = "broken"
    with pytest.raises(ToolError, match="chrome crashed"):
        renderer.render([bad, job("map", tmp_path)])
    slow = job("map", tmp_path)
    slow.payload["title"] = "slow"
    with pytest.raises(ToolError, match="longer than"):
        renderer.render_one(slow, timeout=0.5)


def test_environment_has_no_credentials(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    monkeypatch.setenv("GITHUB_TOKEN", "x")
    env = hyperframes_env(Settings(chrome=tmp_path / "chrome", hf_home=tmp_path / "hf"))
    assert "ANTHROPIC_API_KEY" not in env
    assert "GITHUB_TOKEN" not in env
    assert env["HYPERFRAMES_NO_TELEMETRY"] == "1"
    assert env["HYPERFRAMES_BROWSER_PATH"] == str(tmp_path / "chrome")
    assert env["HYPERFRAMES_CACHE_DIR"] == str(tmp_path / "hf" / "cache")


def test_gpu_only_for_3d():
    assert not use_gpu(Settings(gpu="on"), "card")
    assert use_gpu(Settings(gpu="on"), "rebuild3d")
    assert not use_gpu(Settings(gpu="off"), "rebuild3d")
    assert use_gpu(Settings(gpu="auto"), "rebuild3d") == (sys.platform == "darwin")


def test_missing_runtime(monkeypatch, tmp_path):
    monkeypatch.setattr("factfilm.render.shutil.which", lambda name: None)
    empty = Settings(runtime=tmp_path / "nothing")
    with pytest.raises(DependencyError, match="HyperFrames not found") as e:
        find_hyperframes(empty)
    assert "runtime install" in (e.value.hint or "")
    with pytest.raises(DependencyError, match=r"three\.js not found"):
        find_three(empty)
    mjs = tmp_path / "hf" / "bin" / "hyperframes.mjs"
    mjs.parent.mkdir(parents=True)
    mjs.write_text("")
    with pytest.raises(DependencyError, match="node not found"):
        find_hyperframes(Settings(hyperframes=mjs))


# ── real renders (opt in: pytest -m render) ───────────────────────────────────────────────────────────────────
@pytest.mark.render
@pytest.mark.parametrize("kind", list(SCENES))
def test_real_render_smoke(kind, tmp_path):
    settings = load_settings()
    r = HyperFramesRenderer(settings.model_copy(update={"gpu": "off"}), tmp_path / "cache")
    first = r.render_one(job(kind, tmp_path), timeout=300)
    info = probe(job(kind, tmp_path).out)
    assert (info.width, info.height) == (320, 180)
    assert abs(info.duration - 1.0) < 0.1
    assert r.render_one(job(kind, tmp_path)).cached
    assert not first.cached
