# tiiny-covers

**Deterministic book-cover pipeline: from a book to composed covers to compare — every model call on a Tiiny Pocket.**

Give it a book (PDF, blurb, shelf ISBNs). It researches the shelf, brainstorms cover proposals with
verbatim citations from the book, writes image prompts, renders them, typesets the covers, runs a visual
QC pass, and outputs a static gallery to compare and pick. The laptop only orchestrates, verifies and
composes — all text, vision and image generation runs on the Tiiny device.

![Cover proposals gallery](assets/gallery_screenshot.png)

**[Live demo →](https://3p4dm4.github.io/tiiny-bookcovers/)** — a real 12-cover gallery for *Cenere e sole*
(single self-contained HTML file, no server).

| | |
|---|---|
| CI | [![tests](https://github.com/3p4dm4/tiiny-bookcovers/actions/workflows/ci.yml/badge.svg)](https://github.com/3p4dm4/tiiny-bookcovers/actions/workflows/ci.yml) |
| Python | 3.12+ |
| Device | Tiiny Pocket (any local model set) |
| License | MIT |
| Tests | 145 passing, device fully mocked |

## Sample covers

All rendered on-device with Z-Image-Turbo, then typeset deterministically (title, subtitle, author):

| | |
|---|---|
| ![D1](assets/D1_finestra_accesa.jpg) | ![D2](assets/D2_bicchiere_luce.jpg) |
| ![R1](assets/R1_cenere_sole_acquerello.jpg) | ![R3](assets/R3_disco_chiaro_matite.jpg) |

The full comparison sheet (12 covers, one image):

![Contact sheet](assets/contact_sheet_1800.jpg)

## Why

Cover generators give you one pretty image and no idea why. tiiny-covers treats cover design as an
auditable pipeline: every proposal cites the book verbatim (page markers make citations checkable), every
phase has a validator, every output is checkpointed and hash-chained in an audit log. You get N covers to
**compare**, a QC report that actually reads them, and a reproducible trail from book text to final pixel.

The invariant: **the model generates content, the code decides flow** — readiness gates, budgets,
checkpoints, rollback. No "looks done, ship it".

## How it works

```mermaid
graph LR
    B[book.pdf + book.toml] --> E[extract]
    E --> R[research<br/>shelf ISBNs → contact sheets → VLM analysis]
    R --> I[ideas<br/>proposals with verbatim citations]
    I --> P[prompts<br/>image-model prompts]
    P --> D[render<br/>Z-Image-Turbo on device]
    D --> C[compose<br/>typeset + emblem enlargement]
    C --> V[verify<br/>citations vs pages + VLM reads every cover]
    V --> G[gallery<br/>single-file HTML, ui-checked]
```

Every phase is gated: unchanged inputs + valid outputs → `skipped` (checkpoint); a validator violation
stops the run (exit 1); a device that cannot host the model stops with the exact fix command (exit 2).

**Device etiquette, enforced by tests:** the app loads models when the NPU has room and **never** unloads
anything — it prints the unload command as a suggestion and stops. Your device, your decisions.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate   # or any Python ≥ 3.12
pip install -e ".[test]"

tiiny-covers init data/mybook --title "Title" --author "Author"
# drop book.pdf next to data/mybook/book.toml, edit the toml

tiiny-covers run data/mybook --dry-run     # readiness plan, nothing written, no device use
tiiny-covers run data/mybook --offline     # device-free phases: extract, compose, gallery
tiiny-covers run data/mybook               # full pipeline (Tiiny Pocket required)
tiiny-covers audit data/mybook             # hash-chain + every recorded output vs disk
```

### Commands

| command | what | exit |
|---|---|---|
| `init DIR --title --author` | starter `book.toml` + folders; refuses to overwrite | 0 / 2 |
| `run DIR [--dry-run] [--offline] [--step S…] [--report]` | all phases in order, each gated by its validator | 0 ok · 1 violation · 2 not ready |
| `step DIR STEP…` | named phases only | as `run` |
| `redo DIR NAME…` | re-render chosen covers, then compose + gallery | as `run` |
| `audit DIR` | hash chain of `state.json` + outputs vs disk → `audit.log` | 0 no drift · 1 drift |

### Model readiness, per phase

Before each device phase the app checks the live device (`status`, `top`): `not needed` · `already
running` · `would load: tiiny load <id>` (or loads it) · `cannot load: NPU 84% used, need 48%, free ≥ 32%:
tiiny unload …` → the run **stops with exit 2** and prints the fix; the app never unloads.

## Visual QC that reads the covers

The `verify` step sends every composed cover back to the VLM, which reads the printed text and reports
what it sees. The verdict distinguishes real defects — title words run together, title not read as
printed, stray non-Latin text — and flags them as `QC:` badges in the gallery. On the sample book it
caught a legibility defect in the title spacing on 10 of 12 covers.

## Status

Working today, on real hardware: `extract`, `compose`, `gallery`, `audit`, checkpoints, readiness gates,
`research` (23/23 shelf ISBNs, 209 s), visual `verify` (464 s, 12 covers). The `ideas`/`prompts`/`render`
phases are implemented and tested against a mocked client; their first full real run is in progress
(S002). See [`docs/concept.md`](docs/concept.md) for what/why and [`docs/process.md`](docs/process.md)
for the process and review packet.

## Project rules

- All model calls go through the Tiiny CLI, wrapped in one module (`tiiny_client.py`); no cloud or gateway
  at runtime.
- The app **never** runs `tiiny unload` (test-guarded).
- UI: the gallery is built to strict design-system rules; the `ui-check` gate runs inside the `gallery`
  step, and the rendered page is audited at 320/1280 px with axe-core (0 blocking, 0 should-fix).
- English for code, docs, UI and commits; book content keeps its own language.

## Development

```bash
pip install -e ".[test]"
pytest -q        # 145 tests; only tiiny_client and HTTP are mocked
```

Layout: `src/tiiny_covers/` (cli, pipeline, tiiny_client, one module per phase), `tests/`,
`docs/` (concept, process, sprint reports), `sprints/` (briefs), `legacy/` (the origin workflow, unmodified).
Work data lives in `data/<slug>/` (gitignored): `book.toml`, extraction, research/, ideas/, prompts.json,
renders/, covers/, gallery.html, state.json, audit.log.

## License

MIT — see [LICENSE](LICENSE).
