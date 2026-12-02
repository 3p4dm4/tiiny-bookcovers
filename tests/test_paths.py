"""paths.py: every pipeline file is named once and lives under the book directory."""

from __future__ import annotations

from pathlib import Path

import pytest

from tiiny_covers.paths import STEP_DIRS, BookPaths, book_dir, find_project_root, slugify


ARG_METHODS = {"idea_file": "p", "research_cover": "9780000000000", "render": "x", "cover": "x", "under_root": "renders/x.png"}


def test_every_file_is_under_the_book_root(book: BookPaths):
    for name in dir(book):
        if name.startswith("_") or name in {"root", "relative", "ensure_dirs", *ARG_METHODS}:
            continue
        value = getattr(book, name)
        assert isinstance(value, Path) and value.is_relative_to(book.root), name
    for name, arg in ARG_METHODS.items():
        assert getattr(book, name)(arg).is_relative_to(book.root), name


def test_under_root_refuses_escapes(book: BookPaths):
    with pytest.raises(ValueError):
        book.under_root("../outside.png")
    with pytest.raises(ValueError):
        book.under_root("/etc/passwd")


def test_relative_round_trips(book: BookPaths):
    assert book.relative(book.cover("a")) == "covers/a.png"


def test_ensure_dirs_is_idempotent(book: BookPaths):
    book.ensure_dirs()
    book.ensure_dirs()
    assert all((book.root / d).is_dir() for d in STEP_DIRS)


def test_slugify_and_book_dir(tmp_path: Path):
    assert slugify("Cenere e sole") == "cenere_e_sole"
    assert slugify("  G2: bicchiere! ") == "g2_bicchiere"
    with pytest.raises(ValueError):
        slugify("!!!")
    assert book_dir(tmp_path, "x") == tmp_path / "data" / "x"


def test_find_project_root_from_a_nested_directory(project_root: Path):
    assert find_project_root(project_root / "src" / "tiiny_covers") == project_root
    assert find_project_root(Path("/")) is None
