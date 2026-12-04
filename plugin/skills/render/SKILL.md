---
name: render
description: Render a citefilm spec into a finished MP4 (narration, word-synced captions, chapters, sources list, contact sheet), preview single scenes, change the speed mode, and check the result. Use when the user asks to render, build, preview or re-render a film or a scene, or to make rendering faster or higher quality.
---

# Render a film

## Before the first render

```bash
citefilm doctor
```

Every `XX` line must be fixed first: show those lines to the user (each names what is missing and how to get it)
and wait until they are fixed. Do not install anything yourself. The recogniser (the second word clock) and
espeak-ng are optional (`--` lines).

## Speed modes

`citefilm speed` shows the mode; `citefilm speed fast`, `citefilm speed balanced` or `citefilm speed best` sets it for
this folder.

- **fast**: quicker, cheaper helper models; a half-size draft render; voice-model word times only.
- **balanced** (default): the session's model for research and writing, a quicker one for mechanical steps;
  full size; both word clocks when a recogniser is installed.
- **best**: the strongest models for research and writing; full size; both word clocks required.

## Preview a few scenes, then render everything

Render two scenes as a fast draft (into `out/SLUG/scenes/`), then the whole film with its JSON report:

```bash
citefilm build spec.yaml --only intro,map1 --speed fast
citefilm build spec.yaml --json
```

Scenes render in parallel (`--workers N`; each worker is one headless Chrome, about 0.5-1.5 GB of memory).
Unchanged scenes and narration lines come from the cache, so a build after a small edit only redoes what changed.

Exit codes: 0 done, 1 the fact check found errors (nothing rendered) or the film failed a check (see `problems`),
2 invalid spec or setting, 3 a tool is missing or failed (the message says how to fix it). `--no-check` renders a
draft despite fact-check errors; never hand such a draft over as finished.

## Check the result (agent: `render-qa`)

Get its model from `citefilm agents --json` (`null` = no override). Ask it to read `out/SLUG/build.json`, look at
`out/SLUG/contact.jpg` and report:

- `problems` in build.json (must be empty), and `captions.unheard` and `captions.lag_ms` (words the recogniser
  missed, and how far captions trail the voice);
- the film length against the spec's `length`;
- any scene with empty space, cut-off text, overlapping labels or a blank frame.

Fix what it finds in the spec (or ask the user), re-render the affected scenes with `--only`, then the film.

## Output

`out/SLUG/SLUG.mp4` plus `captions.srt`, `chapters.txt`, `sources.md`, `script.md`, `contact.jpg` and
`build.json`. Tell the user the path, the length and the render time.
