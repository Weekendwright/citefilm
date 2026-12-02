# SPDX-License-Identifier: Apache-2.0
"""Speed modes: one setting that trades speed and cost against quality, for the helper agents and the render.

* ``fast``: quicker, cheaper models for every helper; a half-size draft render; no second word clock.
* ``balanced``: your session's model for research and writing, a quicker one for mechanical steps; full size.
* ``best``: the strongest model for research and writing; full size with both word clocks required.

The agent files in ``agents/`` carry the ``balanced`` choice in their front matter, so they work without any
setting. The skills run ``<name> agents --json`` and pass the model it names when they start a helper; ``null``
means "no override: use the model of the session you are in". Values are Claude Code's standard model aliases;
they appear only here and in the agents' front matter.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, get_args

from .errors import ConfigError

__all__ = [
    "MODES",
    "RENDER",
    "ROLES",
    "RenderPreset",
    "SpeedMode",
    "agent_models",
    "check_mode",
    "describe",
    "render_preset",
]

SpeedMode = Literal["fast", "balanced", "best"]
WordsMode = Literal["off", "auto", "required"]
Quality = Literal["draft", "standard", "high"]
MODES: tuple[SpeedMode, ...] = get_args(SpeedMode)
ROLES: dict[str, str] = {
    "researcher": "finds sources and checks every claim against them",
    "scriptwriter": "writes the narration from the fact table",
    "scene-planner": "turns the script into scenes (cards, maps, 3D) in the spec",
    "render-qa": "checks the rendered film: lengths, caption sync, contact sheet",
}
INHERIT = "inherit"
AGENT_MODELS: dict[SpeedMode, dict[str, str]] = {
    "fast": {"researcher": "sonnet", "scriptwriter": "sonnet", "scene-planner": "haiku", "render-qa": "haiku"},
    "balanced": {"researcher": INHERIT, "scriptwriter": INHERIT, "scene-planner": "sonnet", "render-qa": "haiku"},
    "best": {"researcher": "opus", "scriptwriter": "opus", "scene-planner": INHERIT, "render-qa": "sonnet"},
}


@dataclass(frozen=True)
class RenderPreset:
    """How a speed mode renders.

    Attributes:
        scale: Picture size relative to the spec's ``video`` size.
        words_check: Whether the second word clock (a recogniser) is skipped, used when present, or required.
        crf: H.264 quality (lower = better and larger).
        quality: HyperFrames' quality preset.
    """

    scale: float
    words_check: WordsMode
    crf: int
    quality: Quality


RENDER: dict[SpeedMode, RenderPreset] = {
    "fast": RenderPreset(scale=0.5, words_check="off", crf=24, quality="draft"),
    "balanced": RenderPreset(scale=1.0, words_check="auto", crf=18, quality="standard"),
    "best": RenderPreset(scale=1.0, words_check="required", crf=14, quality="high"),
}


def check_mode(mode: str) -> SpeedMode:
    """Return ``mode`` as a valid speed mode.

    Raises:
        ConfigError: It is not one of :data:`MODES`.
    """
    m = mode.strip().lower()
    for valid in MODES:
        if m == valid:
            return valid
    raise ConfigError(f"speed {mode!r} is not a speed mode", hint=f"use one of {', '.join(MODES)}")


def agent_models(mode: str) -> dict[str, str | None]:
    """Return the model alias per helper role, or ``None`` for "use the session's model"."""
    return {role: None if alias == INHERIT else alias for role, alias in AGENT_MODELS[check_mode(mode)].items()}


def render_preset(mode: str) -> RenderPreset:
    """Return the render settings of a speed mode."""
    return RENDER[check_mode(mode)]


_HELPERS: dict[SpeedMode, str] = {
    "fast": "quicker, cheaper models for every helper",
    "balanced": "your session's model for research and writing, a quicker one for mechanical steps",
    "best": "the strongest model for research and writing, a strong one for checks",
}
_CLOCKS: dict[WordsMode, str] = {
    "off": "voice-model word times only",
    "auto": "both word clocks when a recogniser is installed",
    "required": "both word clocks (a recogniser must be installed)",
}


def describe(mode: str) -> str:
    """Describe a speed mode in plain words (no model names; those are in ``agents --json`` for the skills)."""
    m = check_mode(mode)
    r = RENDER[m]
    size = "half-size draft" if r.scale < 1 else "full size"
    return f"speed: {m}\n  helpers: {_HELPERS[m]}\n  render: {size}, {_CLOCKS[r.words_check]}"
