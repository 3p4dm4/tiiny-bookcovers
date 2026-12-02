"""Shared fixtures: the real project root and a throwaway book directory with a valid `book.toml`."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths, find_project_root

MINIMAL_TOML = """
[book]
title = "Cenere e sole"
title_parts = ["Cenere ", "e sole"]
subtitle = ["Un viaggio interiore per cambiare prospettiva", "e ritrovare la propria luce"]
author = "A. N. Other"

[typography]
title_font = "{font}"
subtitle_font = "{font}"
author_font = "{font}"
"""
FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/noto/NotoSerifDisplay-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
)
IVORY = (240, 232, 215)
NAVY = (28, 40, 78)


def write_render(path: Path, ground: tuple[int, int, int] = IVORY, motif: tuple[int, int, int] = NAVY) -> Path:
    """A synthetic 832x1280 render: flat ground, one motif centred below the title band."""
    from PIL import ImageDraw

    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", (832, 1280), ground)
    ImageDraw.Draw(img).ellipse((266, 750, 566, 1050), fill=motif)
    img.save(path)
    return path



@pytest.fixture(scope="session")
def project_root() -> Path:
    root = find_project_root(Path(__file__))
    assert root is not None, "tests must run inside the tiiny_covers project"
    return root


@pytest.fixture
def font_file(tmp_path: Path) -> Path:
    """Stands in for a font: config validates existence, not rendering."""
    font = tmp_path / "Font.ttf"
    font.write_bytes(b"")
    return font


@pytest.fixture
def minimal_toml(font_file: Path) -> str:
    return MINIMAL_TOML.format(font=font_file)


def _write_book(tmp_path: Path, toml_text: str, slug: str = "test_book") -> BookPaths:
    root = tmp_path / "data" / slug
    root.mkdir(parents=True)
    (root / "book.toml").write_text(toml_text, encoding="utf-8")
    return BookPaths(root)


@pytest.fixture
def make_book(tmp_path: Path):
    """Factory: `make_book(toml_text)` -> BookPaths with that book.toml under a fake project root."""
    return lambda toml_text: _write_book(tmp_path, toml_text)


@pytest.fixture
def book(minimal_toml: str, make_book) -> BookPaths:
    return make_book(minimal_toml)


@pytest.fixture
def config(book: BookPaths) -> BookConfig:
    return BookConfig.load(book.config)


@pytest.fixture(scope="session")
def real_font() -> Path:
    """A font Pillow can load (config validation only checks existence)."""
    from PIL import ImageFont

    for candidate in FONT_CANDIDATES:
        if Path(candidate).is_file():
            ImageFont.truetype(candidate, 12)
            return Path(candidate)
    pytest.fail("no loadable TTF font on this machine")


@pytest.fixture
def render_book(tmp_path: Path, real_font: Path) -> BookPaths:
    """A book with real fonts and two synthetic renders (legacy names)."""
    book = _write_book(tmp_path, MINIMAL_TOML.format(font=real_font), slug="render_book")
    book.ensure_dirs()
    write_render(book.render("L1_bicchiere_notte"))
    write_render(book.render("D1_finestra_accesa"), ground=NAVY, motif=(244, 190, 92))
    return book


@pytest.fixture
def real_config(render_book: BookPaths) -> BookConfig:
    """Config whose fonts Pillow can load (lives in the render_book directory)."""
    return BookConfig.load(render_book.config)
