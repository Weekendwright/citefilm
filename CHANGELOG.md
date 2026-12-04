# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

### Added
- A one-page project website, `docs/index.html`, served by GitHub Pages from `docs/`.
- README badges for PyPI and the Product Hunt launch.
- `make openai-plugin` packages the plugin for OpenAI's plugin directory (ChatGPT and Codex) as
  `dist/citefilm-openai-plugin.zip`. The build converts a copy of `plugin/`: the four helper agents become skills,
  wording that names one host product or its tools is rewritten in neutral terms, and a Codex manifest is added
  (desktop only, because the skills run the local tool). It checks the ZIP against the directory's published
  requirements and, when the codex CLI is installed, loads it in a throwaway Codex home to confirm every skill is
  listed. `plugin/` stays the single source.
- `PRIVACY.md`: what stays on your computer and when citefilm uses the network. The plugin manifest now names
  its documentation, support and privacy links. It also covers the plugin in ChatGPT and Codex.

### Changed
- Plugin 0.1.2. The plugin icon moved out of `plugin/` to `docs/media/plugin-icon.png`: the Claude plugin directory's automatic
  review refuses images it cannot check inside a plugin from an unverified organization.
- The plugin installs as `citefilm-video` (display name "citefilm video"): the Claude plugin directory reads plain
  "citefilm" as a look-alike of another listing. The tool, the package and the marketplace keep the name citefilm.
  Install with `/plugin install citefilm-video@citefilm`.
- Code scanning now runs only through GitHub's CodeQL default setup, which the organisation enables for its public
  repositories. The repository's own CodeQL workflow is removed: with both active, GitHub refused the workflow's
  results and marked every push as failing.
- The Claude Code plugin moved to `plugin/` for the Claude plugin directory (plugin version 0.1.1). The folder holds
  only the manifest, the icon, the skills, the agents, a README and the licence; the repository root is now only the
  marketplace, so `/plugin marketplace add Weekendwright/citefilm` installs it as before. From a clone, run
  `claude --plugin-dir ./plugin`. The skills link to the docs and examples on GitHub, use `citefilm schema` for the
  field list, and send the user to the install guide instead of naming install commands.
- Requires Python 3.11 or newer (3.10 reached end of life in October 2026; a patched dependency needs 3.11).

### Security
- The render runtime pins `undici` 7.30.3 (advisories fixed in 7.30.1+, pulled in by HyperFrames); `filelock` updated to a patched release.

## [0.1.0] - 2026-12-03

### Added

- `citefilm build`: a YAML spec becomes an MP4 with local Kokoro narration, word-synced captions, chapters,
  loudness normalisation, `captions.srt`, `chapters.txt`, `sources.md`, `script.md`, a contact sheet and `build.json`.
- Scene types: fact cards (title, number, quote, list, compare, fact), an animated world map and schematic 3D scenes,
  rendered by HyperFrames in parallel with a render cache.
- Two word clocks (voice model and an optional recogniser); a caption word is drawn only after both say it was
  spoken.
- `citefilm validate`: schema validation plus a mechanical fact check (every number on screen must be in the quote of a
  cited fact); `citefilm build` runs the same check first and stops on errors (`--no-check` for drafts).
- Caption sync measured against the recogniser in `build.json` (`heard_words`, `lag_ms`, `unheard`).
- `citefilm runtime install`: the pinned render runtime (HyperFrames, three.js, headless Chrome) in a user folder,
  for clones and pip installs alike.
- `citefilm doctor`, `speed`, `agents` and `schema`; `--json` output and documented exit codes on every command.
- A JSON Schema for the spec (`schema/spec.schema.json`), generated from the models.
- Claude Code plugin: skills `make-explainer`, `fact-check`, `add-scene`, `render`; agents `researcher`,
  `scriptwriter`, `scene-planner`, `render-qa`; speed modes fast / balanced / best.
- Three example films with READMEs: the Mars Climate Orbiter (NASA Mishap Investigation Board report, 1999), the
  Gimli Glider (Canadian Board of Inquiry report, 1985) and Point Nemo (NOAA and NASA). A test keeps every example
  valid and fact-checked.
- README preview clip and example stills (`docs/media/`); the PyPI page shows them through absolute links.
- Release workflow: builds, tests the wheel and the sdist in clean environments, and publishes to PyPI with trusted
  publishing when a GitHub release is published.

### Fixed

- The fact check reads bare decimals such as `.8` as `0.8`.
- Caption sync: numbers the recogniser splits (`1` + `.77`) and British or American spellings (`litres`, `liters`)
  still count as heard.
- Quote cards in the contact sheet are shot after the last word lights up.
- `*a few words*` in a card colours every word between the stars, not only the first.
- The 3D airliner flies nose first along a `follow` path.

[Unreleased]: https://github.com/Weekendwright/citefilm/compare/v0.1.0...HEAD
[0.1.0]: https://github.com/Weekendwright/citefilm/releases/tag/v0.1.0
