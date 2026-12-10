# Feature: pin-rechazado-a-mitad

## Objective
When the DNIe rejects the app-provided PIN in the middle of a per-page signing session, after it already accepted that same PIN, retry that signature once with a freshly opened key instead of losing the whole document, and record enough diagnostics to understand what the card did.

## Problem / Why
Log evidence (2026-12-04, `firmador.log`): signing `EXP TEC NE-JUN-15 (1).pdf` (597 pages, "firma real en cada página", CNG session with the app PIN, card `CJCOP3`) failed with `SCARD_W_WRONG_CHV` (0x8010006B) on `NCryptSetProperty (PIN)` after 43 successful signatures (09:56) and after 96 (10:56), with the same PIN buffer. The 75-page parts signed with the same PIN finished every time. `SesionFirma._firmar` (`dnie_cng.py`) sets the PIN before every signature and stops the session on any `CODIGOS_PIN` code, so the whole document is lost and the user sees "El PIN es incorrecto", which is false in this case.

## Scope (authorized, user 2026-12-04: "ok si, creo que tiene que depurar")
- `dnie_cng.py` `SesionFirma`: on 0x8010006B or 0x80090033 with an app-provided PIN, when the PIN was accepted at least once in the session since the last retry, reopen the key handle, wait briefly and retry that same signature exactly once. If the retry fails, stop as today. `SCARD_W_CHV_BLOCKED` (0x8010006C) and a rejection before any success are never retried. Cap retries per session.
- Diagnostics in the log (never the PIN): signature number, time since session open and since last success, failing operation, retry outcome, reader/card state if cheaply available, retry count at session close.
- `app.py`: a distinct, truthful message when the PIN is rejected after it was already accepted in the session (retry failed); batch behavior unchanged (stops).
- README: update the "PIN incorrecto" paragraphs.

## Constraints
- At most one extra PIN attempt per rejection event; never two retries without a successful signature in between (each success resets the card counter).
- The PIN stays only in the ctypes buffer; never logged or put in errors.

## Tasks
- [x] T1 Retry once + diagnostics in `SesionFirma` + tests (`tests/test_dnie_cng.py`). Route: delegated writer (trigger: 2+ non-trivial files, preparation reading of the session tests).
- [x] T2 Distinct message in `app.py` + test + README. Route: same delegated writer.
- [x] T3 Also retry once on `SCARD_E_NO_KEY_CONTAINER` (0x80100030) mid-session, same caps as the PIN retry; truthful message in `app.py`; tests; README. Route: delegated writer (trigger: 2+ non-trivial files). Evidence: `prueba/firmador.log` 2026-12-10 15:20 — `EXPEDIENTE DIGITAL NE-AMA-04 - C.P CANJO Y MIRAFLORES.pdf` (495 pages) failed on `NCryptSignHash` with 0x80100030 after 262 accepted signatures; also 2026-12-04 09:57 after 43. Authorized by user 2026-12-10 ("si"). Out of scope: 0x8010006A (may be PIN-related), generic retry of any error, resuming from the last finished part.
- [x] T4 Separate retry budgets: key-container loss (0x80100030) has no per-session cap; PIN rejections keep `MAX_REINTENTOS_PIN = 3`; both keep the rule "never two retries without an accepted signature in between". Evidence: 2026-12-10 15:35 run with a105584 recovered 3 times (sig 59 PIN, 170 PIN, 174 container) and stopped at sig 254 (container) only because the shared cap of 3 was spent. Authorized by user 2026-12-10 ("si no requiere tope hazlo así"). Route: delegated writer (2+ non-trivial files).

## Acceptance criteria
- Session with PIN: success, success, WRONG_CHV, then retry succeeds → document signs; one retry logged.
- WRONG_CHV on the first signature → stops, no retry (today's behavior).
- WRONG_CHV, retry also WRONG_CHV → stops; no third attempt; message says the PIN had been accepted before.
- CHV_BLOCKED → never retried.
- Two rejections separated by successes → each retried once.

## Checks
- `.venv\Scripts\python.exe -m pytest -q --ignore=tests/test_sello_orientacion.py` (known environmental failure: `numpy` missing in `.venv`).

## Delivery
- Branch `fix/pin-rechazado-a-mitad`, stacked on `feat/rango-expediente`. Strategy: `ask-on-risk`. Forecast: about 150-250 authored changed lines.
- RDD: off (global). No native review.

## Progress
- Created 2026-12-04.
- T1/T2 implemented (uncommitted). `ErrorCNG` gained `pin_aceptado_antes` (successful app-PIN signatures before the stop; 0 when the rejected PIN came from the Windows dialog) and `pin_reintentado`. `SesionFirma` retries via `_decidir_reintento_pin` / `_reintentar_pin` (constants `CODIGOS_PIN_REINTENTABLES`, `MAX_REINTENTOS_PIN = 3`, `PAUSA_REINTENTO_PIN = 0.5`, pause through the existing `_dormir`); a successful retry counts as the success that allows a later retry. Reader state logged via read-only `diagnostico_dnie.recolectar_hechos` (no card connect). Close log now: "… N intento(s) fallido(s) y N reintento(s) del PIN con una sola apertura del proveedor." `app.py` shows "El DNIe rechazó el PIN después de aceptarlo en N firmas[, y el reintento también falló]. …" for WRONG_CHV / INCORRECT_PASSWORD with `pin_aceptado_antes > 0`; CHV_BLOCKED keeps its message; `accion_tras_error` unchanged. README updated; `docs/proceso.md` does not discuss PIN errors, left unchanged.

## Verification
- Baseline: `.venv\Scripts\python.exe -m pytest -q --ignore=tests/test_sello_orientacion.py` → 482 passed.
- RED (new tests before implementation): 16 failed, 484 passed.
- GREEN: same command → 500 passed.
- Independent verifier (high risk, RDD off): FAIL with one blocker — a retry that failed with a non-PIN code (e.g. SCARD_W_RESET_CARD) did not stop the session, so the next batch document presented the PIN again with no accepted signature in between. Plus a design note: after a failed retry the message invited an immediate new attempt.
- Work-unit commit: `f54f134` (T1+T2+correction). Next: user tests the 597-page document with the real DNIe and shares `firmador.log`.
- T3 (2026-12-10, delegated writer): new `CODIGOS_SESION_REINTENTABLES = {0x80100030}` (not in `CODIGOS_PIN`) routed through `_decidir_reintento_pin` / `_reintentar_pin` with the shared `MAX_REINTENTOS_PIN` budget; truthful log wording ("perdió el contenedor de la llave"); close log says "reintento(s) de firma"; a failed retry that does not end in a PIN code re-raises 0x80100030 and does not PIN-stop the session; `_MENSAJES_CNG[0x80100030]` added, batch sets unchanged; README bullet. RED: 11 failed, 502 passed; GREEN: 513 passed; parent spot check: 513 passed. Work-unit commit: `a105584`. Not yet verified with the real card. RDD off: no native review.
- Correction (parent, inline): `_reintentar_pin` now re-raises the original PIN rejection on any retry failure (session stops, PIN zeroed); the failed-retry message warns that the DNIe may have lost attempts and not to repeat immediately; README updated. RED: 4 new dnie_cng tests + 2 message cases failed; GREEN: 504 passed.
- T4 (2026-12-10, delegated writer): separate counters `reintentos_pin` (cap 3) and `reintentos_contenedor` (no cap); shared accepted-signature rule kept; logs and README updated. RED: 14 failed, 501 passed; GREEN: 515 passed; parent spot check: 515 passed. Real-card run pending.
