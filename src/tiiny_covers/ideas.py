"""The `ideas` phase: personas × samples → cover proposals with a literal citation, verified by code.

Model output is data: `parse_proposals` reads the strict block format of `templates/ideas.md`; `verify`
keeps only proposals whose citation is found in the book. Files: `ideas/<persona>.md` (raw answers),
`ideas/citations.json` (checks, verified and dropped proposals).
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass
from typing import Any

from tiiny_covers import verify
from tiiny_covers.config import BookConfig
from tiiny_covers.extract import parse_pages
from tiiny_covers.paths import BookPaths
from tiiny_covers.templates import render_template
from tiiny_covers.gateway_client import describe_call
from tiiny_covers.tiiny_client import ARG_SAFE, RunContext

STEP = "ideas"
PERSONAS = {
    "art_director": "the art director of an independent publishing house",
    "bookseller": "a bookseller who judges covers at thumbnail size all day",
    "illustrator": "the illustrator who will have to draw the emblem",
}
FIELDS = {"concept": "Concept", "style": "Style", "citation": "Citation", "thumbnail": "Thumbnail", "risk": "Risk"}
SYSTEM = "You follow the requested output format exactly."
HEADER = re.compile(r"^#{2,4}\s*Proposal\s*\d*\s*[—–-]\s*[«\"“']?(.+?)[»\"”']?\s*$", re.M)
CITATION = re.compile(r"^[«\"“']?(?P<text>.+?)[»\"”']?\s*[—–-]\s*p\.?\s*(?P<page>\d+)\s*\.?\s*$", re.S)


@dataclass(frozen=True)
class Proposal:
    persona: str
    sample: int
    name: str
    concept: str
    style: str
    citation: str
    page: int
    thumbnail: str
    risk: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _field(block: str, label: str) -> str:
    match = re.search(rf"\*\*{label}\*\*\s*[:：]\s*(.+?)(?=\n\s*\*\*|\n\s*#|\n\s*---|\Z)", block, re.S | re.I)
    return " ".join(match.group(1).replace("**", "").split()) if match else ""


def parse_proposals(markdown: str, persona: str, sample: int = 0) -> list[Proposal]:
    """Blocks starting with `### Proposal N — «Name»`; a block without a parsable citation is kept with page 0."""
    proposals = []
    headers = list(HEADER.finditer(markdown))
    for i, head in enumerate(headers):
        block = markdown[head.end(): headers[i + 1].start() if i + 1 < len(headers) else len(markdown)]
        citation, page = _field(block, FIELDS["citation"]), 0
        match = CITATION.match(citation)
        if match:
            citation, page = match.group("text").strip(), int(match.group("page"))
        proposals.append(Proposal(persona, sample, head.group(1).strip(), _field(block, FIELDS["concept"]),
                                  _field(block, FIELDS["style"]), citation, page, _field(block, FIELDS["thumbnail"]),
                                  _field(block, FIELDS["risk"])))
    return proposals


def build_prompt(config: BookConfig, persona: str, analysis: str, book_text: str) -> tuple[str, list]:
    """The brief without the text is the prompt; the full text is inlined only when it fits one argv string."""
    text_source = "below" if len(book_text) + len(analysis) + 4000 < ARG_SAFE else "attached as the file text.txt"
    prompt = render_template("ideas.md", title=config.title, author=config.author, subtitle=" ".join(config.subtitle),
                             blurb=config.blurb, language=config.language, persona=PERSONAS[persona], text_source=text_source,
                             analysis=analysis.strip(), fields=FIELDS)
    if text_source == "below":
        return prompt + "\n\n## Full text\n\n" + book_text, []
    return prompt, ["text.txt"]


def plan(paths: BookPaths, config: BookConfig) -> list[str]:
    """One text command per persona × sample (prompt text summarised)."""
    book_text = paths.text.read_text(encoding="utf-8") if paths.text.is_file() else ""
    analysis = paths.analysis.read_text(encoding="utf-8") if paths.analysis.is_file() else ""
    commands = []
    for persona in config.personas:
        prompt, files = build_prompt(config, persona, analysis, book_text)
        for _ in range(config.samples):
            commands.append(describe_call(config.model("vlm"), f"prompt: {len(prompt)} chars", SYSTEM, [paths.text] if files else None))
    return commands


def verify_all(pages: dict[int, str], proposals: list[Proposal]) -> tuple[list[dict], list[dict], list[dict]]:
    """(verified, dropped, checks): a proposal is verified when its citation is found on the claimed page ± 1."""
    printed = verify.printed_page_numbers(pages)
    verified, dropped, checks = [], [], []
    for p in proposals:
        result = verify.check(pages, p.citation, p.page, printed)
        entry = {**p.as_dict(), "check": result.as_dict()}
        checks.append({"name": p.name, "persona": p.persona, **result.as_dict()})
        (verified if result.ok else dropped).append(entry if result.ok else {"name": p.name, "persona": p.persona, "reason": result.reason})
    return verified, dropped, checks


def load_verified(paths: BookPaths) -> tuple[list[dict], list[dict]]:
    """(verified, dropped) from ideas/citations.json; ValueError with a sentence when the file is malformed."""
    try:
        data = json.loads(paths.citations.read_text(encoding="utf-8"))
        return data["verified"], data["dropped"]
    except (OSError, ValueError, TypeError, KeyError) as e:
        raise ValueError(f"ideas/citations.json: unreadable or malformed ({type(e).__name__})") from None


def run(paths: BookPaths, config: BookConfig, ctx: RunContext) -> str:
    analysis = paths.analysis.read_text(encoding="utf-8") if paths.analysis.is_file() else ""
    paths.ensure_dirs()
    book_text = paths.text.read_text(encoding="utf-8")
    proposals: list[Proposal] = []
    for persona in config.personas:
        answers = []
        for sample in range(1, config.samples + 1):
            prompt, files = build_prompt(config, persona, analysis, book_text)
            ctx.log(f"[ideas] {persona} sample {sample}: {len(prompt)} chars, files={files}")
            answer = ctx.client.run_text(prompt, config.model("vlm"), config.call_timeout, system=SYSTEM, files=[paths.text] if files else None)
            answers.append(f"<!-- sample {sample} -->\n{answer}")
            proposals += parse_proposals(answer, persona, sample)
        paths.idea_file(persona).write_text("\n\n".join(answers), encoding="utf-8")
    verified, dropped, checks = verify_all(parse_pages(book_text), proposals)
    paths.citations.write_text(json.dumps({"checks": checks, "verified": verified, "dropped": dropped}, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"{len(proposals)} proposals, {len(verified)} verified, {len(dropped)} dropped"


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    problems = [f"ideas/{p}.md missing" for p in config.personas if not paths.idea_file(p).is_file()]
    if not paths.citations.is_file():
        return problems + ["ideas/citations.json missing"]
    try:
        verified, dropped = load_verified(paths)
    except ValueError as e:
        return problems + [str(e)]
    if len(verified) + len(dropped) < config.min_proposals:
        problems.append(f"ideas: {len(verified) + len(dropped)} proposals parsed, need {config.min_proposals}")
    if not verified:
        problems.append("ideas: no proposal with a verified citation")
    for v in verified:
        if not all(v.get(k) for k in ("name", "concept", "style", "citation", "page")):
            problems.append(f"ideas: proposal {v.get('name', '?')} lacks name/concept/style/citation/page")
        if not v.get("check", {}).get("ok"):
            problems.append(f"ideas: proposal {v.get('name', '?')} listed as verified without a passed check")
    return problems
