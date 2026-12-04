---
name: add-scene
description: Add or change one scene of a citefilm spec - an animated world map (camera moves, highlighted countries, markers, routes), a fact card (title, number, quote, list, compare, fact), or a "rebuilt in 3D" scene (planets, spacecraft, aircraft, paths, rings, pinned tags, readouts). Use when the user wants a map, a card or a 3D shot in their film, or wants to change what a scene shows.
---

# Add a map, a fact card or a 3D scene

The field reference with examples is [Scene types](https://github.com/Weekendwright/citefilm/blob/main/docs/scenes.md)
in the citefilm repository. The installed CLI prints the spec's JSON Schema, with every field of the version the user
has; unknown fields are errors:

```bash
citefilm schema
```

- A scene is `{id, say, cite, visual, chapter?}`. `visual.type` is `card`, `map`, `rebuild3d` or `sources`.
- Time things to the voice: `"@word"` (when that word of the scene's narration is spoken), `"@word#2"` (its second
  time), `"@word+0.5"` (half a second later), or plain seconds. Fields ending in `_at` (`count_at`, `note_at`...)
  take the same values. Anchors match the written side of `{written|spoken}`, so a number is anchored by its digits:
  `"@4.45"`.
- Every number on screen needs a cited fact (`citefilm validate` enforces it).

## Fact card

```yaml
visual: {type: card, style: number, value: 4.45, prefix: "×", from: 1, count_at: "@factor",
         label: underestimated, note: "one pound of force = *4.45* newtons"}
```

Styles: `title` (text, sub, kicker), `number` (value, prefix, suffix, from, count_at, label, note), `quote` (text,
source), `list` (title, items with an optional `at`), `compare` (left/right `{value, label, sub}`, `sign`), `fact`
(text, sub, kicker). `*word*` colours a word with the accent.

## Map

```yaml
visual:
  type: map
  camera: [{at: 0, center: [-40, 30], zoom: 1.4}, {at: 2, center: [-108, 37], zoom: 5}]
  highlight: [{country: USA, at: 0.6}]
  markers: [{point: [-104.99, 39.74], label: "Denver, Colorado", sub: "spacecraft team", at: "@Denver"}]
  routes: [{from: [-104.99, 39.74], to: [-118.14, 34.15], at: "@Pasadena", dur: 1.4, label: "data"}]
```

Points are `[longitude, latitude]`; countries are ISO 3166 alpha-3 codes; zoom 1 shows the whole world.

## 3D

```yaml
visual:
  type: rebuild3d
  note: Not to scale
  objects:
    - {kind: stars}
    - {id: mars, kind: planet, radius: 10, color: "#C1532B", atmosphere: {thickness: 1}}
    - {id: route, kind: path, points: [[0, -30, 0], [12, -5, 0], [13, 0, 0]], draw: {at: 0.5, dur: 2}}
    - {id: probe, kind: probe, scale: 0.9, follow: {path: route, keys: [{at: 0, u: 0}, {at: 8, u: 1}]}}
  camera: [{at: 0, target: probe, offset: [12, -14, 22]}, {at: 8, pos: [30, -10, 30], look: [8, -3, 0]}]
  tags: [{anchor: probe, text: Orbiter, at: "@orbit"}]
  readouts: [{label: Altitude, suffix: " km", steps: [{at: 0, value: 226}, {at: "@110", value: 110}]}]
```

Kinds: planet, probe, plane, box, cylinder, sphere, ring, path, grid, stars, label. A schematic view must say so in
`note`.

## After editing

Check the spec, then render only the changed scene as a fast draft:

```bash
citefilm validate spec.yaml
citefilm build spec.yaml --only SCENE_ID --speed fast
```

Then look at one frame of that scene before rendering the whole film. The scene clip is
`out/SLUG/scenes/NN-SCENE_ID.mp4`; this saves the frame at 2 seconds next to it:

```bash
ffmpeg -v error -ss 2 -i out/SLUG/scenes/NN-SCENE_ID.mp4 -frames:v 1 out/SLUG/scenes/SCENE_ID.png
```
