# tiiny_covers — book covers from a book, all on Tiiny

Given a book (PDF, subtitle, blurb, constraints), produce **composed book covers to compare**: contact
sheet, 160-px thumbnail proof, static gallery. It is the workflow that worked for *Cenere e sole*
(1–2 Dec 2026, kept in `legacy/`) turned into software. Every model call — text, vision, image — runs on
the **Tiiny Pocket**; the laptop only orchestrates, verifies and composes.

## Status

**EXECUTE, sprint 1 (device-free foundation) implemented and reviewed.** Concept: [`docs/concept.md`](docs/concept.md)
(*what/why*). Process and review packet: [`docs/process.md`](docs/process.md). Sprint:
[`sprints/S001_foundation.md`](sprints/S001_foundation.md). Workstream state: `.project/status.yaml`.

What runs today, verified without a model call: `extract` (PDF → text + pages), `compose` (render +
title → cover, emblem enlargement, 160-px thumbnail proof), `gallery` (static page, `ui_check --strict`
gate), the checkpoint chain, `audit`, `--dry-run` readiness. The device phases (`research`, `ideas`,
`prompts`, `render`) are wired with injectable I/O and tested against a fake client; their first real run
on the Tiiny Pocket is the next sprint.

## Layout

```
tiiny_covers/
├── README.md, docs/, .project/status.yaml, sprints/
├── legacy/                starting material, unmodified (see legacy/README.md)
├── src/tiiny_covers/      cli, pipeline (readiness, checkpoints, budgets), config, paths, state (hash chain),
│                          tiiny_client (the only module that talks to the device), extract, research, ideas,
│                          prompts, render, compose, gallery, templates/ (prompts, gallery page)
├── scripts/make_fixture_book.py   builds data/cenere_e_sole from legacy/ (no model call)
├── tests/                 pytest; only tiiny_client and HTTP are mocked
└── data/                  (gitignored) one folder per book: book.toml, book.pdf, text.txt, pages.json,
                           research/, ideas/, prompts.json, renders/, covers/, gallery.html, state.json, audit.log
```

## Quickstart (executed 2026-12-02, output in the commit body)

```bash
cd ~/Progetti/02_SOFTWARE/tiiny_covers
P=~/Progetti/_SHARED/venv/bin/python3   # shared venv; the package is installed editable
$P scripts/make_fixture_book.py            # data/cenere_e_sole: 94 pages, 12 legacy renders + prompts, 23 shelf ISBNs
$P -m tiiny_covers run data/cenere_e_sole --dry-run     # exit 0, no device use: readiness + planned commands
$P -m tiiny_covers run data/cenere_e_sole --offline     # exit 0: extract, compose, gallery (checkpointed)
$P -m tiiny_covers run data/cenere_e_sole               # today: extract skipped, research stopped → exit 2
$P -m tiiny_covers audit data/cenere_e_sole             # exit 0: no drift
```

`tiiny-covers` is the same entry point. A new book starts with `tiiny-covers init data/<slug> --title "…" --author "…"`,
then edit `data/<slug>/book.toml` (fonts must exist on disk; `book.pdf` goes next to it).

### Commands

| command | what | exit |
|---|---|---|
| `init DIR --title --author` | starter `book.toml` + folders; refuses to overwrite | 0 / 2 |
| `run DIR [--dry-run] [--offline] [--step S…] [--report]` | all phases in order, each gated by its validator; `--offline` = device-free phases only; `--dry-run` = readiness + planned commands, nothing written | 0 ok · 1 violation/error · 2 not ready / usage |
| `step DIR STEP…` | named phases only | as `run` |
| `redo DIR NAME…` | re-render these covers (`NAME` = render/prompt name), then compose + gallery | as `run` |
| `audit DIR` | hash chain of `state.json` + every recorded output vs disk → `audit.log` | 0 no drift · 1 drift |

### Readiness before every device phase

`step · model · state · what happens` — `not needed` (offline phase), `already running`, `would load:
tiiny load <id>` (`--dry-run`) or it loads it, `cannot load: NPU 84% used, need 48%, free >= 32%: tiiny unload
lightx2v/MiniMax-H3-Turbo (49%)` → the run **stops with exit 2** and prints the fix; the app never unloads
anything. Unchanged inputs + valid outputs → `skipped` (checkpoint). A violation stops the run (exit 1):
no later phase sees unvalidated output. The command line is not rewrapped when piped.

### Today, with the NPU full (MiniMax loaded)

`run --offline` produces covers and the gallery from existing renders; `run` stops at `research` with
exit 2 and the unload command above. Free the NPU (your call), then `run` again: the checkpoint skips
what is done.

## Known notes (ui-review 2026-12-02, 320/1280 px, axe-core 4.14.0)

0 blocking, 0 should-fix after two fixes — cards reflow at 320 px, long words wrap inside a card (gallery
`#version` 3; with the real prompts the +30 % expansion made 24 cards overflow) — re-captured; 1 note: no skip
link, the page has one `<main>` and no navigation.

## Running the legacy scripts (as they are)

Hard-wired to *Cenere e sole* (title, subtitle, author, 832×1280, fonts). Need PIL in the shared venv.

```bash
P=~/Progetti/_SHARED/venv/bin/python3   # shared venv (never system pip)
$P legacy/sdn_cop/tools/compose2.py legacy/sdn_cop/v2 legacy/sdn_cop/v2/cop   # compose + CONFRONTO.png + MINIATURE_160px.png
$P legacy/sdn_cop/tools/enlarge.py in.png out.png                               # emblem enlargement only
bash legacy/sdn_cop/v2/gen.sh                                                   # Tiiny queue (reads prompts.tsv, skips existing)
```

`gen.sh` writes in its own folder and **never unloads** other models: it must stay that way.

## Project rules

- All model calls go through the Tiiny CLI, wrapped in one module; never fleet/gateway at runtime.
- Tiiny: `script -qec "tiiny load -y <Model ID>" /dev/null` to load; the app **never** runs `tiiny unload`
  (it prints the command as a fix, test-guarded).
- Cloud or paid models only with the owner's explicit authorization for the task.
- Sources: only the ones the owner indicates; ask before using another session's work.
- UI: gallery built to the `ui-check` rules (tokens, focus, reduced motion; the gate runs inside the
  `gallery` step), audited rendered with `ui-review`.
- Language: English for code, docs, UI and commits; book content keeps its own language.
