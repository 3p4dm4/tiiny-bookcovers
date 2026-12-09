"""Book configuration (`book.toml`): defaults, loading, validation.

Every default lives in DEFAULTS; a book file only overrides what it needs. The canvas literal lives here
and nowhere else (enforced by tests/test_no_bypass.py).
"""

from __future__ import annotations

import copy
import os
import re
import tomllib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

CANVAS_WIDTH = 832  # legacy canvas (legacy/sdn_cop/tools), 1.6:1 book page
CANVAS_HEIGHT = 1280
DEFAULT_IMAGE_SIZE = f"{CANVAS_WIDTH}:{CANVAS_HEIGHT}"  # `tiiny run image --size W:H` (legacy v2/gen.sh)
DEFAULT_VLM = "huihui-ai/Huihui-Ornith-1.5-35B-A3B-abliterated-Turbo"  # concept §9 Q2
DEFAULT_IMAGE_MODEL = "Tongyi-MAI/Z-Image-Turbo"

PHASES = ("extract", "research", "style", "ideas", "prompts", "render", "compose", "verify", "gallery")
NOTO = "/usr/share/fonts/truetype/noto/"
MONTserrat = "~/.fonts/Montserrat-Regular.ttf"

SIZE_RE = re.compile(r"^(\d+):(\d+)$")
MODEL_ID_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
GATEWAY_MODEL_RE = re.compile(r"^gateway:[A-Za-z0-9_.-]+$")  # fleet-gateway text model (gateway_client.py)
PROPOSALS_PER_SAMPLE = 5  # templates/ideas.md asks for FIVE cover proposals per sample
SLUG_RE = re.compile(r"^[a-z0-9_]+$")

COVER_URL = "https://www.ibs.it/images/{isbn}_0_0_536_0_75.jpg"
DEFAULTS: dict[str, Any] = {
    "book": {"title": "", "author": "", "title_parts": [], "subtitle": [], "language": "it", "pdf": "book.pdf", "blurb": ""},
    "models": {"vlm": DEFAULT_VLM, "image": DEFAULT_IMAGE_MODEL},
    "image": {"size": DEFAULT_IMAGE_SIZE, "steps": 9, "min_std": 6.0},  # steps: `tiiny run image` default (legacy); min_std: luminance std-dev below which a render is blank
    # legacy tools/compose2.py values; lengths in canvas pixels
    "typography": {
        "title_font": NOTO + "NotoSerifDisplay-Regular.ttf", "title_size": 124, "title_y": 105,
        "subtitle_font": NOTO + "NotoSerif-Italic.ttf", "subtitle_size": 26, "subtitle_y": 270, "subtitle_leading": 36,
        "author_font": MONTserrat, "author_size": 30, "author_y": 58, "author_tracking": 6,
        "dark_threshold": 120,
        "palette_dark": {"sole": [244, 190, 92], "rest": [246, 236, 214], "author": [230, 220, 200], "subtitle": [214, 200, 175]},
        "palette_light": {"sole": [196, 120, 38], "rest": [28, 40, 78], "author": [60, 60, 70], "subtitle": [70, 70, 85]},
    },
    # legacy tools/enlarge.py values
    "emblem": {"top": 400, "band_h": 120, "max_w": 600, "max_h": 780, "cy": 840, "threshold": 38, "pad": 30,
               "min_scale": 1.05, "max_scale": 2.2, "feather": 40, "bottom_margin": 20},
    # legacy tools/compose.py::sheet values
    "sheets": {"label_font": MONTserrat, "label_size": 20,
               "confronto": {"cols": 3, "width": 400}, "miniature": {"cols": 6, "width": 160}},
    # wall-clock seconds per phase, and per device call
    # ideas: one call ≈ 37k-token prefill (62 s) + reasoning/output at ~20 tok/s; 15-30 min per call observed (S002 T4)
    "budgets": {"extract": 60, "research": 600, "style": 600, "ideas": 3600, "prompts": 1800, "render": 3600, "compose": 120,
                "verify": 300, "gallery": 60, "call_timeout": 1800},
    "research": {"isbns": [], "cover_url": COVER_URL, "cover_min_width": 160},  # COVER_URL: legacy rif/00_RIFERIMENTI.md
    "ideas": {"personas": ["art_director", "bookseller", "illustrator"], "samples": 2, "min_proposals": 5},
    "prompts": {"max_words": 90},
    # external gates (FlowState skills); override in book.toml if the monorepo lives elsewhere
    "tools": {"ui_check": "~/Files/Data/P/Progetti/_SHARED/skills/ui-check/scripts/ui_check.py"},
}


def merge_defaults(raw: dict[str, Any]) -> dict[str, Any]:
    """User values over defaults, section by section (pure)."""
    merged = copy.deepcopy(DEFAULTS)
    for section, values in raw.items():
        if isinstance(values, dict) and isinstance(merged.get(section), dict):
            for key, value in values.items():
                target = merged[section]
                if isinstance(value, dict) and isinstance(target.get(key), dict):
                    target[key] = {**target[key], **value}
                else:
                    target[key] = value
        else:
            merged[section] = values
    return merged


def _walk_unknown(schema: dict[str, Any], data: dict[str, Any], prefix: str = "") -> list[str]:
    out: list[str] = []
    for key, value in data.items():
        path = f"{prefix}{key}"
        if key not in schema:
            out.append(f"unknown key: {path}")
        elif isinstance(value, dict) and isinstance(schema[key], dict):
            out.extend(_walk_unknown(schema[key], value, path + "."))
    return out


def _same_type(value: Any, default: Any) -> bool:
    if isinstance(default, bool):
        return isinstance(value, bool)
    if isinstance(default, int):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    return isinstance(value, type(default))


def _type_problems(schema: dict[str, Any], data: dict[str, Any], prefix: str = "") -> list[str]:
    """Every value must have the type of its default: malformed input becomes problems, never tracebacks."""
    out: list[str] = []
    for key, default in schema.items():
        value = data.get(key)
        path = f"{prefix}{key}"
        if isinstance(default, dict):
            if not isinstance(value, dict):
                out.append(f"{path}: expected a [table], got {type(value).__name__}")
            else:
                out.extend(_type_problems(default, value, path + "."))
        elif not _same_type(value, default):
            out.append(f"{path}: expected {type(default).__name__}, got {type(value).__name__}")
        elif isinstance(default, list) and default:
            bad = [i for i, item in enumerate(value) if not _same_type(item, default[0])]
            if bad:
                out.append(f"{path}: items {bad[:3]} are not {type(default[0]).__name__}")
    for key, kind in (("title_parts", str), ("subtitle", str)):
        value = data.get("book", {}).get(key) if isinstance(data.get("book"), dict) else None
        if isinstance(value, list):
            bad = [i for i, item in enumerate(value) if not isinstance(item, kind)]
            if bad:
                out.append(f"book.{key}: items {bad[:3]} are not {kind.__name__}")
    return out


def _check(cond: bool, msg: str) -> list[str]:
    return [] if cond else [msg]


def _font_ok(path: str) -> bool:
    return Path(os.path.expanduser(path)).is_file()


def validate(merged: dict[str, Any]) -> list[str]:
    """Every rule that a book file must satisfy; empty list = valid (pure, never raises on malformed input)."""
    v: list[str] = _walk_unknown(DEFAULTS, merged)
    v += _type_problems(DEFAULTS, merged)
    if v:
        return v  # semantic rules below assume well-typed values
    book, models, image = merged["book"], merged["models"], merged["image"]
    v += _check(bool(book["title"]) and isinstance(book["title"], str), "book.title: required, non-empty")
    v += _check(bool(book["author"]) and isinstance(book["author"], str), "book.author: required, non-empty")
    v += _check(isinstance(book["title_parts"], list) and len(book["title_parts"]) <= 3, "book.title_parts: list of at most 3 strings")
    v += _check(isinstance(book["subtitle"], list) and len(book["subtitle"]) <= 4, "book.subtitle: list of at most 4 lines")
    v += _check("".join(book["title_parts"]).replace(" ", "") == book["title"].replace(" ", "") if book["title_parts"] else True,
                "book.title_parts: joined parts must rebuild book.title")
    for role, model_id in models.items():
        v += _check(bool(MODEL_ID_RE.match(str(model_id)) or GATEWAY_MODEL_RE.match(str(model_id))),
                    f"models.{role}: '{model_id}' is not org/name nor gateway:<model>")
    size = SIZE_RE.match(str(image["size"]))
    if size:
        w, h = int(size.group(1)), int(size.group(2))
        v += _check(w >= 256 and h >= 256, f"image.size: {w}x{h} too small (>= 256 each)")
    else:
        v.append(f"image.size: '{image['size']}' is not W:H")
    v += _check(isinstance(image["steps"], int) and 1 <= image["steps"] <= 50, "image.steps: int 1..50")
    typo = merged["typography"]
    for key in ("title_font", "subtitle_font", "author_font"):
        v += _check(_font_ok(typo[key]), f"typography.{key}: font not found: {typo[key]}")
    for key in ("title_size", "subtitle_size", "author_size", "subtitle_leading", "author_tracking"):
        v += _check(isinstance(typo[key], int) and typo[key] > 0, f"typography.{key}: positive int")
    for palette in ("palette_dark", "palette_light"):
        for part in ("sole", "rest", "author", "subtitle"):
            rgb = typo[palette][part]
            v += _check(len(rgb) == 3 and all(isinstance(c, int) and 0 <= c <= 255 for c in rgb), f"typography.{palette}.{part}: 3 ints 0..255")
    emblem = merged["emblem"]
    for key, value in emblem.items():
        v += _check(isinstance(value, (int, float)) and value > 0, f"emblem.{key}: positive number")
    v += _check(emblem["min_scale"] <= emblem["max_scale"], "emblem: min_scale <= max_scale")
    v += _check(_font_ok(merged["sheets"]["label_font"]), "sheets.label_font: font not found")
    v += _check(merged["sheets"]["confronto"]["cols"] >= 1 and merged["sheets"]["confronto"]["width"] >= 64, "sheets.confronto: cols >= 1, width >= 64")
    for phase in PHASES:
        v += _check(isinstance(merged["budgets"][phase], int) and merged["budgets"][phase] > 0, f"budgets.{phase}: positive int")
    ideas = merged["ideas"]
    v += _check(bool(ideas["personas"]) and all(SLUG_RE.match(p) for p in ideas["personas"]), "ideas.personas: non-empty list of slugs [a-z0-9_]")
    v += _check(isinstance(ideas["samples"], int) and ideas["samples"] >= 1, "ideas.samples: int >= 1")
    v += _check(isinstance(ideas["min_proposals"], int) and ideas["min_proposals"] >= 1, "ideas.min_proposals: int >= 1")
    from tiiny_covers.ideas import PERSONAS  # local import: ideas depends on config
    v += _check(all(p in PERSONAS for p in ideas["personas"]), f"ideas.personas: known personas {sorted(PERSONAS)}")
    v += _check(isinstance(ideas["min_proposals"], int) and isinstance(ideas["samples"], int) and ideas["min_proposals"] <= PROPOSALS_PER_SAMPLE * ideas["samples"],
                f"ideas.min_proposals: at most {PROPOSALS_PER_SAMPLE} x ideas.samples (the template asks for {PROPOSALS_PER_SAMPLE} proposals per sample)")
    v += _check(isinstance(merged["prompts"]["max_words"], int) and 10 <= merged["prompts"]["max_words"] <= 300, "prompts.max_words: int 10..300")
    v += _check(isinstance(merged["research"]["isbns"], list) and all(isinstance(i, str) and i.replace("-", "").isdigit() and len(i.replace("-", "")) in (10, 13) for i in merged["research"]["isbns"]), "research.isbns: list of ISBN-10/13 strings")
    v += _check("{isbn}" in merged["research"]["cover_url"] and merged["research"]["cover_url"].startswith("https://"), "research.cover_url: https URL containing {isbn}")
    v += _check(_font_ok(merged["tools"]["ui_check"]) or Path(os.path.expanduser(merged["tools"]["ui_check"])).is_file(), "tools.ui_check: ui_check.py not found")
    return v


@dataclass(frozen=True)
class BookConfig:
    """Typed read access over the merged configuration (immutable; resolve paths through BookPaths)."""

    raw: dict[str, Any]

    @classmethod
    def load(cls, path: Path) -> "BookConfig":
        raw = tomllib.loads(Path(path).read_text(encoding="utf-8"))
        cfg = cls(merge_defaults(raw))
        problems = cfg.validate()
        if problems:
            raise ValueError("invalid book.toml:\n  " + "\n  ".join(problems))
        return cfg

    def validate(self) -> list[str]:
        return validate(self.raw)

    # --- book
    @property
    def title(self) -> str:
        return self.raw["book"]["title"]

    @property
    def title_parts(self) -> tuple[str, ...]:
        parts = self.raw["book"]["title_parts"] or [self.title]
        return tuple(parts)

    @property
    def subtitle(self) -> tuple[str, ...]:
        return tuple(self.raw["book"]["subtitle"])

    @property
    def author(self) -> str:
        return self.raw["book"]["author"]

    @property
    def language(self) -> str:
        return self.raw["book"]["language"]

    @property
    def blurb(self) -> str:
        return self.raw["book"]["blurb"]

    # --- models and image
    def model(self, role: str) -> str:
        return self.raw["models"][role]

    @property
    def image_size(self) -> tuple[int, int]:
        w, h = SIZE_RE.match(self.raw["image"]["size"]).groups()
        return int(w), int(h)

    @property
    def image_steps(self) -> int:
        return self.raw["image"]["steps"]

    # --- sections passed as mappings to the pure workers (validated above)
    @property
    def typography(self) -> dict[str, Any]:
        return self.raw["typography"]

    @property
    def emblem(self) -> dict[str, Any]:
        return self.raw["emblem"]

    @property
    def sheets(self) -> dict[str, Any]:
        return self.raw["sheets"]

    def budget(self, phase: str) -> int:
        return self.raw["budgets"][phase]

    @property
    def call_timeout(self) -> int:
        return self.raw["budgets"]["call_timeout"]

    @property
    def isbns(self) -> tuple[str, ...]:
        return tuple(self.raw["research"]["isbns"])

    @property
    def personas(self) -> tuple[str, ...]:
        return tuple(self.raw["ideas"]["personas"])

    @property
    def samples(self) -> int:
        return self.raw["ideas"]["samples"]

    @property
    def min_proposals(self) -> int:
        return self.raw["ideas"]["min_proposals"]

    @property
    def max_words(self) -> int:
        return self.raw["prompts"]["max_words"]

    @property
    def min_std(self) -> float:
        return float(self.raw["image"]["min_std"])

    @property
    def cover_url(self) -> str:
        return self.raw["research"]["cover_url"]

    @property
    def cover_min_width(self) -> int:
        return int(self.raw["research"]["cover_min_width"])

    @property
    def ui_check(self) -> Path:
        return Path(os.path.expanduser(self.raw["tools"]["ui_check"]))
