"""Citation verification: a proposal survives only if its literal citation is found in the book.

The model cites printed page numbers (the isolated numbers it saw); `pages` is keyed by PDF page index
(read from the `⟦p.N⟧` markers), so printed numbers are mapped first when a page carries one.
"""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any, Mapping

_NON_WORD = re.compile(r"[^0-9a-z]+")
_ISOLATED_NUMBER = re.compile(r"^\s*(\d{1,4})\s*$")


def normalize(text: str) -> str:
    """Lowercase, accents stripped, quotes/dashes/punctuation unified: `«Che cos’è — il Buddha?»` → ` che cos e il buddha `."""
    decomposed = unicodedata.normalize("NFKD", text)
    bare = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " " + " ".join(_NON_WORD.sub(" ", bare.lower()).split()) + " "


def fragments(citation: str) -> list[str]:
    """An elided citation (`…`) is verified piece by piece; every piece must appear."""
    parts = [p for p in re.split(r"\.\.\.|…", citation) if normalize(p).strip()]
    return parts or [citation]


def printed_page_numbers(pages: Mapping[int, str]) -> dict[int, int]:
    """Printed page number → page index, from pages that begin or end with an isolated integer.

    Real page numbers follow the index at a constant offset; a stray isolated number (a summary, an index page) sits at another
    offset and is dropped, so it cannot hijack the resolution of «p. N»."""
    candidates: list[tuple[int, int]] = []
    for index, body in pages.items():
        lines = [line for line in body.splitlines() if line.strip()]
        for candidate in (lines[:1] + lines[-1:]) if lines else []:
            match = _ISOLATED_NUMBER.match(candidate)
            if match:
                candidates.append((index, int(match.group(1))))
    if not candidates:
        return {}
    offsets = Counter(printed - index for index, printed in candidates)
    offset = offsets.most_common(1)[0][0]
    return {printed: index for index, printed in candidates if printed - index == offset}


def resolve_page(claimed: int, printed: Mapping[int, int]) -> int:
    return printed.get(claimed, claimed)


def _in_order(bodies: Mapping[int, str], wanted: list[str]) -> int | None:
    """Page of the first fragment when the fragments appear in order on non-decreasing pages (an elision may cross a page break)."""
    order = sorted(n for n, body in bodies.items() if body.strip())
    first, position = None, 0
    for w in wanted:
        for i in range(position, len(order)):
            if w in bodies[order[i]]:
                first = order[i] if first is None else first
                position = i
                break
        else:
            return None
    return first


def find_in_window(pages: Mapping[int, str], citation: str, index: int, window: int = 1) -> int | None:
    wanted = [normalize(f) for f in fragments(citation)]
    return _in_order({n: normalize(pages.get(n, "")) for n in range(index - window, index + window + 1)}, wanted)


def locate(pages: Mapping[int, str], citation: str) -> int | None:
    """First page index of a span containing the citation anywhere (for the report, not for acceptance)."""
    return _in_order({n: normalize(body) for n, body in pages.items()}, [normalize(f) for f in fragments(citation)])


@dataclass(frozen=True)
class Check:
    citation: str
    page: int
    found: int | None
    elsewhere: int | None

    @property
    def ok(self) -> bool:
        return self.found is not None

    @property
    def reason(self) -> str:
        if not normalize(self.citation).strip():
            return "no citation"
        if self.ok:
            return "verified"
        if self.elsewhere is not None:
            return f"found on page {self.elsewhere}, not within ±1 of {self.page}"
        return "not found in the text"

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "ok": self.ok, "reason": self.reason}


def check(pages: Mapping[int, str], citation: str, page: int, printed: Mapping[int, int] | None = None) -> Check:
    index = resolve_page(page, printed or {})
    found = find_in_window(pages, citation, index) if citation.strip() else None
    return Check(citation, page, found, None if found is not None else locate(pages, citation))
