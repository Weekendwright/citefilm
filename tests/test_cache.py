# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from citefilm.cache import content_key, hash_tree, read_json, write_json


def test_content_key_is_stable_and_order_free():
    assert content_key({"a": 1, "b": [1, 2]}) == content_key({"b": [1, 2], "a": 1})
    assert content_key({"a": 1}) != content_key({"a": 2})
    assert content_key("x", length=8) != content_key("y", length=8)
    assert len(content_key("x", length=8)) == 8


def test_hash_tree_tracks_names_and_bytes(tmp_path):
    (tmp_path / "t").mkdir()
    f = tmp_path / "t" / "a.js"
    f.write_text("1")
    first = hash_tree(tmp_path / "t")
    f.write_text("2")
    assert hash_tree(tmp_path / "t") != first
    second = hash_tree(tmp_path / "t")
    f.rename(tmp_path / "t" / "b.js")
    assert hash_tree(tmp_path / "t") not in (first, second)
    renamed = hash_tree(tmp_path / "t")
    (tmp_path / "t" / "__pycache__").mkdir()
    (tmp_path / "t" / "__pycache__" / "x.pyc").write_bytes(b"x")
    assert hash_tree(tmp_path / "t") == renamed  # caches never change a key


def test_json_round_trip(tmp_path):
    p = tmp_path / "d" / "x.json"
    assert read_json(p) is None
    write_json(p, {"a": [1, "é"]})
    assert read_json(p) == {"a": [1, "é"]}
    assert not p.with_suffix(".json.tmp").exists()
    p.write_text("{broken")
    assert read_json(p) is None
