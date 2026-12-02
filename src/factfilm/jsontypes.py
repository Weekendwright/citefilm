# SPDX-License-Identifier: Apache-2.0
"""The JSON value type used for visual blocks and machine-readable output."""

from __future__ import annotations

from typing import TypeAlias

JSONScalar: TypeAlias = str | int | float | bool | None
JSONValue: TypeAlias = dict[str, "JSONValue"] | list["JSONValue"] | JSONScalar
JSONObject: TypeAlias = dict[str, JSONValue]

__all__ = ["JSONObject", "JSONScalar", "JSONValue"]
