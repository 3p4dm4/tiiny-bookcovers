"""compose.py: emblem enlargement, palette choice, typesetting and sheets on synthetic renders (real fonts)."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image, ImageChops

from tiiny_covers import compose
from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.tiiny_client import RunContext

IVORY = (240, 232, 215)
NAVY = (28, 40, 78)
OFFLINE = RunContext(None, 0, False, log=lambda _: None)


def _diff_box(a: Path, b: Path):
    return ImageChops.difference(Image.open(a).convert("RGB"), Image.open(b).convert("RGB")).getbbox()


def _colors(img: Image.Image) -> set[tuple]:
    return {c for _, c in img.getcolors(maxcolors=1 << 20)}


def test_enlarge_leaves_a_flat_render_untouched(render_book: BookPaths, real_config: BookConfig):
    flat = render_book.render("_flat")
    Image.new("RGB", real_config.image_size, IVORY).save(flat)
    out = render_book.cover("_flat")
    assert compose.enlarge_emblem(flat, out, real_config.emblem, *real_config.image_size) is False
    assert _diff_box(flat, out) is None
    flat.unlink()
    out.unlink()


def test_enlarge_grows_the_motif_below_the_title_band(render_book: BookPaths, real_config: BookConfig):
    src = render_book.render("L1_bicchiere_notte")
    out = render_book.cover("L1_bicchiere_notte")
    assert compose.enlarge_emblem(src, out, real_config.emblem, *real_config.image_size) is True
    box = _diff_box(src, out)
    assert box is not None and box[1] >= real_config.emblem["top"], box  # nothing above the title band changes
    assert Image.open(out).size == real_config.image_size
    out.unlink()


def test_enlarge_refuses_a_render_of_the_wrong_size(render_book: BookPaths, real_config: BookConfig):
    bad = render_book.render("_bad")
    Image.new("RGB", (64, 64), IVORY).save(bad)
    with pytest.raises(ValueError, match="64x64"):
        compose.enlarge_emblem(bad, render_book.cover("_bad"), real_config.emblem, *real_config.image_size)


def test_typeset_uses_the_dark_palette_on_a_night_ground(real_config: BookConfig):
    width, height = real_config.image_size
    img = Image.new("RGB", (width, height), (10, 12, 30))  # dark ground that is not a palette colour
    compose.typeset(img, real_config.typography, real_config.title_parts, real_config.subtitle, real_config.author, width)
    present = _colors(img.crop((0, 0, width, real_config.typography["title_y"] + 200)))
    dark = {tuple(v) for v in real_config.typography["palette_dark"].values()}
    light = {tuple(v) for v in real_config.typography["palette_light"].values()}
    assert present & dark and not present & light


def test_typeset_draws_the_author_uppercase_and_tracked(real_config: BookConfig):
    width, _ = real_config.image_size
    img = Image.new("RGB", real_config.image_size, IVORY)
    compose.typeset(img, real_config.typography, real_config.title_parts, real_config.subtitle, "a. n. other", width)
    typo = real_config.typography
    band = img.crop((0, typo["author_y"], width, typo["author_y"] + typo["author_size"] + 10))
    assert tuple(typo["palette_light"]["author"]) in _colors(band)


def test_compose_cover_typesets_every_render(render_book: BookPaths, real_config: BookConfig):
    src = render_book.render("D1_finestra_accesa")
    cover = render_book.cover("D1_finestra_accesa")
    compose.compose_cover(src, cover, real_config)
    assert Image.open(cover).size == real_config.image_size
    assert _diff_box(src, cover) is not None


def test_run_builds_every_cover_and_both_sheets(render_book: BookPaths, real_config: BookConfig):
    messages: list[str] = []
    detail = compose.run(render_book, real_config, RunContext(None, 0, False, log=messages.append))
    assert detail == "2 covers" and any("emblem enlarged" in m for m in messages)
    assert sorted(p.name for p in render_book.covers.glob("*.png")) == ["D1_finestra_accesa.png", "L1_bicchiere_notte.png"]
    assert Image.open(render_book.confronto).size == compose.sheet_size(2, 3, 400, *real_config.image_size)
    assert Image.open(render_book.miniature).size == compose.sheet_size(2, 6, 160, *real_config.image_size)
    assert compose.validate(render_book, real_config) == []


def test_run_without_renders_is_an_input_error(book: BookPaths, config: BookConfig):
    with pytest.raises(FileNotFoundError):
        compose.run(book, config, OFFLINE)


def test_validate_reports_missing_outputs(render_book: BookPaths, real_config: BookConfig):
    compose.run(render_book, real_config, OFFLINE)
    render_book.cover("L1_bicchiere_notte").unlink()
    problems = compose.validate(render_book, real_config)
    assert any("L1_bicchiere_notte" in p for p in problems)
    for p in render_book.renders.glob("*.png"):
        p.unlink()
    assert compose.validate(render_book, real_config) == ["no renders"]
