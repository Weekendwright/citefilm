# Speed modes and settings

## Speed modes

One setting trades speed and cost against quality, for the Claude Code helper agents and for the render.

| | fast | balanced (default) | best |
|---|---|---|---|
| research and fact checks | a quicker, cheaper model | your session's model | the strongest model |
| writing the script | a quicker, cheaper model | your session's model | the strongest model |
| planning scenes | the quickest model | a quicker model | your session's model |
| checking the render | the quickest model | the quickest model | a quicker model |
| render size | half (a draft) | full | full |
| caption word clocks | voice model only | both, when a recogniser is installed | both, required |

```bash
citefilm speed             # show
citefilm speed fast        # set for this folder (writes ./citefilm.yaml)
citefilm agents --json     # the helper model per role, read by the skills
```

The agent files carry the balanced choice, so the helpers work without any setting. The skills read
`citefilm agents --json` and pass the model it names when they start a helper; `null` means "use the model of the
session you are in".

## Parallel rendering

Each scene is rendered by its own headless Chrome; `--workers N` (or the `workers` setting) sets how many run at
once. The default is a quarter of your CPU cores, between 1 and 4. Each worker needs about 0.5-1.5 GB of memory.
Finished scenes are cached by a hash of their data, the templates and the render settings, so unchanged scenes are
never rendered twice. Narration lines and word clocks are cached the same way.

## Settings

Built-in defaults < `~/.config/citefilm/config.yaml` (or `$XDG_CONFIG_HOME/citefilm/config.yaml`) <
`./citefilm.yaml` < environment variables (`CITEFILM_<KEY>`) < command-line flags. An invalid value stops the
command with exit code 2 and names the setting and where it came from. A `citefilm.yaml` in the working folder may come with someone else's
project, so it can only set `speed`, `workers`, `voice_backend`, `words_backend` and `gpu`; the keys that point at
programs, folders or models are read only from the user file and the environment.

| key | default | meaning |
|---|---|---|
| `speed` | `balanced` | fast, balanced or best |
| `workers` | CPU cores / 4 (1-4) | scenes rendered at once (1-16) |
| `cache` | `<out>/.cache` | where renders, narration and word times are cached |
| `voice_backend` | `auto` | `mlx` (Apple Silicon), `kokoro` (PyTorch) or `auto` |
| `voice_python` | this Python | a Python with the voice backend, if it lives in another environment |
| `words_backend` | `auto` | `mlx`, `faster-whisper`, `auto` or `off` |
| `words_python` | this Python | a Python with the recogniser |
| `words_model` | backend default | recogniser model name |
| `runtime` | `$XDG_DATA_HOME/citefilm/runtime` (`~/.local/share/...`) | where `citefilm runtime install` puts HyperFrames and three.js |
| `hyperframes` | the runtime's | path to `hyperframes.mjs`, to use another HyperFrames install |
| `three` | the runtime's | path to the three.js package folder |
| `chrome` | HyperFrames' own | a headless Chrome to use instead |
| `gpu` | `auto` | GPU for 3D scenes: `auto` (on for macOS), `on`, `off` |
| `hf_home` | HyperFrames' default | where HyperFrames keeps its config and cache |
