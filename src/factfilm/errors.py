# SPDX-License-Identifier: Apache-2.0
"""Typed exceptions. Every message says what went wrong; ``hint`` says how to fix it."""

from __future__ import annotations

__all__ = ["ConfigError", "DependencyError", "FactCheckError", "FactfilmError", "SpecError", "ToolError"]


class FactfilmError(Exception):
    """Base class of every error this package raises on purpose.

    Attributes:
        message: What went wrong.
        hint: How to fix it, or ``None`` when the message already says it.
    """

    def __init__(self, message: str, *, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint

    def __str__(self) -> str:
        return f"{self.message} (fix: {self.hint})" if self.hint else self.message


class SpecError(FactfilmError, ValueError):
    """The spec file is not valid. The message names the field."""


class FactCheckError(FactfilmError):
    """The spec is valid but its fact check found errors, so the build stopped before rendering."""


class ConfigError(FactfilmError, ValueError):
    """A setting (settings file, environment variable or flag) is not valid."""


class DependencyError(FactfilmError):
    """A required program or package is not installed. The hint says how to install it."""


class ToolError(FactfilmError):
    """An external program (voice worker, recogniser, HyperFrames, FFmpeg) ran and failed."""
