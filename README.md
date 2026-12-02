# tiiny_covers — book covers from a book, all on Tiiny

Given a book (PDF, subtitle, blurb, constraints), produce **composed book covers to compare**: contact
sheet, 160-px thumbnail proof, static gallery. It is the workflow that worked for *Cenere e sole*
(1–2 Dec 2026, kept in `legacy/`) turned into software. Every model call — text, vision, image — runs on
the **Tiiny Pocket**; the laptop only orchestrates, verifies and composes.

## Status

**EXECUTE.** Concept: [`docs/concept.md`](docs/concept.md) (*what/why*). Process: [`docs/process.md`](docs/process.md).
Sprint in progress: [`sprints/S001_foundation.md`](sprints/S001_foundation.md) — device-free foundation
(pipeline, offline path, gallery). Workstream state: `.project/status.yaml`. No application code yet.

## Layout

```
tiiny_covers/
├── README.md              this file — how to run
├── docs/concept.md        concept, pipeline, deterministic enforcement, UX, decisions, observed constraints
├── docs/process.md        workflow, codebase rules, Definition of Done, review packet, device etiquette
├── .project/status.yaml   workstream state (phase, decisions, open questions)
├── legacy/                starting material, unmodified (see legacy/README.md)
│   └── sdn_cop/           literal snapshot of /tmp/sdn_cop (text only in git)
├── src/tiiny_covers/      the app (planned: cli, extract, research, tiiny_client, ideas, prompts,
│                          render, compose, gallery, pipeline, audit)
├── tests/                 pytest; only tiiny_client and HTTP are mocked
├── config/                static config
└── data/                  (gitignored) one folder per book: book.toml, text, research, ideas, renders, covers, gallery.html
```

Lifecycle: `legacy/` is a reference to be replaced step by step; each file there is deletable once the
app covers and verifies that step.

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
- Tiiny: `script -qec "tiiny load -y <Model ID>" /dev/null` to load; **never** `tiiny unload`.
- Cloud or paid models only with the owner's explicit authorization for the task.
- Sources: only the ones the owner indicates; ask before using another session's work.
- UI: gallery built to the `ui-check` rules (tokens, focus, reduced motion), audited rendered with `ui-review`.
- Language: English for code, docs, UI and commits; book content keeps its own language.
