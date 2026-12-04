# SPDX-License-Identifier: Apache-2.0
"""scripts/plugin_check.py lets through only the expected ICON_MISSING warning of the plugin directory profile."""

from __future__ import annotations

from scripts.plugin_check import only_allowed

ICON = (
    "⚠ Found 1 plugin directory warning:\n\n"
    "  ❯ .claude-plugin/plugin.json icon: No icon (ICON_MISSING). No icon found in the plugin.\n"
    "✘ Validation failed (--profile directory with --strict treats the plugin directory's warnings as errors)\n"
)
TWO = (
    "⚠ Found 2 plugin directory warnings:\n\n"
    "  ❯ .claude-plugin/plugin.json icon: No icon (ICON_MISSING).\n"
    "  ❯ skills/x/SKILL.md: Something else (OTHER_WARNING).\n"
)
OTHER = "⚠ Found 1 plugin directory warning:\n\n  ❯ skills/x/SKILL.md: Something else (OTHER_WARNING).\n"


def test_icon_missing_alone_is_allowed() -> None:
    assert only_allowed(ICON)


def test_any_other_warning_fails() -> None:
    assert not only_allowed(TWO)
    assert not only_allowed(OTHER)


def test_errors_without_a_warning_count_fail() -> None:
    assert not only_allowed("✘ plugin.json is not valid JSON\n")
