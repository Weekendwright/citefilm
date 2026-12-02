# The spec format

A film is one YAML file. `factfilm validate spec.yaml` validates it and runs the fact check;
`factfilm build spec.yaml` renders it. Unknown fields are errors, so a typo never passes silently.

Start every spec with a line that points your editor at the JSON Schema; editors with a YAML language server
(VS Code with the YAML extension, JetBrains IDEs, Neovim, Helix) then complete fields and underline mistakes. Inside
this repository use a relative path (as below); anywhere else use the published URL,
`# yaml-language-server: $schema=https://raw.githubusercontent.com/Weekendwright/factfilm/main/schema/spec.schema.json`,
or write a local copy with `factfilm schema --output spec.schema.json`.

```yaml
# yaml-language-server: $schema=../../schema/spec.schema.json
title: "The Unit Mix-Up That Lost a Mars Orbiter"   # required
slug: mars-climate-orbiter        # output name; default: the file name (the folder name for spec.yaml)
voice: {name: am_michael, speed: 1.05}
video: {width: 1920, height: 1080, fps: 30}   # even sizes, 128-3840 x 72-2160, 12-60 fps
captions: {style: pill, max_words: 4, position: bottom}
theme: {bg: "#0B1020", ink: "#F4F1EA", accent: "#FF6A3D", second: "#4FD1FF"}
length: {min: 60, max: 95}        # seconds; see "Planning the length"
end_hold: 1.0                     # seconds of picture after the last line
music: {file: my-music.mp3, level_db: -22}   # optional: your own file in the spec's folder, looped under the voice
description: "Two or three plain sentences for an upload description."
sources: [...]
facts: [...]
scenes: [...]
```

## Voice

Kokoro English voices: `a` = American, `b` = British English, then `f`/`m` and a name. For example `af_heart`,
`af_bella`, `af_nicole`, `am_michael`, `am_adam`, `am_eric`, `bf_emma`, `bf_isabella`, `bm_george`, `bm_lewis`.
`speed` 0.7-1.4.

## Captions

`style`: `pill` (dark rounded box that grows word by word), `box`, `plain` (shadowed text), `outline`, `off`.
`max_words` per line (1-8). A line also ends at a sentence end, a pause over 0.6 s, a scene change, or 32
characters; names (runs of capitalised words) are kept on one line when they fit.

## Planning the length

The voice speaks about **2.3 words per second** at `voice.speed: 1.0`, and every scene adds its pauses (`pre` 0.2 s
and `post` 0.4 s by default). So a 45-second film needs about 85-95 narration words; a 90-second film about 170-190.
`factfilm validate` prints its estimate ("about 83 s"). Validation fails when the estimate is more than 25 % outside
`length`, and the build reports a finished film outside `length` as a problem. Write the narration for the length
you want, then set `length` around it, not the other way round.

## Scenes

```yaml
scenes:
  - id: factor                          # a-z 0-9 _, 1-32 characters, unique
    chapter: The mix-up                 # optional: opens a chapter (the first scene must open one if any does)
    cite: [factor]                      # facts that back what the scene says and shows
    say: >
      So the navigation software underestimated the thrusters' push by a factor of {4.45.|four point four five.}
    pre: 0.2                            # silence before the line (s)
    post: 0.4                           # silence after it (s)
    hold: 0                             # minimum scene length (s)
    visual: {type: card, style: number, value: 4.45, prefix: "×", label: underestimated, count_at: "@4.45"}
```

### Narration markup

`{written|spoken}` shows one thing in the captions and lets the voice say another. Use it for every number, date,
symbol and abbreviation the voice might read wrongly: `{1999|nineteen ninety-nine}`, `{N·s|newton seconds}`,
`{10 to 14|ten to fourteen}`. A brace group is one caption word, however many words the voice says.

Punctuation glued to the braces belongs to both sides, so put it outside the braces:

| You write | Captions show | The voice says |
|---|---|---|
| `a factor of {4.45\|four point four five}.` | `a factor of 4.45.` | `a factor of four point four five.` |
| `({1999\|nineteen ninety-nine}),` | `(1999),` | `(nineteen ninety-nine),` |
| `{1.77\|one point seven seven} litres` | `1.77 litres` | `one point seven seven litres` |
| `{N·s\|newton seconds}` | `N·s` | `newton seconds` |

Punctuation inside the braces is fine too (`{4.45.|four point four five.}`), but then write it on both sides.

### Anchors: timing to the voice

Any `at` field, and any field ending in `_at` (`count_at`, `note_at`, `label_at`, `sub_at`, `kicker_at`,
`sign_at`), takes:

| Value | Meaning |
|---|---|
| `1.5` | 1.5 s after the scene starts |
| `"@factor"` | when the first caption word starting with "factor" is spoken |
| `"@mars#2"` | the second such word |
| `"@factor+0.5"` / `"@factor-0.2"` | with an offset in seconds |

Anchors match the written side of the markup and ignore case and punctuation: `{4.45.|four point four five.}` is
anchored with `"@4.45"`. `factfilm validate` reports anchors that match no word.

## Sources and facts

```yaml
sources:
  - id: mib
    title: "Mars Climate Orbiter Mishap Investigation Board: Phase I Report"
    publisher: NASA
    date: "1999-11-10"
    url: https://llis.nasa.gov/llis_lib/pdf/1009464main1_0641-mr.pdf
facts:
  - id: factor
    claim: The navigation software underestimated the thrusters' effect by a factor of 4.45.
    source: mib
    page: 16
    quote: "underestimated the effect on the spacecraft trajectory by a factor of 4.45"
```

| Fact field | |
|---|---|
| `id` | required; letters, digits, `_` and `-` |
| `claim` | required; the fact in plain words |
| `source` | required; the `id` of an entry in `sources` |
| `quote` | required in practice: the source's exact words (a fact without one is an error); copy, never paraphrase |
| `page` | optional; a number or text such as `"A-3"`; shown in `sources.md`, never checked |

How to find sources, read PDFs and choose page numbers: [sources.md](sources.md).

`factfilm validate` (and `factfilm build`, before it renders anything) reports:

- **error**: a number written with digits that a viewer reads (narration, chapter titles, card values as drawn,
  labels, tags, notes, readouts) that is not in the **quote** of a fact the scene cites (a number that is only in
  the author's `claim` does not count); a number in a scene that cites nothing; a fact without a quote; no sources.
- **note**: a source no fact uses; a fact no scene cites.

`factfilm build` stops with exit code 1 on any error (`--no-check` renders a draft anyway).

`validate` never opens a source: it does not check that a quote appears in its source or supports its claim.
Single-digit counts and numbers spelled out in words are not checked either. The `fact-check` skill (or you) does
that by reading the sources.

## Output

`out/<slug>/`: `<slug>.mp4` (H.264 + AAC, loudness normalised to -14 LUFS, chapters embedded), `captions.srt`,
`chapters.txt`, `sources.md`, `script.md`, `contact.jpg` (one frame per scene, taken 2 s after the scene's last
reveal, so counts and labels have finished), `build.json` (timings, render speed per scene, caption-sync numbers). Caches live in `out/<slug>/.cache/` unless the `cache` setting points elsewhere.
