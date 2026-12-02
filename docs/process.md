# tiiny_covers — Process

How the work is done and how a change is proven. *What and why*: `docs/concept.md`. *How to run*: `README.md`.
Each fact lives in one place (§6).

## 1. Workflow (flowstate-workflow)

DISCOVER → PLAN → SPEC → SPRINT-BRIEF → EXECUTE → CHECK → close.

- **DISCOVER** — done 2026-12-02: legacy imported (`legacy/`), Tiiny surface observed (concept §6).
- **PLAN** — `docs/concept.md`: pipeline, enforcement, UX, decisions with alternatives (§5).
- **SPEC + SPRINT-BRIEF** — one document per sprint, `sprints/S<NNN>_<slug>.md`: objective, declared
  assumptions, verified evidence, files, tasks with deps, acceptance criteria. The TOON
  `sprints/S<NNN>_<slug>.toon` (`@status @effort @depends @test_plan`, fixed `Tdoc`/`Tstatus`) is derived
  from it — by the `toon_enrichment` hook or written by hand in the same format — and registered in
  `~/.claude/plans/_index.json`. The `workflow_enforcer` gate denies `.py` writes under `src/` without a
  TOON and expects the task being worked on to be `in_progress`.
- **EXECUTE** — one task in progress at a time. Karpathy principles for the phase, kept in context:
  `python3 _SHARED/llm_tools/karpathy_review.py --prompt-only --phase <PLAN|SPEC|EXECUTE|CHECK>`.
- **CHECK** — the review packet (§4). **Close** — against the Definition of Done (§3).
- **Knowledge graph** — `graphify . --update` after every commit, with a local fleet model only
  (`pi -p --provider flowstate --model qwen3.8-27b-mtp`); the node/edge diff goes in the commit body
  (standing convention, 2026-12-02; `graphify-out/` is gitignored).

## 2. Rules of the codebase (enforced, not hoped)

- One job per module, ≤ 300 lines (concept §5a). `utils.py`, `common.py`, `misc.py`, `helpers.py` are
  forbidden module names: a helper gets a home that names its job.
- Deterministic pipeline (concept §3a): validators gate every step; no step sees unvalidated output;
  budgets and checkpoints are code, not discipline.
- No duplicates (concept §2.6): grep before adding a constant, helper, path literal or doc paragraph.
- Mock only the I/O boundary (`tiiny_client`, HTTP). Tests verify behaviour, not `mock.called`.
- English everywhere except book content. Conventional Commits, one logical change per commit, body
  carrying the evidence: `Verified: pytest 34 passed; ui_check --strict clean; run --dry-run ok`.

## 3. Definition of Done (per change)

- [ ] `pytest -q` green; the new behaviour has a test that fails without the change.
- [ ] AST no-bypass test green: import boundaries, no `unload`, path literals only from `paths.py`.
- [ ] UI touched → `ui_check.py src/tiiny_covers/templates/ --strict` clean **and** `ui_review.py` run on the
      rendered gallery (local `http.server`); report read, blocking findings fixed, a new capture taken
      before writing "fixed".
- [ ] Docs touched → full re-read of the changed section; YAML → `yaml.safe_load`.
- [ ] Device touched (a model was loaded) → `tiiny top` before/after in the commit body; nothing unloaded.
- [ ] `python -m tiiny_covers run data/cenere_e_sole --dry-run` prints the planned commands without errors.

## 4. Review packet (a reviewer runs exactly this, from the project root)

```bash
cd ~/Progetti/02_SOFTWARE/tiiny_covers
P=~/Progetti/_SHARED/venv/bin/python3
$P -m pytest -q                                                          # tests + AST no-bypass
$P scripts/make_fixture_book.py                                          # data/cenere_e_sole from legacy/ (no model call)
$P -m tiiny_covers run data/cenere_e_sole --dry-run                      # planned commands, no device use
$P -m tiiny_covers run data/cenere_e_sole --offline                      # extract, compose, gallery
$P -m tiiny_covers audit data/cenere_e_sole                              # state hash chain vs disk
$P ../../_SHARED/skills/ui-check/scripts/ui_check.py src/tiiny_covers/templates/ --strict
$P -m http.server 8766 -d data/cenere_e_sole &                           # then, afterwards: kill %1
$P ../../_SHARED/skills/ui-review/scripts/ui_review.py http://127.0.0.1:8766/gallery.html \
    --out /tmp/ui-review/tiiny-covers --purpose 'compare composed book covers'
git log -1 --format=%B                                            # evidence in the body
```

`data/cenere_e_sole` is the acceptance fixture (regenerable; everything under `data/` is gitignored). Review reports and captures go
to `/tmp/ui-review/` and are summarised in the commit body, not committed.

## 5. Device etiquette (Tiiny Pocket)

- The readiness check (concept §3a) runs before every phase: it reads `tiiny ls` / `top` / `status`, the app
  **loads** the model a phase needs, and stops with the fix command when the NPU is full. It never unloads.
- `load -y` only for the models listed in `book.toml`; **never `unload`** (test-guarded).
- `--dry-run` before any real run; one heavy model at a time; durations in the commit body.
- Observed 2026-12-02: 84 % compute used, no VLM loaded — Q1 (concept §9) blocks every text/vision step.

## 6. Single sources of truth

| Fact | Lives in |
|---|---|
| what/why, pipeline, enforcement, decisions | `docs/concept.md` |
| how to run | `README.md` |
| how we work, Definition of Done, review packet | this file |
| what a sprint does and accepts | `sprints/S<NNN>_<slug>.md` (task state in the `.toon`) |
| workstream state, open questions, to-verify | `.project/status.yaml` |
| per-book parameters | `data/<book>/book.toml` |
| file layout under `data/<book>/` | `src/tiiny_covers/paths.py` |
| prompt wording (brief, personas, research, gallery copy) | `src/tiiny_covers/templates/` |
| defaults: image size, fonts, palette, budgets | `src/tiiny_covers/config.py` |
| what happened in a run | `data/<book>/state.json` (hash-chained run log) |

## 7. Learning loop

A mistake becomes a rule — here or in `docs/concept.md` — with its date and the evidence, and the rule is
enforced by a test or a gate whenever that is possible (FlowState "learned rules").
