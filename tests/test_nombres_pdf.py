"""
Pruebas de los nombres PDF con bytes de control (p. ej. una clave dañada en el
diccionario de una página): pyHanko 0.38.1 los escribe como `#2` en lugar de
`#02` (ISO 32000 7.3.5) y el archivo firmado ya no se puede volver a leer.
Caso real: EXPEDIENTE NE-AMA-04, página 288, clave con los bytes `D0 20 73 02`.
"""
import io

import pytest
from pyhanko.pdf_utils import generic
from pyhanko.pdf_utils.reader import PdfFileReader
from pypdf import PdfWriter
from pypdf import generic as pypdf_generic

import firma_pdf  # noqa: F401  (aplica el reemplazo del serializador al importarse)
from firma_pdf import OpcionesFirma, firmar_pdf

CLAVE_DANADA = "/A\x02"


def _escribir(nombre: str) -> bytes:
    flujo = io.BytesIO()
    generic.NameObject(nombre).write_to_stream(flujo)
    return flujo.getvalue()


@pytest.mark.parametrize(
    ("nombre", "esperado"),
    [
        ("/A\x02", b"/A#02"),
        ("/\xd0 s\x02", b"/#C3#90#20s#02"),
        ("/A#B", b"/A#23B"),
        ("/A\x7f", b"/A#7F"),
        ("/Annots", b"/Annots"),
    ],
)
def test_nombre_se_escribe_con_dos_digitos_hexadecimales(nombre, esperado):
    assert _escribir(nombre) == esperado


def test_nombre_escrito_se_vuelve_a_leer_igual():
    escrito = _escribir("/\xd0 s\x02")
    assert generic.NameObject.read_from_stream(io.BytesIO(escrito + b" ")) == "/\xd0 s\x02"


def test_nombre_sin_barra_inicial_se_rechaza():
    with pytest.raises(Exception, match="must start with /"):
        _escribir("Annots")


def _pdf_con_clave_danada(ruta, paginas: int, danada: int):
    """
    PDF escrito con pypdf (que sí escribe `#02`); la página `danada` lleva una
    clave extra cuyo nombre tiene un byte de control.
    """
    escritor = PdfWriter()
    for _ in range(paginas):
        escritor.add_blank_page(width=595, height=842)
    pagina = escritor.pages[danada]
    pagina[pypdf_generic.NameObject(CLAVE_DANADA)] = pypdf_generic.ArrayObject()
    with open(ruta, "wb") as f:
        escritor.write(f)
    assert b"/A#02" in ruta.read_bytes()


def _assert_se_relee_entero(ruta, paginas: int, danada: int):
    """El resultado se vuelve a leer con pyHanko y cada página carga."""
    reader = PdfFileReader(io.BytesIO(ruta.read_bytes()), strict=False)
    assert int(reader.root["/Pages"]["/Count"]) == paginas
    for indice in range(paginas):
        pagina = reader.find_page_for_modification(indice)[0].get_object()
        assert (CLAVE_DANADA in pagina) == (indice == danada)
    return reader


def test_cada_pagina_firma_un_pdf_con_un_nombre_con_byte_de_control(tmp_path, firmante):
    entrada, salida = tmp_path / "entrada.pdf", tmp_path / "salida.pdf"
    _pdf_con_clave_danada(entrada, paginas=3, danada=0)

    resultado = firmar_pdf(entrada, salida, firmante, "PRUEBA", OpcionesFirma(paginas="cada_pagina"))

    assert resultado.paginas_selladas == [0, 1, 2]
    reader = _assert_se_relee_entero(salida, paginas=3, danada=0)
    assert len(reader.embedded_signatures) == 3


@pytest.mark.parametrize(("modo", "danada"), [("ultima", 2), ("todas", 0)])
def test_firma_unica_con_un_nombre_con_byte_de_control_deja_un_pdf_legible(tmp_path, firmante, modo, danada):
    entrada, salida = tmp_path / "entrada.pdf", tmp_path / "salida.pdf"
    _pdf_con_clave_danada(entrada, paginas=3, danada=danada)

    firmar_pdf(entrada, salida, firmante, "PRUEBA", OpcionesFirma(paginas=modo))

    reader = _assert_se_relee_entero(salida, paginas=3, danada=danada)
    assert len(reader.embedded_signatures) == 1
