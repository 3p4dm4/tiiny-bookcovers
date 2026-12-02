"""render.py: plan skips existing renders, run renders the rest, validator catches missing/blank/wrong size."""

from __future__ import annotations

import json

from PIL import Image

from tiiny_covers import render
from conftest import FakeClient, write_render

ENTRIES = {"D1_finestra_accesa": {"prompt": "a window"}, "L1_bicchiere_notte": {"prompt": "a glass"}}


def _prepared(book) -> None:
    book.prompts.write_text(json.dumps(ENTRIES), encoding="utf-8")


def test_plan_skips_renders_on_disk_unless_asked_again(book, config):
    _prepared(book)
    write_render(book.render("D1_finestra_accesa"))
    assert render.pending(book) == [("L1_bicchiere_notte", "a glass")]
    assert render.pending(book, ("D1_finestra_accesa",)) == [("D1_finestra_accesa", "a window"), ("L1_bicchiere_notte", "a glass")]
    planned = render.plan(book, config)
    assert planned == [f"tiiny run image -p '<prompt: 7 chars>' -m {config.model('image')} -o {book.render('L1_bicchiere_notte')} --size 832x1280 --steps 9"]


def test_run_renders_only_the_missing_ones(book, config, make_ctx):
    _prepared(book)
    write_render(book.render("D1_finestra_accesa"))
    fake = FakeClient()
    ctx, log = make_ctx(fake)
    assert render.run(book, config, ctx) == "1 renders, 1 skipped"
    assert book.render("L1_bicchiere_notte").is_file() and fake.calls[0][2] == book.render("L1_bicchiere_notte")
    assert fake.calls[0][4] == f"{config.image_size[0]}x{config.image_size[1]}" and fake.calls[0][5] == config.image_steps
    assert fake.calls[0][6] == config.call_timeout and any("L1_bicchiere_notte: " in line for line in log)
    assert render.run(book, config, ctx) == "0 renders, 2 skipped"
    assert render.validate(book, config) == []


def test_validate_reports_missing_blank_and_wrong_size(book, config):
    _prepared(book)
    assert render.validate(book, config) == ["render D1_finestra_accesa: missing", "render L1_bicchiere_notte: missing"]
    write_render(book.render("D1_finestra_accesa"))
    Image.new("RGB", (64, 64)).save(book.render("L1_bicchiere_notte"))
    assert render.validate(book, config) == ["render L1_bicchiere_notte: 64x64, expected 832x1280"]
    Image.new("RGB", config.image_size, (240, 232, 215)).save(book.render("L1_bicchiere_notte"))
    assert render.validate(book, config) == ["render L1_bicchiere_notte: blank"]
    assert render.validate(book, config) and render.is_blank(book.render("L1_bicchiere_notte"), config.min_std)
    assert not book.prompts.exists() or render.validate(book, config)
    book.prompts.unlink()
    assert render.validate(book, config) == ["no prompts"]
