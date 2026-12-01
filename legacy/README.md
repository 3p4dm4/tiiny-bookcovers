# legacy/ — starting material from *Cenere e sole*

**Provenance:** literal snapshot of `/tmp/sdn_cop/` (work of 1–2 Dec 2026, "Cenere e sole" session),
copied on 2026-12-02 on the owner's instruction. No file was modified; `tools/__pycache__/` was excluded.

**Lifecycle:** reference to be replaced step by step by the app's modules. Each file is deletable once
the corresponding pipeline step is covered and verified by the app. Nothing is developed here: copy to
`src/` and refactor.

**In git:** text only. Images (`*.png`, `*.jpg`, ~55 MB) stay on disk: the IBS covers belong to third
parties (copyright), the Tiiny renders are regenerable.

## Inventory by pipeline step

| Step | Files | Notes |
|---|---|---|
| 1. Input | `brief.md` (135 KB, 21,882 words) | Master prompt: art-director role + subtitle/blurb/constraints + request (5 proposals, literal citation with page, 160-px test, risk, EN prompt ≤ 90 words) + full text extracted from the PDF (isolated numbers are pages). The template to parameterize. |
| 2. Genre research | `rif/00_RIFERIMENTI.md`, `rif/*.jpg` (22 covers, 17 titles), `rif/00_provino_grande.jpg`, `rif/00_provino_miniature.jpg` | Shelf analysis: schemes A–G, thumbnail verdict, clichés, free space. IBS URL: `https://www.ibs.it/images/<ISBN>_0_0_536_0_75.jpg`. **No script**: the ISBN search and the download (curl + browser UA) were not saved. |
| 3. Multi-model ideas | `call.py`, `out_cloud_glm-5.4.md`, `out_qwen3.8-27b-mtp.md`, `out_halogen-flashnext.md`, `out_fable.md`, `log_*.txt` | `call.py` chats via `urllib` to `:4000`, `max_tokens` 16000, `X-Caller-Id`; for local models `reasoning_effort: high`, `enable_thinking`, `thinking_token_budget` 8192. Evidence: GLM 208 s, truncated (13,412 reasoning tokens of 16,000); qwen 182 s ok; halogen 503 at 600 s then ok in 248 s. `out_fable.md`: model not in the brief's authorized list — kept as material, not as authorization. **The citation check script is missing** (qwen had invented half a citation). |
| 4. Emblem prompts | `v2/prompts.tsv` (13 rows: L1–3, D1–3, R1–3, G1–4), `img/prompts.tsv` (v1) | One symbolic sign, flat ground, "large empty upper third", no text, drawn technique. Full scenes with the title pasted on (v1) were rejected. |
| 5. Tiiny | `v2/gen.sh`, `v2/*.png` (10 renders), `img/gen.sh` | `tiiny run image -m Tongyi-MAI/Z-Image-Turbo --size 832:1280 -o <name>.png -p <prompt>`, `timeout 900`, skips existing files, never unloads. ~147 s per image. "Shown one by one": done by hand looking at the files, not scripted. G2–G4 not generated. |
| 6. Composition | `tools/enlarge.py`, `tools/compose2.py` (v2), `tools/compose.py` (v1, provides `sheet()`), `v2/cop/` (CONFRONTO.png, MINIATURE_160px.png, D2b/D2c variants), `cop/` (v1) | Enlarges the emblem by background difference, then author on top, bicolor title, subtitle; contact sheet + 160-px proof. Hard-wired: title, subtitle, author, 832×1280, `TOP=400`, `cy=840`, globs `0*.png`/`[LD]*.png`, Noto Serif Display/Italic and Montserrat fonts. |
| 7. Fixes | — | Manual regeneration of renders with errors (ghost figures, Chinese characters, stray objects). |

## To refactor (noted, not done)

- Every hard-wired parameter → per-book config (title, subtitle, author, fonts, palette).
- `call.py` → the Tiiny VLM through `tiiny_client`; ideas and prompts in two calls so reasoning cannot truncate the answer.
- Steps without a script: IBS search/download, citation check, selection/regeneration.
- Fonts: Noto (`/usr/share/fonts/truetype/noto/`), Montserrat (`~/.fonts/`) — verify they exist before use.
