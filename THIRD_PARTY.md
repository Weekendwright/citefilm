# Third-party software and data

citefilm's own code is Apache-2.0 (see `LICENSE` and `NOTICE`). This file lists everything it bundles, installs or
calls, with licences. Nothing here is non-commercial.

## Bundled in this repository

| What | Where | Licence |
|---|---|---|
| Anton font | `src/citefilm/templates/common/fonts/Anton-Regular.ttf` | SIL Open Font License 1.1 (`OFL-Anton.txt`) |
| Montserrat font | `src/citefilm/templates/common/fonts/Montserrat-wght.ttf` | SIL Open Font License 1.1 (`OFL-Montserrat.txt`) |
| World map shapes | `src/citefilm/templates/map/world110.js` (made by `scripts/make_world.py`) | Natural Earth, public domain |

The fonts may be used, bundled and redistributed with the software; they may not be sold on their own.

## Installed with npm by `citefilm runtime install` (pinned in `src/citefilm/runtime/package-lock.json`, never copied into the repo)

| Package | Version | Licence | Used for |
|---|---|---|---|
| hyperframes | 0.9.19 | Apache-2.0 | renders each scene page to video in headless Chrome |
| three | 0.187.0 | MIT | the 3D scenes (copied into the render folder at render time) |

HyperFrames' own dependency tree (128 packages in the lock file) is MIT, Apache-2.0, ISC, BSD-2/3-Clause, 0BSD and
CC0-1.0, plus `sharp`'s optional prebuilt `libvips` binaries (LGPL-3.0-or-later, dynamically linked, installed by
npm for your platform). No animation library is needed: the scene pages draw every frame from the seek time
themselves.

## Installed by you

| Tool | Licence | Notes |
|---|---|---|
| Node.js 22+ | MIT | runs HyperFrames |
| Headless Chrome (downloaded by `citefilm runtime install`) | Chromium licence (BSD-3-Clause and others) | downloaded by HyperFrames |
| FFmpeg | LGPL-2.1+ or GPL-2+ depending on the build | joins scenes, mixes audio, writes chapters |
| Python 3.10+ | PSF | runs the tool |

## Python packages the tool depends on (installed by pip or uv)

| Package | Licence | Used for |
|---|---|---|
| PyYAML | MIT | reading specs and settings |
| pydantic, pydantic-core | MIT | validating specs and settings, generating the JSON Schema |
| annotated-types, typing-inspection | MIT | pydantic dependencies |
| typing-extensions | PSF-2.0 | pydantic dependency |

Development tools (pytest, pytest-cov, hypothesis, mypy, ruff, jsonschema, types-PyYAML) are used only to work on
the code and are not installed with the package.

Build tools (hatchling, MIT; hatch-fancy-pypi-readme, MIT, which points the README's images and links at GitHub for
the PyPI page) run only when the package is built and are not installed with it.

## Python extras (`pip install 'citefilm[...]'`)

| Extra | Packages | Licences |
|---|---|---|
| `mlx` (Apple Silicon) | mlx-audio, mlx, mlx-whisper | MIT |
| `kokoro` (any computer) | kokoro, PyTorch, soundfile | Apache-2.0, BSD-3-Clause, BSD-3-Clause |
| `whisper` (optional word clock) | faster-whisper, CTranslate2 | MIT |

Both voice backends use **misaki** (Apache-2.0) to turn English text into sounds. Its English extra installs
`phonemizer-fork` and `espeakng-loader` with **espeak-ng** (GPL-3.0) and `num2words` (LGPL-2.1). citefilm does not
bundle, import or modify them: they are installed by pip into your environment and run inside the separate voice
worker process. If you redistribute a bundle that includes them, their licences apply to that bundle.

## Models (downloaded on first use from Hugging Face)

| Model | Licence |
|---|---|
| Kokoro-82M (`hexgrad/Kokoro-82M`, or the `mlx-community/Kokoro-82M-bf16` conversion) | Apache-2.0 |
| Whisper large-v3-turbo / small.en (optional word clock) | MIT |

## Data in the examples

- **Mars Climate Orbiter** quotes the NASA Mars Climate Orbiter Mishap Investigation Board Phase I Report (1999) and
  NASA's mission page.
- **Point Nemo** quotes NOAA's National Ocean Service, NASA Earth Observatory, NASA's station facts and history pages,
  and NASA's International Space Station Transition Report (2022).
- **Gimli Glider** quotes short passages from the Final Report of the Board of Inquiry into the Air Canada 767
  incident at Gimli (Government of Canada, 1985) and a CBC Archives page, each with its source and page.

Works of the US government are not subject to copyright in the United States. The Gimli Glider spec quotes a few
sentences for the purpose of citation; it does not copy the report. The films in `docs/media/` (a preview clip and
three stills) were made by citefilm from these specs and are covered by the project's licence.
