# SPDX-License-Identifier: Apache-2.0
"""Scene pages: one HTML template per scene type, filled with the scene's data, checked to be offline.

A scene's page is a pure function of time: ``templates/common/ff.js`` registers a seekable clock in
``window.__timelines["main"]``, HyperFrames seeks it frame by frame, and the template draws that moment. Templates
may not load anything from the network, so renders are offline and repeatable.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

from .backends import SceneJob, SceneType
from .errors import DependencyError, ToolError

__all__ = ["TEMPLATES", "THREE_FILES", "assemble_page", "template_dir"]

TEMPLATES = Path(__file__).resolve().parent / "templates"
THREE_FILES = (
    "LICENSE",
    "package.json",
    "build/three.module.js",
    "build/three.core.js",
    "examples/jsm/postprocessing/EffectComposer.js",
    "examples/jsm/postprocessing/RenderPass.js",
    "examples/jsm/postprocessing/UnrealBloomPass.js",
    "examples/jsm/postprocessing/OutputPass.js",
    "examples/jsm/postprocessing/ShaderPass.js",
    "examples/jsm/postprocessing/Pass.js",
    "examples/jsm/postprocessing/MaskPass.js",
    "examples/jsm/shaders/CopyShader.js",
    "examples/jsm/shaders/LuminosityHighPassShader.js",
    "examples/jsm/shaders/OutputShader.js",
    "examples/jsm/environments/RoomEnvironment.js",
)
_REMOTE = re.compile(
    r"""(?:\b(?:src|href|poster|action)\s*=\s*["']\s*(?:https?:)?//)|(?:url\(\s*["']?\s*(?:https?:)?//)"""
    r"""|(?:@import\s+["']?\s*(?:https?:)?//)|(?:\bfetch\s*\(\s*["'](?:https?:)?//)"""
    r"""|(?:\bimport\s*(?:\(|[^;]*?\bfrom)\s*["'](?:https?:)?//)""",
    re.IGNORECASE,
)


def template_dir(scene_type: SceneType, templates: Path = TEMPLATES) -> Path:
    """Return the template folder of a scene type.

    Raises:
        ToolError: The template is missing (a broken install).
    """
    folder = templates / ("cards" if scene_type in ("card", "sources") else scene_type)
    if not (folder / "index.html").is_file():
        raise ToolError(f"no template for scene type {scene_type!r} in {templates}", hint="reinstall the package")
    return folder


def remote_reference(text: str) -> str | None:
    """Return the first network reference in an HTML/JS/CSS text, or ``None``."""
    m = _REMOTE.search(text)
    return text[m.start() : m.start() + 80] if m else None


def assemble_page(job: SceneJob, folder: Path, three_dir: Path | None, templates: Path = TEMPLATES) -> Path:
    """Build the page folder for one scene: its template, the shared files, three.js (3D only), the scene data.

    Args:
        job: The scene.
        folder: Where the page goes (replaced if it exists).
        three_dir: The three.js package folder (needed for 3D scenes).
        templates: The templates folder.

    Raises:
        DependencyError: A 3D scene without three.js, or three.js files missing.
        ToolError: A template references the network.
    """
    if folder.exists():
        shutil.rmtree(folder)
    shutil.copytree(template_dir(job.type, templates), folder)
    shutil.copytree(templates / "common", folder / "common")
    if job.type == "rebuild3d":
        if three_dir is None:
            raise DependencyError("a 3D scene needs three.js", hint="run `npm ci --ignore-scripts`")
        for rel in THREE_FILES:
            src = three_dir / rel
            if not src.is_file():
                raise DependencyError(f"three.js file missing: {rel}", hint="run `npm ci --ignore-scripts`")
            dst = folder / "vendor" / "three" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
    index = folder / "index.html"
    data = json.dumps(
        {**job.payload, "duration": job.duration, "fps": job.fps, "width": job.width, "height": job.height},
        separators=(",", ":"),
        ensure_ascii=False,
    )
    html = (  # placeholders first, so text from the spec is never rewritten
        index.read_text(encoding="utf-8")
        .replace("__DURATION__", f"{job.duration:.4f}")
        .replace("__WIDTH__", str(job.width))
        .replace("__HEIGHT__", str(job.height))
        .replace("/*FF_DATA*/", "window.FF = " + data.replace("<", "\\u003c") + ";")
    )
    for f in sorted(folder.rglob("*")):
        if f.suffix in (".html", ".js", ".css") and "vendor" not in f.relative_to(folder).parts:
            bad = remote_reference(html if f == index else f.read_text(encoding="utf-8"))
            if bad:
                raise ToolError(f"{f.name} loads something from the network (renders are offline): {bad!r}")
    index.write_text(html, encoding="utf-8")
    return folder
