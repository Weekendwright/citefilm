# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

import datetime as dt
from pathlib import Path

import pytest
import yaml

from citefilm.errors import SpecError
from citefilm.spec import default_slug, load_spec, parse_spec
from tests.conftest import EXAMPLE


def test_minimal_spec_parses(base):
    sp = parse_spec(base)
    assert sp.slug == "test-film"
    assert sp.voice.name == "af_heart"
    assert sp.voice.lang == "a"
    assert (sp.video.width, sp.video.height, sp.video.fps) == (320, 180, 30)
    assert sp.scenes[0].cite == ["f1"]
    assert sp.scenes[0].visual_data == {
        "type": "card",
        "style": "number",
        "value": 42,
        "label": "metres",
        "count_at": "@42",
    }
    assert sp.fact("f1") is not None
    assert sp.fact("nope") is None
    assert sp.path is None


@pytest.mark.parametrize(
    ("change", "msg"),
    [
        ({"slug": "Bad Slug"}, "slug"),
        ({"voice": {"name": "xx_nobody"}}, "voice.name"),
        ({"captions": {"style": "rainbow"}}, "captions.style"),
        ({"theme": {"accent": "red"}}, "theme.accent"),
        ({"video": {"width": 1921}}, "video.width"),
        ({"length": {"min": 50, "max": 20}}, "length"),
        ({"colour": "red"}, "colour: unknown field"),
        ({"scenes": []}, "scenes"),
    ],
)
def test_top_level_errors(base, change, msg):
    base.update(change)
    with pytest.raises(SpecError, match=msg):
        parse_spec(base)


def test_error_names_the_scene_and_field(base):
    base["scenes"][0]["visual"]["valu"] = 3
    with pytest.raises(SpecError) as e:
        parse_spec(base)
    assert "scene one.visual.valu: unknown field" in str(e.value)
    assert e.value.hint


def test_error_for_wrong_style(base):
    base["scenes"][0]["visual"] = {"type": "card", "style": "poster", "text": "x"}
    with pytest.raises(SpecError, match="style 'poster'"):
        parse_spec(base)


def test_missing_required_card_field(base):
    base["scenes"][0]["visual"] = {"type": "card", "style": "quote", "text": "x"}
    with pytest.raises(SpecError, match=r"scene one\.visual\.source: Field required"):
        parse_spec(base)


def test_unknown_cite_and_source(base):
    base["scenes"][0]["cite"] = ["nope"]
    with pytest.raises(SpecError, match="cite 'nope'"):
        parse_spec(base)
    base["scenes"][0]["cite"] = "f1"  # one id may be written without a list
    assert parse_spec(base).scenes[0].cite == ["f1"]
    base["facts"][0]["source"] = "missing"
    with pytest.raises(SpecError, match="fact f1: source 'missing'"):
        parse_spec(base)


def test_duplicate_ids(base):
    base["scenes"][1]["id"] = "one"
    with pytest.raises(SpecError, match="duplicate scene id 'one'"):
        parse_spec(base)


def test_chapters_start_at_zero(base):
    del base["scenes"][0]["chapter"]
    base["scenes"][1]["chapter"] = "Later"
    with pytest.raises(SpecError, match="first scene must open"):
        parse_spec(base)


def test_anchor_must_match_a_written_word(base):
    base["scenes"][0]["visual"]["count_at"] = "@forty"  # anchors match the written side ("42")
    with pytest.raises(SpecError, match="matches no word"):
        parse_spec(base)


def test_bad_anchor_syntax(base):
    base["scenes"][0]["visual"]["count_at"] = "@@x"
    with pytest.raises(SpecError, match="count_at"):
        parse_spec(base)


def test_scene_type_checks(base):
    base["scenes"][0]["visual"] = {"type": "map", "markers": [{"point": [200, 10]}]}
    with pytest.raises(SpecError, match=r"markers\[0\].point"):
        parse_spec(base)
    base["scenes"][0]["visual"] = {"type": "rebuild3d", "objects": [{"kind": "teapot"}], "camera": [{"pos": [0, 0, 1]}]}
    with pytest.raises(SpecError, match="kind 'teapot'"):
        parse_spec(base)
    base["scenes"][0]["visual"] = {
        "type": "rebuild3d",
        "objects": [{"id": "a", "kind": "box"}],
        "camera": [{"at": 0, "target": "zz"}],
    }
    with pytest.raises(SpecError, match="camera target 'zz'"):
        parse_spec(base)
    base["scenes"][0]["visual"] = {"type": "rebuild3d", "objects": [{"id": "a", "kind": "box"}], "camera": [{"at": 0}]}
    with pytest.raises(SpecError, match="either `pos`"):
        parse_spec(base)


def test_3d_references(base):
    objs = [{"id": "p", "kind": "box"}, {"id": "c", "kind": "probe", "follow": {"path": "p", "keys": [{"u": 0}]}}]
    base["scenes"][0]["visual"] = {"type": "rebuild3d", "objects": objs, "camera": [{"pos": [0, 0, 9]}]}
    with pytest.raises(SpecError, match="no object of kind `path`"):
        parse_spec(base)
    objs[0] = {"id": "c", "kind": "box"}
    with pytest.raises(SpecError, match="duplicate object id"):
        parse_spec(base)


def test_too_many_words(base):
    base["scenes"][0]["say"] = "word " * 81
    with pytest.raises(SpecError, match="81 words"):
        parse_spec(base)


def test_length_estimate_guard(base):
    base["length"] = {"min": 300, "max": 600}
    with pytest.raises(SpecError, match="script is about"):
        parse_spec(base)


def test_not_a_mapping():
    with pytest.raises(SpecError, match="mapping"):
        parse_spec(["a"])


def test_load_spec_file_errors(tmp_path, base):
    with pytest.raises(SpecError, match="cannot read"):
        load_spec(tmp_path / "missing.yaml")
    bad = tmp_path / "bad.yaml"
    bad.write_text("title: [unclosed\n")
    with pytest.raises(SpecError, match="not valid YAML"):
        load_spec(bad)
    del base["slug"]
    good = tmp_path / "My-Film.yaml"
    good.write_text(yaml.safe_dump(base))
    sp = load_spec(good)
    assert sp.slug == "my-film"
    assert sp.path == good.resolve()


def test_source_dates_are_text(base):
    base["sources"][0]["date"] = dt.date(1999, 11, 10)
    assert parse_spec(base).sources[0].date == "1999-11-10"


def test_numbers_are_kept_as_written(base):
    base["scenes"][0]["visual"]["label"] = 1999  # numbers in text fields become text
    sp = parse_spec(base)
    assert sp.scenes[0].visual_data["label"] == "1999"
    assert sp.scenes[0].visual_data["value"] == 42


def test_example_spec_loads():
    sp = load_spec(EXAMPLE)
    assert sp.slug == "mars-climate-orbiter"
    assert 60 <= sp.estimate_seconds() <= 95
    assert sp.scenes[0].chapter
    assert sp.scenes[-1].visual.type == "sources"
    assert all(f.quote for f in sp.facts)
    assert sp.words == sum(len(s.units) for s in sp.scenes)


def test_country_codes_must_be_on_the_map(base):
    base["scenes"][0]["visual"] = {"type": "map", "highlight": [{"country": "CAN"}], "labels": [{"country": "XYZ"}]}
    with pytest.raises(SpecError, match="country 'XYZ' is not on the world map"):
        parse_spec(base)
    base["scenes"][0]["visual"]["labels"] = []
    assert parse_spec(base).scenes[0].visual.type == "map"


@pytest.mark.parametrize("bad", [float("inf"), float("nan")])
def test_infinite_and_nan_numbers_are_rejected(base, bad):
    base["scenes"][0]["visual"]["value"] = bad
    with pytest.raises(SpecError, match="value"):
        parse_spec(base)


@pytest.mark.parametrize(
    ("path", "slug"),
    [("films/Gimli_Glider/spec.yaml", "gimli-glider"), ("My Film.yaml", "my-film"), ("x/SPEC.yml", "x")],
)
def test_default_slug(path, slug):
    assert default_slug(Path(path)) == slug


def test_spec_yaml_takes_its_folder_name(tmp_path, base):
    del base["slug"]
    folder = tmp_path / "Gimli Glider"
    folder.mkdir()
    (folder / "spec.yaml").write_text(yaml.safe_dump(base))
    assert load_spec(folder / "spec.yaml").slug == "gimli-glider"
