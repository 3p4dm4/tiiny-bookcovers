"""ideas.py: strict parsing, prompt assembly (inline vs attached text), run with a fake VLM, invented citation dropped."""

from __future__ import annotations

import json

import pytest

from tiiny_covers import ideas
from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.tiiny_client import ARG_SAFE
from conftest import FakeClient, MINIMAL_TOML, UI_CHECK_STUB

TEXT = ("⟦p.1⟧\nIl laico Sasaki Doppo praticò Zen con Ganseki.\n«Che cos’è il Buddha?»\nquesti aveva risposto:\n«Il Buddha è il buon cuore».\n\n"
        "⟦p.2⟧\nVedo andare in fumo tutto quello che è stato.\n")
ANSWER_AD = """In 5 righe: un romanzo di crescita.

### Proposal 1 — «Gocce sul tavolo»
**Concept**: Un bicchiere d'acqua su un tavolo di legno, al centro, terra piatta color avorio.
**Style**: Illustrazione digitale, palette avorio, blu notte, ambra.
**Citation**: «Il Buddha è il buon cuore» — p. 1
**Thumbnail**: Resta il bicchiere, il titolo in alto.
**Risk**: Troppo minimale.

### Proposal 2 — «Mare di vetro»
**Concept**: Un mare di vetro liscio.
**Style**: Fotografia.
**Citation**: «Il mare era di vetro e nessuno lo guardava» — p. 2
**Thumbnail**: Nulla.
**Risk**: Inventato.

La mia preferita: la prima.
"""
ANSWER_OTHER = """### Proposal 1 — «Fumo»
**Concept**: Un foglio che brucia, centrato.
**Style**: Olio.
**Citation**: **«Vedo andare in fumo tutto quello che è stato.»** — p. 2
**Thumbnail**: La fiamma.
**Risk**: Mistico.
"""
ANSWERS = {"art director": ANSWER_AD, "bookseller": ANSWER_OTHER, "illustrator": ANSWER_OTHER}


def _book(make_book, font_file, extra: str = "\n[ideas]\nsamples = 1\nmin_proposals = 3\n") -> tuple[BookPaths, BookConfig]:
    book = make_book(MINIMAL_TOML.format(font=font_file, ui_check=UI_CHECK_STUB) + extra)
    book.text.write_text(TEXT, encoding="utf-8")
    return book, BookConfig.load(book.config)


def test_parse_proposals_reads_the_strict_format_and_keeps_unparsable_citations():
    proposals = ideas.parse_proposals(ANSWER_AD, "art_director", 1)
    assert [(p.name, p.page, p.citation) for p in proposals] == [
        ("Gocce sul tavolo", 1, "Il Buddha è il buon cuore"), ("Mare di vetro", 2, "Il mare era di vetro e nessuno lo guardava")]
    assert proposals[0].concept.startswith("Un bicchiere") and proposals[0].style.startswith("Illustrazione") and proposals[0].risk == "Troppo minimale."
    loose = ideas.parse_proposals(ANSWER_OTHER, "bookseller")[0]
    assert loose.citation == "Vedo andare in fumo tutto quello che è stato." and loose.page == 2
    assert ideas.parse_proposals("no proposals here", "x") == []


def test_build_prompt_inlines_short_text_and_attaches_long_text(config: BookConfig):
    prompt, files = ideas.build_prompt(config, "art_director", "## analysis", "short text")
    assert files == [] and prompt.endswith("## Full text\n\nshort text") and "attached" not in prompt
    prompt, files = ideas.build_prompt(config, "art_director", "## analysis", "x" * ARG_SAFE)
    assert files == ["text.txt"] and "Full text" not in prompt
    assert ideas.PERSONAS["art_director"] in prompt and "**Citation**" in prompt


def test_run_verifies_citations_and_drops_the_invented_one(make_book, make_ctx, font_file):
    book, config = _book(make_book, font_file)
    fake = FakeClient(ANSWERS)
    ctx, log = make_ctx(fake)
    detail = ideas.run(book, config, ctx)
    assert detail == "4 proposals, 3 verified, 1 dropped"
    data = json.loads(book.citations.read_text(encoding="utf-8"))
    assert [d["name"] for d in data["dropped"]] == ["Mare di vetro"] and data["dropped"][0]["reason"] == "not found in the text"
    assert {v["name"] for v in data["verified"]} == {"Gocce sul tavolo", "Fumo"} and all(v["check"]["ok"] for v in data["verified"])
    assert data["checks"][0]["found"] == 1 and data["checks"][1]["elsewhere"] is None
    assert all(book.idea_file(p).is_file() for p in config.personas) and book.idea_file("art_director").read_text().startswith("<!-- sample 1 -->")
    assert len(fake.calls) == 3 and fake.calls[0][3] == config.call_timeout and fake.calls[0][4]["system"] == ideas.SYSTEM
    assert any("sample 1: " in line for line in log)
    assert ideas.validate(book, config) == []


def test_run_writes_one_answer_per_sample(make_book, make_ctx, font_file):
    book, config = _book(make_book, font_file, "\n[ideas]\npersonas = [\"illustrator\"]\nsamples = 2\nmin_proposals = 1\n")
    fake = FakeClient(ANSWERS)
    ctx, _ = make_ctx(fake)
    assert ideas.run(book, config, ctx) == "2 proposals, 2 verified, 0 dropped"
    assert book.idea_file("illustrator").read_text().count("<!-- sample ") == 2


def test_validate_reports_missing_files_too_few_proposals_and_no_verified(make_book, make_ctx, font_file):
    book, config = _book(make_book, font_file)
    assert "ideas/citations.json missing" in ideas.validate(book, config)
    ideas.run(book, config, make_ctx(FakeClient(ANSWERS))[0])
    book.config.write_text(book.config.read_text().replace("min_proposals = 3", "min_proposals = 5"), encoding="utf-8")
    stricter = BookConfig.load(book.config)
    assert any("4 proposals parsed, need 5" in p for p in ideas.validate(book, stricter))
    data = json.loads(book.citations.read_text(encoding="utf-8"))
    data["verified"], data["dropped"] = [], data["dropped"] + [{"name": "x", "reason": "not found in the text"}]
    book.citations.write_text(json.dumps(data), encoding="utf-8")
    assert "ideas: no proposal with a verified citation" in ideas.validate(book, config)


def test_a_malformed_citations_file_is_a_problem_not_a_traceback(make_book, make_ctx, font_file):
    book, config = _book(make_book, font_file)
    ideas.run(book, config, make_ctx(FakeClient(ANSWERS))[0])
    for broken in ("{not json", '{"verified": "x"}', '{"verified": []}'):
        book.citations.write_text(broken, encoding="utf-8")
        assert ideas.validate(book, config) == [f"ideas/citations.json: unreadable or malformed ({'JSONDecodeError' if broken == '{not json' else 'KeyError' if 'dropped' not in broken else 'TypeError'})"]
    with pytest.raises(ValueError, match="ideas/citations.json: unreadable or malformed"):
        ideas.load_verified(book)
