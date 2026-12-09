"""research.py: cover URL, JPEG-only fetch, run with a fake fetcher + fake VLM, four-section validator."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from tiiny_covers import research
from tiiny_covers.config import BookConfig
from conftest import FakeClient, MINIMAL_TOML, UI_CHECK_STUB

ISBN = "9788804712345"
ANALYSIS = "## Recurring schemes\nEmblem on a flat ground.\n## Thumbnail verdicts\nOnly the emblem survives.\n## Clichés to avoid\nSilhouette on a cliff.\n## Free space\nUpper third.\n"


def _book(make_book, font_file, isbns: str = f'["{ISBN}"]') -> tuple[Path, BookConfig]:
    root = make_book(MINIMAL_TOML.format(font=font_file, ui_check=UI_CHECK_STUB) + f"\n[research]\nisbns = {isbns}\n")
    return root, BookConfig.load(root.config)


def _fake_fetch(url: str, dst: Path, size: tuple[int, int] = (536, 800)) -> Path:
    dst.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, (200, 180, 150)).save(dst, "JPEG")
    return dst


def test_cover_url_and_default_fetch_accept_only_jpegs(tmp_path: Path):
    assert research.cover_url("https://www.ibs.it/images/{isbn}_0_0_536_0_75.jpg", "978-8804712345") == f"https://www.ibs.it/images/{ISBN}_0_0_536_0_75.jpg"
    jpeg, png = tmp_path / "a.jpg", tmp_path / "b.png"
    Image.new("RGB", (10, 10)).save(jpeg, "JPEG")
    Image.new("RGB", (10, 10)).save(png)
    assert research.default_fetch(jpeg.as_uri(), tmp_path / "copy.jpg") == tmp_path / "copy.jpg"
    with pytest.raises(ValueError, match="not a JPEG"):
        research.default_fetch(png.as_uri(), tmp_path / "copy.png")


def test_run_downloads_builds_sheets_and_asks_the_vlm(make_book, make_ctx, real_font):
    book, config = _book(make_book, real_font)
    urls: list[str] = []

    def fetch(url: str, dst: Path) -> Path:
        urls.append(url)
        return _fake_fetch(url, dst)

    fake = FakeClient({"cover art researcher": ANALYSIS})
    ctx, log = make_ctx(fake)
    assert research.run(book, config, ctx, fetch).startswith("1 shelf covers, analysis ")
    assert urls == [f"https://www.ibs.it/images/{ISBN}_0_0_536_0_75.jpg"] and book.research_cover(ISBN).is_file()
    from tiiny_covers.compose import sheet_size
    assert Image.open(book.provino).size == sheet_size(1, 3, 400, 536, 800) and Image.open(book.provino_miniature).size == sheet_size(1, 6, 160, 536, 800)
    assert book.analysis.read_text() == ANALYSIS and fake.calls[0][4]["files"] == [book.provino, book.provino_miniature]
    assert research.run(book, config, ctx, fetch) and len(urls) == 1  # second run: nothing downloaded again
    assert any("downloading" in line for line in log)
    assert research.validate(book, config) == []


def test_validate_reports_every_gap(make_book, make_ctx, real_font):
    book, config = _book(make_book, real_font)
    problems = research.validate(book, config)
    assert f"research/{ISBN}.jpg missing" in problems and "research/provino_grande.jpg missing" in problems and "research/analysis.md missing" in problems
    research.run(book, config, make_ctx(FakeClient({"cover art researcher": ANALYSIS}))[0], lambda url, dst: _fake_fetch(url, dst, (800, 536)))
    problems = research.validate(book, config)
    assert f"research/{ISBN}.jpg: JPEG 800x536, expected portrait JPEG ≥ 160 px wide" in problems
    _fake_fetch("", book.research_cover(ISBN))
    book.analysis.write_text("## Recurring schemes\nonly one", encoding="utf-8")
    assert research.validate(book, config) == ["analysis: section 'Thumbnail verdicts' missing", "analysis: section 'Clichés to avoid' missing", "analysis: section 'Free space' missing"]
    book.config.write_text(book.config.read_text().replace(f'isbns = ["{ISBN}"]', "isbns = []"), encoding="utf-8")
    assert "research: no shelf ISBNs configured" in research.validate(book, BookConfig.load(book.config))
