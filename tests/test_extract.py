"""extract.py: page markers, pages.json, round trip, validators (PDF generated in the test)."""

from __future__ import annotations

import json

import pymupdf

from tiiny_covers import extract
from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.tiiny_client import RunContext


def _write_pdf(path, texts: list[str]) -> None:
    doc = pymupdf.open()
    for text in texts:
        page = doc.new_page()
        page.insert_text((72, 72), text, fontsize=11)
    doc.save(str(path))
    doc.close()


def test_render_text_and_parse_pages_round_trip():
    pages = ["Ciao mondo", "", "Terza pagina\ncon due righe"]
    text = extract.render_text(pages)
    assert text.count("⟦p.") == 3 and text.startswith("⟦p.1⟧\nCiao mondo")
    assert extract.parse_pages(text) == {1: "Ciao mondo", 2: "", 3: "Terza pagina\ncon due righe"}


def test_run_extracts_every_page_with_its_marker(book: BookPaths, config: BookConfig):
    _write_pdf(book.source_pdf, ["Una città di notte", "Il sole sorge"])
    detail = extract.run(book, config, RunContext(None, 0, False))
    assert detail == "2 pages"
    assert extract.parse_pages(book.text.read_text(encoding="utf-8"))[2] == "Il sole sorge"
    pages = json.loads(book.pages.read_text(encoding="utf-8"))["pages"]
    assert [p["page"] for p in pages] == [1, 2] and pages[0]["chars"] > 10
    assert extract.validate(book, config) == []


def test_validate_flags_marker_mismatch(book: BookPaths, config: BookConfig):
    _write_pdf(book.source_pdf, ["a", "b"])
    extract.run(book, config, RunContext(None, 0, False))
    book.text.write_text("⟦p.1⟧\nonly one", encoding="utf-8")
    assert any("markers for [1]" in p for p in extract.validate(book, config))


def test_validate_flags_a_scanned_pdf(book: BookPaths, config: BookConfig):
    _write_pdf(book.source_pdf, ["", ""])
    extract.run(book, config, RunContext(None, 0, False))
    assert any("scanned PDF" in p for p in extract.validate(book, config))


def test_validate_flags_missing_outputs(book: BookPaths, config: BookConfig):
    assert extract.validate(book, config) == ["pages.json or text.txt missing"]
