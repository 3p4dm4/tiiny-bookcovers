"""make_demo_book.py: the public demo stays fictional — synthetic renders, no personal data, valid state chain."""

from __future__ import annotations

import importlib.util
import tomllib
from pathlib import Path
from types import ModuleType

import pytest
from PIL import Image, ImageStat

from tiiny_covers import state

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_demo_book.py"


@pytest.fixture
def demo_script() -> ModuleType:
    """The script loaded by path (scripts/ is not a package; pythonpath is only src/)."""
    spec = importlib.util.spec_from_file_location("make_demo_book", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_renders_are_non_blank_pngs(demo_script: ModuleType, tmp_path: Path):
    files = demo_script.write_renders(tmp_path / "renders")
    assert len(files) == len(demo_script.RENDER_DRAWERS) == 4
    for f in files:
        img = Image.open(f)
        assert img.size == (demo_script.W, demo_script.H)
        assert ImageStat.Stat(img.convert("L")).stddev[0] > 6.0  # the pipeline's min_std rule


def test_book_toml_is_fictional_and_valid(demo_script: ModuleType):
    book = tomllib.loads(demo_script.BOOK_TOML)["book"]
    assert book["title"] == "Tiiny Pocket" and book["author"] == "A. N. Other" and book["language"] == "en"
    assert len(book["title_parts"]) <= 3  # the config caps title parts; typeset draws one line
    for secret in ("the owner", "Other", "Cenere e sole"):
        assert secret not in demo_script.BOOK_TOML


def test_prompts_cover_every_render(demo_script: ModuleType):
    assert set(demo_script.PROMPTS) == set(demo_script.RENDER_DRAWERS)
    assert all(demo_script.PROMPTS[n]["prompt"] and demo_script.PROMPTS[n]["concept"] for n in demo_script.PROMPTS)


def test_phase_records_pass_the_hash_chain(demo_script: ModuleType):
    records = demo_script.phase_records()
    assert state.verify_chain(records) == []
    assert [r.step for r in records] == ["extract", "research", "ideas", "prompts", "render", "compose", "verify", "gallery"]