# SPDX-License-Identifier: Apache-2.0
"""The ``rebuild3d`` scene: objects, camera keys, tags and readouts of a three.js scene.

The scene is drawn as a pure function of time. Units are the spec's own; say "Not to scale" in ``note`` when sizes or
distances are exaggerated.
"""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, model_validator

from .fields import XYZ, At, Color, Model, Number, ObjectId, Seconds, TimedText

__all__ = ["Object3D", "Rebuild3DVisual"]


class Draw(Model):
    """Draws a line over ``dur`` seconds from ``at``."""

    at: At | None = None
    dur: Annotated[float, Field(gt=0, le=60)] | None = None


class Atmosphere(Model):
    """A glow around a planet."""

    color: Color | None = None
    thickness: Annotated[float, Field(ge=0, le=10)] | None = None
    opacity: Annotated[float, Field(ge=0, le=1)] | None = None


class FollowKey(Model):
    """Position ``u`` (0 = start, 1 = end) along a path at time ``at``."""

    at: At | None = None
    u: Annotated[float, Field(ge=0, le=1)]


class Follow(Model):
    """Makes an object ride along a ``path`` object."""

    path: ObjectId
    keys: Annotated[list[FollowKey], Field(min_length=1)]
    orient: bool | None = None
    """Turn the object along the path (default true)."""


class _Object(Model):
    id: ObjectId | None = None
    pos: XYZ | None = None
    rot: XYZ | None = None
    """Rotation in degrees."""
    scale: Annotated[float, Field(gt=0)] | None = None
    color: Color | None = None
    opacity: Annotated[float, Field(ge=0, le=1)] | None = None
    at: At | None = None
    """When it fades in."""
    until: Seconds | None = None
    fade: Annotated[float, Field(ge=0, le=10)] | None = None
    """Fade time in seconds (default 0.5)."""
    spin: float | None = None
    """Degrees per second around its own vertical axis."""
    follow: Follow | None = None
    tag_lift: float | None = None
    """How far above the object a tag is pinned."""


class Planet(_Object):
    """A procedural planet."""

    kind: Literal["planet"]
    radius: Annotated[float, Field(gt=0)] | None = None
    color2: Color | None = None
    seed: int | None = None
    caps: bool | None = None
    atmosphere: Atmosphere | None = None


class Heat(Model):
    """Makes a probe glow hot."""

    at: At | None = None
    dur: Annotated[float, Field(gt=0, le=60)] | None = None


class Probe(_Object):
    """A small spacecraft."""

    kind: Literal["probe"]
    panels: Literal[1, 2] | None = None
    panel_color: Color | None = None
    heat: Heat | None = None


class Plane(_Object):
    """A small airliner."""

    kind: Literal["plane"]


class Box(_Object):
    """A box."""

    kind: Literal["box"]
    size: XYZ | None = None


class Cylinder(_Object):
    """A cylinder."""

    kind: Literal["cylinder"]
    radius: Annotated[float, Field(gt=0)] | None = None
    height: Annotated[float, Field(gt=0)] | None = None


class Sphere(_Object):
    """A sphere."""

    kind: Literal["sphere"]
    radius: Annotated[float, Field(gt=0)] | None = None


class _Line(_Object):
    width: Annotated[float, Field(gt=0)] | None = None
    dashed: bool | None = None
    dashes: Annotated[int, Field(ge=2, le=1000)] | None = None
    segments: Annotated[int, Field(ge=8, le=4000)] | None = None
    draw: Draw | None = None


class Ring(_Line):
    """A circle around the origin."""

    kind: Literal["ring"]
    radius: Annotated[float, Field(gt=0)] | None = None
    axis: Literal["x", "y", "z"] | None = None


class PathObject(_Line):
    """A smooth curve through ``points``; other objects can ``follow`` it."""

    kind: Literal["path"]
    points: Annotated[list[XYZ], Field(min_length=2)]


class Grid(_Object):
    """A flat grid."""

    kind: Literal["grid"]
    size: Annotated[float, Field(gt=0)] | None = None
    divisions: Annotated[int, Field(ge=1, le=500)] | None = None


class Stars(_Object):
    """A star field."""

    kind: Literal["stars"]
    count: Annotated[int, Field(ge=1, le=20000)] | None = None
    radius: Annotated[float, Field(gt=0)] | None = None
    seed: int | None = None
    size: Annotated[float, Field(gt=0)] | None = None


class LabelPoint(_Object):
    """An invisible point to pin a tag to."""

    kind: Literal["label"]


Object3D = Annotated[
    Planet | Probe | Plane | Box | Cylinder | Sphere | Ring | PathObject | Grid | Stars | LabelPoint,
    Field(discriminator="kind"),
]


class Camera3D(Model):
    """A camera key: a fixed ``pos`` + ``look``, or a ``target`` object followed at ``offset``."""

    at: At | None = None
    pos: XYZ | None = None
    look: XYZ | None = None
    target: ObjectId | None = None
    offset: XYZ | None = None
    look_offset: XYZ | None = None
    fov: Annotated[float, Field(gt=1, lt=170)] | None = None

    @model_validator(mode="after")
    def _pos_or_target(self) -> Camera3D:
        if (self.target is None) == (self.pos is None):
            raise ValueError("a camera key needs either `pos` (with `look`) or `target` (with `offset`)")
        return self


class Tag(Model):
    """A label with a leader line to a 3D point."""

    anchor: ObjectId | XYZ
    """An object id or a point [x, y, z]."""
    text: str
    sub: str | None = None
    at: At | None = None
    until: Seconds | None = None
    hot: bool | None = None
    dx: float | None = None
    """Label offset in pixels at 1080p (default 140)."""
    dy: float | None = None


class ReadoutStep(Model):
    """The readout counts to ``value`` from ``at`` over ``count`` seconds."""

    at: At | None = None
    value: Number
    count: Annotated[float, Field(ge=0, le=30)] | None = None


class Readout(Model):
    """A number in the top-right corner that counts from step to step."""

    label: str
    steps: Annotated[list[ReadoutStep], Field(min_length=1)]
    decimals: Annotated[int, Field(ge=0, le=6)] | None = None
    prefix: str | None = None
    suffix: str | None = None
    at: At | None = None
    until: Seconds | None = None
    hot: bool | None = None


class Rebuild3DVisual(Model):
    """A three.js scene drawn as a pure function of time."""

    type: Literal["rebuild3d"]
    objects: Annotated[list[Object3D], Field(min_length=1)]
    camera: Annotated[list[Camera3D], Field(min_length=1)]
    tags: list[Tag] = Field(default_factory=list)
    readouts: list[Readout] = Field(default_factory=list)
    heading: str | TimedText | None = None
    note: str | None = None
    """Shown small in a corner. Say 'Not to scale' when sizes or distances are exaggerated."""
    sun: XYZ | None = None
    bloom: Annotated[float, Field(ge=0, le=1.5)] | None = None
    exposure: Annotated[float, Field(gt=0, le=4)] | None = None
    background: Color | None = None

    @model_validator(mode="after")
    def _references(self) -> Rebuild3DVisual:
        ids: dict[str, str] = {}
        for o in self.objects:
            if o.id is not None:
                if o.id in ids:
                    raise ValueError(f"duplicate object id {o.id!r}")
                ids[o.id] = o.kind
        for o in self.objects:
            if o.follow is not None and ids.get(o.follow.path) != "path":
                raise ValueError(f"follow.path {o.follow.path!r}: no object of kind `path` with that id")
        for k in self.camera:
            if k.target is not None and k.target not in ids:
                raise ValueError(f"camera target {k.target!r}: no object with that id")
        for t in self.tags:
            if isinstance(t.anchor, str) and t.anchor not in ids:
                raise ValueError(f"tag anchor {t.anchor!r}: no object with that id")
        return self
