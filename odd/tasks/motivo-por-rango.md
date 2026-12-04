# Feature: motivo-por-rango

## Objective
In "Firma real en cada página" (`cada_pagina`), the signer can give the same reason ("Motivo") to a range of pages in one step (for example `10-20, 25`), instead of visiting each page and changing the panel "Motivo" one by one.

## Problem / Why
The second signer often needs one reason (for example "En señal de conformidad") on many pages. Today (feature `motivo-por-pagina`, T5) the panel "Motivo" changes only the page in view, so marking 30 pages means 30 navigations and 30 changes.

## Scope (authorized, user request 2026-12-04)
- UI only. The per-page reason storage already exists (`ajuste.motivosPaginas[indice]` in `ui/app.js`) and the backend/core already accept `motivos_paginas` (`app.py` `motivos_por_pagina`, `firma_pdf.py` `OpcionesFirma.motivos_paginas`).
- New control in the panel, under "Motivo", visible only when "Motivo" is (document open, `cada_pagina`): a text field "Páginas" (placeholder `Ej.: 3-7, 10`) and a button "Aplicar motivo". It applies the reason currently selected in the panel "Motivo" to every listed page of the document in view.
- Range syntax: comma-separated page numbers and `a-b` ranges (1-based, spaces allowed, `a<=b`). Invalid text or a page outside `1..total` shows an inline message and changes nothing.
- Same semantics as setting each page by hand: a page whose reason equals the panel default has no own entry; marks in the queue and thumbnails update; the preview stamp updates if the page in view is in the range.
- User manual: a short paragraph on the range control.

## Constraints
- Reasons stay the closed list of the type (`MOTIVOS_POR_TIPO`).
- Positions are not touched by this control.
- No backend or core changes expected; if one turns out necessary, stop and report.
- Logs: page counts only, never the reason text.

## Tasks
- [x] T1 UI range control (`ui/index.html`, `ui/app.js`, `ui/estilos.css`) + tests in `tests/test_interfaz.py`. Route: delegated writer (trigger: 2+ non-trivial files, preparation reading of the UI).
- [x] T2 User manual paragraph (`docs/Manual_Usuario_Firma_Peru.md`) and README line. Route: inline (passive documentation).

## Acceptance criteria
- With a 30-page document in `cada_pagina`, choosing "En señal de conformidad" and applying `10-20, 25` gives those 12 pages that reason; the others keep theirs; signing sends `motivos_paginas` with exactly those indices (9..19, 24).
- `5-3`, `0`, `31`, `abc`, empty: inline message, no change.
- Existing per-page reason and position tests still pass.

## Checks
- `python -m pytest -q`

## Delivery
- Strategy: `ask-on-risk`. Forecast: about 150-250 authored changed lines (under the 400 budget, one PR).

## Progress
- Branch `feat/motivo-por-rango` created from `main` (`e22bd76`).
- RDD: off (global). Native review not started.
- UI default chosen by the parent (no extra question): text field with printer-style ranges, a familiar pattern for office users.

- T1 (delegated writer; the parent commits). Files: `ui/index.html`, `ui/app.js`, `ui/estilos.css`, `tests/test_interfaz.py` (265+/14-).
  - Approach: `#campo-motivo-rango` inside the "Motivo" field (input `#txt-motivo-paginas`, button `#btn-motivo-rango`, `aria-live` message). `paginasDeRango(texto, total)` pure parser → `{indices}` or `{error}` (also rejects `3,,5` and `3-`). `fijarMotivoDePaginas(a, indices, motivo)` extracted from `cambiarMotivoDelPanel` and reused, so the "equals the document reason → no own entry" rule is shared. `aplicarMotivoARango()` refreshes marks, queue, panel and preview; positions untouched; logs counts only. `actualizarRangoMotivo()` handles visibility (open document + `cada_pagina`) and disabling (signing / no document).
  - RED (observed, 3 failed / 42 passed): `test_el_motivo_del_panel_funciona_como_la_posicion_del_sello`, `test_el_rango_de_paginas_del_motivo_esta_en_el_panel_y_conectado`, `test_aplicar_motivo_a_un_rango_de_paginas`.
  - GREEN: `tests/test_interfaz.py` → `45 passed`. Parent spot check: `.venv\Scripts\python.exe -m pytest -q --ignore=tests/test_sello_orientacion.py` → `478 passed in 37.07s`.
  - Known environmental failure (pre-existing, not in this diff): `tests/test_sello_orientacion.py` imports `numpy`, which is not installed in `.venv`; the full `python -m pytest -q` stops at collection.
  - Running count: 279 authored lines.

- T1 commit `bd00a0d`.
- T2 (inline, passive documentation; no runnable RED, structural readback): manual section 6.1 bullet for the per-page reason plus a sub-bullet for the range control; README usage step 2. Note: this also covers the per-page reason sentence in 6.1 that `motivo-por-pagina` T4 asked for; section 11 of that task is still open there.

- Extra user requests on the same branch (2026-12-04): Ctrl + wheel zoom `8ef2278` (RED 2 failed → GREEN 480 passed); compact snackbar `58fd4e9` (visual, no runnable RED; UI tests 47 passed).
- Release 1.3.0 requested by the user ("en el exe del github"): version bump `3916029`; Inno Setup 6 installed per user (winget); `build.ps1 -SinPruebas` after `pytest --ignore=tests/test_sello_orientacion.py` → 480 passed; installer `dist\installer\FirmaPeru-Setup-1.3.0.exe` (27.7 MB). Branch fast-forwarded into `main`, tag `v1.3.0`, GitHub release with the installer.

## Next step
Open follow-ups offered to the user: fixed help line under "Páginas"; picking a reason in the list should not change the page in view while "Páginas" has text; `numpy` missing in `.venv` breaks the full suite.
