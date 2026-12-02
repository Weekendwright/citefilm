# SPDX-License-Identifier: Apache-2.0
"""The render runtime: HyperFrames and three.js, pinned by the npm lock file that ships inside the package.

``citefilm runtime install`` copies ``runtime/package.json`` and ``runtime/package-lock.json`` into the runtime
folder (the ``runtime`` setting, default ``$XDG_DATA_HOME/<name>/runtime``) and runs ``npm ci --ignore-scripts``
there, then lets HyperFrames download its pinned headless Chrome. The same steps work for a clone and for a pip
install, and nothing is fetched at render time.
"""

from __future__ import annotations

import hashlib
import logging
import os
import shutil
import subprocess
from pathlib import Path

from .config import Settings
from .envs import child_env
from .errors import DependencyError, ToolError
from .names import PROJECT_NAME

__all__ = ["INSTALL_HINT", "MANIFEST", "install", "is_current", "runtime_dir"]

log = logging.getLogger(__name__)
MANIFEST = Path(__file__).resolve().parent / "runtime"
"""The pinned npm manifest (package.json + package-lock.json) shipped with the package."""
INSTALL_HINT = f"run `{PROJECT_NAME} runtime install` (needs Node.js 22+ and npm)"
_FILES = ("package.json", "package-lock.json")


def runtime_dir(settings: Settings) -> Path:
    """Return the folder that holds (or will hold) the runtime's ``node_modules``."""
    if settings.runtime is not None:
        return settings.runtime
    base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / PROJECT_NAME / "runtime"


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else ""


def is_current(settings: Settings) -> bool:
    """Return whether the installed runtime matches the lock file of this version of the package."""
    folder = runtime_dir(settings)
    return (folder / "node_modules").is_dir() and all(
        _digest(folder / name) == _digest(MANIFEST / name) for name in _FILES
    )


def _run(cmd: list[str], cwd: Path, env: dict[str, str] | None = None, timeout: float = 1200) -> None:
    log.info("running %s", " ".join(cmd[:4]))
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired:
        raise ToolError(f"`{' '.join(cmd[:3])}` took longer than {timeout:.0f} s") from None
    if p.returncode != 0:
        raise ToolError(
            f"`{' '.join(cmd[:3])}` failed (exit {p.returncode}): {(p.stderr or p.stdout)[-800:].strip()}",
            hint="check your network connection and Node.js version, then try again",
        )


def install(settings: Settings, *, browser: bool = True) -> Path:
    """Install the pinned render runtime into :func:`runtime_dir`.

    Args:
        settings: The settings (``runtime`` picks the folder; ``chrome`` skips the browser download).
        browser: Also download HyperFrames' headless Chrome (skipped when the ``chrome`` setting is set).

    Returns:
        The runtime folder.

    Raises:
        DependencyError: npm or Node.js is missing.
        ToolError: The install failed.
    """
    npm = shutil.which("npm")
    if not npm:
        raise DependencyError("npm not found", hint="install Node.js 22 or newer (nodejs.org); it includes npm")
    folder = runtime_dir(settings)
    folder.mkdir(parents=True, exist_ok=True)
    for name in _FILES:
        shutil.copyfile(MANIFEST / name, folder / name)
    _run(
        [npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
        cwd=folder,
        env=child_env(prefixes=("NPM_CONFIG_", "npm_config_", "NODE_")),
    )
    if browser and settings.chrome is None:
        from .render import find_hyperframes, hyperframes_env  # noqa: PLC0415 - render imports this module

        _run([*find_hyperframes(settings), "browser", "ensure"], cwd=folder, env=hyperframes_env(settings))
    log.info("render runtime ready in %s", folder)
    return folder
