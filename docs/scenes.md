# Scene types

Every scene has a `visual` with a `type`: `card`, `map`, `rebuild3d` or `sources`. The models in
`src/citefilm/visuals.py` define every field; `schema/spec.schema.json` is generated from them. Unknown fields are
errors. All `at` / `*_at` fields take
seconds or `"@word"` anchors (see [spec.md](spec.md#anchors-timing-to-the-voice)). Text fields accept `*word*` to
colour a word with the accent. Every scene also gets captions, a chapter chip when it opens a chapter, and a short
fade from the background colour (the first scene cuts in, the last one fades out).

## card

Every card needs a `style`; all take `kicker` (a small label above) and `kicker_at`.

| style | fields |
|---|---|
| `title` | `text`, `sub`, `kicker`; words rise in one by one from `at` |
| `number` | `value` (number), `prefix`, `suffix`, `decimals`, `label`, `note`, `from` (count start, default 0), `count_at`, `count` (seconds, default 1.2) |
| `quote` | `text`, `source`; words light up from `at` at `read` seconds per word (default 0.16) |
| `list` | `title`, `items`: strings or `{text, at}` (default: one every 0.9 s) |
| `compare` | `left` and `right`: `{value, label, sub, at}`; `sign` (default `=`; `≠` is drawn for fonts without it), `note` |
| `fact` | `text`, `sub`, `kicker` |

`decimals` defaults to the decimals written in `value` (`value: 4.45` shows two), so you rarely need it. Set it to
show more or fewer: `{style: number, value: 1.5, decimals: 2}` counts up to `1.50`.

```yaml
visual: {type: card, style: number, value: 22300, suffix: " kg", label: fuel needed, count_at: "@22,300"}
```

```yaml
visual: {type: card, style: compare, sign: "≠",
         left: {value: "N·s", label: Required, sub: newton-seconds, at: "@interface"},
         right: {value: "lbf·s", label: Delivered, sub: pound-seconds, at: "@file"}}
```

## map

An equirectangular world map (Natural Earth 1:110m). Points are `[longitude, latitude]`.

| field | meaning |
|---|---|
| `camera` | `[{at, center: [lon, lat], zoom}]`; zoom 1 = the whole world across the frame; moves ease from key to key |
| `highlight` | `[{country, at, until, color, strength}]`; [ISO 3166 alpha-3](https://en.wikipedia.org/wiki/ISO_3166-1_alpha-3) codes (`USA`, `CAN`, `JPN`), checked against the map; strength 0-1 (default 0.45) |
| `markers` | `[{point, label, sub, at, until, side: right\|left}]`; a pulsing dot with a label |
| `routes` | `[{from, to, at, dur, label, color, bend, dashed}]`; an arc drawn over `dur` seconds |
| `labels` | `[{country, text, at, until}]`; a name over the country's label point |
| `title` | `{text, at, until}` |

The camera keeps drifting slightly, so a held view never freezes.

## rebuild3d

A three.js scene. Units are yours; say so when sizes or distances are exaggerated: `note: "Not to scale"`.

**objects** (each may have `id`, `pos`, `rot` in degrees, `scale`, `color`, `opacity`, `at` / `until` to fade in or
out, `fade` (seconds), `spin` in degrees per second, `tag_lift`, `follow: {path, keys: [{at, u}], orient}` to ride
along a `path` object, `u` from 0 to 1):

| kind | fields |
|---|---|
| `planet` | `radius`, `color`, `color2`, `seed`, `caps`, `atmosphere: {color, thickness, opacity}` |
| `probe` | a small spacecraft: `panels` (1 or 2), `panel_color`, `heat: {at, dur}` (glows hot) |
| `plane` | a small airliner, nose along +z (with `follow`, it flies nose first along the path) |
| `box`, `cylinder`, `sphere` | `size: [x, y, z]` / `radius`, `height` / `radius` |
| `ring` | `radius`, `axis` (x, y, z), `width`, `dashed`, `dashes`, `segments`, `draw: {at, dur}` |
| `path` | `points: [[x, y, z], ...]` (a smooth curve through them), `width`, `dashed`, `dashes`, `segments`, `draw: {at, dur}` |
| `grid` | `size`, `divisions` |
| `stars` | `count`, `radius`, `seed`, `size` |
| `label` | an invisible point to pin a tag to |

**camera** (at least one key): `[{at, pos, look, fov}]`, or `{at, target: <object id>, offset: [x, y, z], look_offset,
fov}` to follow a moving object. Each key has either `pos` or `target`.

**tags**: `[{anchor: <object id> | [x, y, z], text, sub, at, until, hot, dx, dy}]`; a label with a leader line to
the 3D point (`dx`/`dy` in pixels at 1080p).

**readouts**: `[{label, steps: [{at, value, count}], decimals, prefix, suffix, at, until, hot}]`; a number in the
top-right corner that counts from step to step.

Also: `heading: {text, at, until}`, `note`, `sun: [x, y, z]`, `bloom` (0-1.5), `exposure`, `background`.

## sources

A closing card listing every entry of the spec's `sources` (title, publisher, date, site). Optional `title`
(default "Sources").
