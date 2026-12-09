"""Layout of a book directory: one property per file the pipeline reads or writes (the only place with names)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

PROJECT_NAME = "tiiny-covers"
DATA_DIR = "data"
STEP_DIRS = ("research", "ideas", "renders", "covers")
STATE_FILE = "state.json"
AUDIT_FILE = "audit.log"


@dataclass(frozen=True)
class BookPaths:
    root: Path

    # --- inputs
    @property
    def config(self) -> Path:
        return self.root / "book.toml"

    @property
    def source_pdf(self) -> Path:
        return self.root / "book.pdf"

    # --- extract
    @property
    def text(self) -> Path:
        return self.root / "text.txt"

    @property
    def pages(self) -> Path:
        return self.root / "pages.json"

    # --- research
    @property
    def research(self) -> Path:
        return self.root / "research"

    @property
    def analysis(self) -> Path:
        return self.research / "analysis.md"

    @property
    def style(self) -> Path:
        return self.root / "style.md"

    def research_cover(self, isbn: str) -> Path:
        return self.under_root(f"research/{isbn}.jpg")

    @property
    def provino(self) -> Path:
        return self.research / "provino_grande.jpg"

    @property
    def provino_miniature(self) -> Path:
        return self.research / "provino_miniature.jpg"

    # --- ideas
    @property
    def ideas(self) -> Path:
        return self.root / "ideas"

    def idea_file(self, persona: str) -> Path:
        return self.under_root(f"ideas/{persona}.md")

    @property
    def citations(self) -> Path:
        return self.root / "ideas" / "citations.json"

    # --- prompts / render / compose
    @property
    def prompts(self) -> Path:
        return self.root / "prompts.json"

    @property
    def renders(self) -> Path:
        return self.root / "renders"

    @property
    def covers(self) -> Path:
        return self.root / "covers"

    @property
    def qc(self) -> Path:
        return self.root / "verify" / "qc.json"

    def render(self, name: str) -> Path:
        return self.under_root(f"renders/{name}.png")

    def cover(self, name: str) -> Path:
        return self.under_root(f"covers/{name}.png")

    @property
    def confronto(self) -> Path:
        return self.root / "CONFRONTO.png"

    @property
    def miniature(self) -> Path:
        return self.root / "MINIATURE_160px.png"

    # --- gallery / state / control
    @property
    def gallery(self) -> Path:
        return self.root / "gallery.html"

    @property
    def state(self) -> Path:
        return self.root / STATE_FILE

    @property
    def audit(self) -> Path:
        return self.root / AUDIT_FILE

    @property
    def redo(self) -> Path:
        return self.root / "redo.json"

    def ensure_dirs(self) -> None:
        """Create the step directories (idempotent)."""
        for name in STEP_DIRS:
            (self.root / name).mkdir(parents=True, exist_ok=True)

    def under_root(self, relative: str) -> Path:
        """Resolve a book-relative path; refuse anything that escapes the book directory."""
        root = self.root.resolve()
        target = (root / relative).resolve()
        if not target.is_relative_to(root):
            raise ValueError(f"path escapes the book directory: {relative}")
        return target

    def relative(self, path: Path) -> str:
        """Book-relative POSIX string of a path inside the book (for records and the gallery)."""
        return path.resolve().relative_to(self.root.resolve()).as_posix()


def slugify(text: str) -> str:
    """'Cenere e sole' -> 'cenere_e_sole' (lowercase letters, digits, underscores)."""
    slug = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    if not slug:
        raise ValueError(f"cannot make a slug from {text!r}")
    return slug


def book_dir(project_root: Path, slug: str) -> Path:
    return Path(project_root) / DATA_DIR / slug


def find_project_root(start: Path) -> Path | None:
    """Walk up from `start` to the directory whose pyproject.toml names this project."""
    current = Path(start).resolve()
    for candidate in (current, *current.parents):
        pyproject = candidate / "pyproject.toml"
        if pyproject.is_file() and f'name = "{PROJECT_NAME}"' in pyproject.read_text(encoding="utf-8"):
            return candidate
    return None
