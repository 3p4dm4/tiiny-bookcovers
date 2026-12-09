"""cli.py: every command through Typer's CliRunner, with the exit codes of the contract (0 ok, 1 failed, 2 not ready/usage)."""

from __future__ import annotations

import json

from conftest import MINIMAL_TOML, UI_CHECK_STUB, write_pdf, write_render
from typer.testing import CliRunner

from tiiny_covers import __version__, cli, state
from tiiny_covers.paths import BookPaths

runner = CliRunner()
PROMPTS = {"D1_finestra_accesa": {"prompt": "a window"}}


def _book(tmp_path, real_font, slug="cli_book") -> BookPaths:
    from conftest import _write_book
    book = _write_book(tmp_path, MINIMAL_TOML.format(font=real_font, ui_check=UI_CHECK_STUB), slug=slug)
    write_pdf(book.source_pdf, ["Una città di notte"])
    book.ensure_dirs()
    write_render(book.render("D1_finestra_accesa"))
    book.prompts.write_text(json.dumps(PROMPTS), encoding="utf-8")
    return book


def test_version_and_help():
    result = runner.invoke(cli.app, ["--version"])
    assert result.exit_code == 0 and result.output.strip() == __version__
    result = runner.invoke(cli.app, ["--help"])
    assert result.exit_code == 0 and all(word in result.output for word in ("init", "run", "step", "redo", "audit"))


def test_init_writes_a_starter_book_and_refuses_to_overwrite(tmp_path):
    target = tmp_path / "data" / "new_book"
    result = runner.invoke(cli.app, ["init", str(target), "--title", 'Un "titolo"', "--author", 'Chi "x"'])
    assert result.exit_code == 0, result.output
    toml = (target / "book.toml").read_text()
    assert "title = \"Un 'titolo'\"" in toml and "author = \"Chi 'x'\"" in toml and (target / "renders").is_dir()
    assert runner.invoke(cli.app, ["init", str(target), "--title", "t", "--author", "a"]).exit_code == 2


def test_run_offline_dry_run_and_real_then_audit(tmp_path, real_font):
    book = _book(tmp_path, real_font)
    result = runner.invoke(cli.app, ["run", str(book.root), "--offline", "--dry-run"])
    assert result.exit_code == 0, result.output
    assert "extract · none · not needed · proceeds" in result.output and "would run extract" in result.output
    result = runner.invoke(cli.app, ["run", str(book.root), "--offline", "--report"])
    assert result.exit_code == 0, result.output
    assert book.gallery.is_file() and "| extract | ok |" in result.output and "| gallery | ok |" in result.output
    result = runner.invoke(cli.app, ["run", str(book.root), "--offline"])
    assert result.exit_code == 0 and result.output.count("skipped") >= 3
    result = runner.invoke(cli.app, ["audit", str(book.root)])
    assert result.exit_code == 0 and "no drift" in result.output and book.audit.read_text().count("OK no drift") == 1
    book.cover("D1_finestra_accesa").unlink()
    result = runner.invoke(cli.app, ["audit", str(book.root)])
    assert result.exit_code == 1 and "D1_finestra_accesa.png" in result.output and "DRIFT" in book.audit.read_text().splitlines()[-1]


def test_usage_errors_are_exit_2(tmp_path, real_font):
    book = _book(tmp_path, real_font)
    assert runner.invoke(cli.app, ["run", str(tmp_path / "nope")]).exit_code == 2
    result = runner.invoke(cli.app, ["step", str(book.root), "bogus"])
    assert result.exit_code == 2 and "unknown step" in result.output
    bad_font = tmp_path / "data" / "bad"
    bad_font.mkdir()
    (bad_font / "book.toml").write_text('[book]\ntitle = 5\n', encoding="utf-8")
    assert runner.invoke(cli.app, ["run", str(bad_font)]).exit_code == 2


def test_step_and_redo(tmp_path, real_font, monkeypatch):
    book = _book(tmp_path, real_font)
    calls: list = []
    monkeypatch.setattr(cli, "TiinyClient", lambda: __import__("conftest").FakeClient())
    assert runner.invoke(cli.app, ["step", str(book.root), "gallery"]).exit_code == 2  # no covers yet: not ready
    result = runner.invoke(cli.app, ["step", str(book.root), "compose"])
    assert result.exit_code == 0 and book.cover("D1_finestra_accesa").is_file()
    result = runner.invoke(cli.app, ["redo", str(book.root), "nope"])
    assert result.exit_code == 1 and "unknown covers" in result.output
    result = runner.invoke(cli.app, ["redo", str(book.root), "D1_finestra_accesa"])
    assert result.exit_code == 0 and "| render | ok |" not in result.output and book.gallery.is_file()
    assert [r.step for r in state.load(book)][-3:] == ["render", "compose", "gallery"]
