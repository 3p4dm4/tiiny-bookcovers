"""T4 acceptance: fixtures taken from the real gateway output (qwen4-35b-a3b, cenere_e_sole, 2026-12-09).

Lifecycle: permanent test fixtures (`tests/fixtures/ideas_qwen4_real.md`, `prompts_qwen4_real.json`),
copied from `data/cenere_e_sole` after the first real ideas+prompts run through the fleet gateway.
The book text itself never enters the test tree: the citation gate is exercised with synthetic pages."""

from __future__ import annotations

import json
from pathlib import Path

from tiiny_covers import ideas, prompts

FIXTURES = Path(__file__).parent / "fixtures"


def _parsed():
    return ideas.parse_proposals((FIXTURES / "ideas_qwen4_real.md").read_text(encoding="utf-8"), "art_director")


def test_real_ideas_output_parses_five_proposals_with_citations():
    parsed = _parsed()
    assert len(parsed) == 5
    assert all(p.citation.strip() and p.page > 0 and p.concept.strip() for p in parsed)


def test_citation_gate_drops_every_real_proposal_when_the_text_is_elsewhere():
    verified, dropped, _ = ideas.verify_all({1: "the whole novel lives somewhere else entirely"}, _parsed())
    assert verified == [] and len(dropped) == 5


def test_citation_gate_keeps_the_proposal_whose_citation_is_on_the_claimed_page():
    parsed = _parsed()
    first = parsed[0]
    pages = {first.page: f"roba prima «{first.citation}» roba dopo"}
    verified, dropped, _ = ideas.verify_all(pages, parsed)
    assert [v["name"] for v in verified] == [first.name] and len(dropped) == len(parsed) - 1


def test_real_prompts_output_passes_every_rule():
    entries = json.loads((FIXTURES / "prompts_qwen4_real.json").read_text(encoding="utf-8"))
    assert len(entries) == 4
    for name, entry in entries.items():
        assert prompts.problems(name, entry["prompt"], 90, set()) == []
        assert entry["idea"] and entry["citation"] and entry["page"] and entry["enlarged"] is False


def test_a_tampered_real_prompt_is_flagged():
    entries = json.loads((FIXTURES / "prompts_qwen4_real.json").read_text(encoding="utf-8"))
    name = next(iter(entries))
    assert prompts.problems(name, "Un bicchiere d'acqua sul tavolo. no text", 90, set())  # not English: flagged
    assert prompts.problems(name, entries[name]["prompt"] + " showing the word SOLE. no text", 90, set())
