# tiiny-covers

**A deterministic pipeline that turns a book into cover proposals you can compare — every model call runs on a Tiiny Pocket, locally.**

Give it a book (PDF + a small `book.toml`). It researches the shelf, brainstorms cover proposals with
verbatim citations from the book, writes image prompts, renders them on-device, typesets the covers,
runs a visual QC pass that reads every cover back — and outputs a single-file HTML gallery to compare
and pick. The laptop only orchestrates, verifies and composes; all text, vision and image generation
runs on the Tiiny device.

| | |
|---|---|
| CI | [![tests](https://github.com/3p4dm4/tiiny-bookcovers/actions/workflows/ci.yml/badge.svg)](https://github.com/3p4dm4/tiiny-bookcovers/actions/workflows/ci.yml) |
| Python | 3.12+ |
| Device | Tiiny Pocket (any local model set) |
| Tests | 149 passing, device fully mocked |
| License | MIT |

## Live demo

**[→ Open the demo gallery](https://3p4dm4.github.io/tiiny-bookcovers/)** — a single self-contained
HTML file, no server needed. The demo book is **fictional** (*Tiiny Pocket* by A. N. Other, a made-up
field guide about the device itself) and its covers are synthetically generated for the demo — no real
artwork, no personal data.

## Why

Cover generators give you one pretty image and no idea why. tiiny-covers treats cover design as an
**auditable pipeline**:

- every proposal **cites the book verbatim** — page markers make citations checkable;
- every phase has a **validator** — a violation stops the run, nothing silently proceeds;
- every output is **checkpointed and hash-chained** in an audit log — you can prove what ran, when, on what.

You get N covers to **compare**, a QC report that actually reads them, and a reproducible trail from
book text to final pixel.

> **The invariant: the model generates content, the code decides flow.**
> Readiness gates, budgets, checkpoints, rollback live in code. No "looks done, ship it".

## How it works

Eight phases, each one gated. Inputs flow left to right; a phase only runs when its inputs are valid
and its output is missing or stale.

```mermaid
graph LR
    B[book.pdf + book.toml] --> E[extract]
    E --> R[research]
    R --> I[ideas]
    I --> P[prompts]
    P --> D[render]
    D --> C[compose]
    C --> V[verify]
    V --> G[gallery]
```

| Phase | What happens | Runs on | Gate (validator) |
|---|---|---|---|
| `extract` | PDF → paginated text | laptop | every page non-empty, page markers kept |
| `research` | shelf ISBNs → cover downloads → VLM reads them into a contact sheet + analysis | Tiiny (VLM) | ISBNs resolve, covers are JPEG ≥ 160 px, all 4 analysis sections present |
| `ideas` | cover proposals per persona, each with verbatim citations | Tiiny (VLM) | minimum proposals per sample, citations exist in the text |
| `prompts` | one image-model prompt per proposal | Tiiny (VLM) | one prompt per proposal, no empty prompts |
| `render` | image generation on-device | Tiiny (image) | non-blank render (luminance std-dev floor), right canvas size |
| `compose` | typeset title/subtitle/author, emblem enlargement | laptop | cover size matches canvas, text lands inside the canvas |
| `verify` | the VLM reads every composed cover back | Tiiny (VLM) | printed text matches the title; defects become `QC:` badges |
| `gallery` | single-file HTML gallery, base64-embedded covers | laptop | `ui-check` design-system gate passes |

**Gating model.** Unchanged inputs + valid outputs → the phase is `skipped` (checkpoint): re-running
picks up where it stopped. A validator violation → exit 1, the run stops. A device that cannot host
the model → exit 2 with the exact fix command. The app **never** unloads anything from the device —
it prints the unload command as a suggestion and stops. Your device, your decisions.

## Quickstart

```bash
# 1. install (Python ≥ 3.12)
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[test]"

# 2. start a book
tiiny-covers init data/mybook --title "Title" --author "Author"
#    → creates data/mybook/book.toml + the phase folders; refuses to overwrite

# 3. add the source and edit the toml
cp /path/to/book.pdf data/mybook/book.pdf
$EDITOR data/mybook/book.toml
```

A minimal `book.toml`:

```toml
[book]
title = "Tiiny Pocket"
title_parts = ["Tiiny", "Pocket"]
subtitle = ["A field guide to the little device that carries the models"]
author = "A. N. Other"
language = "en"
blurb = """A field guide to the pocket-sized computer that runs models locally."""

[research]
isbns = ["9780000000001"]   # shelf ISBNs to research (optional)
```

Then run it:

```bash
tiiny-covers run data/mybook --dry-run   # readiness plan only — nothing written, no device use
tiiny-covers run data/mybook --offline   # device-free phases: extract, compose, gallery
tiiny-covers run data/mybook             # full pipeline (Tiiny Pocket required)
tiiny-covers audit data/mybook           # hash-chain + every recorded output vs disk
```

### What a run looks like

```console
$ tiiny-covers run data/mybook --report
extract  · ok       · not needed        · 3 s    · 142 pages of text extracted
research · ok       · vlm loaded        · 209 s  · shelf covers fetched and read
ideas    · ok       · vlm loaded        · 1450 s · 3 personas, 15 proposals with verbatim citations
prompts  · ok       · vlm loaded        · 320 s  · 4 image prompts written
render   · ok       · image loaded      · 980 s  · 4 renders at 832x1280
compose  · ok       · not needed        · 6 s    · 4 covers typeset, emblem enlarged on 2
verify   · ok       · vlm loaded        · 464 s  · 4 covers read back, 1 flagged
gallery  · ok       · not needed        · 1 s    · single-file HTML, ui-check clean
```

Re-running the same book: every phase with unchanged inputs reports `skipped` — the checkpoints hold.

### Commands

| command | what it does | exit |
|---|---|---|
| `init DIR --title --author` | starter `book.toml` + folders; refuses to overwrite | 0 ok · 2 exists |
| `run DIR [--dry-run] [--offline] [--step S…] [--report]` | all phases in order, each gated by its validator | 0 ok · 1 violation · 2 not ready |
| `step DIR STEP…` | run named phases only | as `run` |
| `redo DIR NAME…` | re-render chosen covers, then compose + gallery | as `run` |
| `audit DIR` | hash chain of `state.json` + outputs vs disk → `audit.log` | 0 no drift · 1 drift |

### Model readiness, per phase

Before each device phase the app checks the live device (`status`, `top`): `not needed` · `already
running` · `would load: tiiny load <id>` (or loads it) · `cannot load: NPU 84% used, need 48%, free ≥ 32%:
tiiny unload …` → the run **stops with exit 2** and prints the fix; the app never unloads.

## Visual QC that reads the covers

The `verify` step sends every composed cover back to the VLM, which reads the printed text and reports
what it sees. The verdict distinguishes real defects — title words run together, title not read as
printed, stray non-Latin text — and flags them as `QC:` badges in the gallery, next to the cover they
belong to. A flagged cover is information, not a crash: the run completes, you decide.

## Sample output

The comparison sheet the `compose` phase builds (4 proposals, one image — in the demo it links
straight from the gallery):

![Contact sheet of 4 synthetic cover proposals](demo/CONFRONTO.png)

## Status

Working today, on real hardware: `extract`, `compose`, `gallery`, `audit`, checkpoints, readiness
gates, `research` (23/23 shelf ISBNs) and visual `verify` (12 covers read back). The `ideas`,
`prompts` and `render` phases are implemented and tested against a mocked device client; their first
full real run is in progress.

## Project rules

- All model calls go through the Tiiny CLI, wrapped in one module (`tiiny_client.py`); no cloud or
  gateway at runtime.
- The app **never** runs `tiiny unload` (test-guarded).
- The gallery is built to strict design-system rules; the `ui-check` gate runs inside the `gallery`
  step, and the rendered page is audited at 320/1280 px.
- English for code, docs, UI and commits; book content keeps its own language.

## Development

```bash
pip install -e ".[test]"
pytest -q        # 149 tests; only the Tiiny client and HTTP are mocked
```

Layout:

```text
src/tiiny_covers/   one module per phase + cli, pipeline, tiiny_client
tests/              hermetic suite (device fully mocked, no host fonts needed)
scripts/            make_fixture_book.py, make_demo_book.py (the fictional demo)
demo/               published gallery: index.html + contact sheets (synthetic)
```

Work data lives in `data/<slug>/` (gitignored): `book.toml`, extraction, research/, ideas/,
prompts.json, renders/, covers/, gallery.html, state.json, audit.log.

Regenerate the demo with:

```bash
python scripts/make_demo_book.py   # rebuilds data/tiiny_pocket_field_guide/ and demo/
```

## License

MIT — see [LICENSE](LICENSE).