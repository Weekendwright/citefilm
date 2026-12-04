# citefilm plugin for Claude Code

Explainer videos where every number on screen is quoted from a source. This plugin lets Claude Code make one from a
topic: it finds primary sources, builds a fact table with the exact quote behind each fact, writes the narration,
plans map, fact-card and 3D scenes, checks every claim, and renders a narrated MP4 on your own computer with a local
voice and captions synced word by word.

The plugin drives the [citefilm](https://github.com/Weekendwright/citefilm) command-line tool, which does the
rendering. The plugin itself holds only instructions (skills and helper agents); it uses your Claude Code session
for research and writing, and the tool needs no account or API key.

## Install the plugin

In Claude Code 2.1.275 or later, one line adds the marketplace and the plugin:

```text
/plugin install citefilm-video --marketplace Weekendwright/citefilm
```

In earlier versions, add the marketplace first:

```text
/plugin marketplace add Weekendwright/citefilm
/plugin install citefilm-video@citefilm
```

## Before you use it

Install the citefilm tool, by following the
[install section of the citefilm README](https://github.com/Weekendwright/citefilm#install-in-3-commands). It needs
an Apple Silicon Mac or Linux and these tools, each from its own install page:

- [uv](https://docs.astral.sh/uv/getting-started/installation/), which also provides Python 3.11 to 3.13;
- [Node.js](https://nodejs.org/en/download) 22 or newer, for the render runtime;
- [FFmpeg](https://ffmpeg.org/download.html), to join the scenes and the narration.

The tool's `doctor` command names anything still missing. The skills run it first and stop until it is clean; they
never install software on their own.

## What you can ask

Ask in plain words, for example:

```text
Make a 60-second explainer about the first transatlantic telegraph cable (1858), from primary sources.
```

Skills:

- **make-explainer**: a whole film from a topic, from research to the rendered MP4.
- **fact-check**: checks that every number on screen is in a cited quote, that each quote is in its source, and that
  the narration says no more than the sources do.
- **add-scene**: adds or changes one scene: an animated world map, a fact card or a schematic 3D shot.
- **render**: previews single scenes, renders the film, sets the speed mode and checks the result.

Helper agents: **researcher** (sources and the fact table), **scriptwriter** (the narration), **scene-planner** (the
visuals of each scene) and **render-qa** (checks the rendered film). Each one gets only the tools its job needs.

## Speed modes

The tool's speed setting (fast, balanced or best) picks the model of each helper agent and the render quality, so a
quick draft and a careful final cut use the same skills.

## Data and network

- Your specs, scripts, narration and videos stay on your computer. citefilm has no account, no server of its own and
  no telemetry.
- The researcher agent reads the sources for your topic with Claude Code's own web search and web fetch tools.
- The citefilm tool that the skills run downloads its open-source voice model, speech recogniser and renderer the
  first time it needs them (from Hugging Face and npm).
- Details: [PRIVACY.md](https://github.com/Weekendwright/citefilm/blob/main/PRIVACY.md).

## Learn more

- [citefilm README](https://github.com/Weekendwright/citefilm#readme): example films, requirements, limits and FAQ.
- [Spec format](https://github.com/Weekendwright/citefilm/blob/main/docs/spec.md) and
  [scene types](https://github.com/Weekendwright/citefilm/blob/main/docs/scenes.md): what a film is made of.
- [Finding and quoting sources](https://github.com/Weekendwright/citefilm/blob/main/docs/sources.md).
- [Issues](https://github.com/Weekendwright/citefilm/issues) and the
  [security policy](https://github.com/Weekendwright/citefilm/blob/main/SECURITY.md).

## Licence

Apache-2.0: see [LICENSE](LICENSE).
