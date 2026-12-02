# SPDX-License-Identifier: Apache-2.0
"""Sourced explainer videos from a YAML spec: local narration, word-synced captions, maps, fact cards, 3D scenes.

The public API:

>>> from factfilm import load_spec, validate
>>> spec = load_spec("examples/mars-climate-orbiter/spec.yaml")  # doctest: +SKIP
>>> [issue.level for issue in validate(spec)]  # doctest: +SKIP
[]

``build()`` renders a spec into a film; see :mod:`factfilm.build`.
"""

from __future__ import annotations

from .errors import ConfigError, DependencyError, FactfilmError, SpecError, ToolError
from .factcheck import Issue
from .factcheck import check as validate
from .names import PROJECT_NAME
from .spec import Spec, load_spec, parse_spec

__version__ = "0.1.0"

__all__ = [
    "PROJECT_NAME",
    "ConfigError",
    "DependencyError",
    "FactfilmError",
    "Issue",
    "Spec",
    "SpecError",
    "ToolError",
    "__version__",
    "load_spec",
    "parse_spec",
    "validate",
]
