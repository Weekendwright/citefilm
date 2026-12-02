# Command line

```
citefilm [--version] COMMAND [--json] [-v | -q] ...
```

Every command takes:

| Option | Meaning |
|---|---|
| `--json` | machine-readable output on stdout (one JSON object); log lines still go to stderr |
| `-v`, `--verbose` | more log lines |
| `-q`, `--quiet` | only warnings and errors |
| `--help` | the command's options and the exit codes |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | success |
| 1 | the command ran and found problems: fact-check errors, missing dependencies, a film that failed its checks |
| 2 | invalid input: a usage error, an invalid spec, an invalid setting |
| 3 | a required tool is missing or failed: FFmpeg, Node.js/HyperFrames, the voice or recogniser worker |
| 130 | interrupted (Ctrl-C) |

With `--json`, an error prints `{"ok": false, "error": {"type": "SpecError", "message": "...", "hint": "..."}}`.
Without it, the error and its fix go to stderr:

```
error: scene factor.visual.valu: unknown field (check the spelling; docs/spec.md lists every field)
  fix: see docs/spec.md, or validate in your editor with schema/spec.schema.json
```

## `citefilm build SPEC`

Renders a spec into `out/<slug>/` (or `--out DIR`).

| Option | Meaning |
|---|---|
| `--out DIR` | output folder (default `out/<slug>`) |
| `--speed fast\|balanced\|best` | speed mode for this build (default: the `speed` setting) |
| `--workers N` | scenes rendered at once, 1-16 |
| `--only ID,ID` | render only these scenes into `<out>/scenes/`; no film |
| `--words off\|auto\|required` | the second word clock (a recogniser); default from the speed mode |
| `--no-check` | render even when the fact check finds errors (drafts only) |

Output paths are stable: `<slug>.mp4`, `captions.srt`, `chapters.txt`, `sources.md`, `script.md`, `contact.jpg`,
`build.json` (and `scenes/` with `--only`). `--json` prints the build report (the same data as `build.json`):
`duration_s`, `word_clock`, `scenes` (per scene: `cached`, `wall_s`, `render_fps`), `captions` (see below),
`problems` (must be empty) and `outputs` (absolute paths).

`captions` measures the captions against the recogniser's clock (what a listener hears), when a recogniser ran:
`heard_words` ("matched/total"), `lag_ms` (`min` / `median` / `max` time from hearing a word to drawing it; never
below the 80 ms draw delay) and `unheard` (caption words the recogniser did not hear: listen to those, they may be
mispronounced). Without a recogniser all three are empty.

Before any work, `build` runs the fact check and stops with exit code 1 when it finds an error; `--no-check` renders
anyway (for drafts).

## `citefilm validate SPEC` (alias `check`)

Validates the spec against the schema (exit 2 with the field names when it is invalid), then runs the fact check
(exit 1 when it reports an `error`). `--json` prints `{"ok", "spec": {title, slug, scenes, words, estimate_s,
sources, facts}, "issues": [{level, where, message}]}`.

## `citefilm doctor`

Checks Python, FFmpeg, Node.js, HyperFrames and its Chrome, three.js, the voice backend, the optional recogniser and
espeak-ng, and the fonts. Exit 1 when something required is missing. `--json` prints `{"ok", "missing", "checks":
[{name, status, detail, fix}]}`; `status` is `ok`, `missing` or `optional`.

## `citefilm speed [MODE]`

Shows the speed mode, or sets it in `./citefilm.yaml`. See [settings.md](settings.md).

## `citefilm agents [--speed MODE]`

The helper-agent model per role under the speed mode. `--json` prints `{"speed", "agents": {role: alias or null}}`;
`null` means "no override: use the session's model". The plugin's skills read this.

## `citefilm runtime [install|path] [--no-browser]`

`install` sets up the render runtime: it copies the pinned npm manifest that ships with the package into the runtime
folder (the `runtime` setting, default `~/.local/share/citefilm/runtime`), runs `npm ci --ignore-scripts` there and
lets HyperFrames download its headless Chrome (skipped with `--no-browser` or when the `chrome` setting is set).
Run it once after installing or upgrading. `path` (the default) prints the folder and whether it is up to date;
`--json` prints `{"path", "current"}`.

## `citefilm schema [--output FILE]`

Prints the spec's JSON Schema (draft 2020-12), or writes it to FILE.

## Environment variables

Every setting can be given as `CITEFILM_<KEY>`, for example `CITEFILM_SPEED=fast` or `CITEFILM_WORKERS=2`. See
[settings.md](settings.md#settings).
