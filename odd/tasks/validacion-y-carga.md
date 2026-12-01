# Feature: validacion-y-carga

## Objective
Two pre-existing bugs reported by the user on 2026-12-01, fixed on `fix/validacion-y-carga` (from `main` `b356c2b`):
1. Validating a PDF hangs when the RENIEC CRL cannot be downloaded in time.
2. Dropping a PDF shows no loading feedback, and the app opens it through the slow byte upload although Python received its full path.

## Problem / Why
1. Log 2026-12-01 11:55:55: the CRL `http://crl.reniec.gob.pe/crl/sha2/caclass2ii.crl` (and `crl2`) timed out after pyHanko's default 10 s `per_request_timeout` (aiohttp fetchers). The `asyncio.TimeoutError` escaped `revocation_mode="soft-fail"`, so `validar_pdf` reported signature 1 as "No se pudo validar esta firma" (`validacion.py` `_con_error`). Then validation of the second of 75 signatures hung with no further log lines. The user could not stop the app.
2. Log 11:51:01.876 → 11:51:07.424: a 597-page PDF took 5.5 s from drop to queue, plus about 10 s until "Firmar" was active. The drop overlay ("Suelte los PDF para abrirlos") stayed on screen with no loader. The log says `1 con pywebviewFullPath`, but the document was opened as "(bytes, copia temporal)". This also happened for a 75-page part. `ESPERA_RUTA_SOLTAR = 1200` ms in `ui/app.js`; Python sends the paths with `evaluate_js(... alSoltar(...))` from `App._al_soltar`.

## Scope (authorized)
- T1 Validation: revocation download failures (timeouts included) never mark a signature invalid and never hang. Longer per-request timeout, an overall bound, and no re-download of a URL that already failed in the same validation. The result says that revocation could not be checked, like the offline case.
- T2 Drop: find out why the path from Python is not used, and fix it so dropped files with a path open by path. The overlay goes away at once, and a loader shows while the document opens.

## Constraints
- Do not weaken signature validation: integrity, cryptography, trust and modification checks are unchanged. Only revocation fetching degrades (soft-fail).
- The byte-upload fallback stays for drops where pywebview gives no path.
- No change to signing.

## Tasks
- [x] T1 Validation does not hang or fail on CRL/OCSP timeouts + tests. Route: delegated writer (trigger: preparation reading of pyHanko certvalidator fetchers).
- [x] T2 Drop uses the path and shows a loader + tests. Route: delegated writer, the same worker after T1 (trigger: preparation reading, 2+ files).
- [x] T3 Validation shows progress ("Validando firma X de N…") + tests. Authorized by the user 2026-12-01 (option chosen over optimizing pyHanko's diff analysis). Route: delegated writer (trigger: 2+ non-trivial files).

## Acceptance criteria
- With a fetcher that times out, `validar_pdf` returns, within a bounded time, every signature with its normal integrity and trust result. The revocation status is reported as not checked, not "No se pudo validar".
- A dropped PDF with `pywebviewFullPath` opens by path (log shows the path, not "bytes, copia temporal"). The overlay disappears on drop and a loader is visible until the document is shown.
- While validating, the UI shows "Validando firma X de N…" with a progress bar; progress from an older validation never overwrites the current one.

## Checks
- `python -m pytest -q`
- Manual (user): validate a 75-signature part; drop the 597-page PDF.

## Delivery
- Forecast: about 200-350 authored lines; one PR from `fix/validacion-y-carga` to `main` when the user decides.

## Progress
- Branch created. RDD: off (global).

### T1 (delegated writer) — files: `validacion.py`, `tests/test_validacion.py`
- Root cause (evidence):
  - `asyncio.TimeoutError` escapes soft-fail: `pyhanko_certvalidator/fetchers/aiohttp_fetchers/crl_client.py` `_grab_crl` only converts `ValueError`/`aiohttp.ClientError` to `CRLFetchError`; a `ClientTimeout(total=...)` firing during `response.read()` raises a plain `TimeoutError` (log traceback 11:56:05: `aiohttp/helpers.py ... raise asyncio.TimeoutError`), and `crl_job_results_as_completed` (`common_utils.py`) only catches `CRLFetchError`. `_check_revocation` (`validate.py`) only soft-fails `CRLFetchError`/`OCSPFetchError`.
  - Shared fetcher state across event loops: `validate_pdf_signature` runs one `asyncio.run` per signature, but the `ValidationContext` (and its fetchers) is shared by all signatures. `queue_fetch_task` (`common_utils.py`) registers an `asyncio.Event` per URL while a job runs and only clears it on `Exception`; a job cancelled when the loop closes (`CancelledError`) leaves that event registered and never set. Reproduced in `test_crl_que_vence_el_tiempo_no_invalida_ni_se_reintenta` on the old code: signatures 2 and 3 failed with `RuntimeError: <asyncio.locks.Event ...> is bound to a different event loop`; a later signature that awaits that URL first in a fresh loop waits forever.
  - The log cannot pin where signature 2 stopped: every fetch path logs at INFO before queueing ("Retrieving CRLs", "About to queue OCSP fetch", "Fetching certificates"), and none appeared after 11:56:05. pyHanko runs the diff analysis (`compute_integrity_info`, synchronous, no log) before any certificate check, and it compares the signed revision with every later revision. Measured offline on `docs/PRUEBA_REAL_100_HOJAS_2_FIRMANTES.pdf` (200 signatures): signature 1 13.3 s, 2 4.5 s, 101 2.5 s, 200 0.01 s. So a 75-signature document also spends minutes in diff analysis with no progress shown; this is not a network hang and is not changed by T1 (follow-up decision for the parent).
- Approach: all signatures are validated in one event loop (`_ejecutar`, `_Validador`) with `async_validate_pdf_signature`/`async_validate_pdf_timestamp`; an `AIOHttpFetcherBackend(per_request_timeout=ESPERA_POR_CONSULTA=30)` wrapped in `OwnedFetcherBackend` (closed by `contexto.aclose()`); each online validation is bounded by `asyncio.wait_for` with what is left of `LIMITE_EN_LINEA=90` s for the document. Any online failure (timeout included) is retried without network; if that works, the signature keeps its integrity/crypto/trust/modification results with `revocacion="no_consultada"`, and the rest of the document is validated without network (a failed URL is never requested again). A failure that also happens offline is reported as before (`_con_error`) and keeps the network on. The diff analysis already computed by the failed online attempt is reused (`skip_diff` when `emb.diff_result` is set). Soft-failed fetches that pyHanko tolerates are detected via `ValidationContext.soft_fail_exceptions`. The loop is closed without `asyncio.run`'s 300 s wait for DNS threads (`shutdown_default_executor(2)`).
- New result field `revocacion`: `consultada` | `no_consultada` (offline, fallback, soft-fail, or untrusted certificate). For a trusted certificate the `resumen` adds "No se pudo consultar en línea la revocación del certificado (sin conexión o sin respuesta a tiempo); por eso no se marca como inválida." `estado` is unchanged (as offline today). No UI change in T1 (the card shows `resumen`).
- RED (old code): `test_crl_que_vence_el_tiempo_no_invalida_ni_se_reintenta` (all 3 signatures "No se pudo validar esta firma: "), `test_consultas_que_no_responden_terminan_en_tiempo_acotado` ("validar_pdf no terminó" within 30 s), `test_sin_red_la_revocacion_se_informa_no_consultada` and `test_revocacion_consultada_con_crl_disponible` (KeyError `revocacion`). Fake fetches replace `crl_client._grab_crl`; no network.
- GREEN: `python -m pytest -q tests/test_validacion.py`: 18 passed; full suite below.

### T2 (delegated writer) — files: `app.py`, `ui/app.js`, `ui/estilos.css`, `tests/test_app.py`, `tests/test_interfaz.py`
- Root cause (evidence):
  - "(bytes, copia temporal)" is `item["temporal"]` in `App._nuevo_item` (`ruta is None and archivo is not None`), set only by `abrir_bytes_fin`, so the PDF really went through the byte upload.
  - Python had the path in time to send it: `_al_soltar` ran in `Thread-16`, created before every byte-upload API thread (`Thread-17`..`Thread-37` for the 75-page file, up to `Thread-374` for the 597-page file). The JS had already switched to bytes, and `alSoltar` returned at `soltado.fase !== "esperando"`.
  - Why the JS timer won: the 1200 ms timer was armed in our `window` capture listener, and in the same `drop` dispatch pywebview's `document` listener runs `pywebview.stringify({event})` (webview/js/api.js `_jsApiCallback`), which serializes `target`, `currentTarget` (= `document`) and `srcElement` with domJSON, deep and with every DOM property. Measured in headless Edge with `ui/index.html` + pywebview's api.js/dom_json.js: 203 ms / 1.46 MB JSON (370 nodes, no document), 229 ms / 1.9 MB (75 thumbnails), 536 ms / 5.1 MB (597 thumbnails). This blocks the UI thread (no repaint, so the overlay stays). After it come postMessage, Python parsing MBs of JSON, a new thread and an `evaluate_js` round trip. On the user's PC this exceeded 1200 ms, so the timer was already overdue when the main thread was free. The pywebview `dragover` handler on `document` (debounce 500) also serialized the whole document during the drag and once more about 500 ms after the drop.
  - No loader: `mostrarCarga` was first called only inside `subirArchivo`'s chunk loop, after the 1.2 s wait and `archivo.arrayBuffer()`, with a 150 ms delay.
- Fix: Python always answers each drop (`alSoltar([])` when there is no PDF path). JS waits for that answer, and the byte fallback timer (`ESPERA_RUTA_SOLTAR = 4000` ms, safety only) starts after the drop dispatch (`setTimeout(…, 0)`); with `sinArrastrar` it reads bytes at once. On an accepted drop JS switches to "Firmar" and shows the loader immediately (`mostrarCarga(…, null, true)`) until a document is shown; `agregarSoltados` closes it if nothing was loaded. pywebview's `drop`/`dragover` handlers are on `#capa-soltar` (which takes pointer events while dragging, `estilos.css`) with `stop_propagation`, so only the overlay is serialized. A `document` drop handler remains for drops outside the overlay. The byte-upload fallback is unchanged for drops with no path.
- RED (old code): `test_soltar_sin_ruta_responde_lista_vacia_para_leer_por_bytes_sin_esperar`, `test_soltar_se_escucha_en_la_capa_de_soltar_y_no_serializa_todo_el_documento` (test_app.py); `test_soltar_quita_la_capa_y_muestra_el_indicador_enseguida`, `test_soltar_usa_la_ruta_de_python_aunque_llegue_tarde`, `test_soltar_sin_ruta_lee_por_bytes_sin_esperar`, `test_soltar_sin_controlador_de_pywebview_no_espera`, `test_la_capa_de_soltar_recibe_el_drop_durante_el_arrastre` (test_interfaz.py; the drop sections of `ui/app.js` run in node with a simulated clock).
- GREEN: see below.

### Checks (both tasks)
- `python -m pytest -q`: 500 passed in 25.51s.
- `node --check ui/app.js`: OK.
- Manual (user):
  - Validate the 75-signature part online. No signature shows "No se pudo validar". If RENIEC does not answer, the summaries say revocation could not be checked, and the log shows "Revocación en línea desactivada para el resto del documento". Expect it still to take minutes because of the diff analysis (see T1).
  - Validate offline (network unplugged). Same results as before, plus the revocation sentence.
  - Drop the 75-page and the 597-page PDFs, with no document open and with a large one open. The overlay disappears at once, the loader shows "Abriendo «…»…" until the pages appear, and the log shows "Documento en la cola: … (con ruta)", not "bytes, copia temporal".
  - Drop a PDF onto an open dialog or a notice (outside the overlay). It still opens, by path through the `document` handler.
  - Drop a file from a source without a path (e.g. from inside a ZIP in Explorer). It opens by bytes with the loader showing.

### T3 (delegated writer) — files: `validacion.py`, `app.py`, `ui/app.js`, `ui/estilos.css`, `tests/test_validacion.py`, `tests/test_app.py`, `tests/test_interfaz.py`
- Approach:
  - `validar_pdf(..., progreso=None)`: `_Validador.validar` calls `progreso(hechas, total)` with (0, N) before the first signature and (k, N) after each one. A callback that raises is logged (WARNING "No se pudo informar el avance de la validación…") and validation goes on; results and the T1 network logic are unchanged. One INFO line at the end: "Validación terminada: N firma(s) en S s."
  - `Api.validar(ruta=None, id_validacion=None)` and `Api.elegir_y_validar(id_validacion=None)` push `{"id", "hechas", "total"}` with `evaluate_js("window.firmador && window.firmador.progresoValidacion(...)")` once per signature (`_emitir_progreso_validacion`, like `_emitir_progreso` for batches); no window or a failing `evaluate_js` is ignored (DEBUG log).
  - UI: `validar()`/`validarOtro()` number each validation (`validacionActual`) and pass the number to Python; `progresoValidacion` ignores any other number, and a stale final result is not shown either. The panel shows "Validando firmas…", then "Validando firma X de N…" (X = done + 1, capped at N) with the existing `.progreso` bar (`.validar-progreso`, `role="progressbar"`), plus the note "Con muchas firmas puede tardar varios minutos, y más si se consulta la revocación en línea." For "Elegir otro PDF…" the indicator appears with the first progress event (after the file is chosen); cancelling the dialog restores the previous number so a validation still running is not left hanging.
- RED (before the change): `test_el_avance_se_informa_antes_de_empezar_y_tras_cada_firma`, `test_un_aviso_de_avance_que_falla_no_interrumpe_la_validacion` (TypeError: unexpected keyword `progreso`); `test_validar_envia_el_avance_a_la_interfaz`, `test_elegir_y_validar_envia_el_avance_con_su_identificador` (test_app.py); `test_python_puede_enviar_el_avance_de_la_validacion` failed and `test_validar_muestra_validando_firma_x_de_n_con_barra`, `test_el_avance_de_una_validacion_anterior_no_pisa_la_actual`, `test_elegir_otro_pdf_muestra_el_avance_con_su_identificador`, `test_cancelar_elegir_otro_pdf_no_deja_colgada_la_validacion_en_curso` errored (test_interfaz.py; the "validación" section of `ui/app.js` runs in node with a minimal DOM). `test_validar_sin_ventana_o_con_ventana_que_falla_no_se_interrumpe` passed before and after (guard).
- GREEN: `python -m pytest -q`: 510 passed in 22.82s; `node --check ui/app.js`: OK.
- Manual (user): validate the 75-signature part. The panel shows "Validando firma 1 de 75…" within a few seconds and the bar advances once per signature; the log ends with "Validación terminada: 75 firma(s) en … s." Start another validation (or open another document while on "Validar") mid-way: the panel shows only the new one's progress. Click "Elegir otro PDF…" during a validation and cancel the dialog: the running validation keeps advancing and shows its result.

## Next step
Parent: commit T3; then the user runs the manual checks (T1, T2, T3) and decides on the PR to `main`.

## Commits
- T1 `db05ec4`, T2 `d7b884d` (parent spot check: `python -m pytest -q` -> `500 passed`; `node --check ui/app.js` OK).
- Follow-up resolved by T3 (progress shown; the diff-analysis time itself is unchanged). T3 commit: pending (parent).
