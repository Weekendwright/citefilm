# SPDX-License-Identifier: Apache-2.0
"""The film spec: one YAML file in, a validated :class:`Spec` out.

The models below (with :mod:`factfilm.visuals`) are the single source of truth for the format: they validate specs
and generate the published JSON Schema (:mod:`factfilm.schema`). Checks that need the whole spec (references
between ids, anchors, the length estimate) run in :func:`parse_spec` after the models.

Pure module: no I/O except :func:`load_spec` reading the file.
"""

from __future__ import annotations

import datetime as dt
import re
from collections import Counter
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Annotated, Literal

import yaml
from pydantic import (
    Field,
    PrivateAttr,
    StringConstraints,
    ValidationError,
    ValidationInfo,
    field_validator,
    model_validator,
)

from .anchors import iter_at_values, matches, parse_anchor
from .errors import SpecError
from .fields import Color, Model
from .jsontypes import JSONObject
from .markup import Unit, parse_say
from .validation import MAX_ERRORS, format_errors
from .visuals import MapVisual, Visual

__all__ = ["WORDS_PER_SECOND", "Fact", "Scene", "Source", "Spec", "load_spec", "parse_spec"]

WORDS_PER_SECOND = 2.3
"""Speaking rate of the voice at speed 1.0, a planning estimate."""
MAX_SCENE_WORDS = 80

Id = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]


def default_slug(path: Path) -> str:
    """Return the slug a spec file gets when it sets none: its name, or its folder's name for ``spec.yaml``.

    Example:
        >>> default_slug(Path("films/Gimli_Glider/spec.yaml")), default_slug(Path("My Film.yaml"))
        ('gimli-glider', 'my-film')
    """
    name = path.parent.name if path.stem.lower() == "spec" else path.stem
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:61]


class Voice(Model):
    """The narrator: a Kokoro English voice."""

    name: Annotated[str, StringConstraints(pattern=r"^[ab][fm]_[a-z]+$")] = "af_heart"
    """``a`` = American, ``b`` = British English, then ``f``/``m`` and a name: af_heart, am_michael, bf_emma..."""
    speed: Annotated[float, Field(ge=0.7, le=1.4)] = 1.0

    @property
    def lang(self) -> Literal["a", "b"]:
        """Kokoro language code: ``a`` (American English) or ``b`` (British English)."""
        return "b" if self.name.startswith("b") else "a"


class Video(Model):
    """Picture size and frame rate of the finished film."""

    width: Annotated[int, Field(ge=128, le=3840, multiple_of=2)] = 1920
    height: Annotated[int, Field(ge=72, le=2160, multiple_of=2)] = 1080
    fps: Annotated[int, Field(ge=12, le=60)] = 30


class Captions(Model):
    """Word-by-word captions."""

    style: Literal["pill", "box", "plain", "outline", "off"] = "pill"
    max_words: Annotated[int, Field(ge=1, le=8)] = 4
    """Words per caption line at most."""
    position: Literal["bottom", "top"] = "bottom"


class Theme(Model):
    """Colours of every scene."""

    bg: Color = "#0B1020"
    ink: Color = "#F4F1EA"
    accent: Color = "#FF6A3D"
    second: Color = "#4FD1FF"


class Length(Model):
    """The intended film length in seconds: validation fails when the script is far off, the build reports it."""

    min: Annotated[float, Field(ge=5, le=3600)] = 20
    max: Annotated[float, Field(ge=5, le=3600)] = 900

    @model_validator(mode="after")
    def _ordered(self) -> Length:
        if self.min > self.max:
            raise ValueError(f"length.min ({self.min:g}) is above length.max ({self.max:g})")
        return self


class Music(Model):
    """Your own music file, looped quietly under the voice."""

    file: Annotated[str, StringConstraints(min_length=1)]
    """An audio file inside the spec's folder (mp3, wav, m4a, aac, flac, ogg)."""
    level_db: Annotated[float, Field(ge=-40, le=-6)] = -22.0


class Source(Model):
    """A document the facts are quoted from."""

    id: Id
    title: Annotated[str, StringConstraints(min_length=1)]
    url: Annotated[str, StringConstraints(pattern=r"^https?://\S+$")]
    publisher: str | None = None
    date: str | None = None
    """Publication date as written, e.g. 1999-11-10."""

    @field_validator("date", mode="before")
    @classmethod
    def _date_text(cls, v: object) -> object:
        return v.isoformat() if isinstance(v, dt.date) else v


class Fact(Model):
    """One claim, backed by an exact quote from a source."""

    id: Id
    claim: Annotated[str, StringConstraints(min_length=1)]
    source: Id
    """The ``id`` of an entry in ``sources``."""
    quote: str | None = None
    """The source's exact words."""
    page: int | str | None = None


class Scene(Model):
    """One narration line and what is on screen while it is spoken."""

    id: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]{1,32}$")]
    say: Annotated[str, StringConstraints(min_length=1)]
    """Narration; ``{written|spoken}`` shows one thing and lets the voice say another."""
    visual: Visual
    chapter: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=70)] | None = None
    """This scene opens a chapter with this title."""
    cite: list[Id] = Field(default_factory=list)
    """Ids of the facts that back what this scene says and shows."""
    pre: Annotated[float, Field(ge=0, le=3)] = 0.2
    """Silence before the line, in seconds."""
    post: Annotated[float, Field(ge=0, le=4)] = 0.4
    """Silence after the line, in seconds."""
    hold: Annotated[float, Field(ge=0, le=30)] = 0.0
    """Minimum scene length, in seconds."""

    @field_validator("cite", mode="before")
    @classmethod
    def _one_or_many(cls, v: object) -> object:
        return [v] if isinstance(v, str) else v

    @field_validator("say")
    @classmethod
    def _markup(cls, v: str) -> str:
        units = parse_say(v)
        if len(units) > MAX_SCENE_WORDS:
            raise ValueError(f"{len(units)} words; split the scene ({MAX_SCENE_WORDS} words at most)")
        return v.strip()

    @cached_property
    def units(self) -> list[Unit]:
        """Caption units of the narration."""
        return parse_say(self.say)

    @cached_property
    def visual_data(self) -> JSONObject:
        """The visual block as plain JSON, as written in the spec (defaults are left to the templates)."""
        data: JSONObject = self.visual.model_dump(mode="json", by_alias=True, exclude_unset=True)
        return data

    @property
    def spoken_words(self) -> list[str]:
        """Every word the voice says, in order."""
        return [w for u in self.units for w in u.spoken]


class Spec(Model):
    """A whole film."""

    title: Annotated[str, StringConstraints(min_length=1, max_length=200)]
    slug: Annotated[str, StringConstraints(pattern=r"^[a-z0-9][a-z0-9-]{1,60}$")]
    """Output name (lowercase, dashes); default: the file name, or the folder name for ``spec.yaml``."""
    voice: Voice = Field(default_factory=Voice)
    video: Video = Field(default_factory=Video)
    captions: Captions = Field(default_factory=Captions)
    theme: Theme = Field(default_factory=Theme)
    length: Length = Field(default_factory=Length)
    music: Music | None = None
    end_hold: Annotated[float, Field(ge=0, le=6)] = 1.0
    """Seconds of picture after the last line."""
    description: str = ""
    """Two or three plain sentences for an upload description."""
    sources: list[Source] = Field(default_factory=list)
    facts: list[Fact] = Field(default_factory=list)
    scenes: Annotated[list[Scene], Field(min_length=2)]

    _path: Path | None = PrivateAttr(default=None)

    @model_validator(mode="before")
    @classmethod
    def _default_slug(cls, data: object, info: ValidationInfo) -> object:
        path = (info.context or {}).get("path")
        if isinstance(data, dict) and not data.get("slug") and isinstance(path, Path):
            slug = default_slug(path)
            return {**data, "slug": slug} if slug else data
        return data

    @property
    def path(self) -> Path | None:
        """The file the spec was loaded from, if any."""
        return self._path

    @property
    def words(self) -> int:
        """Caption words in the whole film."""
        return sum(len(s.units) for s in self.scenes)

    def estimate_seconds(self) -> float:
        """Estimate the film length before any audio exists (speech + pauses)."""
        rate = WORDS_PER_SECOND * self.voice.speed
        return sum(max(len(s.spoken_words) / rate + s.pre + s.post, s.hold) for s in self.scenes) + self.end_hold

    def fact(self, fact_id: str) -> Fact | None:
        """Return the fact with this id, or ``None``."""
        return next((f for f in self.facts if f.id == fact_id), None)


# ── whole-spec checks ──────────────────────────────────────────────────────────────────────────────────────────
def _duplicates(ids: list[str]) -> list[str]:
    return sorted(i for i, n in Counter(ids).items() if n > 1)


def anchor_problems(spec: Spec) -> list[str]:
    """List every ``@word`` anchor that matches no caption word of its own scene."""
    out: list[str] = []
    for sc in spec.scenes:
        words = [u.display for u in sc.units]
        for where, value in iter_at_values(sc.visual_data):
            if not isinstance(value, str):
                continue
            anchor = parse_anchor(value)
            if matches(anchor, words) < anchor.nth:
                out.append(f"scene {sc.id}: visual.{where} {value!r} matches no word of the narration")
    return out


def reference_problems(spec: Spec) -> list[str]:
    """List broken links between ids: duplicates, unknown sources, uncited facts, chapters."""
    out: list[str] = []
    for kind, ids in (
        ("scene", [s.id for s in spec.scenes]),
        ("source", [s.id for s in spec.sources]),
        ("fact", [f.id for f in spec.facts]),
    ):
        out += [f"duplicate {kind} id {d!r}" for d in _duplicates(ids)]
    source_ids = {s.id for s in spec.sources}
    out += [
        f"fact {f.id}: source {f.source!r} is not the id of an entry in `sources`"
        for f in spec.facts
        if f.source not in source_ids
    ]
    fact_ids = {f.id for f in spec.facts}
    out += [
        f"scene {s.id}: cite {c!r} is not the id of an entry in `facts`"
        for s in spec.scenes
        for c in s.cite
        if c not in fact_ids
    ]
    if any(s.chapter for s in spec.scenes) and not spec.scenes[0].chapter:
        out.append(f"scene {spec.scenes[0].id}: with chapters, the first scene must open one (chapters start at 0:00)")
    return out


@lru_cache(maxsize=1)
def map_countries() -> frozenset[str]:
    """Return the ISO 3166 alpha-3 codes of the countries on the bundled world map."""
    data = (Path(__file__).resolve().parent / "templates" / "map" / "world110.js").read_text(encoding="utf-8")
    return frozenset(re.findall(r'"id":"([A-Z]{3})"', data))


def country_problems(spec: Spec) -> list[str]:
    """List map highlights and labels whose country code is not on the bundled 1:110m world map."""
    known = map_countries()
    out: list[str] = []
    for sc in spec.scenes:
        if isinstance(sc.visual, MapVisual):
            codes = [h.country for h in sc.visual.highlight] + [lb.country for lb in sc.visual.labels]
            out += [
                f"scene {sc.id}: country {c!r} is not on the world map (ISO 3166 alpha-3 codes; very small "
                "countries are not on the 1:110m map)"
                for c in codes
                if c not in known
            ]
    return out


def _check_whole(spec: Spec) -> None:
    problems = reference_problems(spec) + anchor_problems(spec) + country_problems(spec)
    if problems:
        raise SpecError("; ".join(problems[:MAX_ERRORS]), hint="fix the ids and anchors named above")
    est, lo, hi = spec.estimate_seconds(), spec.length.min, spec.length.max
    if est > hi * 1.25 or est < lo * 0.75:
        raise SpecError(
            f"the script is about {est:.0f} s long, the spec asks for {lo:.0f}-{hi:.0f} s",
            hint="cut or add narration, or change `length`",
        )


# ── entry points ───────────────────────────────────────────────────────────────────────────────────────────────
def parse_spec(data: object, path: Path | None = None) -> Spec:
    """Validate a spec given as data (e.g. parsed YAML).

    Args:
        data: The spec mapping.
        path: The file it came from; sets the default slug and the base folder for ``music.file``.

    Returns:
        The validated spec.

    Raises:
        SpecError: The spec is invalid; the message lists the fields to fix.
    """
    if not isinstance(data, dict):
        raise SpecError("the spec must be a mapping of fields", hint="start from examples/*/spec.yaml")
    try:
        spec = Spec.model_validate(data, context={"path": path})
    except ValidationError as e:
        raise SpecError(
            format_errors(e, data), hint="see docs/spec.md, or validate in your editor with schema/spec.schema.json"
        ) from None
    spec._path = path
    _check_whole(spec)
    return spec


def load_spec(path: str | Path) -> Spec:
    """Read and validate a spec file.

    Args:
        path: A YAML file.

    Raises:
        SpecError: The file cannot be read, is not YAML, or is not a valid spec.
    """
    p = Path(path)
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except yaml.YAMLError as e:
        raise SpecError(f"{p.name} is not valid YAML: {e}") from None
    except OSError as e:
        raise SpecError(f"cannot read {p}: {e.strerror}", hint="check the path") from None
    return parse_spec(data, p.resolve())
