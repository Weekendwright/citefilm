# SPDX-License-Identifier: Apache-2.0
"""``<name> doctor``: check every dependency and say how to install what is missing."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from .config import Settings
from .errors import DependencyError
from .pages import TEMPLATES
from .render import find_hyperframes, find_three, hyperframes_env, package_version
from .runtime import INSTALL_HINT, is_current, runtime_dir

__all__ = ["Check", "Status", "checks", "missing"]

Status = Literal["ok", "missing", "optional"]
FFMPEG_HINT = "macOS: brew install ffmpeg | Debian/Ubuntu: sudo apt install ffmpeg"
NODE_HINT = "install Node.js 22 or newer (nodejs.org)"


@dataclass(frozen=True)
class Check:
    """One dependency check.

    Attributes:
        name: What was checked.
        status: ``ok``, ``missing`` (required) or ``optional`` (missing but not needed).
        detail: Version or path found, or why not.
        fix: How to install it when it is not ok.
    """

    name: str
    status: Status
    detail: str
    fix: str = ""


def _run(cmd: list[str], timeout: float = 30, env: dict[str, str] | None = None) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, env=env, check=False)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, str(e)
    return p.returncode, (p.stdout + p.stderr).strip()


def _has_modules(python: Path | None, modules: list[str]) -> dict[str, bool]:
    code = "import importlib.util as u, json, sys; print(json.dumps({m: bool(u.find_spec(m)) for m in sys.argv[1:]}))"
    rc, out = _run([str(python or sys.executable), "-I", "-c", code, *modules])
    try:
        found = json.loads(out.splitlines()[-1]) if rc == 0 else {}
    except (ValueError, IndexError):
        found = {}
    return {m: bool(found.get(m)) for m in modules}


def _ffmpeg() -> list[Check]:
    out: list[Check] = []
    for tool in ("ffmpeg", "ffprobe"):
        path = shutil.which(tool)
        if path:
            _, text = _run([path, "-version"])
            out.append(Check(tool, "ok", (text.splitlines() or [""])[0][:60]))
        else:
            out.append(Check(tool, "missing", "not found", FFMPEG_HINT))
    return out


def _node() -> Check:
    node = shutil.which("node")
    if not node:
        return Check("node", "missing", "not found", NODE_HINT)
    _, text = _run([node, "--version"])
    m = re.match(r"v(\d+)", text)
    good = bool(m and int(m.group(1)) >= 22)
    return Check("node", "ok" if good else "missing", text, "" if good else NODE_HINT)


def _renderer(settings: Settings) -> list[Check]:
    try:
        hf = find_hyperframes(settings)
    except DependencyError as e:
        return [
            Check("hyperframes", "missing", e.message, INSTALL_HINT),
            Check("chrome", "missing", "needs HyperFrames first", INSTALL_HINT),
        ]
    version = package_version(Path(hf[-1]).resolve().parents[1])
    if settings.hyperframes is None and not is_current(settings):
        out = [Check("hyperframes", "missing", f"{version}: out of date in {runtime_dir(settings)}", INSTALL_HINT)]
    else:
        out = [Check("hyperframes", "ok", f"{version} ({hf[-1]})")]
    if settings.chrome:
        found = settings.chrome.exists()
        out.append(
            Check(
                "chrome",
                "ok" if found else "missing",
                str(settings.chrome),
                "" if found else "fix the `chrome` setting, or remove it to use HyperFrames' own",
            )
        )
        return out
    rc, text = _run([*hf, "browser", "path"], timeout=60, env=hyperframes_env(settings))
    line = (text.splitlines() or [""])[-1]
    found = rc == 0 and bool(line) and Path(line).exists()
    out.append(
        Check(
            "chrome",
            "ok" if found else "missing",
            line if found else "not downloaded yet",
            "" if found else INSTALL_HINT + " (downloads HyperFrames' headless Chrome)",
        )
    )
    return out


def _speech(settings: Settings) -> list[Check]:
    voice = _has_modules(settings.voice_python, ["mlx_audio", "kokoro", "numpy"])
    have = [k for k in ("mlx_audio", "kokoro") if voice[k]]
    out = [
        Check("voice (Kokoro)", "ok", " + ".join(have))
        if have and voice["numpy"]
        else Check(
            "voice (Kokoro)",
            "missing",
            "no voice backend",
            "in a clone: uv sync --extra mlx (Apple Silicon) or uv sync --extra kokoro (Linux, Python 3.11-3.12); "
            "or set voice_python to a Python that has one",
        )
    ]
    words = _has_modules(settings.words_python, ["mlx_whisper", "faster_whisper"])
    whave = [k for k in words if words[k]]
    out.append(
        Check(
            "word clock (recogniser)",
            "ok" if whave else "optional",
            " + ".join(whave) or "not installed",
            "" if whave else "optional, measures caption sync: uv sync --extra whisper (Linux; mlx includes one)",
        )
    )
    esp = shutil.which("espeak-ng") or shutil.which("espeak")
    out.append(
        Check(
            "espeak-ng",
            "ok" if esp else "optional",
            esp or "not installed",
            ""
            if esp
            else "optional, helps the voice with rare words: brew install espeak-ng | sudo apt install espeak-ng",
        )
    )
    return out


def checks(settings: Settings) -> list[Check]:
    """Check Python, FFmpeg, Node.js, HyperFrames + Chrome, three.js, the speech backends and the fonts."""
    v = sys.version_info
    out = [
        Check(
            "python",
            "ok" if v >= (3, 11) else "missing",
            f"{v.major}.{v.minor}.{v.micro}",
            "install Python 3.11 or newer",
        )
    ]
    out += _ffmpeg()
    out.append(_node())
    out += _renderer(settings)
    try:
        out.append(Check("three.js", "ok", package_version(find_three(settings))))
    except DependencyError:
        out.append(Check("three.js", "missing", "not found", INSTALL_HINT))
    out += _speech(settings)
    fonts = TEMPLATES / "common" / "fonts"
    have_fonts = all((fonts / f).is_file() for f in ("Anton-Regular.ttf", "Montserrat-wght.ttf"))
    out.append(
        Check(
            "fonts",
            "ok" if have_fonts else "missing",
            "Anton, Montserrat" if have_fonts else "missing",
            "reinstall the package",
        )
    )
    return out


def missing(results: list[Check]) -> list[str]:
    """Return the names of the required checks that failed."""
    return [c.name for c in results if c.status == "missing"]
