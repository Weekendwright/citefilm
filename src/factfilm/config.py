# SPDX-License-Identifier: Apache-2.0
"""Settings: built-in defaults < user file < project file < environment < command-line flags.

* User file: ``$XDG_CONFIG_HOME/<name>/config.yaml`` (default ``~/.config/<name>/config.yaml``).
* Project file: ``./<name>.yaml`` in the working folder. It may come with someone else's project, so it can only
  set :data:`PROJECT_KEYS`; keys that point at programs, folders or models are read only from the user file, the
  environment and flags.
* Environment: ``<NAME>_<KEY>``, e.g. ``FACTFILM_SPEED=fast``.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Mapping
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from .errors import ConfigError
from .names import CONFIG_FILE, PROJECT_NAME, env
from .speed import SpeedMode

__all__ = ["PROJECT_KEYS", "Settings", "load_settings", "project_file", "save_project_setting", "user_file"]

PROJECT_KEYS = frozenset({"speed", "workers", "voice_backend", "words_backend", "gpu"})
log = logging.getLogger(__name__)


def _default_workers() -> int:
    return max(1, min(4, (os.cpu_count() or 4) // 4))


class Settings(BaseModel):
    """Every setting, validated. See docs/settings.md for what each one does."""

    model_config = ConfigDict(frozen=True, extra="forbid", use_attribute_docstrings=True, allow_inf_nan=False)

    speed: SpeedMode = "balanced"
    """fast | balanced | best (see :mod:`factfilm.speed`)."""
    workers: Annotated[int, Field(ge=1, le=16)] = Field(default_factory=_default_workers)
    """Scenes rendered at once; default a quarter of the CPU cores, 1-4."""
    cache: Path | None = None
    """Cache folder; default ``<out>/.cache`` next to the film."""
    voice_backend: Literal["auto", "mlx", "kokoro"] = "auto"
    voice_python: Path | None = None
    """A Python that has the voice backend installed, when it lives in another environment."""
    words_backend: Literal["auto", "mlx", "faster-whisper", "off"] = "auto"
    """The second word clock (a speech recogniser); ``off`` skips it."""
    words_python: Path | None = None
    words_model: str | None = None
    runtime: Path | None = None
    """Folder of the render runtime (``<name> runtime install``); default ``$XDG_DATA_HOME/<name>/runtime``."""
    hyperframes: Path | None = None
    """Path to ``hyperframes.mjs``; default the runtime folder's."""
    three: Path | None = None
    """Path to the three.js package folder; default the runtime folder's."""
    chrome: Path | None = None
    """A headless Chrome for HyperFrames; default HyperFrames' own."""
    gpu: Literal["auto", "on", "off"] = "auto"
    """GPU in Chrome for 3D scenes; ``auto`` = on for macOS."""
    hf_home: Path | None = None
    """Where HyperFrames keeps its config and cache."""

    @field_validator("cache", "voice_python", "words_python", "runtime", "hyperframes", "three", "chrome", "hf_home")
    @classmethod
    def _expand(cls, v: Path | None) -> Path | None:
        return v.expanduser() if v is not None else None


KEYS = tuple(Settings.model_fields)


def user_file() -> Path:
    """Return the user settings file path."""
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / PROJECT_NAME / "config.yaml"


def project_file(cwd: Path | None = None) -> Path:
    """Return the per-folder settings file path."""
    return (cwd or Path.cwd()) / CONFIG_FILE


def _read(path: Path) -> dict[str, object]:
    if not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as e:
        raise ConfigError(f"cannot read settings file {path}: {e}", hint="fix or delete the file") from None
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must be a mapping of settings", hint="e.g. `speed: fast`")
    unknown = sorted(str(k) for k in data if k not in KEYS)
    if unknown:
        raise ConfigError(
            f"{path}: unknown setting(s) {', '.join(unknown)}",
            hint=f"check the spelling; the settings are {', '.join(KEYS)}",
        )
    return {str(k): v for k, v in data.items()}


def _project(path: Path) -> dict[str, object]:
    data = _read(path)
    ignored = sorted(k for k in data if k not in PROJECT_KEYS)
    if ignored:
        log.warning(
            "%s: ignored %s (a project file may only set %s; use the user file or the environment)",
            path,
            ", ".join(ignored),
            ", ".join(sorted(PROJECT_KEYS)),
        )
    return {k: v for k, v in data.items() if k in PROJECT_KEYS}


def load_settings(cwd: Path | None = None, **overrides: object) -> Settings:
    """Load the settings from every layer.

    Args:
        cwd: Folder whose project file is read (default: the working folder).
        **overrides: Command-line values; ``None`` means "not given".

    Raises:
        ConfigError: A value is invalid; the message names the setting and where it came from.
    """
    layers: list[tuple[str, Mapping[str, object]]] = [
        (str(user_file()), _read(user_file())),
        (str(project_file(cwd)), _project(project_file(cwd))),
        ("environment", {k: v for k in KEYS if (v := os.environ.get(env(k)))}),
        ("command line", {k: v for k, v in overrides.items() if v is not None and k in KEYS}),
    ]
    merged: dict[str, object] = {}
    origin: dict[str, str] = {}
    for name, values in layers:
        merged.update(values)
        origin.update(dict.fromkeys(values, name))
    try:
        return Settings.model_validate(merged)
    except ValidationError as e:
        err = e.errors(include_url=False)[0]
        key = str(err["loc"][0]) if err["loc"] else "?"
        raise ConfigError(
            f"setting `{key}` from {origin.get(key, 'defaults')}: {err['msg']}",
            hint=f"see `{PROJECT_NAME} --help` and docs/settings.md",
        ) from None


def save_project_setting(key: str, value: str | int, cwd: Path | None = None) -> Path:
    """Set one key in ``./<name>.yaml`` (created when missing), keeping the other keys (comments are not kept).

    Raises:
        ConfigError: The key may not be set in a project file.
    """
    if key not in PROJECT_KEYS:
        raise ConfigError(f"`{key}` cannot be set in {CONFIG_FILE}", hint=f"set it in {user_file()} or with {env(key)}")
    path = project_file(cwd)
    data = _read(path)
    data[key] = value
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path
