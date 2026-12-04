# SPDX-License-Identifier: Apache-2.0
"""Package the plugin in ``plugin/`` for OpenAI's plugin directory (shared by ChatGPT and Codex).

    python -m scripts.build_openai_plugin [--output ZIP] [--try-codex]   (or: make openai-plugin)
    python -m scripts.build_openai_plugin --check ZIP

The Claude plugin in ``plugin/`` stays the single source and is never changed. The build converts a copy:

* a Codex manifest, ``.codex-plugin/plugin.json``: the package identity from ``plugin/.claude-plugin/plugin.json``,
  the listing from ``LISTING`` below, and the icon from ``docs/media/plugin-icon.png`` as ``assets/icon.png``;
* every helper agent (``agents/NAME.md``) becomes a skill (``skills/NAME/SKILL.md``): the directory runs no
  subagents, so their procedures run as skills in the same conversation. Skill front matter keeps only ``name`` and
  ``description``;
* wording that fits only one host product (its name, its tool names, picking a model per helper) is rewritten in
  neutral terms. Every rewrite rule must still match its source, so a change in ``plugin/`` that a rule no longer
  fits stops the build instead of shipping stale text.

The result is checked (``scripts/openai_plugin_check.py``) and written as a reproducible ZIP. ``--try-codex`` also
installs it in a throwaway Codex home and checks that Codex lists every skill (needs the ``codex`` CLI; it never
logs in and never reads or changes your own Codex settings).
"""

from __future__ import annotations

import argparse
import fnmatch
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from scripts.openai_plugin_check import MANIFEST, FormatError, check_package, read_zip, split_front_matter

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_DIR = ROOT / "plugin"
ICON = ROOT / "docs" / "media" / "plugin-icon.png"
OUTPUT = ROOT / "dist" / "citefilm-openai-plugin.zip"
ICON_PATH = "assets/icon.png"
REPO_URL = "https://github.com/Weekendwright/citefilm"

# ── the listing (text for the directory only; the package identity comes from plugin/.claude-plugin/plugin.json) ─
LISTING: dict[str, Any] = {
    "displayName": "citefilm video",
    "shortDescription": "Sourced explainer videos",
    "longDescription": (
        "citefilm video makes short explainer videos in which every number on screen is quoted from a source. "
        "Give it a topic and a length: it finds primary sources (official reports, agency pages, peer-reviewed "
        "papers), builds a fact table with the exact quote behind each fact, writes the narration, plans fact "
        "cards, animated world maps and schematic 3D scenes, checks every claim against its quote, and renders a "
        "narrated MP4 with word-synced captions, chapters and a list of sources.\n\n"
        "For teachers, researchers, journalists, science writers and anyone who explains a topic with evidence.\n\n"
        "How it works: the skills drive citefilm, an open-source (Apache-2.0) command-line tool that renders on "
        "your own computer with a local voice. It needs no account or API key, and your specs, audio and videos "
        "stay on your disk.\n\n"
        "Requirements and limits: the skills run the citefilm tool on your computer, so the plugin works only "
        "where local commands can run (desktop). Install the tool first, on an Apple Silicon Mac or Linux with uv, "
        "Node.js 22 or newer and FFmpeg; the skills check it with citefilm doctor and never install software "
        "themselves. The first render downloads the open-source voice model and renderer. The skills aim at films "
        "of 60 to 90 seconds unless you ask for another length, and 3D scenes are schematic: they say so when "
        "they are not to scale."
    ),
    "developerName": "Weekendwright",
    "category": "Creativity",
    "capabilities": [
        "Research primary sources",
        "Build a fact table with exact quotes",
        "Write narration",
        "Plan map, fact card and 3D scenes",
        "Fact-check every claim",
        "Render a narrated MP4 locally",
    ],
    "websiteURL": REPO_URL,
    "supportURL": f"{REPO_URL}/issues",
    "privacyPolicyURL": f"{REPO_URL}/blob/main/PRIVACY.md",
    "termsOfServiceURL": f"{REPO_URL}/blob/main/LICENSE",
    "defaultPrompt": [
        "Make a 60-second explainer about the first transatlantic telegraph cable, from primary sources.",
        "Fact-check my citefilm spec before I render it.",
        "Render my film, then check the captions and the contact sheet.",
    ],
    "brandColor": "#FF6A3D",
    "composerIcon": f"./{ICON_PATH}",
    "logo": f"./{ICON_PATH}",
}


# ── wording rewrites ────────────────────────────────────────────────────────────────────────────────────────────
def words(phrase: str) -> str:
    """Return a regex for ``phrase`` that matches it across any line wrapping."""
    return r"\s+".join(re.escape(w) for w in phrase.split())


@dataclass(frozen=True)
class Rewrite:
    """One wording change: ``pattern`` (a regex) becomes ``new`` in the package files that match ``files``."""

    files: str
    pattern: str
    new: str
    flags: re.RegexFlag = re.MULTILINE


SKILL_FILES = "skills/*/SKILL.md"
REWRITES: tuple[Rewrite, ...] = (
    # skills that start helper agents run their procedures as skills instead
    Rewrite(SKILL_FILES, r"\(agent: `([a-z0-9-]+)`", r"(the `\1` skill"),
    Rewrite(SKILL_FILES, r"`([a-z0-9-]+)` agent's", r"`\1` skill's"),
    Rewrite(SKILL_FILES, r"^(?:Brief it with|Give it) ", "Run it with "),
    Rewrite(SKILL_FILES, r"^3\. Run `citefilm agents --json`\.[\s\S]*?without a model override\.\n", ""),
    Rewrite(
        SKILL_FILES,
        words(
            "Get its model from `citefilm agents --json` (role `researcher`; `null` = no override). "
            "Give it the spec's `sources` and `facts` and ask it, for every fact, to:"
        ),
        "Follow it with the spec's `sources` and `facts`, and for every fact:",
    ),
    Rewrite(
        SKILL_FILES, words("Get its model from `citefilm agents --json` (`null` = no override). Ask it to"), "Use it:"
    ),
    # speed modes pick the render quality only: there is no helper model to choose
    Rewrite(SKILL_FILES, words("quicker, cheaper helper models;") + r"\s+", ""),
    Rewrite(
        SKILL_FILES,
        words("the session's model for research and writing, a quicker one for mechanical steps;") + r"\s+",
        "",
    ),
    Rewrite(SKILL_FILES, words("the strongest models for research and writing;") + r"\s+", ""),
    # former agent bodies: no host tool names, no "the session that starts you"
    Rewrite(SKILL_FILES, words("with the Read tool;"), "with a file-reading tool;"),
    Rewrite(
        SKILL_FILES, words("You return text; you do not edit files."), "Return text only; edit no files in this step."
    ),
    Rewrite(
        SKILL_FILES,
        words("The session that starts you passes a worked example of each scene type from the `add-scene` skill."),
        "The `add-scene` skill has a worked example of each scene type.",
    ),
    Rewrite(SKILL_FILES, words("Use Bash only for ffmpeg as above."), "Run no command but the ffmpeg one above."),
    # the plugin's README
    Rewrite("README.md", r"^# (\S+) plugin for Claude Code$", r"# \1 video plugin"),
    Rewrite("README.md", words("lets Claude Code make one"), "lets your assistant make one"),
    Rewrite(
        "README.md",
        words("(skills and helper agents); it uses your Claude Code session"),
        "(skills); it uses your assistant",
    ),
    Rewrite("README.md", r"^## Install the plugin\n[\s\S]*?(?=^## )", ""),
    Rewrite("README.md", words("Helper agents:"), "Step skills, which the skills above use:"),
    Rewrite("README.md", r"\s+" + words("Each one gets only the tools its job needs."), ""),
    Rewrite(
        "README.md", words("picks the model of each helper agent and the render quality"), "sets the render quality"
    ),
    Rewrite(
        "README.md",
        words("The researcher agent reads the sources for your topic with Claude Code's own web search")
        + r"\s+"
        + words("and web fetch tools."),
        "The researcher skill reads the sources for your topic with your assistant's own web search and page-reading "
        "tools.",
    ),
)


class BuildError(Exception):
    """The plugin cannot be packaged: the message says why and what to change."""


def rewrite(files: dict[str, bytes], rules: Sequence[Rewrite] = REWRITES) -> None:
    """Apply every rule to the matching text files, in place.

    Raises:
        BuildError: A rule matched nothing: its source text changed, so the rule needs updating.
    """
    for rule in rules:
        hits = 0
        for path in sorted(p for p in files if fnmatch.fnmatch(p, rule.files)):
            text, n = re.subn(rule.pattern, rule.new, files[path].decode("utf-8"), flags=rule.flags)
            files[path] = text.encode("utf-8")
            hits += n
        if not hits:
            raise BuildError(f"rewrite rule no longer matches anything in {rule.files}: {rule.pattern!r}")


# ── the build ───────────────────────────────────────────────────────────────────────────────────────────────────
def skill_text(meta: Mapping[str, Any], body: str) -> bytes:
    """Return a SKILL.md with only the ``name`` and ``description`` the directory reads."""
    head = yaml.safe_dump(
        {"name": meta["name"], "description": meta["description"]}, sort_keys=False, allow_unicode=True, width=10_000
    )
    return f"---\n{head}---\n{body}".encode()


def codex_manifest(claude: Mapping[str, Any]) -> dict[str, Any]:
    """Return the Codex manifest: package identity from the Claude manifest, the listing from ``LISTING``."""
    return {
        "name": claude["name"],
        "version": claude["version"],
        "description": re.sub(r"\s+with Claude Code(?=:)", "", claude["description"]),
        "author": claude["author"],
        "homepage": claude["homepage"],
        "repository": claude["repository"],
        "license": claude["license"],
        "keywords": claude["keywords"],
        "skills": "./skills/",
        # the skills run a command-line tool on the user's computer: a desktop-only plugin
        "requires_local_executor": True,
        "interface": LISTING,
    }


def build_files(plugin_dir: Path = PLUGIN_DIR, icon: Path = ICON) -> dict[str, bytes]:
    """Return the package's files (path in the ZIP -> bytes), converted from the Claude plugin in ``plugin_dir``.

    Raises:
        BuildError: ``plugin_dir`` holds a file the build does not know, has no manifest, or a rewrite rule is stale.
    """
    files: dict[str, bytes] = {}
    claude: dict[str, Any] = {}
    try:
        for path in sorted(p for p in plugin_dir.rglob("*") if p.is_file() and p.name != ".DS_Store"):
            rel = path.relative_to(plugin_dir).as_posix()
            if rel == ".claude-plugin/plugin.json":
                claude = json.loads(path.read_text(encoding="utf-8"))
            elif re.fullmatch(r"agents/[a-z0-9-]+\.md", rel):
                meta, body = split_front_matter(path.read_text(encoding="utf-8"), rel)
                files[f"skills/{meta['name']}/SKILL.md"] = skill_text(meta, body)
            elif re.fullmatch(r"skills/[a-z0-9-]+/SKILL\.md", rel):
                files[rel] = skill_text(*split_front_matter(path.read_text(encoding="utf-8"), rel))
            elif rel.startswith("skills/") or rel in {"README.md", "LICENSE"}:
                files[rel] = path.read_bytes()
            else:
                raise BuildError(f"plugin/{rel}: the OpenAI build does not know this file; package it or leave it out")
    except FormatError as e:
        raise BuildError(str(e)) from e
    if not claude:
        raise BuildError(f"{plugin_dir}/.claude-plugin/plugin.json is missing")
    rewrite(files)
    files[ICON_PATH] = icon.read_bytes()
    files[MANIFEST] = (json.dumps(codex_manifest(claude), indent=2, ensure_ascii=False) + "\n").encode()
    return dict(sorted(files.items()))


def write_zip(files: Mapping[str, bytes], output: Path) -> None:
    """Write ``files`` as a ZIP that is byte for byte the same for the same input (fixed dates and modes)."""
    output.parent.mkdir(parents=True, exist_ok=True)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = 0o100644 << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, data, compresslevel=9)
    output.write_bytes(buf.getvalue())


# ── Codex: install the package in a throwaway home and read the skills it shows the model ──────────────────────
def codex_skills(files: Mapping[str, bytes], codex: str, work: Path) -> list[str]:
    """Install the package from a local marketplace in a new Codex home; return the skills Codex lists for it.

    Everything happens inside ``work``: Codex gets its own home folder and settings there, does not log in, and
    never reads or changes the user's own Codex settings.

    Raises:
        BuildError: A Codex command failed.
    """
    manifest = json.loads(files[MANIFEST])
    name, market = manifest["name"], "plugin-build"
    plugin = work / "marketplace" / "plugins" / name
    for rel, data in files.items():
        (plugin / rel).parent.mkdir(parents=True, exist_ok=True)
        (plugin / rel).write_bytes(data)
    entry = {
        "name": name,
        "source": {"source": "local", "path": f"./plugins/{name}"},
        "policy": {"installation": "AVAILABLE", "authentication": "ON_INSTALL"},
        "category": manifest["interface"]["category"],
    }
    catalog = work / "marketplace" / ".agents" / "plugins" / "marketplace.json"
    catalog.parent.mkdir(parents=True, exist_ok=True)
    catalog.write_text(json.dumps({"name": market, "plugins": [entry]}), encoding="utf-8")
    env = {"PATH": os.environ.get("PATH", ""), "LANG": "C.UTF-8"}
    for var, folder in (("CODEX_HOME", "codex-home"), ("HOME", "home"), ("TMPDIR", "tmp")):
        (work / folder).mkdir(exist_ok=True)
        env[var] = str(work / folder)
    out = ""
    for step in (
        ["plugin", "marketplace", "add", str(work / "marketplace")],
        ["plugin", "add", f"{name}@{market}"],
        ["debug", "prompt-input", "hello"],  # the model's input lists each skill as "plugin:skill: description"
    ):
        run = subprocess.run(
            [codex, *step], cwd=work, env=env, capture_output=True, text=True, timeout=120, check=False
        )
        if run.returncode:
            raise BuildError(f"codex {' '.join(step[:2])} failed ({run.returncode}): {run.stderr.strip()[-500:]}")
        out = run.stdout
    return sorted(set(re.findall(rf"(?<![\w-]){re.escape(name)}:([a-z0-9-]+):", out)))


# ── command line ────────────────────────────────────────────────────────────────────────────────────────────────
def try_codex(files: Mapping[str, bytes], skills: list[str]) -> int:
    """Run ``codex_skills`` in a temporary folder and compare its list with the package; return the exit code."""
    codex = shutil.which("codex")
    if not codex:
        sys.stderr.write("error: --try-codex needs the codex CLI on PATH\n")
        return 2
    with tempfile.TemporaryDirectory(prefix="codex-try-") as work:
        try:
            listed = codex_skills(files, codex, Path(work))
        except (BuildError, subprocess.TimeoutExpired) as e:
            sys.stderr.write(f"error: {e}\n")
            return 2
    print(f"codex lists {len(listed)} skills: {', '.join(listed)}")
    if listed != skills:
        sys.stderr.write(f"problem: codex lists {listed}, the package has {skills}\n")
        return 1
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Build the package (or only check one); exit code 1 for problems, 2 when it cannot be built or read."""
    parser = argparse.ArgumentParser(description="Package plugin/ for OpenAI's plugin directory and check it.")
    parser.add_argument("--output", type=Path, default=OUTPUT, help="the ZIP to write (default: dist/...)")
    parser.add_argument("--check", type=Path, metavar="ZIP", help="only check an existing ZIP")
    parser.add_argument("--try-codex", action="store_true", help="also load it in a throwaway Codex home")
    args = parser.parse_args(argv)
    target: Path = args.check or args.output
    try:
        files, problems = read_zip(target) if args.check else (build_files(), [])
    except (BuildError, OSError, zipfile.BadZipFile) as e:
        sys.stderr.write(f"error: {e}\n")
        return 2
    problems += check_package(files)
    if problems:
        sys.stderr.write("".join(f"problem: {p}\n" for p in problems))
        return 1
    if not args.check:
        write_zip(files, target)
    skills = sorted(p.split("/")[1] for p in files if p.startswith("skills/") and p.endswith("/SKILL.md"))
    print(f"{target}: {target.stat().st_size:,} bytes, {len(files)} files, {len(skills)} skills: {', '.join(skills)}")
    print("checked: manifest, listing, icons, skills and wording meet the directory's requirements")
    return try_codex(files, skills) if args.try_codex else 0


if __name__ == "__main__":
    sys.exit(main())
