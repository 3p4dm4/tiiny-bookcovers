"""The gallery: one static HTML page per book, built from covers, prompts and the run records.

Thumbnails are embedded (160 px JPEG data URIs) so the page is readable on its own; full covers are
linked relatively. The page is English; the book content keeps its own language. `validate` runs the
`ui_check` gate on the rendered page.
"""

from __future__ import annotations

import base64
import io
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from tiiny_covers import verify
from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.state import Record
from tiiny_covers.templates import render_template
from tiiny_covers.tiiny_client import RunContext

STEP = "gallery"
THUMB_WIDTH = 160
PHASE_LABELS = {"extract": "Text", "research": "Research", "ideas": "Ideas", "prompts": "Prompts",
                "render": "Renders", "compose": "Covers", "gallery": "Gallery"}


@dataclass(frozen=True)
class CoverCard:
    name: str
    label: str
    prompt: str
    file: str
    thumb: str
    thumb_size: tuple[int, int]
    enlarged: bool
    qc: str | None  # visual QC verdict: "ok", the problems, or None when verify has not run


def short_model(model_id: str | None) -> str:
    return model_id.split("/")[-1] if model_id else "none"


def thumbnail_uri(cover: Path, width: int = THUMB_WIDTH) -> tuple[str, tuple[int, int]]:
    img = Image.open(cover).convert("RGB")
    height = round(img.height * width / img.width)
    buffer = io.BytesIO()
    img.resize((width, height), Image.LANCZOS).save(buffer, "JPEG", quality=82, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buffer.getvalue()).decode("ascii"), (width, height)


def qc_verdicts(paths: BookPaths) -> dict[str, str | None]:
    """Cover name -> verdict sentence ("ok" or the problems), None where the cover was not read."""
    qc = verify.load_qc(paths)
    if isinstance(qc, str):
        raise ValueError(qc)
    return {name: ("ok" if entry.get("ok") else "; ".join(entry.get("problems", [])) or "flagged") for name, entry in qc.items()}


def cover_cards(paths: BookPaths, prompts: dict[str, Any]) -> list[CoverCard]:
    cards = []
    verdicts = qc_verdicts(paths)
    for cover in sorted(paths.covers.glob("*.png")):
        entry = prompts.get(cover.stem, {})
        thumb, size = thumbnail_uri(cover)
        cards.append(CoverCard(cover.stem, cover.stem.replace("_", " "), entry.get("prompt", ""), paths.relative(cover), thumb, size,
                               bool(entry.get("enlarged", False)), verdicts.get(cover.stem)))
    return cards


def phase_chips(config: BookConfig, records: list[Record]) -> list[dict[str, str]]:
    chips = []
    for step, label in PHASE_LABELS.items():
        rec = next((r for r in reversed(records) if r.step == step), None)
        role = {"research": "vlm", "ideas": "vlm", "prompts": "vlm", "render": "image"}.get(step)
        model = config.model(role) if role else None
        chips.append({
            "step": step, "label": label, "model": short_model(model),
            "state": (rec.model_state or ("not needed" if model is None else "not yet")) if rec else ("not needed" if model is None else "not yet"),
            "status": rec.status if rec else "pending",
            "detail": rec.detail if rec else "",
        })
    return chips


def build_context(paths: BookPaths, config: BookConfig, records: list[Record]) -> dict[str, Any]:
    import json
    prompts = json.loads(paths.prompts.read_text(encoding="utf-8")) if paths.prompts.is_file() else {}
    cards = cover_cards(paths, prompts)
    return {
        "language": config.language, "title": config.title, "author": config.author, "subtitle": config.subtitle,
        "cards": cards, "chips": phase_chips(config, records), "enlarged": sum(c.enlarged for c in cards),
        "sheets": [("CONFRONTO.png", "Compare sheet"), (paths.miniature.name, "160 px thumbnails")],
        "has_covers": bool(cards), "book_dir": paths.root.name,
    }


def render(context: dict[str, Any]) -> str:
    return render_template("gallery.html", **context)


def run_ui_check(script: Path, target: Path) -> list[str]:
    """Findings of `ui_check.py --strict` on one file (empty list = clean or only advisories)."""
    proc = subprocess.run([sys.executable, str(script), str(target), "--strict", "--json"], capture_output=True, text=True, check=False, timeout=120)
    if proc.returncode == 2:
        return [f"ui_check could not run: {proc.stderr.strip()[-200:]}"]
    if proc.returncode == 0:
        return []
    import json
    findings = json.loads(proc.stdout or "[]")
    return [f"ui_check {f.get('rule', '?')} {f.get('path', '')}:{f.get('line', '?')} {f.get('literal', '')} - {f.get('message', '')}".strip()
            for f in findings.get("findings", findings) if isinstance(f, dict)] or [f"ui_check: {proc.stdout[-300:] or proc.stderr[-300:]}"]


def run(paths: BookPaths, config: BookConfig, ctx: RunContext) -> str:
    from tiiny_covers.state import load
    html = render(build_context(paths, config, load(paths)))
    paths.gallery.write_text(html, encoding="utf-8")
    return f"{html.count('<li class=\"card')} covers"


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    if not paths.gallery.is_file():
        return ["gallery.html missing"]
    html = paths.gallery.read_text(encoding="utf-8")
    problems = []
    if "{{" in html or "{%" in html:
        problems.append("gallery.html contains unrendered template syntax")
    for cover in paths.covers.glob("*.png"):
        if f'href="covers/{cover.name}"' not in html:
            problems.append(f"gallery.html does not link {cover.name}")
    problems += run_ui_check(config.ui_check, paths.gallery)
    return problems
