# Feature: motivo-por-pagina

## Objective
In "Firma real en cada página" (`paginas="cada_pagina"`), the signer can give specific pages their own reason ("Motivo"), for example "En señal de conformidad", while the rest of the document keeps the reason chosen in the panel.

## Problem / Why
The second professional signs the parts produced by the first signer. Most pages need "Soy el autor del documento", but some specific pages need "En señal de conformidad". Today the reason is a single panel value (`ui/app.js` `motivoActual`, `firma_pdf.py` `OpcionesFirma.motivo`) applied to every page, so those pages cannot get the right reason.

In `cada_pagina` each page is its own digital signature, so a per-page reason is real: it changes both the stamp text and the signature `/Reason`, not just the drawing.

## Scope (authorized)
- Core: `OpcionesFirma.motivos_paginas: dict[int, str] | None` (page index from 0 → reason). Pages without an entry use `motivo`. Validated like `posiciones_paginas`. Applies to `cada_pagina`, including split documents (`_firmar_por_partes` remaps indices to each part).
- Backend (`app.py`): accept `motivos_paginas` from the UI (single document and batch), log only the count.
- UI (option 1 chosen by the user, 2026-12-01): in the preview, a "Motivo de esta página" control for the page in view, stored per document and per page like the per-page stamp position. The preview stamp shows that page's reason. The queue marks documents with per-page reasons.
- User manual: describe the per-page reason in sections 6.1 and 11.

## Constraints
- Reasons offered in the UI stay the closed list of the type (`MOTIVOS_POR_TIPO`). `firmar_pdf` and the CLI keep accepting any reason.
- `todas` and `ultima` modes have one signature, so a per-page reason makes no sense there: the core rejects `motivos_paginas` outside `cada_pagina`.
- Changing the stamp type clears per-page reasons (the closed lists differ).
- No change to signature validity, the per-page position feature, or batch semantics for the panel reason.

## Tasks
- [x] T1 Core `motivos_paginas` in `firma_pdf.py` (validation, per-page stamp text and `/Reason`, split documents) + tests. Route: delegated writer (trigger: preparation reading of the signing pipeline + 2 non-trivial files).
- [x] T2 `app.py` accepts `motivos_paginas` (single and batch) + tests. Route: delegated writer (same worker as T1 when practical; trigger: preparation reading).
- [x] T3 UI "Motivo de esta página" in `ui/` + UI tests. Route: delegated writer (trigger: 2+ non-trivial files, preparation reading).
- [x] T5 Redesign of T3 requested by the user (2026-12-01, after trying it): one reason control only, the panel "Motivo", working exactly like the stamp position. Changing it changes only the page in view; "Aplicar a todas las páginas" extends the position AND the reason of the page in view to the whole document; "Aplicar a todos los documentos" extends both to every document. The "Motivo de esta página" control above the preview is removed. User's flow: pick "Soy el autor del documento", drag the stamp, "Aplicar a todas las páginas"; then go to a specific page and switch it to "En señal de conformidad" without affecting the others. Route: delegated writer (trigger: 2+ non-trivial files, preparation reading).
- [ ] T4 User manual sections 6.1 and 11. Route: inline (passive documentation).

## Acceptance criteria
- Signing with `cada_pagina` and `motivos_paginas={2: "En señal de conformidad"}`: page 3's signature has that `/Reason` and stamp text; every other page has the panel reason.
- Same for a split document: the page index of the whole document maps to the right page of its part.
- `motivos_paginas` with a non-existent page, an empty reason, or outside `cada_pagina` raises `ErrorFirma` with a user-facing message, before signing anything.
- In the UI, the signer changes the reason of the page in view, sees it on the preview stamp, and the signed PDF matches.

## Checks
- `python -m pytest -q`

## Delivery
- Strategy: `ask-on-risk`. Forecast: about 450-600 authored changed lines. Chain strategy chosen by the user (2026-12-01): `feature-branch-chain` (slices land on `feat/motivo-por-pagina`; the branch enters `main` once, after the manual app check).
- Slices: S1 core + app `ff71ea7`; S2 UI `f2c5f1d` + light theme `97445e2`; S3 manual (T4).

## Progress
- Branch `feat/motivo-por-pagina` created from `main` (`b356c2b`).
- RDD: off (global). Native review not started.
- Pre-existing uncommitted change in `docs/Manual_Usuario_Firma_Peru.md` (84+/47-) belongs to the user; it is not part of this feature's commits unless T4 builds on it.
- T1 + T2 (delegated writer, one work unit; uncommitted, the parent commits):
  - Approach (core): `OpcionesFirma.motivos_paginas`; `_validar_motivos_paginas` in `_examinar_para_firmar` (int index in range, non-empty stripped string, dict), stored on `_Documento.motivos_paginas`. `firmar_pdf` rejects a non-empty `motivos_paginas` outside `cada_pagina` before anything else. `firmador_pdf(campo, giro, motivo_pagina=None)` builds the `/Reason` and caches one stamp style per (reason, θ), all sharing the same image (one logo XObject). `_firmar_paginas` passes `doc.motivos_paginas.get(indice)`; `_firmar_por_partes` remaps the indices to each part like `posiciones_paginas`.
  - Approach (app): `motivos_por_pagina(valor, tipo, total)` converts `{"2": "motivo"}` to `{2: "motivo"}`, dropping malformed keys, out-of-range pages and reasons outside the type's closed list (`motivo_permitido`). `_opciones_firma(..., motivos_paginas=)` applies it only with `paginas="cada_pagina"` (ignored otherwise, so stale UI state never blocks a single-signature mode). Single document: top-level `motivos_paginas`; batch: `ajustes[id].motivos_paginas`. `_resumen_opciones` and `_resumen_opts` log only the count.
  - RED (observed, 20 failed): `test_motivo_propio_de_una_pagina_va_en_su_sello_y_en_su_reason`, `test_paginas_sin_motivo_propio_usan_el_predeterminado`, `test_motivos_por_pagina_se_trasladan_a_cada_parte`, `test_motivos_por_pagina_invalidos_se_rechazan_sin_firmar[motivos0..8]`, `test_motivos_por_pagina_solo_con_cada_pagina[todas,ultima]`, `test_opciones_firma_convierte_los_motivos_por_pagina`, `test_opciones_firma_sin_cada_pagina_no_lleva_motivos_por_pagina[todas,ultima]`, `test_resumen_de_opciones_cuenta_los_motivos_por_pagina`, `test_firmar_un_documento_cada_pagina_con_motivo_propio_de_una_pagina`, `test_lote_cada_pagina_motivos_propios_de_cada_documento`.
  - GREEN: `python -m pytest -q` → `505 passed in 21.87s`.
  - Stamp text is checked by flattening the page with pdfium (`FPDFPage_Flatten`) and extracting its text (`texto_del_sello` in `tests/test_firma_por_pagina.py`).

  - Commit `ff71ea7` (parent spot check: `python -m pytest -q` → `505 passed`). Running count: 379 authored lines.
  - App-level choice: invalid per-page entries from the UI fall back to the panel reason (same as positions); the core still rejects them.

- T3 (delegated writer; uncommitted, the parent commits). Files: `ui/app.js`, `ui/index.html`, `ui/estilos.css`, `tests/test_interfaz.py`.
  - Approach: copies the per-page position pattern. `ajuste.motivosPaginas[indice]` (via `ajusteEditable()`), `tieneMotivosPaginas`, `motivosPaginasParaPython`; `ajusteVacio` now counts per-page reasons, so `limpiarAjuste`, «Página actual» and `aplicarPosicionATodos` no longer drop an ajuste that still holds reasons. Control `#motivo-pagina`/`#sel-motivo-pagina` («Motivo de esta página») in the preview bar between page navigation and zoom, visible only with a document open and `cada_pagina`, disabled without a queued document or while signing; options are `estado.motivos[estado.tipo]`; highlighted (`.propio`) when the page has its own reason. Choosing the panel reason removes the entry. `motivoDePagina(n)` feeds the preview stamp (`textoSello`) and the control; `actualizarControles` refreshes both on navigation. Panel change (`cambiarMotivoDelPanel`) keeps own reasons and drops entries equal to the new panel reason in every document; a type change drops all (`depurarMotivosPaginas(true)`). Queue mark «motivo propio»; thumbnail mark (small square, `.motivo-propio`) next to the position dot. Sending: `firmar` → `motivos_paginas` (only with `cada_pagina`, else `{}`); `ajustesParaPython` → `ajustes[id].motivos_paginas`. Logs: page number and counts only, never the reason text.
  - RED (observed, 7 failed in `tests/test_interfaz.py`): `test_control_motivo_de_esta_pagina_esta_en_la_barra_de_la_vista_previa`, `test_el_control_ofrece_la_lista_del_tipo_y_solo_con_cada_pagina`, `test_la_vista_previa_muestra_el_motivo_de_la_pagina_a_la_vista`, `test_motivos_por_pagina_se_envian_a_python_en_ambas_firmas`, `test_la_cola_marca_los_documentos_con_motivo_propio`, `test_cambiar_el_tipo_quita_los_motivos_por_pagina`, `test_motivos_por_pagina_se_guardan_conservan_y_quitan_como_corresponde`. The last one is behavioural: node runs the state functions extracted from `ui/app.js` with DOM stubs (store, back to panel, «Aplicar a todos los documentos» keeps reasons, panel change drops equal ones, type change drops all, batch payload, logs without reason text). The others are static checks in the existing style. One static regex was too strict after GREEN (did not cross a newline) and was fixed in the test, not the code.
  - GREEN: `python -m pytest -q` → `512 passed in 21.49s`; `node --check ui/app.js` → OK.
  - Manual check pending (the app must be opened): the control fits the preview bar at full width and below 1100 px (label becomes screen-reader only); changing the reason on page 3 updates the stamp text, the thumbnail square and the queue mark; navigating shows each page's reason; signing produces page 3 with the chosen `/Reason`.

- T3 committed `f2c5f1d` (parent spot check: `python -m pytest -q` → `512 passed`; `node --check ui/app.js` OK).
- Extra request (user, 2026-12-01): open the app in light theme by default. Commit `97445e2`. RED: `test_el_tema_claro_es_el_predeterminado_sin_seguir_al_sistema` failed; GREEN: `513 passed`. A saved "dark" choice still wins.

- T5 (delegated writer; uncommitted, the parent commits). Files: `ui/app.js`, `ui/index.html`, `ui/estilos.css`, `tests/test_interfaz.py`. About 485 authored changed lines (additions plus deletions, 203 of them in tests; over the 400 heuristic because the T3 control, its CSS and its tests are replaced in the same unit).
  - Approach: one control, the panel «Motivo» (`el.selMotivo`). Three levels, like the position: common `estado.motivo` (null = the type's default; `motivoComun()`), document `ajuste.motivo`, page `ajuste.motivosPaginas[índice]`. Effective reason: `motivoDePagina(n)` = page → document (`motivoDelDocumento`) → common; page and document levels only count with `cada_pagina`. `cambiarMotivoDelPanel()`: with a document open and `cada_pagina` it sets only the page in view (removed when equal to the document's reason); otherwise it sets the common reason and `depurarMotivos()` drops document reasons equal to the common and page reasons equal to their document's. `actualizarMotivoPanel()` (on navigation, document switch/close, mode and type change) shows the page's effective reason in the panel, highlighted (`select.propio`) when the page or the document has its own. «Aplicar a todas las páginas» makes the page's reason the document's and clears its page reasons; «Aplicar a todos los documentos» makes it the common one and clears document and page reasons everywhere («Página actual» kept). Type change: common back to the default and `depurarMotivos(true)`. The common reason is not saved as a preference (as before). `#motivo-pagina`/`#sel-motivo-pagina` and their CSS removed; panel help, button tooltips, avisos and the position help mention the reason. Button labels kept («Aplicar a todas las páginas», «Aplicar a todos los documentos»): the user's flow uses those words and the buttons are small.
  - Payload (no backend change): single document `motivo` = the document's reason, `motivos_paginas` = its pages with another one. Batch: `motivo` = common; `ajustes[id].motivos_paginas` = every page whose effective reason differs from the common (a document reason becomes an entry for each of its pages, using the queue's page count). Logs: page numbers and counts only.
  - RED (observed, 7 failed in `tests/test_interfaz.py`): `test_el_motivo_se_elige_solo_en_el_panel`, `test_el_panel_muestra_el_motivo_de_la_pagina_a_la_vista`, `test_los_botones_de_aplicar_llevan_la_posicion_y_el_motivo`, `test_motivos_por_pagina_se_envian_a_python_en_ambas_firmas`, `test_la_cola_marca_los_documentos_con_motivo_propio`, `test_cambiar_el_tipo_quita_los_motivos_propios`, `test_el_motivo_del_panel_funciona_como_la_posicion_del_sello` (node scenario: no document → common; page 3 only; navigation shows each page's reason; user flow page 2 «conformidad» + apply to all pages + page 4 «autor»; single and batch payloads; apply to all documents; common change normalizes; non-`cada_pagina` keeps the common; type change). Three expectations in the new scenario were wrong (they forgot document `b`'s «Página actual», and that a page entry equal to the new common is dropped) and were fixed in the test, not the code.
  - GREEN: `python -m pytest -q` → `514 passed in 24.55s`; `node --check ui/app.js` → OK.
  - Manual check pending (the app must be opened): with a 5-page PDF choose «Soy el autor del documento», drag the stamp, «Aplicar a todas las páginas»; go to page 3, choose «En señal de conformidad» in the panel: only page 3's preview stamp, thumbnail square and the queue mark change; navigating shows each page's reason in the panel (highlighted on page 3); sign and check page 3's `/Reason` and stamp text, the others «Soy el autor del documento». With two documents, «Aplicar a todos los documentos» from a page carries its reason to both.

## Next step
T4 (manual sections 6.1 and 11); the user's uncommitted manual changes must be settled first.
