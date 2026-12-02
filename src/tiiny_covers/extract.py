"""Text extraction with PyMuPDF: one marker per page, so that every citation can be verified by page."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pymupdf

from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.tiiny_client import RunContext

STEP = "extract"
MARK = "⟦p.{:d}⟧"
_MARKER_RE = re.compile(r"^⟦p\.(\d+)⟧$", re.M)
MAX_EMPTY_RATIO = 0.3


def extract_pages(pdf: Path) -> list[str]:
    with pymupdf.open(pdf) as doc:
        return [page.get_text("text") for page in doc]


def render_text(pages: list[str]) -> str:
    return "".join(f"{MARK.format(i)}\n{text.strip()}\n\n" for i, text in enumerate(pages, start=1))


def parse_pages(text: str) -> dict[int, str]:
    """Inverse of render_text: page number -> page text (no markers)."""
    marks = list(_MARKER_RE.finditer(text))
    return {int(m.group(1)): text[m.end():marks[k + 1].start() if k + 1 < len(marks) else len(text)].strip()
            for k, m in enumerate(marks)}


def run(paths: BookPaths, config: BookConfig, ctx: RunContext) -> str:
    pages = extract_pages(paths.source_pdf)
    paths.text.write_text(render_text(pages), encoding="utf-8")
    paths.pages.write_text(json.dumps({"pdf": paths.source_pdf.name, "pages": [{"page": i, "chars": len(t.strip())}
                                                                               for i, t in enumerate(pages, start=1)]}, indent=1), encoding="utf-8")
    return f"{len(pages)} pages"


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    if not paths.pages.is_file() or not paths.text.is_file():
        return ["pages.json or text.txt missing"]
    data = json.loads(paths.pages.read_text(encoding="utf-8"))
    pages = data["pages"]
    found = parse_pages(paths.text.read_text(encoding="utf-8"))
    problems = []
    if not pages:
        problems.append("pages.json is empty")
    elif set(found) != {p["page"] for p in pages}:
        problems.append(f"text.txt has markers for {sorted(found)}, pages.json lists {len(pages)} pages")
    empty = [p["page"] for p in pages if p["chars"] == 0]
    if pages and len(empty) == len(pages):
        problems.append("every page has no text: scanned PDF? (OCR is phase 2)")
    elif pages and len(empty) > len(pages) * MAX_EMPTY_RATIO:
        problems.append(f"{len(empty)} of {len(pages)} pages have no text (first: {empty[:5]})")
    return problems
