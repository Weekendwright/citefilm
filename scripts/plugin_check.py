#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Validate the Claude Code plugin (``plugin/``) and the marketplace with the ``claude`` CLI.

    python -m scripts.plugin_check

Runs ``claude plugin validate plugin --strict --profile directory`` and ``claude plugin validate . --strict``.

One warning is expected and allowed: ``ICON_MISSING``. The plugin directory's review refuses images inside a plugin
from an unverified organization, so ``plugin/`` holds no icon; the listing icon lives at
``docs/media/plugin-icon.png``. Any other warning or error fails. Exit code 1 on failure.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys

ALLOWED = {"ICON_MISSING"}
CODE = re.compile(r"\(([A-Z][A-Z0-9_]+)\)")
COUNT = re.compile(r"Found (\d+) plugin directory warnings?")


def run(args: list[str]) -> tuple[int, str]:
    """Run one validate command and return its exit code and combined output."""
    done = subprocess.run(args, capture_output=True, text=True, check=False)
    return done.returncode, done.stdout + done.stderr


def only_allowed(output: str) -> bool:
    """Return True when the directory profile's only findings are allowed warning codes.

    Args:
        output: The validator's combined output.

    Returns:
        True if the output reports warnings and every warning code in it is in ``ALLOWED``.
    """
    count = COUNT.search(output)
    if count is None:
        return False
    codes = set(CODE.findall(output))
    return bool(codes) and codes <= ALLOWED and int(count.group(1)) == len(codes)


def main() -> int:
    """Run both validations; print their output; return the exit code."""
    if shutil.which("claude") is None:
        print("plugin-check needs the claude CLI on PATH", file=sys.stderr)
        return 1
    status, out = run(["claude", "plugin", "validate", "plugin", "--strict", "--profile", "directory"])
    print(out, end="")
    if status != 0 and only_allowed(out):
        print("ok: the only finding is an allowed warning (" + ", ".join(sorted(ALLOWED)) + "), see this script")
        status = 0
    market, out = run(["claude", "plugin", "validate", ".", "--strict"])
    print(out, end="")
    return status or market


if __name__ == "__main__":
    sys.exit(main())
