#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Repository hygiene: nothing secret or private gets committed.

    python scripts/check_hygiene.py [--history] [FILE ...]

Checks every file of the repository (or the given files) for:

* access-token shapes (Google, Meta, Anthropic, OpenAI-style, GitHub, AWS, Slack, Hugging Face, private keys);
* e-mail addresses other than the project's own;
* absolute home-folder paths (``/Users/<name>``, ``/home/<name>``) and private tailnet host names;
* names on a private deny-list, when ``CITEFILM_PRIVATE_TERMS`` points at a file with one term per line. The list is
  never committed (not even hashed: short names can be guessed back from a hash);
* model names in the docs, skills and agent bodies (they describe the speed modes in words; model aliases live only
  in ``speed.py`` and the agents' front matter).

``--history`` also scans the diffs of every commit (not the authors: contributors' own addresses are fine). Exit code
1 when anything is found. Runs in pre-commit and in CI's lint job.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Iterable, Iterator, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SELF = Path(__file__).resolve()
# the project, the co-author trailer, and the sign-off on every Dependabot pull request
ALLOWED_EMAILS = frozenset({"helloweekendwright@gmail.com", "noreply@anthropic.com", "support@github.com"})
SKIP_DIRS = frozenset(
    {
        ".git",
        "node_modules",
        "__pycache__",
        ".pytest_cache",
        ".ruff_cache",
        ".mypy_cache",
        ".hypothesis",
        ".venv",
        "venv",
        "out",
        "build",
        "dist",
        ".uv-cache",
    }
)
TOKENS = {
    "Google API key": re.compile(r"AIza[0-9A-Za-z_\-]{35}"),
    "Google OAuth token": re.compile(r"\bya29\.[0-9A-Za-z_\-]{20,}|\b1//0[0-9A-Za-z_\-]{20,}"),
    "Google client secret": re.compile(r"GOCSPX-[0-9A-Za-z_\-]{20,}"),
    "Meta access token": re.compile(r"\bEAA[A-Za-z0-9]{30,}"),
    "Anthropic key": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    "OpenAI-style key": re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_\-]{32,}"),
    "GitHub token": re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}"),
    "AWS key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "Slack token": re.compile(r"\bxox[abprs]-[A-Za-z0-9-]{10,}"),
    "Hugging Face token": re.compile(r"\bhf_[A-Za-z0-9]{30,}"),
    "private key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "home folder path": re.compile(r"/(?:Users|home)/[a-z][A-Za-z0-9._-]+/"),
    "tailnet host": re.compile(r"\b[a-z0-9-]+\.[a-z0-9-]+\.ts\.net\b"),
}
EMAIL = re.compile(r"(?<![A-Za-z0-9._%+-])[A-Za-z0-9][A-Za-z0-9._%+-]*@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
MODEL_NAMES = re.compile(r"\b(?:opus|sonnet|haiku)\b|claude[- ]?\d", re.IGNORECASE)
MODEL_NAME_FILES = ("README.md", "AGENTS.md", "llms.txt", "docs/", "plugin/", "skills/", "agents/", "examples/")
"""Where model names must not appear (the speed modes are described in words there; ``skills/`` and ``agents/`` are
where the plugin lived before ``plugin/``, for the history scan)."""
AGENT_DIRS = ("plugin/agents/", "agents/")
"""Where agent files live (``agents/`` before the plugin moved to ``plugin/``, for the history scan)."""


def _words(text: str) -> list[str]:
    return re.sub(r"[^a-z0-9]+", " ", text.lower()).split()


def private_terms() -> frozenset[str]:
    """Return the normalised terms of the ``CITEFILM_PRIVATE_TERMS`` file (empty when it is not set)."""
    path = os.environ.get("CITEFILM_PRIVATE_TERMS")
    if not path or not Path(path).is_file():
        return frozenset()
    lines = (ln.strip() for ln in Path(path).read_text(encoding="utf-8").splitlines())
    return frozenset(" ".join(_words(t)) for t in lines if t and not t.startswith("#") and _words(t))


def term_hits(text: str, terms: frozenset[str]) -> set[str]:
    """Return the deny-listed terms that appear in ``text`` as whole word runs (case and punctuation ignored)."""
    if not terms:
        return set()
    tokens = _words(text)
    longest = max(len(t.split()) for t in terms)
    return {
        g
        for n in range(1, longest + 1)
        for i in range(len(tokens) - n + 1)
        if (g := " ".join(tokens[i : i + n])) in terms
    }


def readable(path: Path) -> tuple[str, bool]:
    """Return the text of a file and whether it is binary (then only its embedded printable strings)."""
    data = path.read_bytes()
    try:
        return data.decode("utf-8"), False
    except UnicodeDecodeError:
        return "\n".join(s.decode("latin-1") for s in re.findall(rb"[\x20-\x7e]{6,}", data)), True


def line_of(text: str, pos: int) -> int:
    """Return the 1-based line number of a character offset."""
    return text.count("\n", 0, pos) + 1


def _without_front_matter(text: str) -> str:
    """Blank out a Markdown file's front matter (agents name their model there), keeping the line numbers."""
    if not text.startswith("---\n"):
        return text
    end = text.find("\n---", 4)
    return text if end < 0 else "\n" * text.count("\n", 0, end) + text[end:]


def _plausible_address(found: str) -> bool:
    """Return whether an address found in binary data looks real (its domain is lowercase).

    Compressed image and video bytes hold random printable runs like ``d@7VB.iM``; addresses written by tools
    (metadata, licences) have a lowercase domain.
    """
    domain = found.rsplit("@", 1)[1]
    return domain == domain.lower()


def problems_in(text: str, rel: str, terms: frozenset[str], *, binary: bool = False) -> list[str]:
    """Return every finding in one text as ``file:line: what`` lines."""
    out: list[str] = []
    if rel != "scripts/check_hygiene.py":
        for name, rx in TOKENS.items():
            out += [f"{rel}:{line_of(text, m.start())}: {name}" for m in rx.finditer(text)]
        out += [
            f"{rel}:{line_of(text, m.start())}: e-mail {m.group(0)}"
            for m in EMAIL.finditer(text)
            if m.group(0).lower() not in ALLOWED_EMAILS and (not binary or _plausible_address(m.group(0)))
        ]
        if not binary and rel.startswith(MODEL_NAME_FILES) and rel.endswith((".md", ".txt")):
            docs = _without_front_matter(text) if rel.startswith(AGENT_DIRS) else text
            out += [
                f"{rel}:{line_of(docs, m.start())}: model name {m.group(0)!r} in the docs"
                for m in MODEL_NAMES.finditer(docs)
            ]
    out += [f"{rel}: private term on the deny-list" for _ in sorted(term_hits(text, terms))]
    return out


def _is_git_root(root: Path) -> bool:
    top = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--show-toplevel"], capture_output=True, text=True, check=False
    )
    return top.returncode == 0 and Path(top.stdout.strip()).resolve() == root.resolve()


def repo_files(root: Path) -> Iterator[Path]:
    """Yield every file git would commit (tracked or not ignored); without a git checkout of its own, every file."""
    if _is_git_root(root):
        git = subprocess.run(
            ["git", "-C", str(root), "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
            capture_output=True,
            text=True,
            check=True,
        )
        yield from (root / f for f in sorted(set(git.stdout.split("\0"))) if f)
        return
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.endswith(".egg-info"))
        for f in sorted(filenames):
            yield Path(dirpath) / f


def check_files(files: Iterable[Path], root: Path = ROOT) -> list[str]:
    """Check files; return the findings."""
    terms = private_terms()
    out: list[str] = []
    for f in files:
        if not f.is_file():
            continue
        text, binary = readable(f)
        rel = (
            f.resolve().relative_to(root.resolve()).as_posix()
            if f.resolve().is_relative_to(root.resolve())
            else f.as_posix()
        )
        out += problems_in(text, rel, terms, binary=binary)
    return out


def check_history(root: Path = ROOT) -> list[str]:
    """Check every commit's message and diff in the git history (not its author); return the findings."""
    log = subprocess.run(
        ["git", "-C", str(root), "log", "--all", "-p", "--format=commit %H%n%B"],
        capture_output=True,
        text=True,
        check=False,
    )
    if log.returncode != 0:
        return []
    terms = private_terms()
    out: list[str] = []
    for chunk in re.split(r"(?m)^diff --git ", log.stdout):
        name = chunk.split(" ", 1)[0].removeprefix("a/") if chunk.startswith("a/") else "commit"
        if name == "scripts/check_hygiene.py":
            continue
        # an agent's `model:` front-matter line names its model alias by design
        text = re.sub(r"(?m)^[+ -]model: .*$", "", chunk) if name.startswith(AGENT_DIRS) else chunk
        out += [f"history: {p}" for p in problems_in(text, name if name != "commit" else "history", terms)]
    return out


def main(argv: Sequence[str] | None = None) -> int:
    """Run the checks; print findings; return 1 when anything was found."""
    args = list(sys.argv[1:] if argv is None else argv)
    history = "--history" in args
    files = [Path(a) for a in args if a != "--history"]
    found = check_files(files or repo_files(ROOT))
    if history:
        found += check_history()
    for line in found:
        print(line)
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
