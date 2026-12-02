"""prompts.py: block parsing, the word/no-text/English/banned/unique rules, run with a fake VLM, validator."""

from __future__ import annotations

import json

from tiiny_covers import prompts
from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from conftest import FakeClient, MINIMAL_TOML

ANSWER = """### G1_glass_of_water_at_night
Prompt: A single glass of water on a plain ivory ground, seen from the side, soft blue shadow, flat digital illustration, upper third empty. no text

### F1_burning_sheet
Prompt: A burning sheet of paper centred on a dark ground, oil painting texture, amber and ivory. no text

### G1_glass_of_water_at_night
Prompt: A glass of water, close up, watercolour, blue and ivory. no text
"""
GOOD = "A single glass of water on a plain ivory ground, seen from the side, soft blue shadow, flat digital illustration, upper third empty. no text"
NINE_WORDS = "A glass of water on a plain ivory ground. no text"
VERIFIED = [
    {"name": "Gocce sul tavolo", "concept": "c1", "style": "s1", "citation": "q1", "page": 1, "persona": "art_director"},
    {"name": "Fumo", "concept": "c2", "style": "s2", "citation": "q2", "page": 2, "persona": "bookseller"},
]


def _prepared(make_book, font_file) -> tuple[BookPaths, BookConfig]:
    book = make_book(MINIMAL_TOML.format(font=font_file))
    book.ensure_dirs()
    book.citations.write_text(json.dumps({"verified": VERIFIED, "dropped": [], "checks": []}), encoding="utf-8")
    return book, BookConfig.load(book.config)


def test_parse_blocks_reads_name_and_prompt_line():
    assert prompts.parse_blocks(ANSWER)[0] == ("G1_glass_of_water_at_night", GOOD)
    assert len(prompts.parse_blocks(ANSWER)) == 3 and prompts.parse_blocks("nothing") == []


def test_problems_applies_every_rule():
    assert prompts.problems("A1_x", GOOD, 90, set()) == []
    long = " ".join(["leaf"] * 89) + " no text"
    assert prompts.problems("A1_x", long, 90, set()) == ["A1_x: 91 words, max 90"]
    assert "A2_y: missing 'no text'" in prompts.problems("A2_y", "A glass of water on ivory.", 90, set())
    assert any("banned lettering/title words" in p for p in prompts.problems("A3_y", "A glass with the title in gold. no text", 90, set()))
    assert any("banned scene words ['people']" in p for p in prompts.problems("A4_y", "Two people at a table with a glass. no text", 90, set()))
    assert "A5_y: not English" in prompts.problems("A5_y", "Un bicchiere d'acqua sul tavolo di legno con la luce della luna. no text", 90, set())
    assert "A1_x: duplicate name" in prompts.problems("A1_x", GOOD, 90, {"A1_x"})
    assert "glass: name must look like A1_snake_case" in prompts.problems("glass", GOOD, 90, set())
    assert "A1_x: empty prompt" in prompts.problems("A1_x", "  ", 90, set())


def test_unique_name_appends_a_counter():
    assert prompts.unique_name("A1_x", {"A1_x"}) == "A1_x_2" and prompts.unique_name("A1_x", set()) == "A1_x"


def test_build_prompt_lists_the_proposals_and_the_rules(config: BookConfig):
    prompt = prompts.build_prompt(config, VERIFIED, "## analysis")
    assert "### Gocce sul tavolo\nConcept: c1\nStyle: s1\nCitation: «q1» — p. 1" in prompt
    assert "at most 90 words" in prompt and "## analysis" in prompt and config.title in prompt


def test_run_parses_makes_names_unique_and_keeps_provenance(make_book, make_ctx, font_file):
    book, config = _prepared(make_book, font_file)
    fake = FakeClient({"You write prompts for an image generator": ANSWER})
    ctx, _ = make_ctx(fake)
    assert prompts.run(book, config, ctx) == "3 prompts"
    entries = prompts.load(book)
    assert sorted(entries) == ["F1_burning_sheet", "G1_glass_of_water_at_night", "G1_glass_of_water_at_night_2"]
    g1 = entries["G1_glass_of_water_at_night"]
    assert g1["words"] == len(GOOD.split()) and g1["idea"] == "Gocce sul tavolo" and g1["citation"] == "q1" and g1["page"] == 1 and g1["enlarged"] is False
    assert entries["F1_burning_sheet"]["idea"] == "Fumo" and fake.calls[0][1].startswith("You write prompts")
    assert prompts.validate(book, config) == []


def test_validate_reports_a_missing_prompt_and_rule_violations(make_book, font_file):
    book, config = _prepared(make_book, font_file)
    assert prompts.validate(book, config) == ["prompts.json missing"]
    entries = {"F1_burning_sheet": {"prompt": NINE_WORDS}, "G1_x": {"prompt": "Un bicchiere sul tavolo. no text"}}
    book.prompts.write_text(json.dumps(entries), encoding="utf-8")
    problems = prompts.validate(book, config)
    assert problems == ["G1_x: not English"]
    del entries["G1_x"]
    book.prompts.write_text(json.dumps(entries), encoding="utf-8")
    assert prompts.validate(book, config) == ["prompts: 1 prompts for 2 verified proposals"]
