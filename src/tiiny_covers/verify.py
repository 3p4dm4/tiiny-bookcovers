"""Citation verification: a proposal survives only if its literal citation is found in the book.

The model cites printed page numbers (the isolated numbers it saw); `pages` is keyed by PDF page index
(read from the `⟦p.N⟧` markers), so printed numbers are mapped first when a page carries one.
"""

from __future__ import annotations

import json
import re
import time
import unicodedata
from collections import Counter
from dataclasses import asdict, dataclass
from typing import Any, Mapping

from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.tiiny_client import RunContext, build_run_cmd, format_cmd

_NON_WORD = re.compile(r"[^0-9a-z]+")
_ISOLATED_NUMBER = re.compile(r"^\s*(\d{1,4})\s*$")
_NON_LATIN = re.compile(r"[\u0400-\u04FF\u0370-\u03FF\u3040-\u30FF\u3400-\u9FFF]")  # Cyrillic, Greek, kana, CJK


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


# ---------------------------------------------------------------- visual QC of a composed cover (S002 T6)
QC_SYSTEM = "You are a precise OCR reader for book covers."
QC_PROMPT = ("Transcribe exactly every text block visible on this book cover, one per line, in reading order. "
             "Do not translate, correct or add anything. On the last line write `LANG: ` followed by the language of "
             "the text (it, en, other). If the cover has no text, write only the LANG line.")
_ENGLISH = (" the ", " and ", " of ", " with ", " by ", " a ", " an ", " novel ", " story ")


@dataclass(frozen=True)
class CoverQC:
    """What the VLM read on one composed cover, checked against the book: the title is mandatory, subtitle and
    author are reported when missing; isolated numbers, English and non-Latin text stop the cover from being `ok`."""

    name: str
    lines: tuple[str, ...]
    lang: str
    title_problems: tuple[str, ...]
    optional_missing: tuple[str, ...]
    stray_numbers: tuple[str, ...]
    english: tuple[str, ...]
    non_latin: tuple[str, ...]

    @property
    def problems(self) -> list[str]:
        out: list[str] = list(self.title_problems)
        out += [f"{label} missing" for label in self.optional_missing]
        out += [f"stray page number: {n}" for n in self.stray_numbers]
        if self.english:
            out.append(f"English: {', '.join(w.strip() for w in self.english)}")
        out += [f"non-Latin text read: «{line}»" for line in self.non_latin]
        return out

    @property
    def ok(self) -> bool:
        return not (self.title_problems or self.stray_numbers or self.english or self.non_latin)

    def as_dict(self) -> dict[str, Any]:
        return {**asdict(self), "ok": self.ok, "problems": self.problems}


def parse_transcription(text: str) -> tuple[list[str], str]:
    """(text lines, language) from the VLM answer; the trailing `LANG:` line carries the language."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    lang = "unknown"
    if lines and lines[-1].upper().startswith("LANG:"):
        lang = lines.pop()[5:].strip().lower() or "unknown"
    return lines, lang


def title_problems(lines: list[str], config: BookConfig) -> tuple[str, ...]:
    """Per title part not read as printed: words run together (the letters are there once spaces are dropped) or
    misread/missing (fixture qc_cenere_e_sole.json: «Cenereesole» on 8 of 12 covers, «CANERE e sole» on one)."""
    parts = [part.strip() for part in config.title_parts]
    said = normalize(" ".join(lines))
    missing = [part for part in parts if normalize(part) not in said]
    if not missing:
        return ()
    fused = normalize("".join(parts)).replace(" ", "")
    for line in lines:
        if fused in normalize(line).replace(" ", ""):
            return (f"title words run together: read as «{line}»",)
    return tuple(f"title not read as printed: «{part}»" for part in missing)


def assess(lines: list[str], lang: str, config: BookConfig, name: str) -> CoverQC:
    """Pure: the lines the VLM read on a cover against the book's expected text."""
    said = normalize(" ".join(lines))
    expected = (("subtitle", " ".join(config.subtitle)), ("author", config.author))
    lowered = " " + " ".join(lines).lower() + " "
    english = tuple(word for word in _ENGLISH if word in lowered)
    return CoverQC(name, tuple(lines), lang, title_problems(lines, config),
                   tuple(label for label, value in expected if value and normalize(value) not in said),
                   tuple(line for line in lines if _ISOLATED_NUMBER.match(line)),
                   english + (("lang: en",) if lang == "en" else ()),
                   tuple(line for line in lines if _NON_LATIN.search(line)))


def load_qc(paths: BookPaths) -> dict[str, Any] | str:
    """verify/qc.json by cover name, or a problem sentence (unreadable or malformed input is a problem, never a traceback)."""
    if not paths.qc.is_file():
        return {}
    try:
        data = json.loads(paths.qc.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) and all(isinstance(v, dict) for v in data.values()) else "qc.json is not an object of covers"
    except (OSError, ValueError) as e:
        return f"qc.json unreadable or malformed ({type(e).__name__})"


def plan(paths: BookPaths, config: BookConfig) -> list[str]:
    return [format_cmd(build_run_cmd(f"<prompt: {len(QC_PROMPT)} chars>", config.model("vlm"), QC_SYSTEM, [cover]))
            for cover in sorted(paths.covers.glob("*.png"))]


def run(paths: BookPaths, config: BookConfig, ctx: RunContext) -> str:
    """The VLM reads every composed cover; verify/qc.json keeps what it read and the verdict per cover."""
    report: dict[str, Any] = {}
    for cover in sorted(paths.covers.glob("*.png")):
        started = time.monotonic()
        lines, lang = parse_transcription(ctx.client.run_text(QC_PROMPT, config.model("vlm"), config.call_timeout, system=QC_SYSTEM, files=[cover]))
        qc = assess(lines, lang, config, cover.stem)
        report[qc.name] = {**qc.as_dict(), "seconds": round(time.monotonic() - started, 1)}
        ctx.log(f"[verify] {qc.name}: {'ok' if qc.ok else '; '.join(qc.problems)} ({report[qc.name]['seconds']}s)")
    paths.qc.parent.mkdir(parents=True, exist_ok=True)
    paths.qc.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
    flagged = [n for n, r in report.items() if not r["ok"]]
    return f"{len(report)} cover(s) read, {len(flagged)} flagged: {', '.join(flagged) or 'none'}"


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    """Integrity only: every cover read, qc.json well formed; a flagged cover is a verdict, not a broken step."""
    problems = []
    qc = load_qc(paths)
    if isinstance(qc, str):
        return [f"verify/{paths.qc.name}: {qc}"]
    for cover in sorted(paths.covers.glob("*.png")):
        if cover.stem not in qc:
            problems.append(f"verify: {cover.stem} not read")
    return problems
