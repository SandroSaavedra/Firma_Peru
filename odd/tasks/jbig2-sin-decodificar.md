# Feature: jbig2-sin-decodificar

## Objective
Signing a scanned expediente of more than 75 pages must never depend on external image decoders. Fix the failure "jbig2dec binary is not available." that stops `EXPEDIENTE NE CAJ 12.pdf` (545 pages) while the app prepares part 6.

## Problem / Why
The client log (`dist/installer/prueba/firmador.log (1).txt`, DNIe over PKCS#11, app 1.4.1) shows the signature failing after 307 s, once 375 pages (parts 1-5) were already signed:

```
firma_pdf.py _firmar_por_partes -> _extraer_paginas
pypdf/_writer.py compress_identical_objects
pypdf/generic/_data_structures.py hash_value_data -> get_data
pypdf/filters.py JBIG2Decode.decode
DependencyError: jbig2dec binary is not available.
```

Root cause:
- `_extraer_paginas` calls pypdf 6.21.2 `compress_identical_objects` to store repeated objects once.
- To compare streams, pypdf hashes `StreamObject.hash_value_data`, which calls `get_data()`, so every stream gets DECODED.
- Scanned pages store their images with `/JBIG2Decode`. pypdf decodes JBIG2 only through the external `jbig2dec` program, which the installer does not ship.
- The error leaves no output folder, so the parts already signed are lost.

## Scope (authorized, user 2026-12-11: "si deme el exe y actualiza")
- `firma_pdf.py`: `_comparar_flujos_sin_decodificar()` context manager. While `compress_identical_objects` runs, `EncodedStreamObject.hash_value_data` hashes the dictionary plus the raw ENCODED bytes. A lock serializes the temporary class patch.
- Regression test in `tests/test_firma_por_partes.py`: a pypdf-built PDF whose pages use identical `/JBIG2Decode` images, with `JBIG2Decode.decode` forced to raise `DependencyError`.
- Release 1.4.2.

## Constraints
- No pypdf upgrade and no bundled `jbig2dec`. Image bytes must be copied unchanged.
- Two streams with the same dictionary (filter and parameters included) and the same encoded bytes are identical, so deduplication stays correct. Identical images encoded differently are no longer merged; that is acceptable.
- Code comments in the project's Spanish convention.

## Tasks
- [x] T1 Hash encoded streams without decoding during page extraction, with RED and GREEN regression test. Route: inline (one source file plus its test, root cause already mapped from the log).
- [x] T2 Release 1.4.2 (version bump, installer, tag, GitHub release). Route: inline.

## Acceptance criteria
- The regression test fails with the client's `DependencyError` before the fix and passes after it.
- All 8 parts of the client document are extracted without error.
- The full test suite stays green.

## Checks
- `.venv\Scripts\python.exe -m pytest -q --ignore=tests/test_sello_orientacion.py` (`numpy` is missing in `.venv`; that file is a known environmental failure).

## Delivery
- Direct on `main`. RDD: off.

## Progress
- Created 2026-12-11.
- T1 (2026-12-11, commit adc8a63): RED: `test_extraer_paginas_con_imagenes_jbig2_no_las_decodifica` failed with `DependencyError: jbig2dec binary is not available.`; GREEN: 22 passed in `tests/test_firma_por_partes.py`, 526 passed in the full suite. Check on the real document (545 pages, no `jbig2dec` on the machine): all 8 parts extracted, the heaviest (pages 226-300, 33 MB) in 0.9 s.
- T2 (2026-12-11, commit 5b82837, tag `v1.4.2`): `dist\installer\FirmaPeru-Setup-1.4.2.exe` built with `build.ps1 -SinPruebas`; release https://github.com/SandroSaavedra/Firma_Peru/releases/tag/v1.4.2.

## Next step
- The client installs 1.4.2 and signs `EXPEDIENTE NE CAJ 12.pdf` again from the start. A real-card run of the full 545 pages is pending.
