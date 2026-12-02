# SPDX-License-Identifier: Apache-2.0
"""The published JSON Schema is generated from the models and stays in sync with them."""

from __future__ import annotations

import json
import re

import jsonschema
import pytest
import yaml

from factfilm.schema import SCHEMA_URL, json_schema, schema_text
from tests.conftest import BASE, EXAMPLE, ROOT

SCHEMA_FILE = ROOT / "schema" / "spec.schema.json"


def test_committed_schema_is_up_to_date():
    assert SCHEMA_FILE.read_text(encoding="utf-8") == schema_text(), "run `make schema` and commit the result"


def test_schema_is_valid_draft_2020_12():
    schema = json_schema()
    jsonschema.Draft202012Validator.check_schema(schema)
    assert schema["$id"] == SCHEMA_URL


@pytest.mark.parametrize("spec", [EXAMPLE, *sorted((ROOT / "examples").glob("*/spec.yaml"))])
def test_examples_validate_against_the_schema_and_point_at_it(spec):
    text = spec.read_text(encoding="utf-8")
    first = text.splitlines()[0]
    m = re.fullmatch(r"# yaml-language-server: \$schema=(\S+)", first)
    assert m, f"{spec}: the first line must point editors at the schema"
    assert (spec.parent / m.group(1)).resolve() == SCHEMA_FILE
    jsonschema.validate(yaml.safe_load(text), json.loads(SCHEMA_FILE.read_text(encoding="utf-8")))


def test_schema_rejects_what_the_models_reject():
    bad = {**BASE, "colour": "red"}
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, json_schema())
    jsonschema.validate(BASE, json_schema())
