# SPDX-License-Identifier: Apache-2.0
"""Check a plugin package against OpenAI's plugin directory requirements (shared by ChatGPT and Codex).

``check_package(files)`` takes the package's files (path in the ZIP → bytes) and returns every reason the directory
would refuse it: the Codex manifest's fields and lengths, the listing, the icons, the skills, files the directory
does not support (agents, commands, hooks, MCP and app configuration), and wording that names a host product, a
model or a host tool. ``scripts/build_openai_plugin.py`` runs it on every build; ``--check ZIP`` runs it alone.

The limits are the directory's final submission limits, from developers.openai.com/plugins (build, submission and
submission errors pages).
"""

from __future__ import annotations

import json
import re
import struct
import zipfile
from collections.abc import Mapping
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from citefilm.speed import AGENT_MODELS, INHERIT

MANIFEST = ".codex-plugin/plugin.json"
NAME = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")
PNG = b"\x89PNG\r\n\x1a\n"
FRONT_MATTER = re.compile(r"\A---\n(.*?)\n---\n(.*)\Z", re.DOTALL)
SKILL = re.compile(r"skills/([^/]+)/SKILL\.md")
CATEGORIES = frozenset(
    {
        "Productivity",
        "Creativity",
        "Developer Tools",
        "Business & Operations",
        "Data & Analytics",
        "Communication",
        "Education & Research",
        "Security",
        "Finance",
        "Healthcare",
        "Travel",
        "Entertainment",
        "Other",
    }
)
TEXT_LIMITS = {"displayName": 30, "shortDescription": 30, "longDescription": 4000, "developerName": 80}
ONE_LINE = ("displayName", "shortDescription", "developerName")
URL_FIELDS = ("websiteURL", "supportURL", "privacyPolicyURL", "termsOfServiceURL")
NOT_SUPPORTED = ("agents/", "commands/", "hooks/", ".claude-plugin/", ".mcp.json", "mcp.json", ".app.json")
NOT_SUPPORTED_KEYS = ("hooks", "mcpServers", "apps", "userConfig")
MAX_FILES = 5000
MAX_DEPTH = 20
MODEL_ALIASES = sorted({m for models in AGENT_MODELS.values() for m in models.values() if m != INHERIT})
HOST_WORDING = {
    "a host product's name": re.compile(r"\b(?:claude|anthropic|openai|chatgpt|codex|gpt-?\d)\b", re.IGNORECASE),
    "a model name": re.compile(r"\b(?:" + "|".join(map(re.escape, MODEL_ALIASES)) + r")\b", re.IGNORECASE),
    "helper agents": re.compile(r"\b(?:sub-?)?agents?\b", re.IGNORECASE),
    "a host tool name": re.compile(r"\b(?:WebSearch|WebFetch|Bash)\b|\bthe (?:Read|Write|Edit|Glob|Grep) tool\b"),
    "a host variable": re.compile(r"\$\{?(?:ARGUMENTS|CLAUDE_|user_config)"),
    "an em dash": re.compile("\N{EM DASH}"),
}
"""Wording a neutral package must not hold: the directory asks for "the model" instead of a vendor's product."""


class FormatError(Exception):
    """A plugin file is not in the expected format: the message names the file and the fix."""


def split_front_matter(text: str, where: str) -> tuple[dict[str, Any], str]:
    """Return a Markdown file's YAML front matter and its body.

    Raises:
        FormatError: No front matter on line 1, or it is not a YAML mapping.
    """
    m = FRONT_MATTER.match(text)
    try:
        meta = yaml.safe_load(m.group(1)) if m else None
    except yaml.YAMLError as e:
        raise FormatError(f"{where}: the front matter is not valid YAML ({e})") from e
    if not m or not isinstance(meta, dict):
        raise FormatError(f"{where}: needs YAML front matter (a mapping between '---' lines) on line 1")
    return meta, m.group(2)


def read_zip(archive: Path) -> tuple[dict[str, bytes], list[str]]:
    """Return a ZIP's files (a single top folder removed, as the directory does) and its member path problems."""
    problems: list[str] = []
    files: dict[str, bytes] = {}
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            name = info.filename
            parts = PurePosixPath(name).parts
            if "\\" in name or name.startswith("/") or ".." in parts or len(parts) > MAX_DEPTH:
                problems.append(f"{name}: unsafe or too deep member path")
            elif name in files:
                problems.append(f"{name}: duplicate member")
            elif not info.is_dir():
                files[name] = z.read(info)
    tops = {n.split("/", 1)[0] for n in files}
    if MANIFEST not in files and len(tops) == 1 and all("/" in n for n in files):
        top = f"{tops.pop()}/"
        files = {n.removeprefix(top): data for n, data in files.items()}
    if len(files) > MAX_FILES:
        problems.append(f"{len(files)} files: the directory takes at most {MAX_FILES}")
    return files, problems


def wording_problems(where: str, text: str) -> list[str]:
    """Return the host-specific wording in ``text`` (the first hit of each kind)."""
    return [f"{where}: {what} ({m.group(0)!r})" for what, rx in HOST_WORDING.items() if (m := rx.search(text))]


def _fits(value: Any, limit: int, *, one_line: bool = False) -> bool:
    return isinstance(value, str) and 0 < len(value.strip()) <= limit and not (one_line and "\n" in value)


def _contrast_with_white(colour: str) -> float:
    def linear(c: int) -> float:
        s = c / 255
        return s / 12.92 if s <= 0.04045 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (linear(int(colour[i : i + 2], 16)) for i in (1, 3, 5))
    return 1.05 / (0.2126 * r + 0.7152 * g + 0.0722 * b + 0.05)


def _icon_problems(field: str, ref: Any, files: Mapping[str, bytes]) -> list[str]:
    if not isinstance(ref, str) or not ref.startswith("./"):
        return [f"interface.{field}: needs a './' path to a square image in the package"]
    data = files.get(ref.removeprefix("./"))
    if data is None:
        return [f"interface.{field}: {ref} is not in the package"]
    if not data.startswith(PNG) or len(data) < 24:
        return [f"interface.{field}: {ref} is not a PNG"]
    width, height = struct.unpack(">II", data[16:24])
    if width != height or not 48 <= width <= 4096 or len(data) > 5 * 1024 * 1024:
        return [f"interface.{field}: {ref} is {width}x{height}; it must be square, 48 to 4096 px, under 5 MiB"]
    return []


def package_problems(manifest: Mapping[str, Any]) -> list[str]:
    """Return what the manifest's package identity lacks: name, version, description, author, skills, flags."""
    out: list[str] = []
    name = manifest.get("name")
    if not (isinstance(name, str) and NAME.match(name) and len(name) <= 64):
        out.append("name: lowercase letters, digits and single hyphens, at most 64 characters")
    if not (isinstance(manifest.get("version"), str) and SEMVER.match(manifest["version"])):
        out.append("version: needs a semantic version such as 1.2.3")
    if not _fits(manifest.get("description"), 1024):
        out.append("description: needs 1 to 1024 characters")
    author = manifest.get("author")
    if not (isinstance(author, dict) and _fits(author.get("name"), 120, one_line=True)):
        out.append("author.name: needs a name of at most 120 characters")
    elif not str(author.get("url", "https://")).startswith("https://"):
        out.append("author.url: must be an https:// address")
    if len(manifest.get("keywords", [])) > 25:
        out.append("keywords: at most 25")
    if manifest.get("skills") != "./skills/":
        out.append("skills: must be './skills/'")
    if manifest.get("requires_local_executor") is not True:
        out.append("requires_local_executor: the skills run a local tool, so the package must say it is desktop-only")
    out += [f"{key}: not supported in the directory" for key in NOT_SUPPORTED_KEYS if key in manifest]
    return out + wording_problems(f"{MANIFEST} description", str(manifest.get("description")))


def listing_problems(ui: Mapping[str, Any], files: Mapping[str, bytes]) -> list[str]:
    """Return what the manifest's ``interface`` (the directory listing) lacks."""
    out = [f"interface.{k}: needs 1 to {n} characters" for k, n in TEXT_LIMITS.items() if not _fits(ui.get(k), n)]
    out += [f"interface.{k}: must fit on one line" for k in ONE_LINE if "\n" in str(ui.get(k, ""))]
    if ui.get("category") not in CATEGORIES:
        out.append(f"interface.category: one of {', '.join(sorted(CATEGORIES))}")
    caps = ui.get("capabilities")
    if not (isinstance(caps, list) and len(caps) <= 20 and all(_fits(c, 120, one_line=True) for c in caps)):
        out.append("interface.capabilities: at most 20 one-line strings of at most 120 characters")
    for key in URL_FIELDS:
        url = ui.get(key)
        if not (isinstance(url, str) and url.startswith("https://") and len(url) <= 1024 and "@" not in url):
            out.append(f"interface.{key}: needs an https:// address of at most 1024 characters, without credentials")
    prompts = ui.get("defaultPrompt", [])
    prompts = [prompts] if isinstance(prompts, str) else list(prompts)
    if len(prompts) > 3 or len({str(p).strip().lower() for p in prompts}) != len(prompts):
        out.append("interface.defaultPrompt: at most 3 different prompts")
    out += [
        f"interface.defaultPrompt: {p!r} must be one line of at most 128 characters, without '@'"
        for p in prompts
        if not _fits(p, 128, one_line=True) or "@" in p
    ]
    colour = ui.get("brandColor")
    if colour is not None and not (isinstance(colour, str) and HEX.match(colour) and _contrast_with_white(colour) >= 2):
        out.append("interface.brandColor: #RRGGBB with at least 2:1 contrast against white")
    out += _icon_problems("logo", ui.get("logo"), files) + _icon_problems("composerIcon", ui.get("composerIcon"), files)
    shown = " ".join(str(v) for k, v in ui.items() if k not in {*URL_FIELDS, "logo", "composerIcon"})
    return out + wording_problems(f"{MANIFEST} interface", shown)


def skill_problems(files: Mapping[str, bytes], plugin_name: str) -> list[str]:
    """Return what the skills lack: front matter, names, descriptions, bodies and references to other skills."""
    skills = {m.group(1): p for p in files if (m := SKILL.fullmatch(p))}
    out = [] if skills else ["skills/: the package needs at least one skills/NAME/SKILL.md"]
    for name, path in sorted(skills.items()):
        try:
            meta, body = split_front_matter(files[path].decode("utf-8"), path)
        except (FormatError, UnicodeDecodeError) as e:
            out.append(f"{path}: {e}")
            continue
        if set(meta) != {"name", "description"}:
            out.append(f"{path}: front matter must hold only name and description, not {sorted(meta)}")
        if meta.get("name") != name or not NAME.match(name) or len(f"{plugin_name}:{name}") > 64:
            out.append(f"{path}: name must equal the folder name, in lowercase letters, digits and hyphens")
        if not _fits(meta.get("description"), 1024):
            out.append(f"{path}: description needs 1 to 1024 characters")
        if not body.strip():
            out.append(f"{path}: empty body")
        out += [
            f"{path}: refers to the `{ref}` skill, which is not in the package"
            for ref in re.findall(r"`([a-z0-9-]+)` skill", body)
            if ref not in skills
        ]
    return out


def check_package(files: Mapping[str, bytes]) -> list[str]:
    """Return every reason the directory would refuse the package; an empty list means it is ready to upload."""
    out = [f"{p}: not supported in the directory" for p in sorted(files) if p.startswith(NOT_SUPPORTED)]
    if MANIFEST not in files:
        return [*out, f"{MANIFEST}: missing"]
    try:
        manifest = json.loads(files[MANIFEST])
    except ValueError as e:
        return [*out, f"{MANIFEST}: not valid JSON ({e})"]
    if not isinstance(manifest, dict):
        return [*out, f"{MANIFEST}: must hold a JSON object"]
    out += package_problems(manifest)
    ui = manifest.get("interface")
    out += listing_problems(ui, files) if isinstance(ui, dict) else ["interface: missing"]
    out += skill_problems(files, str(manifest.get("name")))
    for path in sorted(p for p in files if p.endswith(".md")):
        out += wording_problems(path, files[path].decode("utf-8", errors="replace"))
    return out
