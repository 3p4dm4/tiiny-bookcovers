"""pipeline.py: readiness table, checkpoint skip on unchanged inputs, stop on first violation, budget, dry-run, exit codes."""

from __future__ import annotations

import json
from dataclasses import replace

from conftest import FakeClient, MINIMAL_TOML, UI_CHECK_STUB, write_pdf, write_render
from tiiny_covers import compose, pipeline, state
from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.tiiny_client import CANNOT_LOAD, NOT_RUNNING, RUNNING, RunContext

OFFLINE = RunContext(None, 0, False, log=lambda _: None)
PROMPTS = {"D1_finestra_accesa": {"prompt": "a window"}, "L1_bicchiere_notte": {"prompt": "a glass"}}


def _prepared(tmp_path, real_font, budgets: str = "") -> tuple[BookPaths, BookConfig]:
    from conftest import _write_book
    book = _write_book(tmp_path, MINIMAL_TOML.format(font=real_font, ui_check=UI_CHECK_STUB) + budgets, slug="pipe_book")
    write_pdf(book.source_pdf, ["Una città di notte", "Il sole sorge"])
    book.ensure_dirs()
    for name in PROMPTS:
        write_render(book.render(name))
    book.prompts.write_text(json.dumps(PROMPTS), encoding="utf-8")
    return book, BookConfig.load(book.config)


def _lines() -> list[str]:
    lines: list[str] = []
    return lines


def test_readiness_states_and_their_actions(config: BookConfig):
    none = pipeline.readiness(pipeline.STEPS["extract"], config, None, dry_run=False)
    assert (none.state, none.action) == ("not needed", "proceeds")
    vlm, image = config.model("vlm"), config.model("image")
    fake = FakeClient(states={vlm: CANNOT_LOAD, image: RUNNING})
    rd = pipeline.readiness(pipeline.STEPS["research"], config, fake, dry_run=False)
    assert rd.state == CANNOT_LOAD and rd.action.startswith("cannot load") and pipeline.blocked(rd, False)
    assert pipeline.readiness(pipeline.STEPS["render"], config, fake, False).action == "already running"
    offline = pipeline.readiness(pipeline.STEPS["ideas"], config, None, False)
    assert offline.state == pipeline.UNREACHABLE and offline.action.startswith("no device connection")
    not_running = FakeClient(states={vlm: NOT_RUNNING})
    assert pipeline.readiness(pipeline.STEPS["ideas"], config, not_running, True).action.startswith("would load: tiiny load")
    assert not pipeline.blocked(pipeline.readiness(pipeline.STEPS["ideas"], config, not_running, False), False)
    assert pipeline.format_readiness(none) == "extract · none · not needed · proceeds"


def test_offline_run_executes_composes_and_galleries_then_skips_unchanged_steps(tmp_path, real_font):
    book, config = _prepared(tmp_path, real_font)
    lines = _lines()
    code, outcomes = pipeline.run(book, config, OFFLINE, offline=True, out=lines.append)
    assert code == pipeline.EXIT_OK and [o.step for o in outcomes] == ["extract", "compose", "gallery"]
    assert all(o.status == "ok" for o in outcomes) and book.gallery.is_file()
    records = state.load(book)
    assert [r.step for r in records] == ["extract", "compose", "gallery"] and state.verify_chain(records) == []
    assert records[1].inputs["#version"] == "1" and "renders/L1_bicchiere_notte.png" in records[1].inputs
    assert any("extract · none · not needed · proceeds" in line for line in lines) and any("skipped" in line for line in lines) is False
    code, outcomes = pipeline.run(book, config, OFFLINE, offline=True, out=lines.append)
    assert code == pipeline.EXIT_OK and all(o.status == "skipped" for o in outcomes) and len(state.load(book)) == 3
    book.prompts.write_text(json.dumps({**PROMPTS, "X1_new": {"prompt": "x"}}), encoding="utf-8")
    code, outcomes = pipeline.run(book, config, OFFLINE, offline=True, out=lines.append)
    assert [(o.step, o.status) for o in outcomes] == [("extract", "skipped"), ("compose", "skipped"), ("gallery", "ok")]
    assert len(state.load(book)) == 4 and state.audit(book, state.load(book)) == []


def test_a_violation_stops_the_run_and_downstream_steps_never_run(tmp_path, real_font, monkeypatch):
    book, config = _prepared(tmp_path, real_font)
    monkeypatch.setattr(compose, "validate", lambda paths, cfg: ["render X: missing"])
    code, outcomes = pipeline.run(book, config, OFFLINE, offline=True, out=_lines().append)
    assert code == pipeline.EXIT_FAILED and outcomes[-1].status == state.STATUS_VIOLATION and outcomes[-1].detail == "render X: missing"
    assert not book.gallery.is_file() and state.load(book)[-1].status == "violation"


def test_a_validator_that_breaks_is_one_violation_not_a_traceback(tmp_path, real_font, monkeypatch):
    book, config = _prepared(tmp_path, real_font)
    monkeypatch.setattr(compose, "validate", lambda paths, cfg: (_ for _ in ()).throw(ValueError("boom")))
    code, outcomes = pipeline.run(book, config, OFFLINE, offline=True, out=_lines().append)
    assert code == pipeline.EXIT_FAILED and outcomes[1].status == state.STATUS_VIOLATION and outcomes[1].detail == "compose.validate raised ValueError: boom"
    assert not book.gallery.is_file()


def test_missing_input_stops_with_exit_2_and_an_exception_in_a_step_is_recorded_as_error(tmp_path, real_font):
    book, config = _prepared(tmp_path, real_font)
    book.source_pdf.unlink()
    code, outcomes = pipeline.run(book, config, OFFLINE, steps=("extract",), out=_lines().append)
    assert code == pipeline.EXIT_NOT_READY and outcomes[0].detail == "missing input: book.pdf"
    assert state.load(book)[-1].status == "stopped"
    code, outcomes = pipeline.run(book, config, OFFLINE, steps=("extract",), dry_run=True, out=_lines().append)
    assert code == pipeline.EXIT_OK and outcomes[0].status == "planned" and "inputs not there yet: book.pdf" in outcomes[0].detail
    book.render("L1_bicchiere_notte").write_bytes(b"not a png")
    code, outcomes = pipeline.run(book, config, OFFLINE, steps=("compose",), out=_lines().append)
    assert code == pipeline.EXIT_FAILED and outcomes[0].status == state.STATUS_ERROR and "cannot identify image file" in outcomes[0].detail
    assert state.load(book)[-1].status == "error"


def test_budget_caps_the_call_timeout_and_an_overrun_is_recorded(tmp_path, real_font, monkeypatch):
    book, config = _prepared(tmp_path, real_font)
    capped = replace(config, raw={**config.raw, "budgets": {**config.raw, "budgets": config.raw["budgets"], "call_timeout": min(config.call_timeout, config.budget("gallery"))}})
    assert capped.call_timeout == config.budget("gallery") < config.call_timeout
    clock = iter([0.0, 650.0])
    monkeypatch.setattr(pipeline.time, "monotonic", lambda: next(clock))
    code, outcomes = pipeline.run(book, config, OFFLINE, steps=("extract",), out=_lines().append)
    assert code == pipeline.EXIT_OK and outcomes[0].detail.endswith(" (over budget: 650s > 60s)")
    assert state.load(book)[-1].seconds == 650.0


def test_dry_run_printes_every_phase_and_the_planned_commands_without_touching_state(tmp_path, real_font):
    book, config = _prepared(tmp_path, real_font)
    book.analysis.write_text("## Recurring schemes\nx\n", encoding="utf-8")
    book.render("L1_bicchiere_notte").unlink()
    fake = FakeClient(states={config.model("vlm"): CANNOT_LOAD, config.model("image"): RUNNING})
    ctx = RunContext(fake, 0, True, log=lambda _: None)
    lines = _lines()
    code, outcomes = pipeline.run(book, config, ctx, dry_run=True, out=lines.append)
    assert code == pipeline.EXIT_OK and [o.step for o in outcomes] == list(pipeline.ORDER)
    assert [o.status for o in outcomes] == ["planned", "stopped", "stopped", "stopped", "stopped", "planned", "planned", "stopped", "planned"]
    assert [(o.step, o.model_state) for o in outcomes][:4] == [("extract", "not needed"), ("research", CANNOT_LOAD), ("style", CANNOT_LOAD), ("ideas", CANNOT_LOAD)]
    assert outcomes[5].model_state == RUNNING and outcomes[5].detail.startswith("tiiny run image -p '<prompt")
    text = "\n".join(lines)
    assert "research · " in text and "cannot load" in text and "planned: 1 command(s)" in text and "would run gallery" in text
    assert all(c[0] == "ensure" and c[2] is True for c in fake.calls) and not book.state.exists() and not book.gallery.exists()


def test_dry_run_with_the_vlm_loaded_plans_every_phase_even_before_research_ran(tmp_path, real_font):
    """Regression (S002 T2, real device 2026-12-03): with the VLM loaded the dry-run reached prompts.plan, which
    read ideas/citations.json without a guard and crashed on a book whose research had not run."""
    book, config = _prepared(tmp_path, real_font)
    assert not book.analysis.exists() and not book.citations.exists()
    fake = FakeClient(states={config.model("vlm"): RUNNING, config.model("image"): RUNNING})
    lines = _lines()
    code, outcomes = pipeline.run(book, config, RunContext(fake, 0, True, log=lambda _: None), dry_run=True, out=lines.append)
    assert code == pipeline.EXIT_OK and [o.status for o in outcomes] == ["planned"] * 9
    assert outcomes[7].step == "verify" and outcomes[7].detail == "would run verify (inputs not there yet: covers/)"
    assert outcomes[3].detail.startswith("tiiny run -p") and outcomes[3].model_state == RUNNING
    assert "planned: 1 command(s) (inputs not there yet: ideas/citations.json, style.md)" in "\n".join(lines)
    assert "Traceback" not in "\n".join(lines) and not book.state.exists()


def test_real_run_loads_a_stopped_model_once_and_stops_with_exit_2_when_it_cannot(tmp_path, real_font):
    book, config = _prepared(tmp_path, real_font)
    fake = FakeClient(states={config.model("vlm"): CANNOT_LOAD})
    code, outcomes = pipeline.run(book, config, RunContext(fake, 0, False, log=lambda _: None), out=_lines().append)
    assert code == pipeline.EXIT_NOT_READY and [o.step for o in outcomes] == ["extract", "research"]
    assert outcomes[1].status == "stopped" and outcomes[1].model_state == CANNOT_LOAD
    assert (state.load(book)[-1].step, state.load(book)[-1].status) == ("research", "stopped") and state.audit(book, state.load(book)) == []
    fake = FakeClient(states={config.model("vlm"): NOT_RUNNING})
    book.state.unlink()
    code, outcomes = pipeline.run(book, config, RunContext(fake, 0, False, log=lambda _: None), steps=("research",), out=_lines().append)
    assert any(c[0] == "ensure" and c[2] is False for c in fake.calls) and fake.states[config.model("vlm")] == RUNNING
    assert code == pipeline.EXIT_FAILED and "not running -> running" in state.load(book)[0].model_state  # no ISBNs -> empty research -> violation
    assert "no shelf ISBNs configured" in state.load(book)[0].detail


def test_redo_and_report(tmp_path, real_font):
    book, config = _prepared(tmp_path, real_font)
    assert pipeline.redo(book, config, OFFLINE, ("nope",), out=_lines().append)[0] == pipeline.EXIT_FAILED
    assert pipeline.redo(book, config, OFFLINE, (), out=_lines().append)[0] == pipeline.EXIT_FAILED
    fake = FakeClient()
    ctx = RunContext(fake, 0, False, log=lambda _: None)
    code, outcomes = pipeline.redo(book, config, ctx, ("L1_bicchiere_notte",), out=_lines().append)
    assert code == pipeline.EXIT_OK and [o.step for o in outcomes] == ["render", "compose", "gallery"]
    assert [c[2] for c in fake.calls if c[0] == "image"] == [book.render("L1_bicchiere_notte")]
    rows = pipeline.report(book).splitlines()
    assert rows[0].startswith("| # | step |") and len(rows) == 2 + len(state.load(book)) and "| render | ok |" in rows[-3]
    # redo after a green render: the step cache must not swallow it (real-run bug 2026-12-09: redo was a silent no-op)
    fake2 = FakeClient()
    code, _ = pipeline.redo(book, config, RunContext(fake2, 0, False, log=lambda _: None), ("L1_bicchiere_notte",), out=_lines().append)
    assert code == pipeline.EXIT_OK and [c[2] for c in fake2.calls if c[0] == "image"] == [book.render("L1_bicchiere_notte")]  # exactly the named cover, again


def test_unknown_steps_and_invalid_config_fail_cleanly(tmp_path, real_font):
    book, config = _prepared(tmp_path, real_font)
    assert pipeline.run(book, config, OFFLINE, steps=("nope",), out=_lines().append)[0] == pipeline.EXIT_FAILED
    broken = replace(config, raw={**config.raw, "ideas": {**config.raw["ideas"], "samples": 0}})
    assert pipeline.run(book, broken, OFFLINE, out=_lines().append) == (pipeline.EXIT_FAILED, [])
