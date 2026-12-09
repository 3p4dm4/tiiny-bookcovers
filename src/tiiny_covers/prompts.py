"""The `prompts` phase: verified proposals → one emblem prompt each (English, ≤ max_words, "no text").

Model output is data: `parse_blocks` reads `### Name` + `Prompt:` blocks; `problems` applies the rules;
names are made unique by code. Output: `prompts.json` (`name` → prompt + provenance).
"""

from __future__ import annotations

import json
import re
from typing import Any

from tiiny_covers.config import BookConfig
from tiiny_covers import style
from tiiny_covers.paths import BookPaths
from tiiny_covers.templates import render_template
from tiiny_covers.gateway_client import describe_call
from tiiny_covers.tiiny_client import RunContext

STEP = "prompts"
NAME_RE = re.compile(r"^[A-Z](?P<number>\d+)_[a-z0-9]+(?:_[a-z0-9]+)*$")
ENGLISH_FUNCTION_WORDS = frozenset("a an the of on in with and or at from to by for under over into is are".split())
BLOCK = re.compile(r"^###\s+(?P<name>\S+)\s*\n(?P<body>.*?)(?=^###|\Z)", re.M | re.S)
PROMPT_LINE = re.compile(r"^Prompt\s*[:：]\s*(.+)$", re.M)
NO_TEXT = "no text"
TEXT_WORDS = re.compile(r"\b(texts?|lettering|typography|typographic|letters?|words?|captions?|titles?|logo|writing|written)\b", re.I)
SCENE_WORDS = re.compile(r"\b(scenes?|people|persons?|men|women|man|woman|children|child|boys?|girls?|figures?|crowd|rooms?|landscapes?|city|street|horizon)\b", re.I)
# `e` and `per` stay out: single-letter `e` and English-legal `per` ("one per shape", "e.g.") produced false negatives on real English prompts (style-brief run 2026-12-09); Italian prompts still fall on the other stopwords or on the missing-English-function-word rule.
ITALIAN_STOPWORDS = frozenset("il lo la i gli le del della dei delle dell che con una uno su nel nella nei nelle sul sulla dal dalla "
                              "di da è un senza tra fra anche questo questa quello quella".split())


def word_count(prompt: str) -> int:
    return len(prompt.split())


def looks_english(prompt: str) -> bool:
    """At least one English function word and no Italian one: a short Italian title (`Luna e ombre`, `Sole d'argento`) is not English."""
    tokens = re.findall(r"[a-zàèéìòù]+", prompt.lower())
    italian = [t for t in tokens if t in ITALIAN_STOPWORDS]
    english = [t for t in tokens if t in ENGLISH_FUNCTION_WORDS]
    return bool(english) and not italian


def problems(name: str, prompt: str, max_words: int, taken: set[str]) -> list[str]:
    out = []
    if not NAME_RE.match(name):
        out.append(f"{name}: name must look like A1_snake_case")
    if name in taken:
        out.append(f"{name}: duplicate name")
    if not isinstance(prompt, str):
        return out + [f"{name}: prompt is not a string"]
    if not prompt.strip():
        out.append(f"{name}: empty prompt")
        return out
    if word_count(prompt) > max_words:
        out.append(f"{name}: {word_count(prompt)} words, max {max_words}")
    if NO_TEXT not in prompt.lower():
        out.append(f"{name}: missing '{NO_TEXT}'")
    if not looks_english(prompt):
        out.append(f"{name}: not English")
    body = re.sub(NO_TEXT, "", prompt, flags=re.I)
    for label, pattern in (("lettering/title word", TEXT_WORDS), ("scene word", SCENE_WORDS)):
        hits = sorted({m.group(0).lower() for m in pattern.finditer(body)})
        if hits:
            out.append(f"{name}: banned {label}s {hits}")
    return out


def unique_name(name: str, taken: set[str]) -> str:
    base, n = name, 2
    while name in taken:
        name = f"{base}_{n}"
        n += 1
    return name


def parse_blocks(markdown: str) -> list[tuple[str, str]]:
    blocks = []
    for m in BLOCK.finditer(markdown):
        line = PROMPT_LINE.search(m.group("body"))
        if line:
            blocks.append((m.group("name").strip(), " ".join(line.group(1).split())))
    return blocks


def build_prompt(config: BookConfig, verified: list[dict], analysis: str, style: str) -> str:
    proposals = "\n\n".join(f"### {v['name']}\nConcept: {v['concept']}\nStyle: {v['style']}\nCitation: «{v['citation']}» — p. {v['page']}" for v in verified)
    return render_template("prompts.md", title=config.title, author=config.author, language=config.language, proposals=proposals,
                           analysis=analysis.strip(), style=style.strip(), max_words=config.max_words)


def plan(paths: BookPaths, config: BookConfig) -> list[str]:
    from tiiny_covers.ideas import load_verified
    verified = load_verified(paths)[0] if paths.citations.is_file() else []  # dry-run: ideas not run yet
    prompt = build_prompt(config, verified, paths.analysis.read_text(encoding="utf-8") if paths.analysis.is_file() else "", style.load(paths))
    return [describe_call(config.model("vlm"), f"prompt: {len(prompt)} chars")]


def load(paths: BookPaths) -> dict[str, dict[str, Any]] | str:
    """The entries, or a problem sentence when the file is unreadable or not a JSON object (malformed input is a problem, never a traceback)."""
    if not paths.prompts.is_file():
        return {}
    try:
        data = json.loads(paths.prompts.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        return f"prompts.json: not valid JSON ({type(e).__name__})"
    return data if isinstance(data, dict) else "prompts.json: expected a JSON object"


def source_for(name: str, verified: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The verified proposal a block names: the letter is the proposal's initial, the digit its 1-based position among the proposals
    sharing that initial, in the order they were listed; an exact name match wins. None when no proposal answers to it."""
    exact = [v for v in verified if v["name"].upper() == name.upper()]
    if exact:
        return exact[0]
    match = NAME_RE.match(name)
    if not match:
        return None
    same_initial = [v for v in verified if v["name"].upper().startswith(name[0])]
    position = int(match.group("number")) - 1
    return same_initial[position] if 0 <= position < len(same_initial) else None


def run(paths: BookPaths, config: BookConfig, ctx: RunContext) -> str:
    from tiiny_covers.ideas import load_verified
    verified, _ = load_verified(paths)
    analysis = paths.analysis.read_text(encoding="utf-8") if paths.analysis.is_file() else ""
    answer = ctx.client.run_text(build_prompt(config, verified, analysis, style.load(paths)), config.model("vlm"), config.call_timeout)
    entries, taken, rejected = {}, set(), 0
    for raw_name, prompt in parse_blocks(answer):
        name = unique_name(raw_name, taken)
        source = source_for(raw_name, verified)
        if source is None:  # a cover must trace to a verified proposal: an unknown one is dropped here, not downstream
            rejected += 1
            continue
        taken.add(name)
        entries[name] = {"prompt": prompt, "words": word_count(prompt), "idea": source["name"], "concept": source["concept"],
                         "citation": source["citation"], "page": source["page"], "persona": source.get("persona", ""), "enlarged": False}
    paths.prompts.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"{len(entries)} prompts" + (f", {rejected} block(s) rejected: unknown proposal" if rejected else "")


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    """Every entry must trace to exactly one verified proposal — same idea, same citation, same page — and no proposal may feed two entries."""
    from tiiny_covers.ideas import load_verified
    if not paths.prompts.is_file():
        return ["prompts.json missing"]
    entries = load(paths)
    if isinstance(entries, str):
        return [entries]
    try:
        verified = load_verified(paths)[0]
    except ValueError as e:
        return [str(e)]
    problems = []
    if len(entries) < len(verified):
        problems.append(f"prompts: {len(entries)} prompts, need one per verified proposal ({len(verified)})")
    taken: set[str] = set()
    used: set[str] = set()
    for name, entry in entries.items():
        if not isinstance(entry, dict):
            problems.append(f"{name}: entry is not an object")
            continue
        problems += problems_for(name, entry.get("prompt", ""), config.max_words, taken)
        taken.add(name)
        source = source_for(name, verified)
        if source is None:
            problems.append(f"{name}: no verified proposal answers to this name")
            continue
        if not all(entry.get(k) for k in ("idea", "citation")) or not entry.get("page"):
            problems.append(f"{name}: no provenance (idea, citation, page)")
            continue
        if (entry["idea"], entry["citation"], entry["page"]) != (source["name"], source["citation"], source["page"]):
            problems.append(f"{name}: cites «{entry['citation']}» p. {entry['page']}, but «{source['name']}» is «{source['citation']}» p. {source['page']}")
        if source["name"] in used:
            problems.append(f"{name}: «{source['name']}» already feeds another prompt")
        used.add(source["name"])
    return problems


def problems_for(name: str, prompt: str, max_words: int, taken: set[str]) -> list[str]:
    return problems(name, prompt, max_words, taken)
