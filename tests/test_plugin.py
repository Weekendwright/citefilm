# SPDX-License-Identifier: Apache-2.0
"""The Claude Code plugin: manifests agree with the package, skills and agents are well formed."""

from __future__ import annotations

import json
import re

import pytest
import yaml

from factfilm import __version__, speed
from factfilm.names import PROJECT_NAME
from tests.conftest import ROOT

PLUGIN = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
MARKET = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
SKILLS = sorted((ROOT / "skills").glob("*/SKILL.md"))
AGENTS = sorted((ROOT / "agents").glob("*.md"))
KNOWN_TOOLS = {"Read", "Write", "Edit", "Bash", "Glob", "Grep", "WebSearch", "WebFetch"}


def front_matter(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    assert m, f"{path}: front matter must start on line 1"
    return yaml.safe_load(m.group(1)), m.group(2)


def test_manifests_agree_with_the_package():
    assert PLUGIN["name"] == PROJECT_NAME
    assert PLUGIN["version"] == __version__
    assert MARKET["name"] == PROJECT_NAME
    assert MARKET["owner"]["name"]
    entry = MARKET["plugins"][0]
    assert entry["name"] == PLUGIN["name"]
    assert entry["source"] == "./"
    assert PLUGIN["license"] == "Apache-2.0"


def test_every_version_string_agrees():
    assert MARKET["plugins"][0]["version"] == __version__
    citation = yaml.safe_load((ROOT / "CITATION.cff").read_text(encoding="utf-8"))
    assert citation["version"] == __version__
    assert f"## [{__version__}]" in (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")


def test_every_skill_says_when_to_use_it():
    assert [p.parent.name for p in SKILLS] == ["add-scene", "fact-check", "make-explainer", "render"]
    for p in SKILLS:
        meta, body = front_matter(p)
        assert meta["name"] == p.parent.name
        desc = meta["description"]
        assert 80 <= len(desc) <= 1024, p
        assert "Use when" in desc, p
        assert "<" not in desc
        assert ">" not in desc
        assert body.strip()


@pytest.mark.parametrize("path", AGENTS, ids=lambda p: p.stem)
def test_agents_declare_name_model_and_fewest_tools(path):
    meta, body = front_matter(path)
    assert meta["name"] == path.stem
    assert meta["description"]
    assert body.strip()
    tools = {t.strip() for t in meta["tools"].split(",")}
    assert tools <= KNOWN_TOOLS
    assert tools
    assert meta["model"] == speed.AGENT_MODELS["balanced"][path.stem]  # the balanced default


def test_agents_match_the_roles():
    assert {p.stem for p in AGENTS} == set(speed.ROLES)


def test_read_only_agents_cannot_edit():
    for name in ("render-qa",):
        meta, _ = front_matter(ROOT / "agents" / f"{name}.md")
        assert not {"Write", "Edit"} & {t.strip() for t in meta["tools"].split(",")}
