# SPDX-License-Identifier: Apache-2.0
"""Environments for child processes: an allowlist, so credentials in your shell never reach a renderer or a worker."""

from __future__ import annotations

import os
from collections.abc import Mapping

__all__ = ["child_env"]

_NAMES = frozenset(
    {
        "PATH",
        "HOME",
        "USER",
        "LOGNAME",
        "SHELL",
        "LANG",
        "LANGUAGE",
        "TZ",
        "TMPDIR",
        "TMP",
        "TEMP",
        "SYSTEMROOT",
        # networks that need a proxy or their own certificates (model and browser downloads)
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "NO_PROXY",
        "http_proxy",
        "https_proxy",
        "no_proxy",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
        "REQUESTS_CA_BUNDLE",
        "NODE_EXTRA_CA_CERTS",
    }
)
_PREFIXES = ("LC_", "XDG_")


def child_env(
    *, prefixes: tuple[str, ...] = (), extra: Mapping[str, str] | None = None, source: Mapping[str, str] | None = None
) -> dict[str, str]:
    """Return a minimal environment for a child process.

    Args:
        prefixes: Extra variable-name prefixes the child needs (e.g. ``("HF_",)`` for a speech model's cache).
        extra: Variables to set on top.
        source: The environment to copy from (default: this process's).
    """
    src = os.environ if source is None else source
    keep = _PREFIXES + prefixes
    env = {k: v for k, v in src.items() if k in _NAMES or k.startswith(keep)}
    env.update(extra or {})
    return env
