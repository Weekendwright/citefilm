# SPDX-License-Identifier: Apache-2.0
"""The base model and the field types shared by every part of the spec (``at`` values, colours, points)."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from .anchors import ANCHOR_PATTERN

__all__ = ["XYZ", "At", "Color", "Country", "LonLat", "Model", "Number", "ObjectId", "Seconds", "TimedText"]


class Model(BaseModel):
    """Base for every spec model: unknown keys are errors, so typos never pass silently."""

    model_config = ConfigDict(
        extra="forbid", coerce_numbers_to_str=True, use_attribute_docstrings=True, allow_inf_nan=False
    )


# ── shared field types ─────────────────────────────────────────────────────────────────────────────────────────
Seconds = Annotated[float, Field(ge=0)]
AnchorStr = Annotated[str, StringConstraints(pattern=ANCHOR_PATTERN)]
At = Annotated[
    Seconds | AnchorStr,
    Field(description="Seconds after the scene start, or '@word', '@word#2', '@word+0.5' to follow the voice."),
]
Color = Annotated[str, StringConstraints(pattern=r"^#[0-9a-fA-F]{6}$")]
Number = int | float
Lon = Annotated[float, Field(ge=-180, le=180)]
Lat = Annotated[float, Field(ge=-90, le=90)]
LonLat = Annotated[tuple[Lon, Lat], Field(description="[longitude, latitude] in degrees.")]
XYZ = Annotated[tuple[float, float, float], Field(description="[x, y, z] in scene units.")]
Country = Annotated[str, StringConstraints(pattern=r"^[A-Z]{3}$"), Field(description="ISO 3166 alpha-3 code.")]
ObjectId = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,40}$")]


class TimedText(Model):
    """A line of text that appears at ``at`` and optionally leaves at ``until``."""

    text: str
    at: At | None = None
    until: Seconds | None = None
    """Seconds after the scene start when it fades out."""
