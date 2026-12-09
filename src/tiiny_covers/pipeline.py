"""The deterministic runner (concept §3a): readiness → checkpoint → run in budget → validate → checkpoint, per step.

`run` decides what happens from `book.toml`, the files on disk and `state.json`; the model only produces
data that a validator must accept. Exit codes: 0 ok · 1 a step failed · 2 device not ready.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, replace
from types import ModuleType
from typing import Callable

from tiiny_covers import compose, extract, gallery, ideas, prompts, render, research, state, style, verify
from tiiny_covers.config import BookConfig
from tiiny_covers.gateway_client import gateway_health, gateway_url, is_gateway
from tiiny_covers.paths import BookPaths
from tiiny_covers.state import Entry, Record
from tiiny_covers.tiiny_client import (CANNOT_LOAD, MISSING, NOT_RUNNING, RUNNING, TiinyClient, TiinyError, build_load_cmd, format_cmd)

EXIT_OK, EXIT_FAILED, EXIT_NOT_READY = 0, 1, 2
UNREACHABLE = "unreachable"
ENTRY_ERR = (TiinyError, FileNotFoundError, ValueError, OSError, state.StateError)  # what a step may raise; anything else is a bug
VERSION = {name: 1 for name in ("extract", "research", "style", "ideas", "prompts", "render", "compose", "verify", "gallery")}  # bump a step when its code or template changes
VERSION["prompts"] = 3  # 2: the model must not use lettering vocabulary inside a prompt (gateway run 2026-12-09: «La parola scritta» kept producing banned words); 3: the style brief from `style` replaces the ideas model's generic style line
VERSION["style"] = 3  # 2: the brief must stay emblem-agnostic (real run 2026-12-09: the model wrote «the emblem is exactly one circle», banning the book's other emblems); 3: the `## ` headings the validator reads must be requested explicitly (the model emitted bare CAPS)
VERSION["gallery"] = 4  # 2: cards reflow at 320 px; 3: long unbreakable words wrap in cards; 4: visual QC badge per card (ui-review 2026-12-02)


@dataclass(frozen=True)
class StepSpec:
    name: str
    module: ModuleType
    model_role: str | None
    requires: tuple[str, ...]   # book-relative files; a trailing "/" means every file under the directory
    produces: tuple[str, ...]


STEPS: dict[str, StepSpec] = {
    "extract": StepSpec("extract", extract, None, ("book.pdf",), ("text.txt", "pages.json")),
    "research": StepSpec("research", research, "vlm", ("book.toml",), ("research/",)),
    "style": StepSpec("style", style, "vlm", ("book.toml", "research/analysis.md"), ("style.md",)),
    "ideas": StepSpec("ideas", ideas, "vlm", ("book.toml", "text.txt", "research/analysis.md"), ("ideas/",)),
    "prompts": StepSpec("prompts", prompts, "vlm", ("book.toml", "ideas/citations.json", "style.md"), ("prompts.json",)),
    "render": StepSpec("render", render, "image", ("book.toml", "prompts.json"), ("renders/",)),
    "compose": StepSpec("compose", compose, None, ("book.toml", "renders/"), ("covers/", "CONFRONTO.png", "MINIATURE_160px.png")),
    "verify": StepSpec("verify", verify, "vlm", ("book.toml", "covers/"), ("verify/",)),
    "gallery": StepSpec("gallery", gallery, None, ("book.toml", "covers/", "prompts.json"), ("gallery.html",)),
}
ORDER = tuple(STEPS)


def offline_steps() -> tuple[str, ...]:
    return tuple(name for name, spec in STEPS.items() if spec.model_role is None)


# ---------------------------------------------------------------- digests
def _files(paths: BookPaths, name: str) -> list:
    target = paths.under_root(name)
    if not name.endswith("/"):
        return [target]
    return sorted(p for p in target.rglob("*") if p.is_file()) if target.is_dir() else []


def digests_of(paths: BookPaths, names: tuple[str, ...]) -> dict[str, str]:
    files = [p for name in names for p in _files(paths, name)]
    out = state.digests(paths, files) if files else {}
    for name in names:
        if name.endswith("/") and not _files(paths, name):
            out[name] = state.MISSING
    return out


def input_digests(paths: BookPaths, spec: StepSpec) -> dict[str, str]:
    return {"#version": str(VERSION[spec.name]), **digests_of(paths, spec.requires)}


# ---------------------------------------------------------------- readiness
@dataclass(frozen=True)
class Readiness:
    step: str
    model: str | None
    state: str
    action: str


def short_model(model_id: str | None) -> str:
    return model_id.split("/")[-1] if model_id else "none"


def readiness(spec: StepSpec, config: BookConfig, client: TiinyClient | None, dry_run: bool) -> Readiness:
    if spec.model_role is None:
        return Readiness(spec.name, None, "not needed", "proceeds")
    model = config.model(spec.model_role)
    if is_gateway(model):
        ok = gateway_health()
        return Readiness(spec.name, model, RUNNING if ok else UNREACHABLE,
                         "gateway model: no device NPU needed" if ok else f"gateway not answering: check `{gateway_url()}/health`")
    if client is None:
        return Readiness(spec.name, model, UNREACHABLE, "no device connection: check `tiiny status`")
    try:
        result = client.ensure_loaded(model, dry_run=True)
    except TiinyError as exc:
        return Readiness(spec.name, model, UNREACHABLE, f"tiiny error: {exc}")
    if result.state.state == RUNNING:
        return Readiness(spec.name, model, RUNNING, "already running")
    if result.state.state == NOT_RUNNING:
        cmd = format_cmd(build_load_cmd(model))
        return Readiness(spec.name, model, NOT_RUNNING, f"would load: {cmd}" if dry_run else cmd)
    return Readiness(spec.name, model, result.state.state, result.action)


def blocked(rd: Readiness, dry_run: bool) -> bool:
    if rd.state in (MISSING, CANNOT_LOAD, UNREACHABLE):
        return True
    return dry_run and rd.state == NOT_RUNNING


def format_readiness(rd: Readiness) -> str:
    return f"{rd.step} · {short_model(rd.model)} · {rd.state} · {rd.action}"


# ---------------------------------------------------------------- runner
@dataclass(frozen=True)
class Outcome:
    step: str
    status: str
    detail: str
    model_state: str | None
    seconds: float = 0.0


def _violations(spec: StepSpec, paths: BookPaths, config: BookConfig) -> list[str]:
    """The step's validator, as problems; a validator that itself breaks is one problem, never a traceback."""
    try:
        return [str(p) for p in spec.module.validate(paths, config)]
    except ENTRY_ERR as e:
        return [f"{spec.name}.validate raised {type(e).__name__}: {e}"]


def _record(paths: BookPaths, entry: Entry) -> Record:
    records = state.load(paths)
    records.append(state.append(records, entry))
    state.save(paths, records)
    return records[-1]


def _load_model(paths: BookPaths, spec: StepSpec, config: BookConfig, rd: Readiness, client: TiinyClient | None) -> Readiness:
    """Real run: a `not running` model is loaded here, once, before the step; the before/after goes in the record."""
    if rd.state != NOT_RUNNING or client is None:
        return rd
    result = client.ensure_loaded(config.model(spec.model_role))
    after = result.after.state if result.after else rd.state
    return Readiness(rd.step, rd.model, f"{rd.state} -> {after}", result.action)


def run(paths: BookPaths, config: BookConfig, ctx, steps: tuple[str, ...] = ORDER, dry_run: bool = False,
        offline: bool = False, names: tuple[str, ...] = (), out: Callable[[str], None] = print) -> tuple[int, list[Outcome]]:
    problems = config.validate()
    if problems:
        out("invalid book.toml:\n  " + "\n  ".join(problems))
        return EXIT_FAILED, []
    if offline:
        steps = tuple(s for s in steps if s in offline_steps())
    unknown = [s for s in steps if s not in STEPS]
    if unknown:
        out(f"unknown steps: {', '.join(unknown)} (known: {', '.join(ORDER)})")
        return EXIT_FAILED, []
    outcomes: list[Outcome] = []
    for name in steps:
        spec = STEPS[name]
        rd = readiness(spec, config, ctx.client, dry_run)
        out(format_readiness(rd))
        inputs = input_digests(paths, spec)
        if blocked(rd, dry_run):
            if not dry_run:
                _record(paths, Entry(name, state.STATUS_STOPPED, inputs, {}, rd.model, rd.state, detail=rd.action))
                outcomes.append(Outcome(name, state.STATUS_STOPPED, rd.action, rd.state))
                return EXIT_NOT_READY, outcomes
            out("  planned: nothing (model not ready)")
            outcomes.append(Outcome(name, state.STATUS_STOPPED, rd.action, rd.state))
            continue
        missing = [k for k, v in inputs.items() if v == state.MISSING]
        if missing and not dry_run:
            detail = f"missing input: {', '.join(missing)}"
            _record(paths, Entry(name, state.STATUS_STOPPED, inputs, {}, rd.model, rd.state, detail=detail))
            out(f"  stopped: {detail}")
            outcomes.append(Outcome(name, state.STATUS_STOPPED, detail, rd.state))
            return EXIT_NOT_READY, outcomes
        if dry_run:
            planned = spec.module.plan(paths, config) if spec.model_role else []
            note = f" (offline step: would run {name})" if not spec.model_role else ""
            note += f" (inputs not there yet: {', '.join(missing)})" if missing else ""
            out(f"  planned: {len(planned)} command(s){note}")
            outcomes.append(Outcome(name, "planned", "; ".join(planned) or f"would run {name}" + note, rd.state))
            continue
        outputs = digests_of(paths, spec.produces)
        if not names and state.up_to_date(state.load(paths), name, inputs, outputs) and not _violations(spec, paths, config):
            # `names` (redo) disables the step cache: the named covers must be re-rendered even when the step looks up to date
            out(f"  skipped: inputs unchanged, outputs valid")
            outcomes.append(Outcome(name, state.STATUS_SKIPPED, "inputs unchanged, outputs valid", rd.state))
            continue
        budget = config.budget(name)
        rd = _load_model(paths, spec, config, rd, ctx.client)
        step_config = replace(config, raw={**config.raw, "budgets": {**config.raw["budgets"], "call_timeout": min(config.call_timeout, budget)}})
        started, started_at = time.monotonic(), state.now()
        try:
            detail = spec.module.run(paths, step_config, ctx, names=names) if name == "render" else spec.module.run(paths, step_config, ctx)
        except ENTRY_ERR as exc:
            seconds = time.monotonic() - started
            _record(paths, Entry(name, state.STATUS_ERROR, inputs, digests_of(paths, spec.produces), rd.model, rd.state, started_at, state.now(), seconds, detail=f"{type(exc).__name__}: {exc}"))
            out(f"  error: {type(exc).__name__}: {exc}")
            outcomes.append(Outcome(name, state.STATUS_ERROR, str(exc), rd.state, seconds))
            return EXIT_FAILED, outcomes
        seconds = time.monotonic() - started
        detail += f" (over budget: {seconds:.0f}s > {budget}s)" if seconds > budget else ""
        violations = _violations(spec, paths, config)
        status = state.STATUS_VIOLATION if violations else state.STATUS_OK
        _record(paths, Entry(name, status, inputs, digests_of(paths, spec.produces), rd.model, rd.state, started_at, state.now(), seconds,
                             detail="; ".join(violations) or detail))
        out(f"  {status}: {'; '.join(violations) or detail} ({seconds:.1f}s)")
        outcomes.append(Outcome(name, status, "; ".join(violations) or detail, rd.state, seconds))
        if violations:
            return EXIT_FAILED, outcomes
    return EXIT_OK, outcomes


def redo(paths: BookPaths, config: BookConfig, ctx, names: tuple[str, ...], out: Callable[[str], None] = print) -> tuple[int, list[Outcome]]:
    """Re-render the named covers, then compose and gallery."""
    unknown = [n for n in names if n not in prompts.load(paths)]
    if unknown or not names:
        out(f"unknown covers: {', '.join(unknown)} (known: {', '.join(sorted(prompts.load(paths)))})" if unknown else "redo needs at least one cover name")
        return EXIT_FAILED, []
    return run(paths, config, ctx, steps=("render", "compose", "gallery"), names=names, out=out)


def report(paths: BookPaths) -> str:
    """The run log (`state.json`) as a Markdown table."""
    lines = ["| # | step | status | model | model state | seconds | detail |", "|---|---|---|---|---|---|---|"]
    for r in state.load(paths):
        lines.append(f"| {r.seq} | {r.step} | {r.status} | {short_model(r.model)} | {r.model_state or ''} | {r.seconds:.1f} | {r.detail.replace('|', '/')} |")
    return "\n".join(lines) or "no records"
