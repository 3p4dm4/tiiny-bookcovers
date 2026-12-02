"""verify.py: normalization, page window, printed-page mapping, invented citation dropped."""

from __future__ import annotations

from tiiny_covers import verify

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
