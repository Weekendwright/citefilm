# SPDX-License-Identifier: Apache-2.0
"""The published JSON Schema of the spec, generated from the models in :mod:`citefilm.spec`.

``schema/spec.schema.json`` in the repository is this output; a test keeps the two in sync
(regenerate with ``make schema`` or ``citefilm schema --output schema/spec.schema.json``).
"""

from __future__ import annotations

import json

from .jsontypes import JSONObject
from .names import PROJECT_NAME
from .spec import Spec

__all__ = ["SCHEMA_URL", "json_schema", "schema_text"]

SCHEMA_URL = f"https://raw.githubusercontent.com/Weekendwright/{PROJECT_NAME}/main/schema/spec.schema.json"


def json_schema() -> JSONObject:
    """Return the JSON Schema (draft 2020-12) of a spec file."""
    body: JSONObject = Spec.model_json_schema(by_alias=True, mode="validation")
    head: JSONObject = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": SCHEMA_URL,
        "title": f"{PROJECT_NAME} spec",
        "description": f"A film for `{PROJECT_NAME} build`: narration, scenes, sources and facts. "
        "Docs: docs/spec.md and docs/scenes.md.",
    }
    body.pop("title", None)
    body.pop("description", None)
    return {**head, **body}


def schema_text() -> str:
    """Return the schema as the stable, pretty-printed text that is committed to the repository."""
    return json.dumps(json_schema(), indent=2, ensure_ascii=False, sort_keys=False) + "\n"
