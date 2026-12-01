# tiiny_covers — copertina da un libro

App per rifare, dato un libro, il percorso che ha funzionato il 1–2/12/2026 per
«Cenere e sole»: ricerca sul genere → idee da più modelli → prompt a emblema →
immagini sul Tiiny → copertine impaginate da confrontare (affiancate + miniatura 160 px).

Modelli: GLM `cloud/glm-5.4` (autorizzato da the owner per questo compito) e locali
`qwen3.8-27b-mtp`, `halogen-flashnext` con ragionamento alto. Tutto via gateway `:4000`.
Immagini: `Tongyi-MAI/Z-Image-Turbo` sul Tiiny Pocket (`tiiny run image`).

## Stato

**DISCOVER.** Materiale di partenza importato intatto in `legacy/sdn_cop/`
(snapshot di `/tmp/sdn_cop`). Nessun codice dell'app ancora: prima della forma
(CLI / galleria web / da telefono) serve la conferma di the owner — vedi `.project/status.yaml`.

## Layout

```
tiiny_covers/
├── README.md              questo file
├── .project/status.yaml   stato del workstream (phase, decisioni aperte)
├── legacy/                base di partenza, non modificata
│   ├── README.md          provenienza, inventario per passo della pipeline, cosa manca
│   └── sdn_cop/           snapshot letterale di /tmp/sdn_cop (solo testo in git)
└── data/                  (gitignored) PDF, immagini grezze, copertine impaginate
```

Ciclo di vita: `legacy/` è riferimento da sostituire passo per passo con i moduli
dell'app; ogni file lì è eliminabile quando il passo corrispondente è coperto.

## Eseguire gli script di partenza (così come sono)

Richiedono PIL nel venv condiviso e i font indicati dentro gli script.
Sono cablati su «Cenere e sole» (titolo, sottotitolo, autore, 832×1280).

```bash
P=~/Progetti/_SHARED/venv/bin/python3   # venv condiviso (mai pip di sistema)
$P legacy/sdn_cop/tools/compose2.py legacy/sdn_cop/v2 legacy/sdn_cop/v2/cop   # impagina + CONFRONTO.png + MINIATURE_160px.png
$P legacy/sdn_cop/tools/enlarge.py in.png out.png                               # solo ingrandimento emblema
bash legacy/sdn_cop/v2/gen.sh                                                   # coda Tiiny (legge prompts.tsv, salta i file già presenti)
```

`gen.sh` scrive nella sua cartella e **non fa unload** di altri modelli: così deve restare.

## Regole di progetto

- Ogni chiamata a un modello passa dal gateway `http://127.0.0.1:4000` (`fleet_loader.gateway_call`); mai porte dirette.
- Tiiny: `script -qec "tiiny load -y <Model ID>" /dev/null` per caricare; **mai** `tiiny unload` di modelli altrui.
- Modelli cloud solo con autorizzazione esplicita di the owner per il compito (`cloud/glm-5.4` vale per questo progetto).
- Fonti: solo quelle indicate da the owner; il lavoro di altre sessioni si chiede prima di usarlo.
