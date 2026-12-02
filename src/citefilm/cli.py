# SPDX-License-Identifier: Apache-2.0
"""The command line. Run ``<name> --help`` or ``<name> COMMAND --help``.

Every command takes ``--json`` (machine-readable output on stdout), ``-v`` (more log lines) and ``-q`` (warnings
and errors only). Log lines go to stderr. Exit codes are listed in :class:`ExitCode`.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from enum import IntEnum
from pathlib import Path
from typing import NoReturn

from . import __version__, doctor, factcheck, runtime
from . import speed as speedmod
from .build import build
from .config import load_settings, save_project_setting
from .errors import CitefilmError, ConfigError, FactCheckError, SpecError
from .jsontypes import JSONObject, JSONValue
from .names import PROJECT_NAME
from .schema import schema_text
from .spec import load_spec

__all__ = ["ExitCode", "main"]

log = logging.getLogger(__name__)


class ExitCode(IntEnum):
    """Exit codes of every command."""

    OK = 0
    """Success."""
    PROBLEMS = 1
    """The command ran and found problems: fact-check errors, missing dependencies, a film that failed its checks."""
    INVALID = 2
    """Invalid input: a usage error, an invalid spec, or an invalid setting."""
    TOOL = 3
    """A required tool is missing or failed: FFmpeg, Node.js/HyperFrames, the voice or recogniser worker."""
    INTERRUPTED = 130
    """Stopped with Ctrl-C."""


EPILOG = f"""exit codes:
  0    success
  1    problems found (fact-check errors, missing dependencies, film checks)
  2    invalid input (usage, spec, settings)
  3    a required tool is missing or failed
  130  interrupted

docs: docs/cli.md, docs/spec.md; `{PROJECT_NAME} schema` prints the spec's JSON Schema."""


def _emit(args: argparse.Namespace, data: JSONValue, text: str) -> None:
    """Print ``data`` as JSON with ``--json``, else ``text``."""
    print(json.dumps(data, ensure_ascii=False, indent=None) if args.json else text)


# ── commands ───────────────────────────────────────────────────────────────────────────────────────────────────
def cmd_build(args: argparse.Namespace) -> ExitCode:
    """Render a spec into a film."""
    settings = load_settings(workers=args.workers)
    only = [x.strip() for x in args.only.split(",") if x.strip()] if args.only else None
    report = build(
        Path(args.spec),
        out_dir=Path(args.out) if args.out else None,
        settings=settings,
        speed=args.speed,
        only=only,
        words=args.words,
        check=not args.no_check,
    )
    text = "\n".join([*(f"problem: {p}" for p in report.problems), f"film: {report.outputs.get('film', '-')}"])
    _emit(args, report.to_json(), text)
    return ExitCode.PROBLEMS if report.problems else ExitCode.OK


def cmd_validate(args: argparse.Namespace) -> ExitCode:
    """Validate a spec against the schema, then run the fact checks."""
    spec = load_spec(args.spec)
    issues = factcheck.check(spec)
    ok = not any(i.level == "error" for i in issues)
    summary: JSONObject = {
        "title": spec.title,
        "slug": spec.slug,
        "scenes": len(spec.scenes),
        "words": spec.words,
        "estimate_s": round(spec.estimate_seconds(), 1),
        "sources": len(spec.sources),
        "facts": len(spec.facts),
    }
    text = (
        f"{spec.title}: {len(spec.scenes)} scenes, {spec.words} words, about {spec.estimate_seconds():.0f} s, "
        f"{len(spec.sources)} source(s), {len(spec.facts)} fact(s)\n{factcheck.report(issues)}"
    )
    _emit(args, {"ok": ok, "spec": summary, "issues": [asdict(i) for i in issues]}, text)
    return ExitCode.OK if ok else ExitCode.PROBLEMS


def cmd_doctor(args: argparse.Namespace) -> ExitCode:
    """Check every dependency and print how to install what is missing."""
    results = doctor.checks(load_settings())
    gone = doctor.missing(results)
    mark = {"ok": "ok ", "missing": "XX ", "optional": "-- "}
    width = max(len(c.name) for c in results)
    rows: list[str] = []
    for c in results:
        rows.append(f"{mark[c.status]} {c.name.ljust(width)}  {c.detail}")
        if c.fix and c.status != "ok":
            rows.append(f"    {' ' * width}  -> {c.fix}")
    rows.append("\nready to render" if not gone else f"\nmissing: {', '.join(gone)}")
    _emit(args, {"ok": not gone, "missing": list(gone), "checks": [asdict(c) for c in results]}, "\n".join(rows))
    return ExitCode.PROBLEMS if gone else ExitCode.OK


def cmd_speed(args: argparse.Namespace) -> ExitCode:
    """Show the speed mode, or set it for this folder."""
    saved = None
    if args.mode:
        saved = save_project_setting("speed", speedmod.check_mode(args.mode))
    mode = speedmod.check_mode(args.mode or load_settings().speed)
    preset = speedmod.render_preset(mode)
    text = (f"saved speed: {mode} in {saved}\n" if saved else "") + speedmod.describe(mode)
    _emit(args, {"speed": mode, "saved": str(saved) if saved else None, "render": asdict(preset)}, text)
    return ExitCode.OK


def cmd_agents(args: argparse.Namespace) -> ExitCode:
    """Show the model of each helper agent under the speed mode (``null`` = the session's model)."""
    mode = speedmod.check_mode(args.speed or load_settings().speed)
    models = speedmod.agent_models(mode)
    rows = [f"speed: {mode}"] + [
        f"  {role:14s} {what}: {models[role] or 'session model'}" for role, what in speedmod.ROLES.items()
    ]
    agents: JSONObject = dict(models.items())
    _emit(args, {"speed": mode, "agents": agents}, "\n".join(rows))
    return ExitCode.OK


def cmd_runtime(args: argparse.Namespace) -> ExitCode:
    """Install the render runtime (HyperFrames + three.js, pinned), or show where it lives."""
    settings = load_settings()
    folder = (
        runtime.install(settings, browser=not args.no_browser)
        if args.action == "install"
        else (runtime.runtime_dir(settings))
    )
    current = runtime.is_current(settings)
    text = f"{folder} ({'installed' if current else f'not installed or out of date: {runtime.INSTALL_HINT}'})"
    _emit(args, {"path": str(folder), "current": current}, text)
    return ExitCode.OK


def cmd_schema(args: argparse.Namespace) -> ExitCode:
    """Print the spec's JSON Schema, or write it to a file."""
    text = schema_text()
    if args.output:
        Path(args.output).write_text(text, encoding="utf-8")
        log.info("wrote %s", args.output)
    else:
        sys.stdout.write(text)
    return ExitCode.OK


# ── parser ─────────────────────────────────────────────────────────────────────────────────────────────────────
class _Parser(argparse.ArgumentParser):
    """An argument parser whose usage errors follow ``--json`` (a JSON error object on stdout, exit code 2)."""

    json_errors = False

    def error(self, message: str) -> NoReturn:
        if self.json_errors:
            error: JSONObject = {"type": "UsageError", "message": message, "hint": f"see `{self.prog} --help`"}
            sys.stdout.write(json.dumps({"ok": False, "error": error}) + "\n")
            raise SystemExit(int(ExitCode.INVALID))
        super().error(message)


def _parser(*, json_errors: bool = False) -> argparse.ArgumentParser:
    _Parser.json_errors = json_errors
    common = _Parser(add_help=False)
    common.add_argument("--json", action="store_true", help="machine-readable output on stdout")
    noise = common.add_mutually_exclusive_group()
    noise.add_argument("-v", "--verbose", action="store_true", help="more log lines (on stderr)")
    noise.add_argument("-q", "--quiet", action="store_true", help="only warnings and errors")

    ap = _Parser(
        prog=PROJECT_NAME,
        description="Sourced explainer videos from a YAML spec.",
        epilog=EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--version", action="version", version=f"{PROJECT_NAME} {__version__}")
    sub = ap.add_subparsers(dest="command", required=True, metavar="COMMAND")

    def add(
        name: str, fn: Callable[[argparse.Namespace], ExitCode], helptext: str, aliases: Sequence[str] = ()
    ) -> argparse.ArgumentParser:
        p = sub.add_parser(
            name,
            parents=[common],
            help=helptext,
            description=fn.__doc__,
            aliases=list(aliases),
            epilog=EPILOG,
            formatter_class=argparse.RawDescriptionHelpFormatter,
        )
        p.set_defaults(fn=fn)
        return p

    b = add("build", cmd_build, "render a spec into a film (out/<slug>/<slug>.mp4)")
    b.add_argument("spec", help="the spec file (YAML)")
    b.add_argument("--out", metavar="DIR", help="output folder (default: out/<slug>)")
    b.add_argument("--speed", choices=speedmod.MODES, help="speed mode for this build")
    b.add_argument("--workers", type=int, metavar="N", help="scenes rendered at once (1-16)")
    b.add_argument("--only", metavar="IDS", help="render only these scene ids (comma separated); no film")
    b.add_argument("--words", choices=("off", "auto", "required"), help="the second word clock (a recogniser)")
    b.add_argument("--no-check", action="store_true", help="render even when the fact check finds errors (drafts only)")
    v = add("validate", cmd_validate, "validate a spec (schema + fact check)", aliases=["check"])
    v.add_argument("spec", help="the spec file (YAML)")
    add("doctor", cmd_doctor, "check the dependencies and print how to install what is missing")
    s = add("speed", cmd_speed, "show the speed mode, or set it for this folder")
    s.add_argument("mode", nargs="?", choices=speedmod.MODES, help="set this mode in ./" + PROJECT_NAME + ".yaml")
    g = add("agents", cmd_agents, "helper-agent model per role under the speed mode")
    g.add_argument("--speed", choices=speedmod.MODES, help="show this mode instead of the current one")
    r = add("runtime", cmd_runtime, "install the render runtime (HyperFrames + three.js), or show its folder")
    r.add_argument("action", nargs="?", choices=("install", "path"), default="path", help="default: path")
    r.add_argument("--no-browser", action="store_true", help="skip the download of HyperFrames' headless Chrome")
    o = add("schema", cmd_schema, "print the spec's JSON Schema")
    o.add_argument("--output", metavar="FILE", help="write it to FILE instead of stdout")
    return ap


def _logging(args: argparse.Namespace) -> None:
    level = logging.DEBUG if args.verbose else logging.WARNING if args.quiet else logging.INFO
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%H:%M:%S"))
    root = logging.getLogger(PROJECT_NAME)
    root.handlers[:] = [handler]
    root.setLevel(level)
    root.propagate = False


def _fail(args: argparse.Namespace, e: CitefilmError, code: ExitCode) -> ExitCode:
    if getattr(args, "json", False):
        _emit(args, {"ok": False, "error": {"type": type(e).__name__, "message": e.message, "hint": e.hint}}, "")
    else:
        sys.stderr.write(f"error: {e.message}\n" + (f"  fix: {e.hint}\n" if e.hint else ""))
    return code


def _exit_code(e: CitefilmError) -> ExitCode:
    if isinstance(e, FactCheckError):
        return ExitCode.PROBLEMS
    if isinstance(e, (SpecError, ConfigError)):
        return ExitCode.INVALID
    return ExitCode.TOOL  # DependencyError, ToolError and any other deliberate error


def main(argv: Sequence[str] | None = None) -> int:
    """Run the command line and return its exit code."""
    argv = list(sys.argv[1:] if argv is None else argv)
    args = _parser(json_errors="--json" in argv).parse_args(argv)
    _logging(args)
    try:
        return int(args.fn(args))
    except CitefilmError as e:
        return int(_fail(args, e, _exit_code(e)))
    except OSError as e:  # a file or folder the command had to read or write
        where = f" ({e.filename})" if e.filename else ""
        error = CitefilmError(f"{e.strerror or e}{where}", hint="check the path and permissions")
        return int(_fail(args, error, ExitCode.TOOL))
    except KeyboardInterrupt:
        sys.stderr.write("interrupted\n")
        return int(ExitCode.INTERRUPTED)


if __name__ == "__main__":
    sys.exit(main())
