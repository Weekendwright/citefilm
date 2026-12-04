# SPDX-License-Identifier: Apache-2.0
"""scripts/check_hygiene.py finds token shapes, foreign e-mails, home paths, deny-listed terms and model names.

The scan of the repository itself runs in pre-commit and CI's lint job (``make lint``), not here: a fork or an
unpacked sdist should be able to run the tests.
"""

from __future__ import annotations

import subprocess

from scripts import check_hygiene as hygiene


def test_finds_token_shapes_emails_paths_and_model_names():
    key = "AKIA" + "Q" * 16  # built at run time so this file holds no token shape
    mail, home = "someone" + "@example.org", "/Us" + "ers/someone/x"
    text = f"x = '{key}'\nmail {mail}\nsee {home}\nuse the {'son' + 'net'} model\n"
    found = hygiene.problems_in(text, "docs/x.md", frozenset())
    assert "docs/x.md:1: AWS key" in found
    assert any(f"e-mail {mail}" in f for f in found)
    assert any("home folder path" in f for f in found)
    assert any("model name" in f for f in found)


def test_allowed_places():
    assert hygiene.problems_in("write to helloweekendwright@gmail.com", "README.md", frozenset()) == []
    model = "son" + "net"
    assert hygiene.problems_in(f"model: {model}", "src/citefilm/speed.py", frozenset()) == []
    assert hygiene.problems_in(f"the {'op' + 'us'} audio codec", "src/citefilm/x.py", frozenset()) == []
    agent = f"---\nname: x\nmodel: {model}\n---\nbody\n"
    for where in ("plugin/agents/x.md", "agents/x.md"):  # agents/ is where they lived before the move
        assert hygiene.problems_in(agent, where, frozenset()) == []
        assert hygiene.problems_in(agent + model, where, frozenset())
    assert hygiene.problems_in(f"runs on {model}", "plugin/skills/x/SKILL.md", frozenset())


def test_private_terms_file(monkeypatch, tmp_path):
    assert hygiene.private_terms() == frozenset()
    terms = tmp_path / "terms.txt"
    terms.write_text("# comment\nSecret Project\n\nacme\n")
    monkeypatch.setenv("CITEFILM_PRIVATE_TERMS", str(terms))
    loaded = hygiene.private_terms()
    assert loaded == {"secret project", "acme"}
    assert hygiene.term_hits("the SECRET-project files", loaded) == {"secret project"}
    assert not hygiene.term_hits("a secret about projects", loaded)
    assert hygiene.problems_in("Acme, 2026", "x.md", loaded) == ["x.md: private term on the deny-list"]


def test_files_and_exit_codes(tmp_path, capsys):
    clean = tmp_path / "a.md"
    clean.write_text("nothing here\n")
    assert hygiene.main([str(clean)]) == 0
    mail = "someone" + "@example.org"
    clean.write_text(f"mail {mail}\n")
    assert hygiene.main([str(clean)]) == 1
    assert mail in capsys.readouterr().out
    binary = tmp_path / "b.bin"
    binary.write_bytes(b"\x00\xff" + mail.encode() + b"\x00")
    assert hygiene.check_files([binary], tmp_path)


def test_compressed_bytes_that_only_look_like_an_address_are_not_flagged():
    # Video and image data hold random printable runs that look like an address; a real one has a lowercase domain.
    noise = "d" + "@7VB.iM"
    assert hygiene.problems_in(f"xx {noise} yy", "docs/media/a.webp", frozenset(), binary=True) == []
    real = "someone" + "@example.org"
    assert hygiene.problems_in(f"xx {real} yy", "docs/media/a.webp", frozenset(), binary=True)
    assert hygiene.problems_in(noise, "notes.md", frozenset())


def test_repo_files_lists_what_git_would_commit():
    files = {p.name for p in hygiene.repo_files(hygiene.ROOT)}
    assert "pyproject.toml" in files
    assert ".venv" not in {p.parts[len(hygiene.ROOT.parts)] for p in hygiene.repo_files(hygiene.ROOT)}


def test_history_scan(tmp_path):
    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-C", str(tmp_path), "-c", "user.name=t", "-c", "user.email=t" + "@example.org", *args],
            check=True,
            capture_output=True,
        )

    git("init", "-q")
    (tmp_path / "agents").mkdir()
    model = "hai" + "ku"
    (tmp_path / "agents" / "a.md").write_text(f"---\nname: a\nmodel: {model}\n---\nbody\n")
    git("add", ".")
    git("commit", "-q", "-m", "add an agent")
    assert hygiene.check_history(tmp_path) == []  # front matter may name the model; the author e-mail is fine
    (tmp_path / "README.md").write_text(f"uses {model}\n")
    git("add", ".")
    git("commit", "-q", "-m", "docs")
    assert any("model name" in f for f in hygiene.check_history(tmp_path))
