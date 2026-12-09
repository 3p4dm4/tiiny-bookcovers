"""The `style` phase: shelf research → a binding style brief (`style.md`) the prompt writer must obey.

Two extractions, each doing one thing: the palette comes from the pixels (deterministic PIL quantization
over the shelf covers, no model), the art direction from the VLM reading the research analysis as text
(the gateway backend is text-only, so the contact sheets stay out). This is what closes the gap the real
run exposed (2026-12-09): the analysis knew the shelf's visual system, but the prompts received a
generic "flat two-pass illustration" from the ideas model — clipart, not art direction.
"""

from __future__ import annotations

import re
from collections import Counter
from pathlib import Path

from PIL import Image

from tiiny_covers.config import BookConfig
from tiiny_covers.gateway_client import describe_call
from tiiny_covers.paths import BookPaths
from tiiny_covers.templates import render_template
from tiiny_covers.tiiny_client import RunContext

STEP = "style"
SECTIONS = ("Palette", "Technique", "Composition", "Rendering rules")
SYSTEM = "You follow the requested output format exactly."
THUMB = 64  # covers are reduced to this before binning: palette is about dominant masses, not detail
BIN = 32  # channel bin width: close hexes merge, pure primaries stay exact


def _bin(value: int) -> int:
    return min(255, round(value / BIN) * BIN)


def palette_from(covers: list[Path], top: int = 10) -> list[tuple[str, float]]:
    """[(hex, share %)] dominant colors pooled over the covers, most frequent first. Pure: pixels in, hexes out.

    Channels are binned (not quantized): a binning groups similar colours without inventing in-between ones —
    MEDIANCUT was splitting a pure red band into #fe0000/#e40626 (test found it, 2026-12-09).
    """
    counts: Counter[tuple[int, int, int]] = Counter()
    for path in covers:
        with Image.open(path) as img:
            small = img.convert("RGB").resize((THUMB, THUMB), Image.BOX)  # BOX: area average, no ringing
            rgb = small.tobytes()
            counts.update((_bin(rgb[i]), _bin(rgb[i + 1]), _bin(rgb[i + 2])) for i in range(0, len(rgb), 3))
    total = sum(counts.values())
    return [(f"#{r:02x}{g:02x}{b:02x}", round(100 * share / total, 1)) for (r, g, b), share in counts.most_common(top)]


def shelf_covers(paths: BookPaths) -> list[Path]:
    """The downloaded shelf jpgs, contact sheets excluded."""
    return sorted(p for p in paths.research.glob("*.jpg") if not p.name.startswith("provino"))


def build_prompt(config: BookConfig, analysis: str, palette: list[tuple[str, float]]) -> str:
    colors = ", ".join(f"{hex_code} ({share}%)" for hex_code, share in palette)
    return render_template("style.md", title=config.title, author=config.author, language=config.language,
                           analysis=analysis.strip(), palette=colors)


def plan(paths: BookPaths, config: BookConfig) -> list[str]:
    analysis = paths.analysis.read_text(encoding="utf-8") if paths.analysis.is_file() else ""
    prompt = build_prompt(config, analysis, palette_from(shelf_covers(paths)))
    return [describe_call(config.model("vlm"), f"prompt: {len(prompt)} chars", SYSTEM)]


def run(paths: BookPaths, config: BookConfig, ctx: RunContext) -> str:
    covers = shelf_covers(paths)
    analysis = paths.analysis.read_text(encoding="utf-8")
    palette = palette_from(covers)
    brief = ctx.client.run_text(build_prompt(config, analysis, palette), config.model("vlm"), config.call_timeout, system=SYSTEM)
    paths.style.write_text(brief, encoding="utf-8")
    return f"{len(covers)} shelf covers, palette {len(palette)} colors, brief {len(brief.split())} words"


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    if not paths.style.is_file():
        return ["style/style.md missing"]
    brief = paths.style.read_text(encoding="utf-8")
    return [f"style: section '{s}' missing" for s in SECTIONS if not re.search(rf"^##\s*{re.escape(s)}\s*$", brief, re.M)]


def load(paths: BookPaths) -> str:
    """The brief text for the prompts template; empty when the phase never ran (the template's validator catches it)."""
    return paths.style.read_text(encoding="utf-8").strip() if paths.style.is_file() else ""
