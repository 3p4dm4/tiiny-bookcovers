"""verify.py: normalization, page window, printed-page mapping, invented citation dropped; visual QC of a cover."""

from __future__ import annotations

import json
from pathlib import Path

from conftest import FakeClient
from tiiny_covers import verify
from tiiny_covers.tiiny_client import RunContext

OFFLINE = RunContext(None, 0, False, log=lambda _: None)
FIXTURES = Path(__file__).parent / "fixtures" / "tiiny"

PAGES = {
    1: "Il laico Sasaki Doppo praticò Zen con Ganseki.\n«Che cos’è il Buddha?»\nquesti aveva risposto:\n«Il Buddha è il buon cuore».",
    2: "Vedo andare in fumo tutto quello che è stato.\nIl mare non appare da nessuna parte.",
    3: "14\nUn’altra pagina con una citazione: «il buon cuore».",
}


def test_normalize_strips_accents_quotes_dashes_and_case():
    assert verify.normalize("«Che cos’è — il Buddha?»") == verify.normalize("che cos e il buddha")
    assert verify.normalize("  Caffè,\ncaffè  ") == " caffe caffe "


def test_check_finds_the_citation_on_the_claimed_page():
    assert verify.check(PAGES, "«Il Buddha è il buon cuore»", 1).ok
    off_by_one = verify.check(PAGES, "«Il Buddha è il buon cuore»", 2)
    assert off_by_one.ok and off_by_one.found == 1


def test_an_invented_citation_is_not_verified_and_says_why():
    missing = verify.check(PAGES, "Il mare era di vetro", 2)
    assert not missing.ok and missing.reason == "not found in the text"
    elsewhere = verify.check(PAGES, "«Il Buddha è il buon cuore»", 3)
    assert not elsewhere.ok and elsewhere.found is None and elsewhere.elsewhere == 1
    assert verify.check(PAGES, "   ", 1).reason == "no citation"


def test_elided_citations_are_verified_piece_by_piece():
    assert verify.check(PAGES, "«Che cos’è il Buddha?» … «Il Buddha è il buon cuore»", 1).ok
    assert not verify.check(PAGES, "«Che cos’è il Buddha?» … il mare era di vetro", 1).ok


def test_an_elision_can_cross_a_page_break_and_fragments_must_stay_in_order():
    pages = {1: "alpha beta", 2: "gamma delta", 3: "epsilon", 4: "zeta"}
    assert verify.find_in_window(pages, "alpha … gamma", 1) == 1
    assert verify.find_in_window(pages, "gamma … alpha", 2) is None  # reversed order: not the book's sentence
    assert verify.find_in_window(pages, "alpha … epsilon", 2) == 1 and verify.find_in_window(pages, "alpha … zeta", 2) is None  # found = first page; zeta is outside the ±1 window
    assert verify.locate(pages, "beta … zeta") == 1 and verify.locate(pages, "zeta … alpha") is None


def test_a_stray_page_number_on_a_summary_or_index_page_does_not_hijack_the_mapping():
    before = {1: "14\nSommario", 2: "14\nCapitolo primo", 3: "15\nsecondo", 4: "16\nterzo"}
    assert verify.printed_page_numbers(before) == {14: 2, 15: 3, 16: 4}  # offset 12 wins; the summary «14» (offset 13) is dropped
    after = {1: "14\nCapitolo primo", 2: "15\nsecondo", 3: "16\nterzo", 4: "99\nIndice"}
    printed = verify.printed_page_numbers(after)
    assert printed == {14: 1, 15: 2, 16: 3} and 99 not in printed  # the index page «99» (offset 95) is dropped
    assert verify.resolve_page(14, printed) == 1 and verify.resolve_page(99, printed) == 99


def test_printed_page_numbers_map_to_page_indices():
    printed = verify.printed_page_numbers(PAGES)
    assert printed == {14: 3}
    assert verify.resolve_page(14, printed) == 3 and verify.resolve_page(2, printed) == 2
    assert verify.check(PAGES, "un'altra pagina con una citazione", 14, printed).ok


# ---------------------------------------------------------------- visual QC of a composed cover (S002 T6)
SUBTITLE = "Un viaggio interiore per cambiare prospettiva e ritrovare la propria luce"
CLEAN = f"CENERE\ne sole\n{SUBTITLE}\nA. N. Other\nLANG: it"


def test_assess_accepts_the_expected_text_and_flags_title_numbers_and_english(config):
    lines, lang = verify.parse_transcription(CLEAN)
    assert lang == "it" and lines == ["CENERE", "di notte", SUBTITLE, "A. N. Other"]
    clean = verify.assess(lines, lang, config, "L1_bicchiere_notte")
    assert clean.ok and clean.problems == [] and clean.as_dict()["ok"] is True
    broken = verify.assess(["Sole", "A novel", "12"], "en", config, "L2")
    assert not broken.ok and broken.title_problems == ("title not read as printed: «e sole»",) and broken.stray_numbers == ("12",)
    assert broken.problems == ["title not read as printed: «e sole»", "subtitle missing", "author missing", "stray page number: 12",
                              "English: a, novel, lang: en"]
    assert verify.assess(["Cenere e sole", "12"], "it", config, "L3").problems == ["subtitle missing", "author missing", "stray page number: 12"]
    assert verify.parse_transcription("")[1] == "unknown" and verify.parse_transcription("LANG:\n")[0] == []


def test_real_transcriptions_of_the_fixture_book_get_precise_verdicts(config):
    """12 covers read on the device 2026-12-03: the title is there but «Cenereesole» (words run together) on 8,
    misread on 2, a CJK line hallucinated on L3; D2 and R3 read clean."""
    raw = json.loads((FIXTURES / "qc_cenere_e_sole.json").read_text(encoding="utf-8"))
    verdicts = {name: verify.assess(entry["lines"], entry["lang"], config, name) for name, entry in raw.items()}
    assert [n for n, q in verdicts.items() if q.title_problems == () and q.non_latin == ()] == ["D2_bicchiere_luce", "R3_disco_chiaro_matite"]
    assert verdicts["D1_finestra_accesa"].title_problems == ("title words run together: read as «Cenereesole»",)
    assert verdicts["D3_cerchio_mano"].title_problems == ("title not read as printed: «Cenere»",)
    assert verdicts["R2_mezzo_sole_xilografia"].title_problems == ("title not read as printed: «Cenere»",)
    assert verdicts["L3_omino_luna"].non_latin == ("页　-　日",) and verdicts["L3_omino_luna"].title_problems == verdicts["D1_finestra_accesa"].title_problems
    assert [n for n, q in verdicts.items() if q.ok] == ["D2_bicchiere_luce", "R3_disco_chiaro_matite"]
    assert all(q.optional_missing == ("subtitle",) for q in verdicts.values()), "the fixture config's subtitle is not the real book's: reported, never fatal"


def test_run_reads_every_cover_writes_qc_json_and_validate_checks_completeness(render_book, real_config):
    from tiiny_covers.compose import run as compose_run
    compose_run(render_book, real_config, OFFLINE)
    covers = sorted(render_book.covers.glob("*.png"))
    fake = FakeClient({verify.QC_PROMPT[:40]: CLEAN})
    summary = verify.run(render_book, real_config, RunContext(fake, 0, False, log=lambda _: None))
    qc = verify.load_qc(render_book)
    assert isinstance(qc, dict) and sorted(qc) == [c.stem for c in covers] and summary == f"{len(covers)} cover(s) read, 0 flagged: none"
    assert all(entry["ok"] and entry["seconds"] >= 0 and entry["lang"] == "it" for entry in qc.values())
    assert [call[4]["files"] for call in fake.calls if call[0] == "text"] == [[c] for c in covers]
    assert verify.validate(render_book, real_config) == []
    planned = verify.plan(render_book, real_config)
    assert len(planned) == len(covers) and planned[0].startswith(f"tiiny run -p '<prompt: {len(verify.QC_PROMPT)} chars>' -m ") and " -f " in planned[0]
    qc.pop(covers[0].stem)
    render_book.qc.write_text(json.dumps(qc), encoding="utf-8")
    assert verify.validate(render_book, real_config) == [f"verify: {covers[0].stem} not read"]
    render_book.qc.write_text("{not json", encoding="utf-8")
    assert verify.load_qc(render_book) == "qc.json unreadable or malformed (JSONDecodeError)"
    render_book.qc.write_text('[1, 2]', encoding="utf-8")
    assert verify.load_qc(render_book) == "qc.json is not an object of covers"
