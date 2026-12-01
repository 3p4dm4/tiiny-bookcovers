# legacy/ — base di partenza «Cenere e sole»

**Provenienza:** snapshot letterale di `/tmp/sdn_cop/` (lavoro del 1–2/12/2026, sessione
«Cenere e sole»), copiato il 2026-12-02 su indicazione di the owner. Nessun file è stato
modificato; `tools/__pycache__/` è stato escluso.

**Ciclo di vita:** riferimento da sostituire passo per passo con i moduli dell'app.
Ogni file è eliminabile quando il passo corrispondente della pipeline è coperto dall'app
e verificato. Non si sviluppa qui: si copia in `src/` rifattorizzato.

**In git:** solo testo. Le immagini (`*.png`, `*.jpg`, ~55 MB) restano su disco:
le copertine IBS sono di terzi (copyright), i render Tiiny sono rigenerabili.

## Inventario per passo della pipeline

| Passo | File | Note |
|---|---|---|
| 1. Ingresso | `brief.md` (135 KB, 21.882 parole) | Prompt maestro: ruolo da art director + sottotitolo/quarta/vincoli + richiesta (5 proposte, citazione letterale con pagina, prova a 160 px, rischio, prompt EN ≤90 parole) + testo integrale estratto dal PDF (i numeri isolati sono le pagine). È il template da parametrizzare. |
| 2. Ricerca genere | `rif/00_RIFERIMENTI.md`, `rif/*.jpg` (22 copertine, 17 titoli), `rif/00_provino_grande.jpg`, `rif/00_provino_miniature.jpg` | Analisi dello scaffale: schemi A–G, resa in miniatura, cliché, spazio libero. URL IBS: `https://www.ibs.it/images/<ISBN>_0_0_536_0_75.jpg`. **Nessuno script**: la ricerca ISBN e lo scaricamento (curl + UA browser) non sono stati salvati. |
| 3. Idee multi-modello | `call.py`, `out_cloud_glm-5.4.md`, `out_qwen3.8-27b-mtp.md`, `out_halogen-flashnext.md`, `out_fable.md`, `log_*.txt` | `call.py` chiatta via `urllib` su `:4000`, `max_tokens` 16000, `X-Caller-Id`; per i locali `reasoning_effort: high`, `enable_thinking`, `thinking_token_budget` 8192. Evidenze: GLM 208 s, troncato (13.412 token di ragionamento su 16.000); qwen 182 s ok; halogen 503 a 600 s poi ok in 248 s. `out_fable.md`: modello non nella lista autorizzata del brief — conservato come materiale, non come autorizzazione. **Manca lo script di verifica delle citazioni** (qwen ne aveva inventata mezza). |
| 4. Prompt a emblema | `v2/prompts.tsv` (13 righe: L1–3, D1–3, R1–3, G1–4), `img/prompts.tsv` (v1) | Un segno simbolico, fondo piatto, «large empty upper third», no testo, tecnica disegnata. Le scene complete con titolo incollato (v1) sono state bocciate. |
| 5. Tiiny | `v2/gen.sh`, `v2/*.png` (10 render), `img/gen.sh` | `tiiny run image -m Tongyi-MAI/Z-Image-Turbo --size 832:1280 -o <name>.png -p <prompt>`, `timeout 900`, salta i file presenti, mai unload. ~147 s a immagine. «Mostrate una per una»: fatto a mano guardando i file, non scripted. G2–G4 non generati. |
| 6. Impaginazione | `tools/enlarge.py`, `tools/compose2.py` (v2), `tools/compose.py` (v1, fornisce `sheet()`), `v2/cop/` (CONFRONTO.png, MINIATURE_160px.png, varianti D2b/D2c), `cop/` (v1) | Ingrandisce l'emblema per differenza dal fondo, poi autore in alto, titolo bicolore, sottotitolo; foglio di confronto + miniatura a 160 px. Cablato: titolo, sottotitolo, autore, 832×1280, `TOP=400`, `cy=840`, glob `0*.png`/`[LD]*.png`, font Noto Serif Display/Italic e Montserrat. |
| 7. Correzioni | — | Rigenerazione manuale dei render con errori (figure fantasma, caratteri cinesi, oggetti spuri). |

## Da rifattorizzare (segnalazioni, non fatto)

- Tutti i parametri cablati → configurazione per libro (titolo, sottotitolo, autore, font, palette).
- `call.py` → `fleet_loader.gateway_call` (regola di progetto), prompt in due chiamate per GLM (idee, poi prompt) per non troncare.
- Passi senza script: ricerca ISBN/scarico IBS, verifica citazioni nel testo, selezione/rigenerazione.
- Font: Noto (`/usr/share/fonts/truetype/noto/`), Montserrat (`~/.fonts/`) — verificare esistenza in `tiiny_covers` prima di usare.
