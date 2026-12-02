"""Shared fixtures: the real project root and a throwaway book directory with a valid `book.toml`."""

from __future__ import annotations

from pathlib import Path

import pytest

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
