# SPDX-License-Identifier: Apache-2.0
"""The project's name, in one place.

The name also appears in ``.claude-plugin/plugin.json`` and ``pyproject.toml``. To rename the whole project
(package, CLI, plugin, docs) run ``scripts/rename.sh NEWNAME``.
"""

from __future__ import annotations

PROJECT_NAME = "factfilm"
ENV_PREFIX = PROJECT_NAME.upper()
"""Prefix of every environment variable, e.g. ``FACTFILM_SPEED``."""
CONFIG_FILE = PROJECT_NAME + ".yaml"
"""Optional per-folder settings file, read from the working folder."""


def env(key: str) -> str:
    """Return the environment variable that holds a setting.

    Args:
        key: Setting name in any case, e.g. ``"speed"``.

    Returns:
        The variable name, e.g. ``"FACTFILM_SPEED"``.
    """
    return f"{ENV_PREFIX}_{key.upper()}"
