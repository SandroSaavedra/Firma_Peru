# Feature: rango-expediente

## Objective
1. Document the real signing process of a long file ("expediente") in `docs/proceso.md`.
2. When the second signer works on the parts of a split expediente, the "Páginas" range of the reason control uses the page numbers of the whole expediente (for example `300-310`), not the page numbers of the part in view (1-75).

## Problem / Why
The first signer signs every page of a ~600-page expediente and the app splits it into parts of 75 pages (`firma_pdf.PAGINAS_POR_PARTE`), named `<raiz>_parteNNdeMM_firmado.pdf` (`firma_pdf.nombres_de_partes`). The second signer receives the parts, loads them and signs again; nothing is split (a signed PDF with more than 75 pages is rejected), so N parts in give N parts out (`..._firmado_firmado.pdf`). The second signer thinks in pages of the expediente, but today "Páginas" (feature `motivo-por-rango`) uses the numbering of the part in view, so page 300 of the expediente must be typed as page 75 of part 4.

## Scope (authorized, user request 2026-12-04: "sí, el rango también" + "que quede en un archivo proceso.md")
- `docs/proceso.md`: the process in neutral professional Spanish, for the people who sign (first and second professional) and support.
- UI (`ui/app.js`, `ui/index.html`, `ui/estilos.css`) + tests (`tests/test_interfaz.py`):
  - A queued document is a part when its file name matches `<raiz>_parteNNdeMM` followed by any number of `_firmado`/`_vb` suffixes, an optional ` (n)` and `.pdf` (case-insensitive). Part n covers expediente pages `(n-1)*P+1 .. (n-1)*P+pages` with `P = estado.info.paginas_por_parte` (75).
  - When the document in view is a part, "Páginas" reads expediente page numbers and applies the selected reason to every queued part of the same expediente (same `raiz` and `MM`) that contains those pages, each with its own per-page reason entry (same semantics as today per document).
  - Pages of the expediente whose part is not in the queue, or beyond the expediente → inline message, nothing changes.
  - A short hint under the field for a part shows the expediente pages of the part in view (e.g. "Esta parte: hojas 226-300 del expediente").
  - Documents that are not parts keep today's behavior (page numbers of the document).
- User manual / README: update the range paragraph.

## Constraints
- No backend or core change expected (the UI already receives `paginas_por_parte`). If one turns out necessary, stop and report.
- Positions untouched; reasons stay the closed list; logs carry counts only.
- Part detection by file name is a heuristic: a renamed part is treated as a normal document (documented in `proceso.md`).

## Tasks
- [x] T1 `docs/proceso.md` (current behavior). Route: inline (passive documentation).
- [x] T2 Expediente numbering in "Páginas" + tests. Route: delegated writer (trigger: 2+ non-trivial files, preparation reading of the UI queue and range code).
- [x] T3 Update `docs/proceso.md`, manual and README for T2. Route: inline (passive documentation).

## Acceptance criteria
- Queue with `exp_parte01de03_firmado.pdf` (75 p), `exp_parte02de03_firmado.pdf` (75 p), `exp_parte03de03_firmado.pdf` (30 p); viewing part 2, applying `70-80, 151` sets part 1 indices 69..74, part 2 indices 0..4, part 3 index 0.
- `181` (beyond 180) or pages of a part not in the queue → message, nothing changes.
- A non-part document keeps 1-based local numbering (existing range tests pass).

## Checks
- `.venv\Scripts\python.exe -m pytest -q --ignore=tests/test_sello_orientacion.py` (known environmental failure: `numpy` missing in `.venv`).

## Delivery
- Strategy: `ask-on-risk`. Forecast: about 250-350 authored changed lines (under the 400 budget).

## Progress
- Branch `feat/rango-expediente` created from `main` (`a9588c5`).
- RDD: off (global).
- Design decided by the parent: when the part in view belongs to an expediente, the range applies across all queued parts of that expediente (the user thinks in expediente pages, not in parts).

- T1 commit `9093345` (structural readback; passive documentation).
- T2 (delegated writer; the parent commits) commit `840a514`. Files: `ui/app.js` (+116/-8), `ui/index.html`, `tests/test_interfaz.py`; `ui/estilos.css` unchanged (existing `.ayuda`).
  - Approach: `parteDeExpediente(nombre)` (regex `^(.+)_parte(\d{2,})de(\d{2,})(?:_firmado|_vb| \(\d+\))*\.pdf$`, i, 1<=n<=MM); `expedienteActual()` (part in view from `estado.info.nombre`, queued siblings with same raiz and MM, `desde`/`hasta`; a "part" larger than `paginas_por_parte` is a normal document); `hojasDelExpediente(texto, exp)` reuses `paginasDeRango` and validates everything before mutating; `aplicarMotivoAlExpediente(exp)` uses `fijarMotivoDePaginas` per part. Hint `#txt-motivo-rango-ayuda`, placeholder `Ej.: 300-310` for parts.
  - Deviations accepted: ` (n)` allowed between suffixes; when part MM is not queued the bound is `MM*P`; duplicate part copies both receive the reason; messages say "página", hint says "hojas".
  - RED (observed, 4 failed with `falta parteDeExpediente`); GREEN: writer 482 passed; parent spot check `.venv\Scripts\python.exe -m pytest -q --ignore=tests/test_sello_orientacion.py` → `482 passed in 47.22s`, `node --check ui/app.js` exit 0.
- T3 (inline, passive documentation): `docs/proceso.md` range section rewritten for expediente numbering (examples checked: 300 → part 4 page 75; 600 → part 8 page 75), manual 6.1 sub-bullet, README step 2.

## Next step
User app check with real parts (load several parts, apply an expediente range, sign). Release / push are the user's decisions.
