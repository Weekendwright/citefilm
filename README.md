# factfilm

**Turn a topic into a narrated explainer video on your own computer, with every number on screen backed by a quoted
source.**

[![CI](https://github.com/Weekendwright/factfilm/actions/workflows/ci.yml/badge.svg)](https://github.com/Weekendwright/factfilm/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
![Python 3.10-3.13](https://img.shields.io/badge/python-3.10%E2%80%933.13-blue.svg)

![One frame from each scene of the example film](examples/mars-climate-orbiter/preview.jpg)

*The example film: why NASA lost the Mars Climate Orbiter in 1999, told from the investigation board's report
(89 s, 10 scenes, 5 chapters). Its spec is [`examples/mars-climate-orbiter/spec.yaml`](examples/mars-climate-orbiter/spec.yaml).*

## Quickstart

Needs [uv](https://docs.astral.sh/uv/), Node.js 22+, FFmpeg and `make`, on an Apple Silicon Mac or Linux
(see [Requirements](#requirements-and-speed)).

```bash
git clone https://github.com/Weekendwright/factfilm && cd factfilm
make setup                                                         # Python env + voice, render runtime, headless Chrome
uv run factfilm build examples/mars-climate-orbiter/spec.yaml      # → out/mars-climate-orbiter/mars-climate-orbiter.mp4
```

`make setup` installs the Python environment with a voice backend, runs `factfilm runtime install` (the pinned
HyperFrames and three.js, plus a headless Chrome) and ends with `factfilm doctor`, which lists anything still missing
and the command that installs it. The first build downloads the voice model (a few hundred MB). The package is not
on PyPI yet; until it is, install from a clone as above.

## How it works

```mermaid
flowchart LR
    spec["spec.yaml<br/>scenes · narration<br/>sources · facts"] --> check{"validate<br/>schema + fact check"}
    check --> voice["narrator<br/>Kokoro, local"]
    voice --> clocks["word clocks<br/>voice model + optional recogniser"]
    clocks --> plan["timeline + captions<br/>(pure functions)"]
    plan --> scenes["scene renderer<br/>HyperFrames, parallel, cached"]
    scenes --> film["FFmpeg<br/>join · loudness · chapters"]
    film --> out["out/&lt;slug&gt;/<br/>mp4 · srt · chapters · sources · contact sheet"]
```

A film is one YAML file. Each scene has a narration line and a visual. The voice speaks every line locally, the
word times decide when each caption word and each on-screen reveal appears, and every scene is rendered as its own
short video by a headless browser, then joined into one MP4.

## What you get

- **A film from one file.** Scenes, narration, sources and facts live in `spec.yaml`. The same spec renders the same
  film every time.
- **Local narration.** Kokoro (Apache-2.0) runs on your machine: through MLX on Apple Silicon, through PyTorch on the
  CPU everywhere else. No API key, no upload.
- **Captions that never run ahead of the voice.** Word times come from the voice model and, when installed, a speech
  recogniser listening to the finished audio. A word appears when the later of the two says it was spoken.
- **Scene types:** fact cards (title, number, quote, list, compare, fact), an animated world map (camera moves,
  countries, markers, routes) and schematic 3D scenes (planets, spacecraft, aircraft, paths, rings, labels, readouts).
- **Sourced by design.** Every number on screen must appear in the exact quote of a fact the scene cites:
  `factfilm validate` reports it and `factfilm build` refuses to render it. Every film ships with `sources.md`,
  `chapters.txt` and `captions.srt`.
- **Fast re-renders.** Scenes render in parallel and are cached: change one scene and only that scene renders again.
- **Editor support.** A JSON Schema ([`schema/spec.schema.json`](schema/spec.schema.json)) gives autocomplete and
  inline errors in any editor with a YAML language server.
- **A Claude Code plugin** with skills for the whole job (topic → research → script → scenes → fact check → render)
  and four helper agents whose speed you choose.

## Use it from Claude Code

After `make setup`, put the clone's `factfilm` on your PATH (it keeps using the locked environment), then add the
plugin:

```bash
ln -s "$PWD/.venv/bin/factfilm" ~/.local/bin/factfilm      # any folder on your PATH
claude plugin marketplace add Weekendwright/factfilm         # in a session: /plugin marketplace add Weekendwright/factfilm
claude plugin install factfilm@factfilm                      # in a session: /plugin install factfilm@factfilm
```

Then ask: *"Make a 60-second explainer about the Gimli Glider fuel error."* The `make-explainer` skill researches
primary sources, builds a fact table with exact quotes, writes the script, plans the scenes, fact-checks the spec and
renders the film. The other skills are `fact-check`, `add-scene` and `render`.

### Speed modes

One setting trades speed and cost against quality, for the helper agents and for the render:

- **fast**: quicker, cheaper helper models; a half-size draft render; voice-model word times only.
- **balanced** (default): your session's model for research and writing, a quicker one for mechanical steps; full
  size; both word clocks when a recogniser is installed.
- **best**: the strongest models for research and writing; full size; both word clocks required.

```bash
factfilm speed fast        # set it for this folder; `factfilm speed` shows the current mode
```

## The spec at a glance

```yaml
# yaml-language-server: $schema=../../schema/spec.schema.json
title: "The Unit Mix-Up That Lost a Mars Orbiter"
voice: {name: am_michael, speed: 1.05}
sources:
  - {id: mib, title: "Mars Climate Orbiter Mishap Investigation Board: Phase I Report", url: "https://llis.nasa.gov/..."}
facts:
  - id: factor
    claim: The navigation software underestimated the thrusters' effect by a factor of 4.45.
    source: mib
    quote: "underestimated the effect on the spacecraft trajectory by a factor of 4.45"
scenes:
  - id: factor
    cite: [factor]
    say: So the software underestimated the thrusters' push by a factor of {4.45.|four point four five.}
    visual: {type: card, style: number, value: 4.45, prefix: "×", label: underestimated, count_at: "@4.45"}
```

`{written|spoken}` shows one thing in the captions and lets the voice say another. `"@4.45"` starts the count when
that word is spoken. Full reference: [docs/spec.md](docs/spec.md) and [docs/scenes.md](docs/scenes.md).

## Command line

| Command | What it does |
|---|---|
| `factfilm build SPEC` | render a film into `out/<slug>/` (`--only ids` for single scenes, `--speed`, `--workers N`) |
| `factfilm validate SPEC` | check the spec against the schema, then run the fact check |
| `factfilm doctor` | check every dependency and print how to install what is missing |
| `factfilm speed [MODE]` | show or set the speed mode for this folder |
| `factfilm agents` | the helper-agent model per role under the speed mode |
| `factfilm runtime install` | install the pinned render runtime (HyperFrames, three.js, headless Chrome) |
| `factfilm schema` | print the spec's JSON Schema |

Every command takes `--json` for machine-readable output, `-v` and `-q`. Exit codes: 0 success, 1 problems found,
2 invalid input, 3 a tool is missing or failed. Details: [docs/cli.md](docs/cli.md).

## Requirements and speed

| | |
|---|---|
| OS | macOS on Apple Silicon, or Linux (x86-64 or ARM64). Windows through WSL may work but is not tested. Intel Macs can validate specs, but no supported voice backend runs there. |
| Python | 3.10-3.13 for the tool (uv installs it). The voice needs 3.11-3.13 on Apple Silicon (MLX) or 3.10-3.12 on Linux (Kokoro on PyTorch); `make setup` uses 3.12. With another Python, point the `voice_python` setting at an environment that has a voice backend. |
| Other | Node.js 22+, FFmpeg; HyperFrames downloads its own headless Chrome |
| Memory | about 0.5-1.5 GB per parallel render worker (default: a quarter of your CPU cores, at most 4) |
| Disk | a few hundred MB for the voice model; 0.5-1.6 GB more for the optional recogniser |

On an Apple Silicon laptop the 89-second example renders at 1920x1080 in about a minute with 4 workers. On a CPU-only
Linux machine expect several minutes. 3D scenes are the slowest.

## Limits

- English narration only (Kokoro's American and British English voices).
- Narration runs on Apple Silicon Macs and Linux only (see Requirements).
- The scene vocabulary is fixed: cards, a world map and simple 3D shapes. 3D scenes are schematic, not realistic.
- The world map is Natural Earth 1:110m, so very small countries and islands are missing.
- The mechanical fact check covers numbers written with digits: each must appear in the quote of a cited fact, and
  the build refuses to render otherwise. It never opens the sources: whether a quote really appears in its source,
  spelled-out numbers and wording are checked by the `fact-check` skill and by you.
- No music is bundled. You can add your own file (see [docs/spec.md](docs/spec.md)).

## FAQ

**Does it need an API key or an internet connection?** The CLI does not. After the first downloads (voice model,
headless Chrome) it renders offline. The Claude Code plugin uses your Claude Code session for research and writing.

**Can I use the films commercially?** The code is Apache-2.0 and Kokoro's weights are Apache-2.0. The facts and quotes
come from your sources: check their terms. See [THIRD_PARTY.md](THIRD_PARTY.md) for every dependency's licence.

**Can I add a scene type?** Yes: [AGENTS.md](AGENTS.md#add-a-scene-type) walks through it (a model, a template, a test).

**Why does a scene render again after I only changed its narration?** The scene's timing changed, so its picture
changed. Scenes whose narration and visual did not change come from the cache.

## Docs

- [Spec format](docs/spec.md) · [Scene types](docs/scenes.md) · [Finding and quoting sources](docs/sources.md) ·
  [Command line](docs/cli.md) · [Speed modes and settings](docs/settings.md)
- [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [Changelog](CHANGELOG.md) ·
  [Code of conduct](CODE_OF_CONDUCT.md)

## Licence

Apache-2.0 ([LICENSE](LICENSE), [NOTICE](NOTICE)). Fonts: SIL Open Font License. Map data: Natural Earth (public
domain). Third-party licences: [THIRD_PARTY.md](THIRD_PARTY.md). If you use factfilm in research, see
[CITATION.cff](CITATION.cff). Built with Claude Code.
