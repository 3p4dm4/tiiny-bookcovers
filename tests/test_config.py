"""config.py: defaults applied, validation rules, typed access (behaviour, not calls)."""

from __future__ import annotations

import tomllib

import pytest

from tiiny_covers.config import (
    CANVAS_HEIGHT, CANVAS_WIDTH, DEFAULTS, DEFAULT_IMAGE_MODEL, DEFAULT_VLM, PHASES, BookConfig, merge_defaults, validate,
)


def test_defaults_fill_every_section():
    merged = merge_defaults({"book": {"title": "T", "author": "A"}})
    assert merged["image"]["size"] == f"{CANVAS_WIDTH}:{CANVAS_HEIGHT}"
    assert merged["models"] == {"vlm": DEFAULT_VLM, "image": DEFAULT_IMAGE_MODEL}
    assert merged["emblem"]["top"] == 400 and merged["typography"]["dark_threshold"] == 120  # legacy values
    assert set(merged["budgets"]) >= set(PHASES)


def test_merge_keeps_defaults_inside_overridden_sections():
    merged = merge_defaults({"typography": {"palette_dark": {"sole": [1, 2, 3]}}})
    assert merged["typography"]["palette_dark"]["sole"] == [1, 2, 3]
    assert merged["typography"]["palette_dark"]["rest"] == DEFAULTS["typography"]["palette_dark"]["rest"]


def test_minimal_book_loads_and_has_no_violations(book):
    cfg = BookConfig.load(book.config)
    assert cfg.validate() == []
    assert cfg.title_parts == ("Cenere ", "e sole") and cfg.subtitle[0].startswith("Un viaggio")
    assert cfg.image_size == (832, 1280) and cfg.model("vlm") == DEFAULT_VLM


def test_title_parts_default_to_the_title():
    merged = merge_defaults({"book": {"title": "Titolo", "author": "A"}})
    assert BookConfig(merged).title_parts == ("Titolo",)


def test_title_parts_must_rebuild_the_title():
    merged = merge_defaults({"book": {"title": "Cenere e sole", "author": "A", "title_parts": ["Luna", "bianca"]}})
    assert any("title_parts" in m for m in validate(merged))


@pytest.mark.parametrize(
    "raw, needle",
    [
        ({"book": {"author": "A"}}, "book.title"),
        ({"book": {"title": "T"}}, "book.author"),
        ({"models": {"vlm": "not-a-model-id"}}, "models.vlm"),
        ({"image": {"size": "832x1280"}}, "image.size"),
        ({"image": {"steps": 0}}, "image.steps"),
        ({"typography": {"title_font": "/nonexistent/font.ttf"}}, "font not found"),
        ({"typography": {"palette_dark": {"sole": [300, 0, 0]}}}, "palette_dark.sole"),
        ({"emblem": {"max_scale": 1.0}}, "min_scale <= max_scale"),
        ({"ideas": {"personas": ["Art Director"]}}, "ideas.personas"),
        ({"prompts": {"max_words": 5}}, "prompts.max_words"),
        ({"budgets": {"render": -1}}, "budgets.render"),
        ({"typographie": {"title_size": 10}}, "unknown key: typographie"),
        ({"typography": {"title_sise": 10}}, "unknown key: typography.title_sise"),
    ],
)
def test_each_rule_fires_for_its_defect(raw, needle):
    problems = validate(merge_defaults({**{"book": {"title": "T", "author": "A"}}, **raw}))
    assert any(needle in p for p in problems), problems


def test_load_rejects_a_broken_file_with_all_problems(make_book):
    broken = "\n".join([
        "[book]", 'title = "T"', 'author = "A"', "", "[typography]",
        'title_font = "/nonexistent.ttf"', 'subtitle_font = "/x.ttf"', 'author_font = "/x.ttf"', "",
        "[image]", 'size = "big"', "",
    ])
    paths = make_book(broken)
    with pytest.raises(ValueError) as exc:
        BookConfig.load(paths.config)
    text = str(exc.value)
    assert "font not found" in text and "image.size" in text


def test_load_reports_toml_syntax_errors(make_book):
    paths = make_book("[book\ntitle = ")
    with pytest.raises(tomllib.TOMLDecodeError):
        BookConfig.load(paths.config)
