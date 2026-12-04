# SPDX-License-Identifier: Apache-2.0
"""The Claude Code plugin in plugin/: manifests, skills and agents, and the plugin directory's file rules."""

from __future__ import annotations

import json
import re

import pytest
import yaml

from citefilm import __version__, speed
from citefilm.names import PROJECT_NAME
from tests.conftest import ROOT

PLUGIN_DIR = ROOT / "plugin"
PLUGIN = json.loads((PLUGIN_DIR / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
MARKET = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
SKILLS = sorted((PLUGIN_DIR / "skills").glob("*/SKILL.md"))
AGENTS = sorted((PLUGIN_DIR / "agents").glob("*.md"))
KNOWN_TOOLS = {"Read", "Write", "Edit", "Bash", "Glob", "Grep", "WebSearch", "WebFetch"}

# The Claude plugin directory accepts only Markdown, text, JSON and YAML from an unverified organization, reads
# every file of the submitted folder, and refuses the ones that look runnable or that it cannot check (images and
# fonts included). The listing icon lives at docs/media/plugin-icon.png, outside the plugin.
PLUGIN_FILES = {".claude-plugin/plugin.json", "README.md", "LICENSE"}
PLUGIN_FILE = re.compile(r"^(?:skills/[a-z0-9-]+/SKILL\.md|agents/[a-z0-9-]+\.md)$")
IMAGES = (".png", ".jpg", ".jpeg")
TEXT_LIMIT = 500 * 1024
INTERPRETERS = {"sh", "bash", "zsh", "fish", "dash", "python", "python3", "node", "deno", "ruby", "perl", "pwsh"}
FENCE = re.compile(r"^\s*(```|~~~)")
INLINE_CODE = re.compile(r"`[^`]*`")
ENV_READ = re.compile(r"\$\{?[A-Z_][A-Z0-9_]*|\bCITEFILM_[A-Z]|\bgetenv\b|\bos\.environ\b|\bprintenv\b")
DOWNLOAD_AND_RUN = re.compile(
    r"\b(?:curl|wget|iwr|irm|iex|uvx|npx|bunx)\b|\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"
    r"|\b(?:pip|pip3|brew|npm|pnpm|yarn|apt|apt-get|dnf|winget|choco)\s+install\b|\buv\s+(?:tool|pip)\s+install\b"
)


def front_matter(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"^---\n(.*?)\n---\n(.*)$", text, re.DOTALL)
    assert m, f"{path}: front matter must start on line 1"
    return yaml.safe_load(m.group(1)), m.group(2)


def plugin_files():
    return sorted(p for p in PLUGIN_DIR.rglob("*") if p.is_file() and p.name != ".DS_Store")


def prose_lines(text):
    """Yield (line number, line, line without inline code) for every line outside fenced code blocks."""
    fenced = False
    for n, line in enumerate(text.splitlines(), 1):
        if FENCE.match(line):
            fenced = not fenced
            continue
        if not fenced:
            yield n, line, INLINE_CODE.sub("``", line)


def test_manifests_agree_with_the_package():
    # The directory listing name: plain "citefilm" reads like another listing there.
    assert PLUGIN["name"] == f"{PROJECT_NAME}-video"
    assert MARKET["name"] == PROJECT_NAME
    assert MARKET["owner"]["name"]
    entry = MARKET["plugins"][0]
    assert entry["name"] == PLUGIN["name"]
    assert entry["source"] == "./plugin"
    assert PLUGIN["license"] == "Apache-2.0"


def test_the_repository_root_is_a_marketplace_not_a_plugin():
    assert sorted(p.name for p in (ROOT / ".claude-plugin").iterdir()) == ["marketplace.json"]
    assert not (ROOT / "skills").exists()
    assert not (ROOT / "agents").exists()


def test_every_version_string_agrees():
    # The plugin has its own patch releases (text only); it drives the CLI of the same minor version.
    assert MARKET["plugins"][0]["version"] == PLUGIN["version"]
    assert PLUGIN["version"].split(".")[:2] == __version__.split(".")[:2]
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
        meta, _ = front_matter(PLUGIN_DIR / "agents" / f"{name}.md")
        assert not {"Write", "Edit"} & {t.strip() for t in meta["tools"].split(",")}


def test_the_plugin_folder_holds_only_the_plugin():
    rel = [p.relative_to(PLUGIN_DIR).as_posix() for p in plugin_files()]
    assert set(rel) >= PLUGIN_FILES
    assert [r for r in rel if r not in PLUGIN_FILES and not PLUGIN_FILE.match(r)] == []
    assert (PLUGIN_DIR / "LICENSE").read_bytes() == (ROOT / "LICENSE").read_bytes()
    assert all(p.stem.lower() not in INTERPRETERS for p in plugin_files())
    text = [p for p in plugin_files() if not p.name.endswith(IMAGES)]
    assert sum(p.stat().st_size for p in text) <= TEXT_LIMIT


@pytest.mark.parametrize(
    "path",
    [p for p in plugin_files() if not p.name.endswith(IMAGES)],
    ids=lambda p: p.relative_to(PLUGIN_DIR).as_posix(),
)
def test_plugin_files_pass_the_directory_text_rules(path):
    text = path.read_bytes().decode("utf-8")  # raises on anything but UTF-8
    assert "#!" not in text
    assert "\N{EM DASH}" not in text  # no em dashes in public text
    found = []
    for n, line, prose in prose_lines(text):
        if path.suffix == ".md" and re.match(r"^( {4,}|\t)\S", line) and not line.lstrip().startswith(("-", "*")):
            found.append(f"{n}: indented code outside a fenced block")
        if "@" in prose and path.suffix != ".json":
            found.append(f"{n}: '@' outside backticks reads as an import")
    for n, line in enumerate(text.splitlines(), 1):
        if ENV_READ.search(line):
            found.append(f"{n}: reads an environment variable: {line.strip()}")
        if DOWNLOAD_AND_RUN.search(line):
            found.append(f"{n}: download-and-run or install command: {line.strip()}")
    assert found == []
