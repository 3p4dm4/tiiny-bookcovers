# tiiny_covers — Concept

**Status:** PLAN · v0.1 · 2026-12-02. ✅ decided · ⚠ to verify on the device · ❓ needs the owner.
Source of truth for *what* and *why*; `README.md` holds *how to run*; `docs/process.md` holds *how we work*;
`.project/status.yaml` holds state.

## 1. Purpose

Given a book — PDF, subtitle, back-cover blurb, constraints — produce **composed book covers to compare**:
a contact sheet, a 160-px thumbnail proof (Amazon size) and a static gallery. It is the workflow that
worked for *Cenere e sole* (1–2 Dec 2026, preserved in `legacy/`), turned into repeatable software.

**User story.** the owner runs one command on a `book.toml`, waits, opens `gallery.html` on the laptop or
on the phone (the folder syncs), compares the covers large and at 160 px, flags the ones to redo, runs
`redo` for those. **Every model call — text, vision, image — runs on the Tiiny Pocket.** The laptop only
orchestrates, verifies and composes.

## 2. Principles

1. **Code orchestrates, models generate.** Steps, budgets, retries, checkpoints and verification are
   deterministic Python (FlowState invariant). A model never decides what happens next.
2. **Everything model-powered goes through Tiiny.** `tiiny_client.py` is the only module that knows the
   CLI. No fleet/gateway calls at runtime (the GLM authorization stays unused by this app).
3. **Verified, not believed.** Citations are checked by code against the page-tagged text; renders get a
   vision QC pass (phase 2); every step is idempotent and restartable.
4. **Lean MVP, with craft where the user looks:** CLI ergonomics and the gallery. The gallery is built
   to the `ui-check` design-system rules from the first commit and audited rendered with `ui-review`.
5. **Never disturb the device.** `tiiny load <model_id>` only for models listed in the book config; **never `unload`**.
6. **A fact lives in one place** (see the table in `docs/process.md` §6): step semantics → `docs/concept.md`;
   how to run → `README.md`; how we work → `docs/process.md`; state → `.project/status.yaml`; per-book
   parameters → `data/<book>/book.toml`; file layout → `paths.py`; prompt wording → `templates/`; defaults
   (image size, fonts, palette) → `config.py`. Before adding a constant or helper, grep for it.

## 3. Pipeline

| # | Step | Input | Model (Tiiny) | Who does the work | Output | Verified by |
|---|------|-------|---------------|-------------------|--------|-------------|
| 1 | `extract` | `book.pdf` | — (OCR model, phase 2) | PyMuPDF, page-wise (code). Scanned pages → `tiiny run ocr` (phase 2) | `text.txt` with `⟦p.N⟧` markers, `pages.json` | page count = PDF pages |
| 2 | `research` | shelf ISBNs in config (search automation: phase 2) | `vlm` | code: download covers (IBS image URL), contact sheets large + 160 px → **Tiiny VLM** `run -f provino.jpg`: recurring schemes, thumbnail verdicts, clichés, free space | `research/*.jpg`, `research/analysis.md` | sheets exist, answer parses |
| 3 | `ideas` | text + subtitle + blurb + constraints + `analysis.md` | `vlm` | **Tiiny VLM** (256K ctx) × personas × samples → 5 proposals each, literal citation + page | `ideas/<persona>.md`, `ideas/citations.json` | **code**: every citation found in text (normalized), page ±1; proposals with 0 verified citations dropped |
| 4 | `prompts` | verified ideas | `vlm` | **Tiiny VLM** → emblem prompts: one symbol, flat ground, empty upper third, no text, drawn technique, ≤ 90 words EN | `prompts.json` | code: word count, banned patterns (full scene + title), "no text" present |
| 5 | `render` | `prompts.json` | `image` | `tiiny run image -m <image.model> --size <image.size> --steps <image.steps>`, queue, skip existing, timeout 900 s | `renders/<name>.png` | file exists + dimensions; VLM QC (phase 2) |
| 6 | `compose` | renders + typography config | — | PIL: enlarge emblem, author / bicolor title / subtitle, ink chosen by luminance; sheets | `covers/*.png`, `CONFRONTO.png`, `MINIATURE_160px.png` | images open, configured size |
| 7 | `gallery` | all of the above | — | Jinja2 → `gallery.html` (one file, embedded thumbnails) | `gallery.html` | `ui_check.py` clean; `ui_review.py` on the rendered page |
| 8 | `redo` | cover names | `image` | re-render → compose → gallery for the named covers only | — | same as 5–7 |

`vlm` and `image` are roles named in `book.toml` (`models.vlm`, `models.image`), resolved to Model IDs in one place.

`run` executes 1→7 in order, skipping steps whose inputs and outputs are unchanged (hashes in `state.json`).

### 3a. Deterministic enforcement

Control flow is deterministic: the same inputs and the same `state.json` always produce the same decisions
about what runs, what is skipped and what fails. Model output is *data* that a validator must accept before
the pipeline advances — a fluent answer is never a green signal.

**Runner** (`pipeline.py`), per step in order:
1. **Model readiness, per phase** (before each phase, not once): for the model the phase needs, the app resolves
   one of four states and acts — the table `phase · model · state · action` is printed, stored in the
   checkpoint and shown in the gallery chips:

   | state | how it is read | what the app does |
   |---|---|---|
   | `running` | listed in `tiiny top` | proceeds |
   | `not running` | downloaded (`tiiny ls -d`), absent from `tiiny top` | **loads it** (`tiiny load <id>`), re-reads `tiiny top`, records before/after NPU usage |
   | `missing` | absent from `tiiny ls` | stops that phase with the exact `tiiny download <id>`; downloads only with `--download` (opt-in: 9–17 GB, store-dependent) |
   | `cannot load` | NPU headroom (`tiiny status`) < the model's share (`tiiny ls`) | stops with exit 2 and the exact unload(s) that would free enough; **never unloads** |

   `--dry-run` prints the same table with "would load" instead of loading. Config schema and input files
   are checked in the same preflight.
2. **Checkpoint check:** SHA-256 of inputs (files + config + step version) equal to the last valid record and
   the validator still passes → *skip*.
3. **Run** inside a budget: `timeout_s`, `max_retries` with backoff, `max_model_calls` per run.
4. **Validate** with a pure function → `list[Violation]`. Any violation: record `failed` with the violations,
   **stop** (exit 1). Downstream steps never see unvalidated output.
5. **Checkpoint:** append a record — inputs, outputs, hashes, duration, model id, exact commands, `prev`
   hash — forming a SHA-256 chain. `state.json` is therefore also the run log; `audit` recomputes the
   output hashes from disk and reports drift; `run --report` prints the log as Markdown.

**Validators** (pure, in the owning step module, unit-tested on fixtures):

| Step | Accepts only if |
|---|---|
| extract | `len(pages) == pdf_pages`; every page has text or is marked `ocr_pending`; markers well-formed |
| research | every downloaded ISBN is a JPEG of the expected size; both sheets exist; analysis has the 4 required sections |
| ideas | ≥ `min_proposals` proposals parsed, each with name, concept, style, citation; **≥ 1 citation found in the text** (normalized: whitespace, quotes, dashes, accents) with page ± 1 |
| prompts | one prompt per surviving proposal; ≤ 90 words; English; contains "no text"; no banned pattern (lettering, title, scene-with-text); unique names |
| render | one PNG per prompt, configured size, not blank (std-dev above threshold) |
| compose | one PNG per render, configured size; both sheets present |
| gallery | file exists and contains every cover name (`ui_check.py` on the template is a `pytest` gate, not a per-run gate) |

**No-bypass** (AST test in `tests/`): only `tiiny_client.py` may import `subprocess`/`httpx` to reach the
device; only `pipeline.py` may import a step's `run`; only `cli.py` may import `pipeline`; the command
builder never emits `unload`; every path literal comes from `paths.py`.

## 4. UX

### CLI (Typer)

```
tiiny-covers init  data/cenere_e_sole            # scaffold book.toml from questions
tiiny-covers run   data/cenere_e_sole            # all steps, idempotent, resumable
tiiny-covers ideas data/cenere_e_sole            # one step
tiiny-covers redo  data/cenere_e_sole D2 G1      # regenerate these covers
tiiny-covers audit data/cenere_e_sole            # verify the state hash chain
```

- Every step prints what it will do, what it skipped and how long it took; progress via `rich`.
- **Model readiness is visible before every phase:** one line `phase · model · state · action`, e.g.
  `ideas · huihui-ai/Huihui-Ornith… · not running → loaded (+48 %, 35 → 83 %)` or
  `ideas · … · cannot load: NPU 84 % used, need 48 %, free ≥ 33 % — tiiny unload lightx2v/MiniMax-H3-Turbo (49 %)`.
- `--dry-run` prints the exact `tiiny` commands without running them.
- Exit codes: `0` ok · `1` a step failed · `2` device not ready (not connected / model not loaded) —
  with the exact command to fix it, never an automatic unload.

### Gallery (static, one file)

- **Header:** title, author, subtitle, status chips (steps done, covers count, **model + state per phase**),
  links to `CONFRONTO.png` and `MINIATURE_160px.png`.
- **Grid of cover cards:** cover, name, one-line concept, source idea, citation badge (✓ verified / ✗),
  *redo* checkbox.
- **160 px proof:** toggle that shows every cover at thumbnail size, side by side with the real size.
- **Compare:** pick 2–3 covers → side by side at equal height. **Lightbox** with keyboard (Esc, ←/→).
- **Redo list:** export button copies `tiiny-covers redo data/<book> A B C`.
- **States:** pending (step running: text + spinner), empty (no covers yet: the command to run),
  error (device busy: the exact `tiiny load` line).
- **Accessibility:** `lang="en"`, heading order, skip link, `:focus-visible`, `prefers-reduced-motion`
  guard, alt text per cover, typed buttons, labels for every control.
- **Language:** UI in English; book content (title, citations, proposals) stays in the book's language.
- **Quality gates:** `ui_check.py` on the template (tokens `--color-*` `--space-*` `--fs-*`; no raw
  lengths or colours, no emoji, no `100vh`, no `transition: all`); `ui_review.py` at 320/1280 px via a
  local `http.server` (axe A/AA, reflow, +30 % text). The it-IT format rule is waived on purpose
  (English UI) and declared in the report's `Coverage:`.

## 5. Technical decisions

| Decision | Choice | Alternatives considered | Why |
|----------|--------|-------------------------|-----|
| Runtime | Python 3.12 in `_SHARED/venv` | Node/TS | PIL, PyMuPDF, Typer, Jinja2 already in the venv; legacy proven; python rule |
| Layout | `src/tiiny_covers/` · `tests/` · `docs/` · `config/` | flat package | python rule: importable package, no loose `.py` in root |
| CLI | Typer + rich | argparse | in venv; typed options, auto `--help`, progress — the CLI is a UI surface |
| Config | TOML via stdlib `tomllib` | YAML | no extra dependency, comments allowed |
| PDF text | PyMuPDF page-wise | pdftotext, pdfminer | page numbers come for free; citations need pages |
| Tiiny access | subprocess `tiiny … --json` behind `tiiny_client` | device HTTP API | the CLI is the documented, versioned surface (ricettario); HTTP later only if the argv limit blocks `-f` |
| Long context | whole book in one VLM call (Ornith 256K) | chunk / map-reduce; `vault` RAG | simplest; fallbacks exist (Embedding-0.6B = 1 % NPU, `vault query`) |
| Multi-model ideas | one VLM × personas × samples | load several VLMs | NPU fits one large model; diversity from system prompts + temperature |
| Images | Z-Image-Turbo, 832:1280, 9 steps | FLUX.2-klein-4B; 864:1536 | 10 good renders in legacy; both sizes allowed (multiples of 16) |
| Composition | PIL, ported from `legacy/` `enlarge.py` + `compose2.py`, parameterized | HTML/CSS screenshot | deterministic, fast, real fonts |
| Gallery | Jinja2 → single HTML, inline CSS/JS, data-URI thumbs | React/Next; live server | lean; opens from `file://` and from the synced phone folder |
| State / audit | `state.json`, SHA-256 hash chain per step | SQLite | tamper-evident, diffable, tiny |
| Tests | pytest; mock `tiiny_client` + HTTP only | — | mock only the I/O boundary (AGENTS.md) |

### 5a. Module map — one job each, ≤ 300 lines, no `utils.py`

| Module | Owns | Must not |
|---|---|---|
| `cli.py` | Typer commands, options, exit codes, `--dry-run`, `--report` | step logic, device calls, file-layout knowledge |
| `config.py` | `BookConfig` schema, `load()`, `validate()` (tomllib), defaults | steps, paths |
| `paths.py` | `BookPaths`: every file name under `data/<book>/` | content logic |
| `pipeline.py` | `StepSpec` registry and the runner (§3a) | implementing a step |
| `state.py` | `state.json` records, hash chain, `audit()` | device, steps |
| `tiiny_client.py` | the only `tiiny` calls; `--json` parsing; `model_state()` (ls / top / status), `ensure_loaded()` (load, never unload), `download()` (opt-in); retries; timeouts | books, steps, file layout |
| `extract.py` | PDF → pages → marked text (PyMuPDF) | device (OCR, phase 2, goes through `tiiny_client`) |
| `research.py` | downloads, contact sheets, VLM shelf analysis | prompt wording (lives in `templates/`) |
| `ideas.py` | persona requests, proposal parsing | citation matching (→ `verify.py`) |
| `verify.py` | text normalization, citation search, page lookup | device |
| `prompts.py` | emblem-prompt request and validation rules | rendering |
| `render.py` | image queue, skip-existing, timeout | composition |
| `compose.py` | PIL: `enlarge_emblem`, `typeset`, `sheet` — ported **once** from legacy | gallery |
| `gallery.py` | collects data, renders `templates/gallery.html` | CSS/JS (they live in the template) |
| `templates/` | `brief.md`, `personas.md`, `research.md`, `gallery.html` (tokens, CSS, JS inline) | Python |
| `__main__.py` | `python -m tiiny_covers` | anything else |

The gallery template keeps the `.html` extension because `ui_check.py` does not scan `.j2` files.

## 6. Constraints — observed 2026-12-02 (commands run, not assumed)

- Device `192.168.2.114`, service 0.1.58, connected. `tiiny status`: **NPU-COMPUTE 84 %**
  (MiniMax-H3-Turbo 49, VoxCPM2 7, Whisper-large-v3-turbo 5, Z-Image-Turbo 23), NPU-RAM 16.5 / 47.9 GiB.
- VLMs cost 47–53 % compute (`tiiny ls`) → **none can load without freeing ≥ 33 points.** ⚠ the `%` in
  `tiiny ls` equals `tiiny top` for loaded models (Z-Image-Turbo 23 % in both), so it is the headroom
  predictor; confirm at the first real load.
- `tiiny info`: `huihui-ai/Huihui-Ornith-1.5-35B-A3B-abliterated-Turbo` — Text+Image, reasoning always on,
  **256K context**, 16.3 GiB, 48 %. `Qwen/Qwen3.8-27B` — dense, effort low/medium/xhigh, 52 %.
  `google/gemma-4-31B-it` 53 %. `Qwen/Qwen3.6-35B-A3B-Turbo` effort low only, 49 %.
  `Qwen/Qwen3-Embedding-0.6B` — 32K input, 100+ languages, **1 %**.
- `Tongyi-MAI/Z-Image-Turbo` — 10B, 9.5 GiB, 23 %; verified sizes include 864×1536, 1280×960, 960×1280;
  any size with both sides divisible by 16 is allowed (832×1280 ✓). Legacy: ~147 s per image.
- Linux `MAX_ARG_STRLEN` = 128 KB per argument → `-p "$(cat brief.md)"` (135 KB) **cannot** work. The book
  must travel as a document attachment `-f` (⚠) or as a trimmed prompt with the instructions in `-s`.
- CLI flags (observed 2026-12-02, `--help`): `tiiny load <model_id>` (no `-y`); `tiiny ls -d | -l | -r` (downloaded,
  loaded, remote); `tiiny run -p -s -f -m -t --thinking-depth`; `tiiny run image -p -m -o --size --steps` (defaults
  `512:512`, 9 steps; **no negative-prompt flag**); `--json` not honoured by `top`/`status`.
  `tiiny vault add | index | query`. Global `--json` where supported.
- Legacy evidence: GLM burned 13 412 of 16 000 tokens in reasoning and truncated (prompt design must budget
  reasoning); qwen invented half a citation (the code check is mandatory, not optional).

## 7. Risks → mitigation

| Risk | Mitigation |
|------|------------|
| No VLM can load (NPU full) | the readiness check prints the exact unload(s) needed and stops with exit 2; the app never unloads |
| `-f` does not accept txt/pdf | ⚠ probe first; fallback: per-chapter prompts + `vault query` retrieval; citations still checked by code on the full text |
| VLM takes minutes per call | batch by default, per-step progress and elapsed time, resumable steps, `--dry-run` |
| Invented citations | normalized code check; proposals with zero verified citations are dropped, not shown |
| Generator artefacts (ghost figures, CJK glyphs, stray objects) | `redo` loop (MVP); VLM QC pass with automatic retry (phase 2) |
| Gallery heavy on the phone | thumbnails ≤ 60 KB JPEG embedded; full-size covers via links |
| Accidental `unload` | the app never emits it; a test greps the command builder for it |

## 8. Out of scope (phase 2+)

Scanned-PDF OCR path · IBS search automation (ISBN list is manual in MVP) · VLM QC of renders · `vault` RAG ·
a second VLM for true multi-model ideas · running on the Tiiny device itself · live/server gallery.

## 9. Open questions

- ❓ **Q1 — blocks every Tiiny text/vision step.** May the app tell you (never do it) to unload
  `lightx2v/MiniMax-H3-Turbo` (49 %) so that `huihui-ai/Huihui-Ornith-1.5-35B-A3B-abliterated-Turbo` (48 %)
  fits — or will you load it yourself? Afterwards: 48 + 7 + 5 + 23 = 83 %.
- ❓ **Q2** — default VLM = Huihui-Ornith (256K, always-on reasoning, approved reviewer on Tiiny). OK?
- ⚠ Needs a loaded VLM: does `-f text.txt` / `-f book.pdf` attach the document and how does the model see
  `⟦p.N⟧` markers; `--json` output shape of `run` and `run image`; tokens/s on a 36k-token prompt; accepted
  `--thinking-depth` values.
- ⚠ No NPU needed: IBS image URL pattern still live; fonts present on this machine (Noto Serif Display,
  Montserrat).
