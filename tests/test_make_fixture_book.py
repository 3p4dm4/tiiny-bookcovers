"""make_fixture_book.py: the fixture carries the v2 renders with the prompts recorded in prompts.tsv (sprint 1, A5)."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path
from types import ModuleType

import fitz
import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_fixture_book.py"


@pytest.fixture
def fixture_book(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[ModuleType, Path]:
    """The script loaded by path, pointed at a fake legacy tree: 2 renders, 1 recorded prompt, 2 ISBNs."""
    spec = importlib.util.spec_from_file_location("make_fixture_book", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    legacy = tmp_path / "legacy" / "sdn_cop"
    (legacy / "v2").mkdir(parents=True)
    (legacy / "rif").mkdir()
    (legacy / "brief.md").write_text(
        "# Brief\n\n## Testo integrale\n\nPrimo paragrafo.\n\nSecondo paragrafo.\n\n## Altro\n\nFuori.\n", encoding="utf-8")
    (legacy / "rif" / "00_RIFERIMENTI.md").write_text(
        "- 9788804712345 Libro\n- 9788804712346 Libro\n- 9788804712345 ripetuto\n", encoding="utf-8")
    (legacy / "v2" / "B_bicchiere_luce.png").write_bytes(b"\x89PNG fake")
    (legacy / "v2" / "A_finestra.png").write_bytes(b"\x89PNG fake")
    (legacy / "v2" / "prompts.tsv").write_text(
        "A_finestra\tBook cover, a lit window at night.\n\nB_bicchiere_luce\nmalformed without tab\n", encoding="utf-8")
    monkeypatch.setattr(module, "LEGACY", legacy)
    return module, tmp_path / "book"


def test_build_copies_renders_with_their_recorded_prompts(fixture_book):
    module, target = fixture_book
    built = module.build(target)
    prompts = json.loads((built / "prompts.json").read_text(encoding="utf-8"))
    assert prompts == {
        "A_finestra": {"prompt": "Book cover, a lit window at night.", "concept": "finestra"},
        "B_bicchiere_luce": {"prompt": "", "concept": "bicchiere luce"},  # its tsv row has no tab: no prompt
    }
    assert sorted(p.name for p in (built / "renders").glob("*.png")) == ["A_finestra.png", "B_bicchiere_luce.png"]
    assert (built / "renders" / "A_finestra.png").read_bytes() == b"\x89PNG fake"


def test_build_writes_the_book_from_the_legacy_material(fixture_book):
    module, target = fixture_book
    built = module.build(target)
    with fitz.open(built / "book.pdf") as doc:
        pages = len(doc)
        text = doc[0].get_text()
    assert pages == 1 and "Primo paragrafo." in text and "Fuori." not in text  # only the full text section
    toml = (built / "book.toml").read_text(encoding="utf-8")
    assert '[research]\nisbns = ["9788804712345", "9788804712346"]' in toml


def test_pages_split_at_the_limit_keeping_paragraphs_whole(fixture_book):
    module, _ = fixture_book
    pages = module._pages(["a" * 100, "b" * 100, "c" * 100], limit=250)
    assert pages == ["a" * 100 + "\n\n" + "b" * 100 + "\n\n", "c" * 100]
