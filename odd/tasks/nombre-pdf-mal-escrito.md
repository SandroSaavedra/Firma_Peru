# Feature: nombre-pdf-mal-escrito

## Objective
Signing must never write a PDF that pyHanko itself cannot read back. Fix the corruption that makes `EXPEDIENTE DIGITAL NE-AMA-04 - C.P CANJO Y MIRAFLORES.pdf` (495 pages) fail at page 289, every time, on every machine.

## Problem / Why
The client log (`prueba/firmador-cliente.log.txt`, DNIe 3.0 over PKCS#11, app 1.4.0) shows 7 out of 7 attempts failing right after 288 signatures with `PdfReadError: Failed to read dictionary key ... expected PDF name` (cause: `Unterminated escape in PDF name /#C3#90#20s#2`).

Root cause (reproduced without a card, scratch scripts in the session scratchpad `p289/`):
- Page 288 of the source has a damaged key whose raw name bytes are `D0 20 73 02`.
- pypdf (`_extraer_paginas`) re-emits it as the valid `/#C3#90#20s#02`.
- When page 288 is signed, pyHanko 0.38.1 rewrites that page object. `NameObject.write_to_stream` (`pyhanko/pdf_utils/generic.py:1215`) writes `f'#{b:X}'` with no zero padding, so `0x02` becomes `#2`, which breaks ISO 32000 7.3.5.
- The next page lookup walks the page tree, loads page 288 and fails.
- Single-signature modes (`ultima`, `todas`) finish "successfully" but write a corrupt file.

## Scope (authorized, user 2026-12-10: "haz lo mejor que solucione")
- `firma_pdf.py`: at import time, replace `generic.NameObject.write_to_stream` with a version that always writes two hex digits (`#%02X`).
- A regression test: a PDF built with pypdf, with a page key that holds a byte below 0x10, signed in `cada_pagina` mode and in one single-signature mode; the result must read back with `PdfFileReader`, and every page must load.
- A test that pins the serializer: `NameObject('/A\x02')` writes `/A#02`.

## Constraints
- No pyHanko upgrade in this change. The test must fail if a future pyHanko changes this behavior unnoticed.
- Code comments in the project's Spanish convention.

## Tasks
- [x] T1 Patch the name serializer, with RED and GREEN regression tests. Route: delegated writer (preparation reading of the signing test fakes, 2 files).

## Acceptance criteria
- Signing part 4 (pages 226-300) of the client document finishes all 75 pages. Validated in scratch with the patch: 75/75 signatures, all valid.
- The full test suite stays green.

## Checks
- `.venv\Scripts\python.exe -m pytest -q --ignore=tests/test_sello_orientacion.py` (`numpy` is missing in `.venv`; that file is a known environmental failure).

## Delivery
- Branch `fix/nombre-pdf-mal-escrito`, stacked on `fix/pin-rechazado-a-mitad` (0916b03).
- RDD: off.

## Progress
- Created 2026-12-10.
- T1 (2026-12-10, delegated writer): `_escribir_nombre_pdf` replaces `generic.NameObject.write_to_stream` at import in `firma_pdf.py`; `tests/test_nombres_pdf.py` (10 tests: serializer cases, round trip, and cada_pagina/ultima/todas signing of a pypdf-built PDF with `/A\x02`). RED: 6 failed, 4 passed (the failures are the client's PdfReadError); GREEN: 525 passed. Parent check on the real document: part 4 (pages 226-300) of NE-AMA-04 signed through repo code with a test signer -> OK, 75 signatures. Real-card run on the full 495 pages pending.
