# Sprint S002 — First real run: Tiiny in the loop

## Objective

Prove the S001 pipeline end to end on the real device for one book (`data/cenere_e_sole`): research → ideas →
prompts → render → verify, with every model call on the Tiiny, every output checkpointed and audited, and no
manual step except the device decision that belongs to the owner (Q1).

## Scope

**In:** the CLI surface probes left in `to_verify` (T1); readiness and the "NPU full → stops with the fix
command" path on the real device (T2); one real run of each phase on bounded subsets (T3–T6); one full `run`,
`audit` and one `redo` (T7); docs with the observed numbers (T8); report, graph, status (Tdoc, Tstatus).
**Out (sprint 3+):** GUI/web gallery, multi-book batches, host OCR (tesseract), model downloads, any automatic
unload (never), other languages, full-size runs (all 23 ISBNs, all proposals).

## Assumptions (declared before coding)

- **A1** Q1 is the owner's decision and a human action on the device: the app never unloads (test-guarded). T3
  cannot start until the VLM (Huihui-Ornith, 48 %) is loaded — by the owner, or by the app's `load -y` once the
  NPU has room. Observed 2026-12-02: 84 % compute, no VLM loaded; re-observed read-only at T2.
- **A2** Q2: default VLM = Huihui-Ornith unless vetoed before T3.
- **A3** Images come from Z-Image-Turbo, already loaded (23 %): no load. One heavy model at a time — no render
  while a VLM call is in flight.
- **A4** Test book = `data/cenere_e_sole` (S001 A5). It stays until S002 closes, then it is deletable.
- **A5** Bounded subsets to limit NPU time: research 6 of 23 ISBNs (one contact sheet), 3 proposals, 3 prompts,
  3 renders, verify all 3. Full sizes are sprint 3.
- **A6** The 2023 PDF of the book is still not available (S001 A4): `extract` runs on the fixture PDF; the
  printed page numbers of the real book stay unverified.
- **A7** `main`; one commit per task with durations (wall clock, `--json` when honored) and NPU readings
  before/after in the body; TOON `in_progress` only for the task being done.
- **A8** Knowledge graph: `graphify . --update` after every commit, with a local fleet model only
  (`pi -p --provider flowstate --model qwen3.8-27b-mtp`); the node/edge diff goes in the body of Tdoc.

## Verified Evidence (pre-computed — do not re-explore)

- Device observed 2026-12-02 (S001): service 0.1.58; `status` NPU-COMPUTE 84.0 %; `top`: MiniMax-H3-Turbo 49,
  VoxCPM2 7, Whisper-large-v3-turbo 5, Z-Image-Turbo 23 — no VLM. Parsers tested against `tests/fixtures/tiiny/*.txt`.
- Offline path green on the fixture: extract 94 pages, compose 12 covers, gallery v3; `run` stops at research
  with exit 2; `audit` no drift; 138 tests; S001 closed 2026-12-02 (`docs/sprint_reports/S001_foundation.md`).
- Research is the only HTTP in the project (`config.COVER_URL`, IBS pattern `{isbn}_0_0_536_0_75.jpg`, injectable
  `fetch`); the VLM sees the contact sheets and the book through `-f`.
- `verify.py` is a pure citation check (no model call): printed page numbers are mapped to PDF pages through the
  `⟦p.N⟧` markers. The visual QC (VLM reads the composed cover) does not exist yet — T6 implements it.
- **T1 probes, 2026-12-02/03, Huihui-Ornith loaded at 48 % (NPU 84 % = 48+7+5+1+23):** `tiiny run` reasons
  always (no `-t`), prints the reasoning between `=== Start Reasoning ===` / `=== End Reasoning ===`, then the
  answer; `--json` is not honoured (same text) → `run_text` strips the reasoning (fixtures `run_*.txt`, test).
  Latency: first call after the load ~1.5–2 min for a 6-word prompt, then ~40 s, then 1–9 s (txt, pdf, image
  attachments) — warm-up after load is real, budgets assume a cold first call. `-f text.txt`: markers `⟦p.1⟧`
  seen exactly; `-f file.pdf`: markers become `?p.1?` (device-side extraction loses them) → the book travels
  as `text.txt`, never as PDF; `-f image.png` (832×1280): described correctly. `--thinking-depth bogus` is
  accepted silently → not validated, not used by the app.
- **T2 readiness on the real device, 2026-12-03:** live `ls`/`top`/`status` parse like the fixtures (captured as
  `top_vlm_loaded.txt` / `status_vlm_loaded.txt`, test); `run --dry-run` exits 0 with 7 steps planned. Found and
  fixed: with the VLM loaded the dry-run reached `prompts.plan`, which read `ideas/citations.json` without a guard
  and crashed on a book whose research had not run (S001's dry-run stopped earlier because the VLM could not
  load). NPU-full path observed read-only: `Qwen/Qwen3.6-35B-A3B` → `cannot load, need 47, free 16`, suggestion
  `tiiny unload huihui… (48 %)` never issued; unknown model → `missing`.
- **T3 research, real, 2026-12-03:** `run --step research` → ok in **208.8 s** (23 ISBNs downloaded in 13 s, all
  found; VLM call with the two contact sheets (1280×5460 + 1100×1252) ≈ 3.3 min), analysis 529 words with the four
  headings, validate clean, checkpoint seq 8. Finding: the analysis came out **in English** although the prompt says
  "Write in it" — accepted as a declared choice (model-facing intermediate artifact; the prompts for the image model
  are English by design); the language that matters is the one printed on the covers, checked by T6.
- **T6 visual QC, real, 2026-12-03:** new `verify` step; `run --step verify` on the 12 legacy covers → ok, **464 s**
  (budget 300 s exceeded: the device was shared with a `review_fleet.py` job — calls queued; intrinsic call time
  5–9 s, one 138.7 s, the first 230.6 s waiting). **10 of 12 flagged**: the VLM reads the title as «Cenereesole» on 8
  covers (the word gap does not read as a gap at cover scale → legibility defect of the title layout, not of the
  QC), misread on D3 («So e sole») and R2 («CANERE e sole»); D2 and R3 clean; L3 carries a hallucinated CJK
  line «页 - 日». `assess` now distinguishes «title words run together» from «title not read as printed» and flags
  non-Latin text; fixture `qc_cenere_e_sole.json` is the real `verify/qc.json`, re-assessed in a test. Gallery shows
  a `QC:` badge per card.
- **T4 ideas, real — blocked, 2026-12-03 00:34–02:18:** the single-call run (fixture bounded to `personas =
  ["art_director"], `samples = 1`; the prompt asks FIVE proposals with verbatim citations) hit `call_timeout` three
  times: 900 s, 1750 s, 1800 s. Discriminating probes on a free device: prefill of the whole `text.txt` (37k tokens)
  costs **62 s** (trivial prompt); a one-citation task costs **123 s** (4.6k chars of reasoning, verbatim quote with
  the right marker) → ~20 tok/s generation; `--thinking-depth low` is harmful (same task 1310 s, 119k chars of
  reasoning, hallucinated English proverb) and stays unused. The device was also shared with another session's
  `review_fleet.py` loop (24k-token calls) during the timeouts. Defaults raised (`call_timeout` 1800, ideas 3600,
  prompts 1800 — `013ad12`), not enough: the five-proposal task is generation-bound at >30 min per call.
  **Open Q3 (the owner):** (a) one proposal per call (5 short calls, template change, method intact — recommended,
  hypothesis from the 123 s probe), (b) keep five per call with a detached, untimed run (≥30 min per call, fragile
  on a shared device), (c) another VLM for ideas (needs unloading Huihui — against T0).

## Files

No new module expected. Touched: `tiiny_client.py` (`strip_reasoning`, T1), `research.py` / `ideas.py` /
`prompts.py` / `render.py` (validator fixes from real outputs), `verify.py` (new vision call, T6), `tests/fixtures/tiiny/*` and the
tests that read them, `docs/process.md` §5, `README.md`, `docs/concept.md`.

## Tasks

- **T0 (the owner, before T3)** — Q1: free the NPU or load the VLM yourself, or defer S002. No code.
- **T1** CLI surface probes — `-f txt` / `-f pdf` attachment and `⟦p.N⟧` visibility, `--json` shape of `run` /
  `run image`, accepted `--thinking-depth` values, tokens/s on a 36k-token prompt. Probes use ≤ 20-token prompts on
  the already loaded model: no load, no unload. One fixture per probe.
- **T2** Readiness on the real device — live `ls` / `top` / `status` against the fixtures; `run --dry-run` in full;
  the "NPU full → stops with the fix command" path observed; NPU readings recorded.
- **T3** research, real — 6 ISBNs → downloads → one contact sheet → VLM analysis → validate → checkpoint.
- **T4** ideas + prompts, real — 3 proposals, 3 prompts; validators; checkpoints.
- **T5** render, real — 3 covers with Z-Image-Turbo → compose → gallery; durations; `redo` of one cover.
- **T6** visual QC, real — new `verify.run`: the VLM reads the 3 composed covers (`-f cover.png`) and reports the
  printed text; validators compare it with the expected title/subtitle/author, flag stray page numbers and
  English; citations stay checked against `pages.json`.
- **T7** end to end — one `run` with every phase real on the fixture book; `audit` no drift; NPU before/after;
  0 gateway calls at runtime (no-bypass test extended to the real-run path).
- **T8** docs — README real-run quickstart with the observed durations; `process.md` §5 with the observed
  etiquette numbers; `concept.md` corrections.
- **Tdoc** sprint report `docs/sprint_reports/S002_real_run.md` + knowledge-graph diff.
- **Tstatus** `.project/status.yaml` + `~/.claude/plans/_index.json`.

## Acceptance Criteria

1. Every phase executed at least once on the device, output verified, one checkpoint per phase.
2. `run` end to end on the fixture book: exit 0; `audit` no drift.
3. No unload ever issued (test-guarded); 0 gateway calls at runtime (AST test).
4. Durations and NPU readings in the commit bodies.
5. Review packet green; ui-review of the real gallery 0 blocking / 0 should-fix.
6. Karpathy gate `passa` on the sprint diff.

## Risks

- The NPU stays full → T3+ blocked: the sprint pauses at T2; nothing is forced.
- `--json` not honored by `run` → parse the text output as for `status` (S001 A3).
- IBS URL pattern dead → research stops with a clear error; the legacy covers are the fallback (declared, not silent).
- VLM output drift (page numbers, English) → the validators drop the item; the fix goes in the validators, not in
  the prompts.
