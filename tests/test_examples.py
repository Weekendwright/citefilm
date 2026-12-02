# SPDX-License-Identifier: Apache-2.0
"""Every example film validates: schema, anchors and the fact check, with no warnings or notes left over."""

from __future__ import annotations

from pathlib import Path

import pytest

from citefilm.factcheck import check
from citefilm.spec import load_spec

from .conftest import ROOT

SPECS = sorted((ROOT / "examples").glob("*/spec.yaml"))


def test_there_are_examples() -> None:
    assert len(SPECS) >= 3


@pytest.mark.parametrize("path", SPECS, ids=lambda p: p.parent.name)
def test_example_passes_the_fact_check(path: Path) -> None:
    spec = load_spec(path)
    assert [str(i) for i in check(spec)] == []
    assert spec.slug == path.parent.name


@pytest.mark.parametrize("path", SPECS, ids=lambda p: p.parent.name)
def test_example_is_documented_and_points_at_the_schema(path: Path) -> None:
    assert path.read_text(encoding="utf-8").startswith("# yaml-language-server: $schema=../../schema/spec.schema.json")
    assert (path.parent / "README.md").is_file()
