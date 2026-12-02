"""gallery.py: rendered page content, escaping, states, and the ui_check gate wired into validate (real files)."""

from __future__ import annotations

import json

import pytest
from dataclasses import replace

from tiiny_covers import gallery
from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.state import Entry, append, save
from tiiny_covers.tiiny_client import CANNOT_LOAD, RUNNING, RunContext

OFFLINE = RunContext(None, 0, False, log=lambda _: None)


def _prompts(book: BookPaths, prompt: str = "A glass of water at night, plain ivory ground, large empty upper third") -> None:
    book.prompts.write_text(json.dumps({name: {"prompt": prompt, "enlarged": i == 0} for i, name in enumerate(("D1_finestra_accesa", "L1_bicchiere_notte"))}), encoding="utf-8")


def _composed(render_book: BookPaths, real_config: BookConfig, records=None) -> None:
    from tiiny_covers.compose import run as compose_run
    compose_run(render_book, real_config, OFFLINE)
    _prompts(render_book)
    save(render_book, records or [append([], Entry("compose", "ok", {}, {}, model_state=None))])


def test_context_has_cards_chips_and_sheets(render_book: BookPaths, real_config: BookConfig):
    _composed(render_book, real_config, [append([], Entry("render", "ok", {}, {}, model="Tongyi-MAI/Z-Image-Turbo", model_state=RUNNING)),
                                         append([], Entry("ideas", "stopped", {}, {}, model="huihui-ai/Huihui-Ornith-1.5-35B-A3B-abliterated-Turbo", model_state=CANNOT_LOAD, detail="free 16%"))])
    ctx = gallery.build_context(render_book, real_config, __import__("tiiny_covers.state", fromlist=["load"]).load(render_book))
    assert [c.name for c in ctx["cards"]] == ["D1_finestra_accesa", "L1_bicchiere_notte"] and ctx["enlarged"] == 1
    assert all(c.thumb.startswith("data:image/jpeg;base64,") and c.thumb_size[0] == 160 for c in ctx["cards"])
    chips = {c["step"]: c for c in ctx["chips"]}
    assert chips["render"]["state"] == RUNNING and chips["render"]["model"] == "Z-Image-Turbo"
    assert chips["ideas"]["state"] == CANNOT_LOAD and chips["ideas"]["status"] == "stopped"
    assert chips["extract"]["state"] == "not needed" and chips["prompts"]["state"] == "not yet"


def test_render_escapes_book_text_and_links_every_cover(render_book: BookPaths, real_config: BookConfig):
    _composed(render_book, real_config)
    html = gallery.render(gallery.build_context(render_book, real_config, []))
    assert html.count('<li class="card') == 2 and 'href="covers/L1_bicchiere_notte.png"' in html
    assert 'href="CONFRONTO.png"' in html and 'href="MINIATURE_160px.png"' in html
    assert "{{" not in html
    config_xss = replace(real_config, raw={**real_config.raw, "book": {**real_config.raw["book"], "author": "Eve <script>alert(1)</script>"}})
    html = gallery.render(gallery.build_context(render_book, config_xss, []))
    assert "<script>alert(1)</script>" not in html and "&lt;script&gt;" in html


def test_empty_state_without_covers(book: BookPaths, config: BookConfig):
    html = gallery.render(gallery.build_context(book, config, []))
    assert "No covers yet" in html and 'id="export-redo"' not in html


def test_run_writes_the_page_and_validate_is_clean_including_ui_check(render_book: BookPaths, real_config: BookConfig):
    _composed(render_book, real_config)
    detail = gallery.run(render_book, real_config, OFFLINE)
    assert detail == "2 covers" and render_book.gallery.is_file()
    assert gallery.validate(render_book, real_config) == []


def test_validate_catches_a_missing_page_an_unlinked_cover_and_a_raw_color(render_book: BookPaths, real_config: BookConfig):
    assert gallery.validate(render_book, real_config) == ["gallery.html missing"]
    _composed(render_book, real_config)
    gallery.run(render_book, real_config, OFFLINE)
    html = render_book.gallery.read_text(encoding="utf-8").replace('href="covers/L1_bicchiere_notte.png"', 'href="#"')
    render_book.gallery.write_text(html + "<style>.x{color:#123456}</style>", encoding="utf-8")
    problems = gallery.validate(render_book, real_config)
    assert any("does not link L1_bicchiere_notte.png" in p for p in problems)
    assert any(p.startswith("ui_check rule/color-raw") for p in problems), problems


def test_cards_show_the_visual_qc_verdict_when_verify_ran(render_book: BookPaths, real_config: BookConfig):
    _composed(render_book, real_config)
    names = sorted(p.stem for p in render_book.covers.glob("*.png"))
    assert len(names) == 2
    render_book.qc.parent.mkdir(parents=True)
    render_book.qc.write_text(json.dumps({names[0]: {"ok": True, "problems": []},
                                           names[1]: {"ok": False, "problems": ["stray page number: 12"]}}), encoding="utf-8")
    prompts = json.loads(render_book.prompts.read_text(encoding="utf-8"))
    cards = {c.name: c for c in gallery.cover_cards(render_book, prompts)}
    assert cards[names[0]].qc == "ok" and cards[names[1]].qc == "stray page number: 12"
    html = gallery.render(gallery.build_context(render_book, real_config, []))
    assert 'class="card__qc" data-ok="true">QC: ok<' in html and 'class="card__qc" data-ok="false">QC: stray page number: 12<' in html
    assert html.count('class="card__qc"') == 2
    render_book.qc.write_text(json.dumps({names[0]: {"ok": True, "problems": []}}), encoding="utf-8")
    assert {c.name: c.qc for c in gallery.cover_cards(render_book, prompts)} == {names[0]: "ok", names[1]: None}
    render_book.qc.write_text("{broken", encoding="utf-8")
    with pytest.raises(ValueError, match="unreadable"):
        gallery.cover_cards(render_book, {})
