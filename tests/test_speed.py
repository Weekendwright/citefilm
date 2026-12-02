# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import re

import pytest

from citefilm import speed
from citefilm.errors import ConfigError

ALIASES = {"haiku", "sonnet", "opus", "inherit"}


def test_every_mode_covers_every_role():
    for m in speed.MODES:
        assert set(speed.AGENT_MODELS[m]) == set(speed.ROLES)
        assert set(speed.AGENT_MODELS[m].values()) <= ALIASES


def test_modes_order_cost_and_quality():
    rank = {"haiku": 0, "sonnet": 1, "inherit": 2, "opus": 3}
    for role in speed.ROLES:
        f, b, x = (rank[speed.AGENT_MODELS[m][role]] for m in ("fast", "balanced", "best"))
        assert f <= b <= x, role
    assert speed.RENDER["fast"].scale < speed.RENDER["balanced"].scale
    assert speed.RENDER["best"].crf < speed.RENDER["balanced"].crf < speed.RENDER["fast"].crf


def test_inherit_becomes_null():
    m = speed.agent_models("balanced")
    assert m["researcher"] is None
    assert m["render-qa"] == "haiku"


def test_mode_names_are_forgiving_but_strict():
    assert speed.check_mode(" Fast ") == "fast"
    with pytest.raises(ConfigError, match="turbo"):
        speed.check_mode("turbo")


def test_describe_uses_words_not_model_names():
    for m in speed.MODES:
        text = speed.describe(m)
        assert m in text
        assert not re.search(r"haiku|sonnet|opus", text, re.IGNORECASE)
    assert "half-size" in speed.describe("fast")
