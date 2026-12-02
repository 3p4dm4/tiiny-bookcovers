"""The `prompts` phase: verified proposals → one emblem prompt each (English, ≤ max_words, "no text").

Model output is data: `parse_blocks` reads `### Name` + `Prompt:` blocks; `problems` applies the rules;
names are made unique by code. Output: `prompts.json` (`name` → prompt + provenance).
"""

from __future__ import annotations

import json
import re
from typing import Any

from tiiny_covers.config import BookConfig
from tiiny_covers.paths import BookPaths
from tiiny_covers.templates import render_template
from tiiny_covers.tiiny_client import RunContext

STEP = "prompts"
NAME_RE = re.compile(r"^[A-Z]\d+_[a-z0-9]+(?:_[a-z0-9]+)*$")
BLOCK = re.compile(r"^###\s+(?P<name>\S+)\s*\n(?P<body>.*?)(?=^###|\Z)", re.M | re.S)
PROMPT_LINE = re.compile(r"^Prompt\s*[:：]\s*(.+)$", re.M)
NO_TEXT = "no text"
TEXT_WORDS = re.compile(r"\b(texts?|lettering|typography|typographic|letters?|words?|captions?|titles?|logo|writing|written)\b", re.I)
SCENE_WORDS = re.compile(r"\b(scenes?|people|persons?|men|women|man|woman|children|child|boys?|girls?|figures?|crowd|rooms?|landscapes?|city|street|horizon)\b", re.I)
ITALIAN_STOPWORDS = frozenset("il lo la i gli le del della dei delle dell che con per una uno su nel nella nei nelle sul sulla dal dalla "
                              "di da e è un senza tra fra anche questo questa quello quella".split())


def word_count(prompt: str) -> int:
    return len(prompt.split())


def looks_english(prompt: str) -> bool:
    tokens = re.findall(r"[a-zàèéìòù]+", prompt.lower())
    italian = sum(t in ITALIAN_STOPWORDS for t in tokens)
    return len(tokens) >= 3 and not (italian >= 2 and italian / len(tokens) > 0.15)


def problems(name: str, prompt: str, max_words: int, taken: set[str]) -> list[str]:
    out = []
    if not NAME_RE.match(name):
        out.append(f"{name}: name must look like A1_snake_case")
    if name in taken:
        out.append(f"{name}: duplicate name")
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


def build_prompt(config: BookConfig, verified: list[dict], analysis: str) -> str:
    proposals = "\n\n".join(f"### {v['name']}\nConcept: {v['concept']}\nStyle: {v['style']}\nCitation: «{v['citation']}» — p. {v['page']}" for v in verified)
    return render_template("prompts.md", title=config.title, author=config.author, language=config.language, proposals=proposals,
                           analysis=analysis.strip(), max_words=config.max_words)


def load(paths: BookPaths) -> dict[str, dict[str, Any]]:
    return json.loads(paths.prompts.read_text(encoding="utf-8")) if paths.prompts.is_file() else {}


def run(paths: BookPaths, config: BookConfig, ctx: RunContext) -> str:
    from tiiny_covers.ideas import load_verified
    verified, _ = load_verified(paths)
    analysis = paths.analysis.read_text(encoding="utf-8") if paths.analysis.is_file() else ""
    answer = ctx.client.run_text(build_prompt(config, verified, analysis), config.model("vlm"), config.call_timeout)
    entries, taken = {}, set()
    for raw_name, prompt in parse_blocks(answer):
        name = unique_name(raw_name, taken)
        taken.add(name)
        source = next((v for v in verified if v["name"].upper().startswith(name[0].upper())), {})
        entries[name] = {"prompt": prompt, "words": word_count(prompt), "idea": source.get("name", ""), "concept": source.get("concept", ""),
                         "citation": source.get("citation", ""), "page": source.get("page", 0), "persona": source.get("persona", ""), "enlarged": False}
    paths.prompts.write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    return f"{len(entries)} prompts"


def validate(paths: BookPaths, config: BookConfig) -> list[str]:
    from tiiny_covers.ideas import load_verified
    if not paths.prompts.is_file():
        return ["prompts.json missing"]
    entries, verified = load(paths), load_verified(paths)[0]
    problems = []
    if len(entries) < len(verified):
        problems.append(f"prompts: {len(entries)} prompts for {len(verified)} verified proposals")
    taken: set[str] = set()
    for name, entry in entries.items():
        problems += problems_for(name, entry.get("prompt", ""), config.max_words, taken)
        taken.add(name)
    return problems


def problems_for(name: str, prompt: str, max_words: int, taken: set[str]) -> list[str]:
    return problems(name, prompt, max_words, taken)
