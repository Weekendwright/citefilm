# SPDX-License-Identifier: Apache-2.0
"""The ``visual`` block of a scene: fact cards, a world map, a 3D scene, or the closing sources card.

These models are the single source of truth for the scene vocabulary: they validate specs, and the published JSON
Schema (``schema/spec.schema.json``) is generated from them. Every ``at`` / ``*_at`` field takes seconds after the
scene start or a ``"@word"`` anchor (see :mod:`citefilm.anchors`). Text fields accept ``*word*`` to colour a word
with the theme's accent.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field

from .fields import At, Color, Country, LonLat, Model, Number, Seconds, TimedText
from .scene3d import Rebuild3DVisual

__all__ = ["MapVisual", "Visual"]


# ── cards ──────────────────────────────────────────────────────────────────────────────────────────────────────
class _Card(Model):
    type: Literal["card"]
    kicker: str | None = None
    """Small label above the card."""
    kicker_at: At | None = None


class TitleCard(_Card):
    """Big title; words rise in one by one from ``at``."""

    style: Literal["title"]
    text: str
    sub: str | None = None
    at: At | None = None
    sub_at: At | None = None


class NumberCard(_Card):
    """A number that counts up from ``from`` to ``value``."""

    style: Literal["number"]
    value: Number
    label: str
    prefix: str | None = None
    suffix: str | None = None
    decimals: Annotated[int, Field(ge=0, le=6)] | None = None
    """Decimal places shown; default: as written in ``value``."""
    from_: Number | None = Field(default=None, alias="from")
    """Where the count starts (default 0)."""
    at: At | None = None
    count_at: At | None = None
    """When the count starts (default: ``at``)."""
    count: Annotated[float, Field(gt=0, le=10)] | None = None
    """Seconds the count takes (default 1.2)."""
    label_at: At | None = None
    note: str | None = None
    note_at: At | None = None


class QuoteCard(_Card):
    """A verbatim quote whose words light up as they are read."""

    style: Literal["quote"]
    text: str
    source: str
    at: At | None = None
    read: Annotated[float, Field(gt=0, le=2)] | None = None
    """Seconds per word (default 0.16)."""


class ListItem(Model):
    """One row of a list card."""

    text: str
    at: At | None = None


class ListCard(_Card):
    """A numbered list; rows appear one by one (default every 0.9 s)."""

    style: Literal["list"]
    items: Annotated[list[str | ListItem], Field(min_length=1, max_length=6)]
    title: str | None = None


class CompareSide(Model):
    """One side of a compare card."""

    value: str | int | float
    label: str
    sub: str | None = None
    at: At | None = None


class CompareCard(_Card):
    """Two values side by side with a sign between them."""

    style: Literal["compare"]
    left: CompareSide
    right: CompareSide
    sign: str = "="
    """The sign between the sides; ``≠`` is drawn for fonts without the glyph."""
    sign_at: At | None = None
    at: At | None = None
    note: str | None = None
    note_at: At | None = None


class FactCard(_Card):
    """A one-line statement with an optional sub line."""

    style: Literal["fact"]
    text: str
    sub: str | None = None
    at: At | None = None
    sub_at: At | None = None


CardVisual = Annotated[
    TitleCard | NumberCard | QuoteCard | ListCard | CompareCard | FactCard, Field(discriminator="style")
]


# ── map ────────────────────────────────────────────────────────────────────────────────────────────────────────
class MapCamera(Model):
    """A camera key; the view eases from key to key."""

    center: LonLat
    at: At | None = None
    zoom: Annotated[float, Field(ge=1, le=40)] = 1.0
    """1 shows the whole world across the frame."""


class Highlight(Model):
    """A country filled with a colour."""

    country: Country
    at: At | None = None
    until: Seconds | None = None
    color: Color | None = None
    strength: Annotated[float, Field(ge=0, le=1)] | None = None
    """How strongly the colour is mixed in (default 0.45)."""


class Marker(Model):
    """A pulsing dot with a label."""

    point: LonLat
    label: str | None = None
    sub: str | None = None
    at: At | None = None
    until: Seconds | None = None
    side: Literal["right", "left"] | None = None


class Route(Model):
    """An arc drawn from one point to another over ``dur`` seconds."""

    from_: LonLat = Field(alias="from")
    to: LonLat
    at: At | None = None
    dur: Annotated[float, Field(gt=0, le=30)] | None = None
    label: str | None = None
    color: Color | None = None
    bend: Annotated[float, Field(ge=-1, le=1)] | None = None
    dashed: bool | None = None


class CountryLabel(Model):
    """A name over a country's label point."""

    country: Country
    text: str | None = None
    at: At | None = None
    until: Seconds | None = None


class MapVisual(Model):
    """An animated world map (Natural Earth 1:110m)."""

    type: Literal["map"]
    camera: list[MapCamera] = Field(default_factory=list)
    highlight: list[Highlight] = Field(default_factory=list)
    markers: list[Marker] = Field(default_factory=list)
    routes: list[Route] = Field(default_factory=list)
    labels: list[CountryLabel] = Field(default_factory=list)
    title: str | TimedText | None = None


class SourcesVisual(Model):
    """The closing card: every entry of the spec's ``sources``."""

    type: Literal["sources"]
    title: str | None = None
    """Heading (default 'Sources')."""


Visual = Annotated[CardVisual | MapVisual | Rebuild3DVisual | SourcesVisual, Field(discriminator="type")]
"""A scene's visual block, chosen by ``type``."""
