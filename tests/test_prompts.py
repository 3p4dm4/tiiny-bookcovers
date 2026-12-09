"""prompts.py: block parsing, the word/no-text/English/banned/unique rules, run with a fake VLM, validator."""

from __future__ import annotations

import json

from tiiny_covers import prompts
from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from conftest import FakeClient, MINIMAL_TOML, UI_CHECK_STUB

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
    book = make_book(MINIMAL_TOML.format(font=font_file, ui_check=UI_CHECK_STUB))
    book.ensure_dirs()
    book.citations.write_text(json.dumps({"verified": VERIFIED, "dropped": [], "checks": []}), encoding="utf-8")
    return book, BookConfig.load(book.config)


def test_parse_blocks_reads_name_and_prompt_line():
    assert prompts.parse_blocks(ANSWER)[0] == ("G1_glass_of_water_at_night", GOOD)
    assert len(prompts.parse_blocks(ANSWER)) == 3 and prompts.parse_blocks("nothing") == []


def test_problems_applies_every_rule():
    assert prompts.problems("A1_x", GOOD, 90, set()) == []
    long = "the " + " ".join(["leaf"] * 89) + " no text"
    assert prompts.problems("A1_x", long, 90, set()) == ["A1_x: 92 words, max 90"]
    assert "A2_y: missing 'no text'" in prompts.problems("A2_y", "A glass of water on ivory.", 90, set())
    assert any("banned lettering/title words" in p for p in prompts.problems("A3_y", "A glass with the title in gold. no text", 90, set()))
    assert any("banned scene words ['people']" in p for p in prompts.problems("A4_y", "Two people at a table with a glass. no text", 90, set()))
    assert "A5_y: not English" in prompts.problems("A5_y", "Un bicchiere d'acqua sul tavolo di legno con la luce della luna. no text", 90, set())
    assert "A1_x: duplicate name" in prompts.problems("A1_x", GOOD, 90, {"A1_x"})
    assert "glass: name must look like A1_snake_case" in prompts.problems("glass", GOOD, 90, set())
    assert "A1_x: empty prompt" in prompts.problems("A1_x", "  ", 90, set())
    assert "A1_x: prompt is not a string" in prompts.problems("A1_x", ["a", "list"], 90, set())  # type: ignore[arg-type]


def test_looks_english_needs_an_english_word_and_no_italian_one():
    assert prompts.looks_english(GOOD) and prompts.looks_english("A glass on a table. no text")
    assert not prompts.looks_english("Luna e ombre") and not prompts.looks_english("Sole d'argento") and not prompts.looks_english("Bicchiere e luna")
    assert not prompts.looks_english("Moonlight")  # no function word in either language: not certified English
    assert prompts.looks_english("One opaque ink per closed shape, e.g. amber, on a ground. no text")  # English `per`/`e.g.` are not Italian evidence (style-brief run 2026-12-09)


def test_unique_name_appends_a_counter():
    assert prompts.unique_name("A1_x", {"A1_x"}) == "A1_x_2" and prompts.unique_name("A1_x", set()) == "A1_x"


def test_validate_demands_one_prompt_per_verified_proposal(make_book, font_file):
    book, config = _prepared(make_book, font_file)  # 2 verified proposals
    book.prompts.write_text(json.dumps({"G1_glass": {"prompt": GOOD, "idea": "Gocce sul tavolo", "concept": "c1",
                                                     "style": "s1", "citation": "q1", "page": 1}}), encoding="utf-8")
    assert prompts.validate(book, config) == ["prompts: 1 prompts, need one per verified proposal (2)"]


def test_build_prompt_lists_the_proposals_and_the_rules(config: BookConfig):
    prompt = prompts.build_prompt(config, VERIFIED, "## analysis", "Midnight blue #1b2a4a ground, linoleum grain")
    assert "Midnight blue #1b2a4a ground, linoleum grain" in prompt and "binding" in prompt  # the brief reaches the model as binding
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
    # the second G1 block feeds the same proposal as the first: 1:1 provenance is a validator rule now
    assert prompts.validate(book, config) == ["G1_glass_of_water_at_night_2: «Gocce sul tavolo» already feeds another prompt"]


TWO_G = [
    {"name": "Gocce sul tavolo", "concept": "c1", "style": "s1", "citation": "q1", "page": 1, "persona": "art_director"},
    {"name": "Grande sole", "concept": "c2", "style": "s2", "citation": "q2", "page": 5, "persona": "bookseller"},
    {"name": "Fumo", "concept": "c3", "style": "s3", "citation": "q3", "page": 9, "persona": "illustrator"},
]


def test_blocks_resolve_to_proposals_by_initial_and_position_and_unknown_ones_are_dropped(make_book, make_ctx, font_file):
    book = make_book(MINIMAL_TOML.format(font=font_file, ui_check=UI_CHECK_STUB) + "\n[ideas]\nmin_proposals = 2\n")
    book.ensure_dirs()
    book.citations.write_text(json.dumps({"verified": TWO_G, "dropped": [], "checks": []}), encoding="utf-8")
    config = BookConfig.load(book.config)
    answer = "### G2_grand_sun\nPrompt: The sun over a plain ivory ground. no text\n\n### Z1_not_a_proposal\nPrompt: A cat on a roof. no text\n\n### G1_drops_on_table\nPrompt: Drops on a table with the moon. no text\n\n### F1_smoking_mirror\nPrompt: A mirror releasing smoke over a dark ground. no text"
    ctx, _ = make_ctx(FakeClient({"You write prompts for an image generator": answer}))
    assert prompts.run(book, config, ctx) == "3 prompts, 1 block(s) rejected: unknown proposal"
    entries = prompts.load(book)
    assert sorted(entries) == ["F1_smoking_mirror", "G1_drops_on_table", "G2_grand_sun"]
    assert (entries["G2_grand_sun"]["idea"], entries["G2_grand_sun"]["citation"], entries["G2_grand_sun"]["page"]) == ("Grande sole", "q2", 5)
    assert (entries["G1_drops_on_table"]["idea"], entries["G1_drops_on_table"]["page"]) == ("Gocce sul tavolo", 1)
    assert prompts.validate(book, config) == []


def test_validate_reports_a_missing_prompt_and_rule_violations(make_book, font_file):
    book, config = _prepared(make_book, font_file)
    assert prompts.validate(book, config) == ["prompts.json missing"]
    fumo = {"prompt": NINE_WORDS, "idea": "Fumo", "concept": "c2", "style": "s2", "citation": "q2", "page": 2}
    entries = {"F1_burning_sheet": dict(fumo), "G1_x": {"prompt": "Un bicchiere sul tavolo. no text"}}
    book.prompts.write_text(json.dumps(entries), encoding="utf-8")
    assert prompts.validate(book, config) == ["G1_x: not English", "G1_x: no provenance (idea, citation, page)"]


def test_validate_demands_one_to_one_provenance(make_book, font_file):
    book, config = _prepared(make_book, font_file)
    wrong = {"prompt": NINE_WORDS, "idea": "Fumo", "concept": "c2", "style": "s2", "citation": "q1", "page": 1}  # Gocce's citation
    unknown = {"prompt": NINE_WORDS, "idea": "Fumo", "concept": "c", "style": "s", "citation": "q2", "page": 2}
    twice = {"prompt": GOOD, "idea": "Fumo", "concept": "c", "style": "s", "citation": "q2", "page": 2}
    entries = {"F1_burning_sheet": wrong, "Z9_nowhere": unknown, "F1_smoke_again": twice, "G1_gocce": {"prompt": ["not", "a", "string"], "idea": "Gocce sul tavolo", "citation": "q1", "page": 1}, "D1_odd": "a string"}
    book.prompts.write_text(json.dumps(entries), encoding="utf-8")
    problems = prompts.validate(book, config)
    assert "F1_burning_sheet: cites «q1» p. 1, but «Fumo» is «q2» p. 2" in problems
    assert "Z9_nowhere: no verified proposal answers to this name" in problems
    assert "F1_smoke_again: «Fumo» already feeds another prompt" in problems
    assert "G1_gocce: prompt is not a string" in problems and "D1_odd: entry is not an object" in problems
    book.prompts.write_text("{not json", encoding="utf-8")
    assert prompts.validate(book, config) == ["prompts.json: not valid JSON (JSONDecodeError)"]
    book.prompts.write_text("[1, 2]", encoding="utf-8")
    assert prompts.validate(book, config) == ["prompts.json: expected a JSON object"]
    book.citations.write_text("{not json", encoding="utf-8")
    book.prompts.write_text(json.dumps({"F1_burning_sheet": dict(wrong, citation="q2", page=2)}), encoding="utf-8")
    assert prompts.validate(book, config) == ["ideas/citations.json: unreadable or malformed (JSONDecodeError)"]  # unreadable provenance source: nothing else can be judged
