"""Prompt and page templates: one Jinja environment, `render_template(name, **slots)`.

Markdown templates carry prompt wording (docs/process.md §6); `gallery.html` is autoescaped.
"""

from __future__ import annotations

from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape

TEMPLATES = Path(__file__).parent / "templates"

_env = Environment(loader=FileSystemLoader(str(TEMPLATES)), autoescape=select_autoescape(("html",)),
                   trim_blocks=True, lstrip_blocks=True, keep_trailing_newline=True)


def render_template(name: str, **slots: object) -> str:
    return _env.get_template(name).render(**slots)
