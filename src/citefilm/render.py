# SPDX-License-Identifier: Apache-2.0
"""The default scene renderer: HyperFrames (headless Chrome), N scenes in parallel, with a render cache.

A scene is never rendered twice: its cache key covers the scene data, size, frame rate, encoder settings, the
templates, the HyperFrames version and (for 3D) the three.js version.
"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from pathlib import Path

from .backends import SceneJob, SceneResult, SceneType
from .cache import content_key, hash_tree, read_json
from .config import Settings
from .envs import child_env
from .errors import CitefilmError, DependencyError, ToolError
from .jsontypes import JSONValue
from .pages import TEMPLATES, assemble_page, template_dir
from .runtime import INSTALL_HINT, runtime_dir

__all__ = ["HyperFramesRenderer", "find_hyperframes", "find_three", "hyperframes_env", "use_gpu"]

log = logging.getLogger(__name__)


def _candidates(settings: Settings, rel: str, configured: Path | None) -> list[Path]:
    # an explicit setting, then the runtime folder; never the working folder (it may hold anything)
    return [*([configured] if configured else []), runtime_dir(settings) / "node_modules" / rel]


def find_hyperframes(settings: Settings) -> list[str]:
    """Return the command prefix that runs the HyperFrames CLI.

    Raises:
        DependencyError: Node.js or HyperFrames is missing.
    """
    for p in _candidates(settings, "hyperframes/bin/hyperframes.mjs", settings.hyperframes):
        if p.is_file():
            node = shutil.which("node")
            if not node:
                raise DependencyError("node not found", hint="install Node.js 22 or newer (nodejs.org)")
            return [node, str(p)]
    exe = shutil.which("hyperframes")
    if exe:
        return [exe]
    raise DependencyError("HyperFrames not found", hint=INSTALL_HINT)


def find_three(settings: Settings) -> Path:
    """Return the three.js package folder.

    Raises:
        DependencyError: three.js is missing.
    """
    for p in _candidates(settings, "three", settings.three):
        if (p / "build" / "three.module.js").is_file():
            return p
    raise DependencyError("three.js not found", hint=INSTALL_HINT)


def package_version(folder: Path) -> str:
    """Return the ``version`` in a package's package.json, or ``"?"``."""
    data = read_json(folder / "package.json")
    version = data.get("version") if isinstance(data, dict) else None
    return str(version) if version else "?"


def hyperframes_env(settings: Settings) -> dict[str, str]:
    """Return the environment for HyperFrames: an allowlist (no credentials), no telemetry, no update checks."""
    env = child_env(
        prefixes=("HYPERFRAMES_", "PUPPETEER_", "NODE_"),
        extra={
            "HYPERFRAMES_NO_TELEMETRY": "1",
            "DO_NOT_TRACK": "1",
            "HYPERFRAMES_NO_UPDATE_CHECK": "1",
            "HYPERFRAMES_SKIP_SKILLS": "1",
            "HYPERFRAMES_NO_CAPTURE_DOTENV": "1",
            "HYPERFRAMES_NO_PREVIEW_DISCOVERY": "1",
            # our own scheduler runs `workers` renders side by side; HyperFrames' one-render-per-user lock would make
            # every parallel scene but one fail
            "HYPERFRAMES_RENDER_LOCK": "off",
        },
    )
    if settings.chrome:
        env["HYPERFRAMES_BROWSER_PATH"] = str(settings.chrome)
    if settings.hf_home:
        env["HYPERFRAMES_CONFIG_DIR"] = str(settings.hf_home / "config")
        env["HYPERFRAMES_CACHE_DIR"] = str(settings.hf_home / "cache")
    return env


def use_gpu(settings: Settings, scene_type: SceneType) -> bool:
    """Return whether Chrome gets the GPU for this scene (3D only; ``auto`` = on for macOS)."""
    if scene_type != "rebuild3d":
        return False
    return settings.gpu == "on" or (settings.gpu == "auto" and sys.platform == "darwin")


class HyperFramesRenderer:
    """Renders scene jobs with HyperFrames, ``settings.workers`` at a time, through a render cache."""

    def __init__(self, settings: Settings, cache: Path, *, templates: Path = TEMPLATES) -> None:
        self.settings = settings
        self.cache = cache.resolve()
        self.templates = templates
        self._engine: list[str] | None = None

    def engine(self) -> list[str]:
        """Return the HyperFrames command prefix (looked up once)."""
        if self._engine is None:
            self._engine = find_hyperframes(self.settings)
        return self._engine

    def job_key(self, job: SceneJob) -> str:
        """Return the cache key of a scene: it covers every input of the render."""
        engine = self.engine()
        tools: dict[str, JSONValue] = {"hyperframes": package_version(Path(engine[-1]).resolve().parents[1])}
        if job.type == "rebuild3d":
            tools["three"] = package_version(find_three(self.settings))
        return content_key(
            job.type,
            job.payload,
            job.duration,
            job.width,
            job.height,
            job.fps,
            asdict(job.settings),
            tools,
            hash_tree(template_dir(job.type, self.templates), self.templates / "common"),
        )

    def render(self, jobs: Sequence[SceneJob]) -> list[SceneResult]:
        """Render scenes in parallel; the first failure is raised after the others finish.

        Raises:
            ToolError: One or more scenes failed (all failures are in the message).
        """
        errors: list[str] = []

        def one(job: SceneJob) -> SceneResult | None:
            try:
                return self.render_one(job)
            except CitefilmError as e:
                errors.append(str(e))
                return None

        with ThreadPoolExecutor(max_workers=max(1, self.settings.workers)) as pool:
            results = list(pool.map(one, jobs))
        if errors:
            raise ToolError("\n".join(errors))
        return [r for r in results if r is not None]

    def render_one(self, job: SceneJob, timeout: float | None = None) -> SceneResult:
        """Render one scene, or copy it from the cache.

        Raises:
            DependencyError: HyperFrames or three.js is missing.
            ToolError: The render failed or timed out.
        """
        key = self.job_key(job)
        cached = self.cache / "scenes" / f"{key}.mp4"
        job.out.parent.mkdir(parents=True, exist_ok=True)
        if cached.is_file():
            shutil.copy2(cached, job.out)
            return SceneResult(job.id, key, cached=True, wall_s=0.0)
        three = find_three(self.settings) if job.type == "rebuild3d" else None
        work = self.cache / "work" / f"{job.id}-{key}"
        page = assemble_page(job, work / "page", three, self.templates)
        tmp = work / "out.mp4"
        args = [
            "render",
            str(page),
            "-o",
            str(tmp),
            "--fps",
            str(job.fps),
            "--format",
            "mp4",
            "--workers",
            "1",
            "--quality",
            job.settings.quality,
            "--crf",
            str(job.settings.crf),
            "--no-wait",
            "--quiet",
        ]
        if job.settings.gpu:
            args.append("--browser-gpu")
        frames = job.duration * job.fps
        limit = timeout or max(600.0, frames * 2.0)
        t0 = time.monotonic()
        try:
            p = subprocess.run(
                [*self.engine(), *args],
                cwd=page,
                env=hyperframes_env(self.settings),
                capture_output=True,
                text=True,
                timeout=limit,
                check=False,
            )
        except subprocess.TimeoutExpired:
            raise ToolError(
                f"scene {job.id}: the render took longer than {limit:.0f} s",
                hint="lower `workers`, or try `--speed fast` to find the slow scene",
            ) from None
        wall = time.monotonic() - t0
        if p.returncode != 0 or not tmp.is_file():
            tail = (p.stderr or p.stdout or "")[-1200:].strip()
            raise ToolError(
                f"scene {job.id}: HyperFrames failed (exit {p.returncode}):\n{tail}",
                hint="run the doctor command; if it is clean, render this scene alone with --only",
            )
        cached.parent.mkdir(parents=True, exist_ok=True)
        part = cached.with_name(f"{cached.name}.{os.getpid()}.{threading.get_ident()}.part")
        shutil.copy2(tmp, part)
        part.replace(cached)  # atomic: an interrupted copy never becomes a cache entry
        shutil.move(tmp, job.out)
        shutil.rmtree(work, ignore_errors=True)
        fps = round(frames / wall, 1) if wall > 0 else None
        log.info("scene %s (%s): %.1fs rendered in %.0fs (%s frames/s)", job.id, job.type, job.duration, wall, fps)
        return SceneResult(job.id, key, cached=False, wall_s=round(wall, 1), render_fps=fps)
