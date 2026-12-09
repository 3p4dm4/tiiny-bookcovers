"""style.py: palette measured from pixels, brief from the (fake) model, section validator, prompts binding."""

from __future__ import annotations

from PIL import Image

from tiiny_covers import style
from tiiny_covers.paths import BookPaths
from conftest import FakeClient

BRIEF = """## Palette
Midnight blue #1b2a4a carries the ground, warm ochre #d98e32 the emblem, bone #efe6d2 the accent.

## Technique
Two-colour linoleum cut: flat fields, visible grain, thick irregular edges, no gradients.

## Composition
The emblem sits centred in the lower two thirds at half the width; the upper third stays bare ground.

## Rendering rules
No lettering, no photography, no gradients, one ground colour, one emblem colour plus accent.
"""


def _cover(path, top: tuple[int, int, int], bottom: tuple[int, int, int]):
    """A shelf cover stand-in: two flat bands of colour, so the measured palette is known exactly."""
    im = Image.new("RGB", (64, 128), top)
    im.paste(Image.new("RGB", (64, 64), bottom), (0, 64))
    im.save(path)


def _researched(book: BookPaths) -> BookPaths:
    book.ensure_dirs()
    (book.research / "analysis.md").write_text("## Recurring schemes\nflat ground + emblem wins.\n", encoding="utf-8")
    _cover(book.research / "9780000000001.jpg", (255, 0, 0), (0, 0, 255))
    return book


def test_palette_is_measured_from_pixels(tmp_path):
    a, b = tmp_path / "a.jpg", tmp_path / "b.jpg"
    _cover(a, (255, 0, 0), (0, 0, 255))
    _cover(b, (255, 0, 0), (0, 0, 255))
    palette = style.palette_from([a, b])
    assert [hex_code for hex_code, _ in palette[:2]] == ["#ff0000", "#0000ff"]  # the two bands dominate (JPEG edges add faint neighbours, as on real covers)
    assert palette[0][1] > 40 and palette[1][1] > 40


def test_shelf_covers_excludes_contact_sheets(book: BookPaths):
    _researched(book)
    _cover(book.research / "provino_grande.jpg", (1, 1, 1), (2, 2, 2))
    assert [p.name for p in style.shelf_covers(book)] == ["9780000000001.jpg"]


def test_run_writes_the_brief_and_validates(book: BookPaths, config, make_ctx):
    _researched(book)
    ctx, _lines = make_ctx(FakeClient(answers={"style brief": BRIEF}))
    detail = style.run(book, config, ctx)
    assert detail.startswith("1 shelf covers") and book.style.is_file()
    assert style.validate(book, config) == []
    assert style.load(book) == BRIEF.strip()


def test_validate_flags_missing_sections(book: BookPaths, config):
    book.ensure_dirs()
    book.style.write_text(BRIEF.replace("## Technique", "## Styles"), encoding="utf-8")
    assert style.validate(book, config) == ["style: section 'Technique' missing"]


def test_load_is_empty_before_the_phase_runs(book: BookPaths):
    book.ensure_dirs()
    assert style.load(book) == ""
