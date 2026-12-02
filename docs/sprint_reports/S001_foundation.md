# Sprint Report: S001_foundation
**Closed:** 2026-12-02
**Tasks:** 12 done / 12 total (`sprints/S001_foundation.toon`, all `@status:done`)

## Summary
- Deterministic pipeline behind an injected Tiiny client: `extract` (PyMuPDF pages.json), `compose` (Pillow covers),
  `gallery` (autoescaped Jinja), step modules `research/ideas/prompts/render/verify` with pure validators, runner with
  readiness per phase, checkpoints, budgets, exit codes 0/1/2, Typer CLI (`init/run/step/redo/audit`).
- Offline path proven end to end on the acceptance fixture `data/cenere_e_sole` (94 pages, 12 v2 renders with their
  recorded prompts, 23 shelf ISBNs): `run --offline` → extract/compose/gallery ok, 12 covers; `run` → research
  stopped, exit 2; `audit` → no drift; `--dry-run` 7 steps planned; 138 tests green.
- Two deep reviews by the fleet (qwen3.8-27b-mtp via `pi -p --provider flowstate`): T1-T4 → 3 P1 fixed (`099d21a`…`a3edd04`);
  T7 → 1 P0 + 6 P1 fixed (`3d566aa`): provenance 1:1, elision across pages, stray page numbers, English check, malformed JSON.
- ui-review 320/1280 (axe-core 4.14.0): 0 blocking, 0 should-fix after two fixes (card reflow at 320 px; `overflow-wrap`
  in cards, found once the real prompts were in the fixture), 1 note (no skip link).
- Summary written by the session model (no extra model call). Zero model calls from the application: the Tiiny phases
  are sprint 2.

## Fleet Review
No `/fleet-karen` (application project, not infra/gateway). Deep reviews: see `.project/status.yaml` →
`review_2026_12_02` (reviewer, packets, fixed items, mutation check 7/7 killed).

## Karpathy Review
Verdetto **passa** (`karpathy_review.py --phase CHECK` on `1b79f33..HEAD`, src/ + scripts/): 0 blocking after
`tests/test_make_fixture_book.py` (the first run was `falla`: that script had no test), 1 advisory
(`goal_driven`: `templates.py` has no test of its own — exercised by the gallery tests) plus `simplicity_first`
hits on public functions consumed by other modules/tests. LLM advisory not run: the gateway answered
`401 valid API key required` to `fleet_loader.gateway_call` for the `coding` capability (2026-12-02) — gate valid on the
deterministic checks only. Violation LLM più rilevante: niente — LLM non raggiunto.

## Deferred
- Real runs on the Tiiny Pocket, OCR, IBS research, VLM QC → sprint 2 (out of S001 by brief; Q1: free the NPU).
- `backup` git remote (bare repo on bosgame) not configured for this project yet.
