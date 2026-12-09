"""The `research` phase: shelf covers (ISBNs from config) → two contact sheets → VLM analysis in four sections.

Downloads are the only HTTP in the project (injectable `fetch`); the VLM sees the sheets through `-f`.
Files: `research/<isbn>.jpg`, `research/provino_grande.jpg`, `research/provino_miniature.jpg`, `research/analysis.md`.
"""

from __future__ import annotations

import re
import urllib.request
from pathlib import Path
from typing import Callable

from PIL import Image

from tiiny_covers import compose
from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.templates import render_template
from tiiny_covers.gateway_client import describe_call
from tiiny_covers.tiiny_client import RunContext

STEP = "research"
SECTIONS = ("Recurring schemes", "Thumbnail verdicts", "Clichés to avoid", "Free space")
SYSTEM = "You follow the requested output format exactly."
MAX_BYTES = 20 * 1024 * 1024
Fetcher = Callable[[str, Path], Path]


def cover_url(template: str, isbn: str) -> str:
    return template.format(isbn=isbn.replace("-", ""))


def default_fetch(url: str, dst: Path) -> Path:
    request = urllib.request.Request(url, headers={"User-Agent": "tiiny-covers/0.1 (+book cover research)"})
    with urllib.request.urlopen(request, timeout=30) as response:
        data = response.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES or not data.startswith(b"\xff\xd8"):
        raise ValueError(f"{url}: not a JPEG under {MAX_BYTES} bytes")
    dst.write_bytes(data)
    return dst


def build_prompt(config: BookConfig) -> str:
    return render_template("research.md", title=config.title, author=config.author, subtitle=" ".join(config.subtitle),
                           language=config.language, sections=SECTIONS)


def plan(paths: BookPaths, config: BookConfig) -> list[str]:
    prompt = build_prompt(config)
    return [describe_call(config.model("vlm"), f"prompt: {len(prompt)} chars", SYSTEM, [paths.provino, paths.provino_miniature])]


def run(paths: BookPaths, config: BookConfig, ctx: RunContext, fetch: Fetcher = default_fetch) -> str:
    paths.ensure_dirs()
    if not config.isbns:
        ctx.log("[research] no shelf ISBNs configured: nothing to analyse")
        return "0 shelf covers"
    covers = []
    for isbn in config.isbns:
        dst = paths.research_cover(isbn)
        if not dst.is_file():
            ctx.log(f"[research] downloading {isbn}")
            fetch(cover_url(config.cover_url, isbn), dst)
        covers.append(dst)
    cover_w, cover_h = Image.open(covers[0]).size
    compose.sheet(covers, paths.provino, config.sheets["confronto"], config.sheets["label_font"], config.sheets["label_size"], cover_w, cover_h)
    compose.sheet(covers, paths.provino_miniature, config.sheets["miniature"], config.sheets["label_font"], config.sheets["label_size"], cover_w, cover_h)
    analysis = ctx.client.run_text(build_prompt(config), config.model("vlm"), config.call_timeout, system=SYSTEM, files=[paths.provino, paths.provino_miniature])
    paths.analysis.write_text(analysis, encoding="utf-8")
    return f"{len(covers)} shelf covers, analysis {len(analysis.split())} words"


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    problems = []
    if not config.isbns:
        problems.append("research: no shelf ISBNs configured")
    for isbn in config.isbns:
        path = paths.research_cover(isbn)
        if not path.is_file():
            problems.append(f"research/{isbn}.jpg missing")
            continue
        with Image.open(path) as img:
            if img.format != "JPEG" or img.width < config.cover_min_width or img.height <= img.width:
                problems.append(f"research/{isbn}.jpg: {img.format} {img.width}x{img.height}, expected portrait JPEG ≥ {config.cover_min_width} px wide")
    problems += [f"research/{n} missing" for n in ("provino_grande.jpg", "provino_miniature.jpg") if not (paths.research / n).is_file()]
    if not paths.analysis.is_file():
        problems.append("research/analysis.md missing")
    else:
        analysis = paths.analysis.read_text(encoding="utf-8")
        problems += [f"analysis: section '{s}' missing" for s in SECTIONS if not re.search(rf"^##\s*{re.escape(s)}\s*$", analysis, re.M)]
    return problems
