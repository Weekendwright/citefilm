# SPDX-License-Identifier: Apache-2.0
from __future__ import annotations

from citefilm.factcheck import Issue, check, displayed, numbers_in, report, shown_strings
from citefilm.factcheck import errors as factcheck_errors
from citefilm.spec import load_spec, parse_spec
from tests.conftest import EXAMPLE


def spec_with(say, visual, *, cite=("f1",), quote="it was 42 m long in 1999", sources=True, claim="Length"):
    return parse_spec(
        {
            "title": "T",
            "slug": "tt",
            "length": {"min": 5, "max": 60},
            "sources": [{"id": "s", "title": "Report", "url": "https://example.org"}] if sources else [],
            "facts": [{"id": "f1", "claim": claim, "source": "s", "quote": quote}] if sources else [],
            "scenes": [
                {"id": "a", "say": say, "cite": list(cite) if sources else [], "visual": visual},
                {"id": "b", "say": "Sources follow.", "visual": {"type": "sources"}},
            ],
        }
    )


def errors(sp):
    return factcheck_errors(check(sp))


def test_numbers_in_normalises():
    assert numbers_in("$1,250.50 and 226km, 09:04:52, 10-14x, 7 days") == {"1250.5", "226", "9", "4", "52", "10", "14"}
    assert numbers_in("22,300.00 kg") == numbers_in("22300 kg") == {"22300"}
    assert numbers_in("4.50") == numbers_in("4.5")


def test_numbers_in_reads_bare_decimals_with_their_zero():
    # Reports often write ".8"; a card shows "0.8". Both must be the same number, and "4.45" must not yield ".45".
    assert numbers_in("is approximately .8.") == numbers_in("0.8") == {"0.8"}
    assert numbers_in("a factor of 4.45") == {"4.45"}
    assert numbers_in("lbs. per litre, No. 143") == {"143"}


def test_shown_strings_skip_coordinates_and_ids():
    vis = {"type": "map", "markers": [{"point": [12.5, 41.9], "label": "Rome 753", "at": 1.0}]}
    assert shown_strings(vis) == ["Rome 753"]


def test_backed_number_passes():
    assert (
        errors(spec_with("It was {42|forty-two} metres.", {"type": "card", "style": "title", "text": "In 1999"})) == []
    )


def test_unbacked_number_on_card_fails():
    errs = errors(spec_with("It was long.", {"type": "card", "style": "number", "value": 77, "label": "metres"}))
    assert errs
    assert "'77'" in errs[0].message


def test_number_without_cite_fails():
    sp = spec_with("In {1999|nineteen ninety-nine}.", {"type": "card", "style": "title", "text": "x"}, cite=())
    assert any("cites no fact" in i.message for i in errors(sp))  # even when some fact could back it


def test_numbers_must_be_in_a_quote_not_only_in_the_claim():
    sp = spec_with(
        "It was {77|seventy-seven} metres.",
        {"type": "card", "style": "title", "text": "x"},
        quote="it was long",
        claim="It was 77 m long.",
    )
    assert [i.message for i in errors(sp)] == [
        "shows '77', which is in a cited claim but in no cited quote; quote the source's words that contain it"
    ]


def test_missing_quote_is_an_error_and_notes_are_listed():
    sp = spec_with("Hello there.", {"type": "card", "style": "title", "text": "x"}, quote="", cite=())
    levels = {(i.level, i.where) for i in check(sp)}
    assert ("error", "fact f1") in levels
    assert ("note", "fact f1") in levels


def test_chapter_titles_and_displayed_rounding_are_checked():
    sp = spec_with(
        "It was long.",
        {"type": "card", "style": "number", "value": 41.996, "decimals": 2, "label": "m"},
        quote="it was 42.00 m long",
    )
    assert errors(sp) == []  # drawn as 42.00, which the quote backs
    sp = spec_with(
        "It was long.", {"type": "card", "style": "number", "value": 41.996, "label": "m"}, quote="it was 42 m long"
    )
    assert any("'41.996'" in i.message for i in errors(sp))
    raw = {
        "title": "T",
        "slug": "tt",
        "length": {"min": 5, "max": 60},
        "sources": [{"id": "s", "title": "R", "url": "https://example.org"}],
        "facts": [{"id": "f1", "claim": "c", "source": "s", "quote": "q"}],
        "scenes": [
            {
                "id": "a",
                "chapter": "The 1999 crash",
                "say": "Hello there.",
                "cite": ["f1"],
                "visual": {"type": "card", "style": "title", "text": "x"},
            },
            {"id": "b", "say": "Sources follow.", "visual": {"type": "sources"}},
        ],
    }
    assert any("'1999'" in i.message for i in errors(parse_spec(raw)))


def test_route_coordinates_are_not_numbers_on_screen():
    vis = {"type": "map", "routes": [{"from": [12.5, 41.9], "to": [2.35, 48.86], "label": "flight"}]}
    assert shown_strings(vis) == ["flight"]
    assert shown_strings({"type": "card", "style": "number", "value": 4, "from": 1, "label": "x"}) == ["4", "1", "x"]


def test_readouts_are_checked_as_drawn():
    vis = {"type": "rebuild3d", "readouts": [{"label": "Alt", "steps": [{"value": 226.4}]}]}
    assert displayed(vis)["readouts"][0]["steps"][0]["value"] == "226"


def test_no_sources_is_an_error():
    sp = spec_with("Hello there.", {"type": "card", "style": "title", "text": "x"}, sources=False)
    assert [i.where for i in errors(sp)] == ["sources"]


def test_report_text():
    assert report([]) == "fact check: no problems found"
    text = report([Issue("error", "scene a", "bad"), Issue("note", "fact f", "unused")])
    assert text.splitlines()[-1] == "fact check: 1 error(s), 1 other"
    assert str(Issue("error", "scene a", "bad")).startswith("error   scene a: bad")


def test_example_has_no_errors():
    assert errors(load_spec(EXAMPLE)) == []
