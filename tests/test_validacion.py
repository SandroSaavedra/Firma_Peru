"""Pruebas de `validacion.py` con PDF firmados por el firmante simulado."""
import asyncio
import datetime
import re
import threading
import time

import pytest
from asn1crypto import keys as asn1_keys
from asn1crypto import x509 as asn1_x509
from cryptography import x509 as c_x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509 import ocsp as c_ocsp
from cryptography.x509.oid import AuthorityInformationAccessOID, NameOID
from pyhanko.pdf_utils import generic
from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
from pyhanko_certvalidator import errors as errores_certvalidator
from pyhanko_certvalidator.fetchers.aiohttp_fetchers.util import LazySession

import validacion
from conftest import A4, construir_pdf
from firma_pdf import OpcionesFirma, firmar_pdf
from validacion import validar_pdf


@pytest.fixture
def pdf_firmado(tmp_path, pdf_multipagina, firmante):
    salida = tmp_path / "firmado.pdf"
    firmar_pdf(pdf_multipagina, salida, firmante, "PRUEBA", OpcionesFirma())
    return salida


def test_pdf_sin_firmas_devuelve_lista_vacia(tmp_path):
    ruta = tmp_path / "simple.pdf"
    ruta.write_bytes(construir_pdf([{"media_box": A4}]))
    assert validar_pdf(ruta, permitir_red=False) == []


def test_firma_intacta(pdf_firmado):
    (firma,) = validar_pdf(pdf_firmado, permitir_red=False)
    assert firma["campo"] == "FirmaDNIe"
    assert firma["firmante"] == "PRUEBA FIRMANTE FIR 12345678"
    assert firma["integridad"] == "intacta"
    assert firma["criptografia_valida"] is True
    assert firma["cubre_todo"] is True
    assert firma["modificaciones"] == "ninguna"
    assert firma["fecha_firma"]
    assert firma["subfilter"] == "/ETSI.CAdES.detached"
    # el certificado de prueba no está en el almacén raíz de Windows
    assert firma["confianza"] == "no_confiable"
    assert firma["estado"] == "advertencia"
    assert isinstance(firma["resumen"], str) and firma["resumen"]


def test_firma_confiable_con_raiz_extra(pdf_firmado, material_prueba):
    (firma,) = validar_pdf(pdf_firmado, permitir_red=False, raices_extra=[material_prueba[1]])
    assert firma["confianza"] == "confiable"
    assert firma["estado"] == "valida"


def test_copia_alterada_se_reporta_modificada(tmp_path, pdf_firmado):
    datos = pdf_firmado.read_bytes()
    assert datos.count(b"Pagina de prueba") >= 1
    alterado = tmp_path / "alterado.pdf"
    alterado.write_bytes(datos.replace(b"Pagina de prueba", b"Pagina de pruebX", 1))

    (firma,) = validar_pdf(alterado, permitir_red=False)
    assert firma["error"] is None  # detectado por la validación, no por una excepción
    assert firma["integridad"] == "modificada"
    assert firma["estado"] == "invalida"


def test_segunda_firma_reporta_modificaciones_permitidas(tmp_path, pdf_firmado, firmante):
    segunda = tmp_path / "segunda.pdf"
    firmar_pdf(pdf_firmado, segunda, firmante, "PRUEBA", OpcionesFirma(paginas="todas"))

    primera, ultima = validar_pdf(segunda, permitir_red=False)
    assert primera["integridad"] == "intacta"
    assert primera["cubre_todo"] is False
    assert primera["modificaciones"] == "permitidas"
    assert ultima["modificaciones"] == "ninguna"


# --- Cambios posteriores: sellos permitidos, alteraciones no -------------------


@pytest.fixture
def pdf_todas(tmp_path, pdf_multipagina, firmante):
    """Firmado con «todas»: campo en la página 3, /Stamp + /Link en las páginas 1 y 2."""
    salida = tmp_path / "todas.pdf"
    firmar_pdf(pdf_multipagina, salida, firmante, "PRUEBA", OpcionesFirma(paginas="todas"))
    return salida


def _revision(entrada, salida, cambio):
    """Agrega a `entrada` una revisión incremental (sin firmar) con `cambio(writer)`."""
    with open(entrada, "rb") as inf:
        writer = IncrementalPdfFileWriter(inf, strict=False)
        cambio(writer)
        with open(salida, "wb") as outf:
            writer.write(outf)
    return salida


def _anotacion(writer, indice, subtipo):
    pagina_ref = writer.find_page_for_modification(indice)[0]
    annots = pagina_ref.get_object()["/Annots"]
    (ref,) = [a for a in annots if a.get_object()["/Subtype"] == subtipo]
    return pagina_ref, annots, ref


def test_dos_firmas_todas_reportan_cambios_permitidos(tmp_path, pdf_todas, firmante):
    segunda = tmp_path / "segunda.pdf"
    firmar_pdf(pdf_todas, segunda, firmante, "PRUEBA", OpcionesFirma(paginas="todas", tipo="visto_bueno"))
    tercera = tmp_path / "tercera.pdf"
    firmar_pdf(segunda, tercera, firmante, "PRUEBA", OpcionesFirma(paginas="todas"))

    resultado = validar_pdf(tercera, permitir_red=False)
    assert [f["integridad"] for f in resultado] == ["intacta"] * 3
    assert [f["modificaciones"] for f in resultado] == ["permitidas", "permitidas", "ninguna"]
    assert [f["nivel_modificacion"] for f in resultado[:2]] == ["ANNOTATIONS", "ANNOTATIONS"]
    assert all(f["estado"] != "invalida" for f in resultado)


def test_cambio_de_contenido_de_una_pagina_no_se_permite(tmp_path, pdf_todas):
    def cambiar_contenido(writer):
        pagina_ref = writer.find_page_for_modification(0)[0]
        flujo = generic.StreamObject(stream_data=b"BT /F1 18 Tf 72 720 Td (Pagina ALTERADA) Tj ET")
        pagina_ref.get_object()[generic.pdf_name("/Contents")] = writer.add_object(flujo)
        writer.update_container(pagina_ref.get_object())

    alterado = _revision(pdf_todas, tmp_path / "alterado.pdf", cambiar_contenido)
    (firma,) = validar_pdf(alterado, permitir_red=False)
    assert firma["integridad"] == "intacta"  # la revisión firmada no cambió...
    assert firma["modificaciones"] == "no_permitidas"  # ...pero lo agregado después no está permitido
    assert firma["estado"] == "invalida"


def test_quitar_un_sello_no_se_permite(tmp_path, pdf_todas):
    def quitar_sello(writer):
        pagina_ref, annots, sello = _anotacion(writer, 0, "/Stamp")
        annots.remove(sello)
        writer.update_container(pagina_ref.get_object())

    alterado = _revision(pdf_todas, tmp_path / "sin_sello.pdf", quitar_sello)
    (firma,) = validar_pdf(alterado, permitir_red=False)
    assert firma["modificaciones"] == "no_permitidas"
    assert firma["estado"] == "invalida"


def test_mover_un_sello_firmado_no_se_permite(tmp_path, pdf_todas):
    def mover_sello(writer):
        _, _, sello = _anotacion(writer, 0, "/Stamp")
        sello.get_object()[generic.pdf_name("/Rect")] = generic.ArrayObject(
            generic.FloatObject(v) for v in (10, 10, 170, 50)
        )
        writer.mark_update(sello)

    alterado = _revision(pdf_todas, tmp_path / "movido.pdf", mover_sello)
    (firma,) = validar_pdf(alterado, permitir_red=False)
    assert firma["modificaciones"] == "no_permitidas"


def test_cambiar_la_apariencia_firmada_no_se_permite(tmp_path, pdf_todas):
    def cambiar_apariencia(writer):
        _, _, sello = _anotacion(writer, 0, "/Stamp")
        apariencia = sello.get_object()["/AP"].raw_get("/N")
        flujo = apariencia.get_object()
        flujo.strip_filters()
        flujo._data = flujo._encoded_data = flujo.data + b"\nq 1 0 0 RG 0 0 160 40 re S Q"
        writer.mark_update(apariencia)

    alterado = _revision(pdf_todas, tmp_path / "apariencia.pdf", cambiar_apariencia)
    (firma,) = validar_pdf(alterado, permitir_red=False)
    assert firma["modificaciones"] == "no_permitidas"


def test_agregar_un_widget_que_no_es_de_firma_no_se_permite(tmp_path, pdf_todas):
    # Un /Widget nuevo sin campo de firma no es una «anotación» permitida.
    def agregar_widget(writer):
        pagina_ref = writer.find_page_for_modification(0)[0]
        widget = generic.DictionaryObject(
            {
                generic.pdf_name("/Type"): generic.pdf_name("/Annot"),
                generic.pdf_name("/Subtype"): generic.pdf_name("/Widget"),
                generic.pdf_name("/Rect"): generic.ArrayObject(generic.FloatObject(v) for v in (0, 0, 50, 50)),
            }
        )
        writer.register_annotation(pagina_ref, writer.add_object(widget))

    alterado = _revision(pdf_todas, tmp_path / "widget.pdf", agregar_widget)
    (firma,) = validar_pdf(alterado, permitir_red=False)
    assert firma["modificaciones"] == "no_permitidas"


@pytest.mark.parametrize("permiso", ["FILL_FORMS", "ANNOTATE"])
def test_firma_visible_despues_de_certificar_es_cambio_permitido(tmp_path, pdf_multipagina, firmante, material_prueba, permiso):
    """
    Como Acrobat: con DocMDP 2 o 3, un campo de firma visible nuevo es llenado
    de formulario (pyHanko por omisión lo rechaza después de una certificación).
    """
    from pyhanko.sign import fields, signers

    certificado = tmp_path / "certificado.pdf"
    with open(pdf_multipagina, "rb") as inf:
        meta = signers.PdfSignatureMetadata(
            field_name="Autor", certify=True, docmdp_permissions=getattr(fields.MDPPerm, permiso)
        )
        with open(certificado, "wb") as outf:
            signers.PdfSigner(meta, signer=firmante).sign_pdf(IncrementalPdfFileWriter(inf), output=outf)
    salida = tmp_path / "s.pdf"
    firmar_pdf(certificado, salida, firmante, "PRUEBA", OpcionesFirma(paginas="ultima"))

    certificacion, aprobacion = validar_pdf(salida, permitir_red=False, raices_extra=[material_prueba[1]])
    assert certificacion["modificaciones"] == "permitidas", certificacion
    assert certificacion["docmdp_ok"] is True
    assert certificacion["nivel_modificacion"] == "FORM_FILLING"
    assert certificacion["estado"] == "valida"
    assert aprobacion["estado"] == "valida"


# --- Revocación en línea: fallas de descarga y tiempo acotado ------------------
#
# Cadena de prueba: una CA raíz (de confianza con `raices_extra`) y un
# certificado de firmante con dos puntos de distribución de CRL, como los de
# RENIEC (crl y crl2). La descarga se simula reemplazando `_descargar_crl`
# (el que usa el descargador de CRL del contexto en línea): nunca hay red real.

URL_CRL_1 = "http://crl.prueba.invalid/ca.crl"
URL_CRL_2 = "http://crl2.prueba.invalid/ca.crl"
URL_OCSP = "http://ocsp.prueba.invalid"


@pytest.fixture(scope="module")
def cadena_con_crl():
    """(llave del firmante, cert del firmante, cert de la CA) en asn1crypto y una CRL vacía (DER) de la CA."""
    cadena = _crear_cadena(con_ocsp=False)
    return cadena["llave"], cadena["hoja"], cadena["ca"], cadena["crl"]


@pytest.fixture(scope="module")
def cadena_con_ocsp():
    """Como los certificados de RENIEC: el del firmante declara OCSP (AIA) y dos CRL."""
    return _crear_cadena(con_ocsp=True)


def _crear_cadena(con_ocsp: bool) -> dict:
    """CA raíz y firmante con dos puntos de distribución de CRL y, si `con_ocsp`, un respondedor OCSP."""
    ahora = datetime.datetime.now(datetime.timezone.utc)
    llave_ca = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    nombre_ca = c_x509.Name([c_x509.NameAttribute(NameOID.COMMON_NAME, "CA PRUEBA REVOCACION")])
    ca = (
        c_x509.CertificateBuilder()
        .subject_name(nombre_ca)
        .issuer_name(nombre_ca)
        .public_key(llave_ca.public_key())
        .serial_number(c_x509.random_serial_number())
        .not_valid_before(ahora - datetime.timedelta(days=1))
        .not_valid_after(ahora + datetime.timedelta(days=365))
        .add_extension(c_x509.BasicConstraints(ca=True, path_length=None), critical=True)
        .add_extension(
            c_x509.KeyUsage(
                digital_signature=False, content_commitment=False, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=True, crl_sign=True,
                encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .sign(llave_ca, hashes.SHA256())
    )
    llave = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    constructor = (
        c_x509.CertificateBuilder()
        .subject_name(c_x509.Name([c_x509.NameAttribute(NameOID.COMMON_NAME, "FIRMANTE CON CRL")]))
        .issuer_name(nombre_ca)
        .public_key(llave.public_key())
        .serial_number(c_x509.random_serial_number())
        .not_valid_before(ahora - datetime.timedelta(days=1))
        .not_valid_after(ahora + datetime.timedelta(days=30))
        .add_extension(
            c_x509.KeyUsage(
                digital_signature=True, content_commitment=True, key_encipherment=False,
                data_encipherment=False, key_agreement=False, key_cert_sign=False, crl_sign=False,
                encipher_only=False, decipher_only=False,
            ),
            critical=True,
        )
        .add_extension(
            c_x509.CRLDistributionPoints(
                [
                    c_x509.DistributionPoint([c_x509.UniformResourceIdentifier(url)], None, None, None)
                    for url in (URL_CRL_1, URL_CRL_2)
                ]
            ),
            critical=False,
        )
    )
    if con_ocsp:
        constructor = constructor.add_extension(
            c_x509.AuthorityInformationAccess(
                [c_x509.AccessDescription(AuthorityInformationAccessOID.OCSP, c_x509.UniformResourceIdentifier(URL_OCSP))]
            ),
            critical=False,
        )
    hoja = constructor.sign(llave_ca, hashes.SHA256())

    def asn1(cert):
        return asn1_x509.Certificate.load(cert.public_bytes(serialization.Encoding.DER))

    llave_asn1 = asn1_keys.PrivateKeyInfo.load(
        llave.private_bytes(
            serialization.Encoding.DER, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    crl_vacia = (
        c_x509.CertificateRevocationListBuilder()
        .issuer_name(nombre_ca)
        .last_update(ahora - datetime.timedelta(hours=1))
        .next_update(ahora + datetime.timedelta(days=7))
        .sign(llave_ca, hashes.SHA256())
        .public_bytes(serialization.Encoding.DER)
    )
    return {
        "llave": llave_asn1,
        "hoja": asn1(hoja),
        "ca": asn1(ca),
        "crl": crl_vacia,
        "llave_ca": llave_ca,
        "hoja_c": hoja,
        "ca_c": ca,
    }


@pytest.fixture
def pdf_tres_firmas_con_crl(tmp_path, pdf_multipagina, cadena_con_crl):
    """Tres firmas de aprobación del mismo firmante (como «cada_pagina»)."""
    llave, hoja, ca, _ = cadena_con_crl
    return _tres_firmas(tmp_path, pdf_multipagina, llave, hoja, ca)


@pytest.fixture
def pdf_tres_firmas_con_ocsp(tmp_path, pdf_multipagina, cadena_con_ocsp):
    c = cadena_con_ocsp
    return _tres_firmas(tmp_path, pdf_multipagina, c["llave"], c["hoja"], c["ca"])


def _tres_firmas(tmp_path, pdf_multipagina, llave, hoja, ca):
    from pyhanko.sign import signers
    from pyhanko_certvalidator.registry import SimpleCertificateStore

    firmante = signers.SimpleSigner(
        signing_cert=hoja, signing_key=llave, cert_registry=SimpleCertificateStore.from_certs([ca])
    )
    entrada = pdf_multipagina
    for i in range(3):
        salida = tmp_path / f"firma{i}.pdf"
        with open(entrada, "rb") as inf, open(salida, "wb") as outf:
            signers.PdfSigner(signers.PdfSignatureMetadata(field_name=f"Firma{i}"), signer=firmante).sign_pdf(
                IncrementalPdfFileWriter(inf, strict=False), output=outf
            )
        entrada = salida
    return entrada


def _validar_con_limite(ruta, segundos, **kwargs):
    """`validar_pdf` en otro hilo: (resultado, excepción, segundos); resultado None si no terminó."""
    salida = {}

    def correr():
        try:
            salida["resultado"] = validacion.validar_pdf(ruta, **kwargs)
        except BaseException as e:  # noqa: BLE001 - la prueba lo informa
            salida["error"] = e

    inicio = time.monotonic()
    hilo = threading.Thread(target=correr, daemon=True)
    hilo.start()
    hilo.join(segundos)
    return salida.get("resultado"), salida.get("error"), time.monotonic() - inicio


def _sin_revocacion_pero_integras(resultado):
    assert resultado is not None, "validar_pdf no terminó"
    assert len(resultado) == 3
    for firma in resultado:
        assert firma["error"] is None, firma["resumen"]
        assert firma["integridad"] == "intacta"
        assert firma["criptografia_valida"] is True
        assert firma["confianza"] == "confiable"  # soft-fail: sin CRL no se marca como no confiable
        assert firma["modificaciones"] in ("permitidas", "ninguna")
        assert firma["estado"] == "valida"
        assert firma["revocacion"] == "no_consultada"
        assert "revocación" in firma["resumen"]


def test_crl_que_vence_el_tiempo_no_invalida_ni_se_reintenta(monkeypatch, pdf_tres_firmas_con_crl, cadena_con_crl):
    """
    Como en el registro de 2026-12-01: una URL de CRL vence el tiempo
    (asyncio.TimeoutError, que pyHanko no convierte en falla tolerable) y la
    otra no responde. Ninguna firma queda como «No se pudo validar», nada se
    cuelga y la URL que falló no se vuelve a pedir para cada firma.
    """
    pedidas = []

    async def descarga_falsa(url, **kwargs):
        pedidas.append(url)
        if url == URL_CRL_1:
            await asyncio.sleep(0.05)
            raise asyncio.TimeoutError
        await asyncio.sleep(3600)  # servidor que no responde

    monkeypatch.setattr(validacion, "_descargar_crl", descarga_falsa)
    resultado, error, segundos = _validar_con_limite(
        pdf_tres_firmas_con_crl, 30, permitir_red=True, raices_extra=[cadena_con_crl[2]]
    )
    assert error is None
    _sin_revocacion_pero_integras(resultado)
    assert segundos < 30
    assert pedidas.count(URL_CRL_1) == 1


def test_consultas_que_no_responden_terminan_en_tiempo_acotado(monkeypatch, pdf_tres_firmas_con_crl, cadena_con_crl):
    """Si ninguna descarga responde, el límite del documento corta la espera y se valida sin red."""

    async def descarga_colgada(url, **kwargs):
        await asyncio.sleep(3600)

    monkeypatch.setattr(validacion, "_descargar_crl", descarga_colgada)
    monkeypatch.setattr(validacion, "LIMITE_EN_LINEA", 1.0, raising=False)
    resultado, error, segundos = _validar_con_limite(
        pdf_tres_firmas_con_crl, 30, permitir_red=True, raices_extra=[cadena_con_crl[2]]
    )
    assert error is None
    _sin_revocacion_pero_integras(resultado)
    assert segundos < 15


def test_sin_red_la_revocacion_se_informa_no_consultada(pdf_tres_firmas_con_crl, cadena_con_crl):
    resultado = validacion.validar_pdf(pdf_tres_firmas_con_crl, permitir_red=False, raices_extra=[cadena_con_crl[2]])
    _sin_revocacion_pero_integras(resultado)


def test_revocacion_consultada_con_crl_disponible(monkeypatch, pdf_tres_firmas_con_crl, cadena_con_crl):
    """Con la CRL descargada (vacía, firmada por la CA) la revocación queda consultada, y se pide una sola vez."""
    from asn1crypto import crl as asn1_crl

    pedidas = []
    crl_der = cadena_con_crl[3]

    async def descarga_ok(url, **kwargs):
        pedidas.append(url)
        return asn1_crl.CertificateList.load(crl_der)

    monkeypatch.setattr(validacion, "_descargar_crl", descarga_ok)
    resultado = validacion.validar_pdf(pdf_tres_firmas_con_crl, permitir_red=True, raices_extra=[cadena_con_crl[2]])
    assert [f["estado"] for f in resultado] == ["valida"] * 3
    assert [f["revocacion"] for f in resultado] == ["consultada"] * 3
    assert sorted(set(pedidas)) == sorted({URL_CRL_1, URL_CRL_2})
    assert len(pedidas) == 2  # una vez por URL para todo el documento


def test_descarga_rechazada_tolerada_por_pyhanko_se_informa_no_consultada(monkeypatch, pdf_tres_firmas_con_crl, cadena_con_crl):
    """Una falla que pyHanko sí tolera (CRLFetchError) no invalida, pero la revocación no se informa como consultada."""
    from pyhanko_certvalidator import errors

    async def descarga_rechazada(url, **kwargs):
        raise errors.CRLFetchError(f"Failure to fetch CRL from URL {url}")

    monkeypatch.setattr(validacion, "_descargar_crl", descarga_rechazada)
    resultado = validacion.validar_pdf(pdf_tres_firmas_con_crl, permitir_red=True, raices_extra=[cadena_con_crl[2]])
    _sin_revocacion_pero_integras(resultado)


# --- CRL enormes y OCSP (registro de 2026-12-01 12:41) --------------------------
#
# La CRL de «ECEP-RENIEC CA Class 2 II» ocupa 113.701.925 bytes (2,9 millones
# de entradas). Se descarga en ~5 s, pero pyHanko la recorre dentro del bucle
# de asyncio (trabajo síncrono): 82 s sin un solo await y 5,5 GB de memoria
# con las dos copias (crl y crl2), así que ningún límite de tiempo actuaba.
# Se llegaba a ella porque pyHanko rechazaba la respuesta OCSP de RENIEC
# («OCSP response is too recent»): RENIEC la emite en el momento y vale 1 s,
# pero el instante de validación se fija al crear el contexto.
#
# Aquí la red se simula con una sesión HTTP falsa (`LazySession.get_session`):
# GET para las CRL, POST para OCSP. Nunca hay red real.

TAMANO_CRL_RENIEC = 113_701_925


class _RespuestaFalsa:
    """Respuesta HTTP simulada que cuenta los bytes del cuerpo que se leen."""

    def __init__(self, cuerpo=b"", tamano=None, declarar_tamano=True):
        self.cuerpo = cuerpo
        self.tamano = len(cuerpo) if tamano is None else tamano
        self.content_length = self.tamano if declarar_tamano else None
        self.leidos = 0
        self.content = self  # `respuesta.content.iter_chunked(...)` de aiohttp

    async def read(self):
        self.leidos = self.tamano  # lee el cuerpo entero
        return self.cuerpo

    async def iter_chunked(self, n):
        while self.leidos < self.tamano:
            trozo = min(n, self.tamano - self.leidos)
            if self.tamano == len(self.cuerpo):
                datos = self.cuerpo[self.leidos : self.leidos + trozo]
            else:
                datos = b"\0" * trozo  # cuerpo «virtual» de una CRL enorme
            self.leidos += trozo
            yield datos


class _Abierta:
    def __init__(self, respuesta):
        self.respuesta = respuesta

    async def __aenter__(self):
        return self.respuesta

    async def __aexit__(self, *excepcion):
        return False


class _SesionFalsa:
    """Sesión aiohttp simulada: `crl(url)` da la respuesta de cada GET y `ocsp(datos)` el cuerpo de cada POST."""

    def __init__(self, crl=None, ocsp=None):
        self.crl = crl
        self.ocsp = ocsp
        self.get_pedidas = []
        self.post_pedidas = []
        self.respuestas = []

    def get(self, url, **kwargs):
        self.get_pedidas.append(url)
        respuesta = self.crl(url)
        self.respuestas.append(respuesta)
        return _Abierta(respuesta)

    def post(self, url, data=None, **kwargs):
        self.post_pedidas.append(url)
        return _Abierta(_RespuestaFalsa(self.ocsp(data)))


def _usar_sesion(monkeypatch, sesion):
    monkeypatch.setattr(LazySession, "get_session", lambda self: sesion)


def _respondedor_ocsp(cadena, revocado=False):
    """
    Respondedor OCSP como el de RENIEC: firma la respuesta en el momento y la
    da por válida 1 s (thisUpdate → nextUpdate). Aquí se emite 3 s después
    de empezar a validar, como tras el análisis de diferencias de un documento real.
    """

    def responder(datos):
        solicitud = c_ocsp.load_der_ocsp_request(datos)
        emitida = datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(seconds=3)
        constructor = c_ocsp.OCSPResponseBuilder().add_response(
            cert=cadena["hoja_c"],
            issuer=cadena["ca_c"],
            algorithm=solicitud.hash_algorithm,
            cert_status=c_ocsp.OCSPCertStatus.REVOKED if revocado else c_ocsp.OCSPCertStatus.GOOD,
            this_update=emitida,
            next_update=emitida + datetime.timedelta(seconds=1),
            revocation_time=emitida - datetime.timedelta(hours=1) if revocado else None,
            revocation_reason=None,
        )
        constructor = constructor.responder_id(c_ocsp.OCSPResponderEncoding.HASH, cadena["ca_c"])
        for extension in solicitud.extensions:  # el nonce de la solicitud
            constructor = constructor.add_extension(extension.value, extension.critical)
        return constructor.sign(cadena["llave_ca"], hashes.SHA256()).public_bytes(serialization.Encoding.DER)

    return responder


def _crl_enorme(url):
    return _RespuestaFalsa(tamano=TAMANO_CRL_RENIEC)


def test_crl_con_content_length_mayor_al_tope_se_rechaza_sin_leerla():
    respuesta = _RespuestaFalsa(tamano=TAMANO_CRL_RENIEC)
    sesion = _SesionFalsa(crl=lambda url: respuesta)
    with pytest.raises(errores_certvalidator.CRLFetchError, match="bytes"):
        asyncio.run(validacion._descargar_crl(URL_CRL_1, user_agent="prueba", session=sesion, timeout=5))
    assert respuesta.leidos == 0


def test_crl_sin_content_length_se_corta_al_pasar_el_tope():
    respuesta = _RespuestaFalsa(tamano=TAMANO_CRL_RENIEC, declarar_tamano=False)
    sesion = _SesionFalsa(crl=lambda url: respuesta)
    with pytest.raises(errores_certvalidator.CRLFetchError):
        asyncio.run(validacion._descargar_crl(URL_CRL_1, user_agent="prueba", session=sesion, timeout=5))
    assert validacion.TAMANO_MAXIMO_CRL < respuesta.leidos <= validacion.TAMANO_MAXIMO_CRL + 1024 * 1024


def test_crl_pequena_se_descarga_entera(cadena_con_crl):
    from asn1crypto import crl as asn1_crl

    crl_der = cadena_con_crl[3]
    sesion = _SesionFalsa(crl=lambda url: _RespuestaFalsa(crl_der, declarar_tamano=False))
    lista = asyncio.run(validacion._descargar_crl(URL_CRL_1, user_agent="prueba", session=sesion, timeout=5))
    assert isinstance(lista, asn1_crl.CertificateList)
    assert lista.dump() == crl_der


def test_crl_enorme_no_se_descarga_y_la_validacion_termina_enseguida(
    monkeypatch, pdf_tres_firmas_con_crl, cadena_con_crl, caplog
):
    """Sin OCSP y con la CRL de 113 MB: se rechaza por tamaño (soft-fail), una vez por URL, sin leerla."""
    sesion = _SesionFalsa(crl=_crl_enorme)
    _usar_sesion(monkeypatch, sesion)
    resultado, error, segundos = _validar_con_limite(
        pdf_tres_firmas_con_crl, 30, permitir_red=True, raices_extra=[cadena_con_crl[2]]
    )
    assert error is None
    _sin_revocacion_pero_integras(resultado)
    assert segundos < 15
    assert sorted(sesion.get_pedidas) == sorted([URL_CRL_1, URL_CRL_2])  # una vez por URL en todo el documento
    assert all(r.leidos == 0 for r in sesion.respuestas)
    assert "demasiado grande" in caplog.text


def test_con_ocsp_la_revocacion_queda_consultada_sin_descargar_la_crl(
    monkeypatch, pdf_tres_firmas_con_ocsp, cadena_con_ocsp
):
    sesion = _SesionFalsa(crl=_crl_enorme, ocsp=_respondedor_ocsp(cadena_con_ocsp))
    _usar_sesion(monkeypatch, sesion)
    resultado, error, segundos = _validar_con_limite(
        pdf_tres_firmas_con_ocsp, 30, permitir_red=True, raices_extra=[cadena_con_ocsp["ca"]]
    )
    assert error is None
    assert resultado is not None, "validar_pdf no terminó"
    assert [f["estado"] for f in resultado] == ["valida"] * 3, [f["resumen"] for f in resultado]
    assert [f["confianza"] for f in resultado] == ["confiable"] * 3
    assert [f["revocacion"] for f in resultado] == ["consultada"] * 3
    assert all("revocación" not in f["resumen"] for f in resultado)
    assert sesion.get_pedidas == []  # la CRL no se pide si OCSP respondió
    assert sesion.post_pedidas == [URL_OCSP]  # una consulta OCSP para las tres firmas del mismo certificado


def test_certificado_revocado_por_ocsp_invalida_la_firma(monkeypatch, pdf_tres_firmas_con_ocsp, cadena_con_ocsp):
    sesion = _SesionFalsa(crl=_crl_enorme, ocsp=_respondedor_ocsp(cadena_con_ocsp, revocado=True))
    _usar_sesion(monkeypatch, sesion)
    resultado = validacion.validar_pdf(pdf_tres_firmas_con_ocsp, permitir_red=True, raices_extra=[cadena_con_ocsp["ca"]])
    assert [f["confianza"] for f in resultado] == ["revocado"] * 3
    assert [f["estado"] for f in resultado] == ["invalida"] * 3
    assert [f["revocacion"] for f in resultado] == ["consultada"] * 3


# --- Avance: la interfaz muestra «Validando firma X de N» ----------------------


def test_el_avance_se_informa_antes_de_empezar_y_tras_cada_firma(pdf_tres_firmas_con_crl, cadena_con_crl, caplog):
    caplog.set_level("INFO", logger="validacion")
    avances = []
    resultado = validacion.validar_pdf(
        pdf_tres_firmas_con_crl,
        permitir_red=False,
        raices_extra=[cadena_con_crl[2]],
        progreso=lambda hechas, total: avances.append((hechas, total)),
    )
    assert avances == [(0, 3), (1, 3), (2, 3), (3, 3)]
    _sin_revocacion_pero_integras(resultado)
    # Una línea al final con la cantidad de firmas y el tiempo total.
    (linea,) = [r.getMessage() for r in caplog.records if r.getMessage().startswith("Validación terminada")]
    assert re.search(r"3 firma\(s\) en \d+\.\d s", linea), linea


def test_un_aviso_de_avance_que_falla_no_interrumpe_la_validacion(pdf_tres_firmas_con_crl, cadena_con_crl, caplog):
    llamadas = []

    def aviso_roto(hechas, total):
        llamadas.append(hechas)
        raise RuntimeError("la ventana se cerró")

    resultado = validacion.validar_pdf(
        pdf_tres_firmas_con_crl, permitir_red=False, raices_extra=[cadena_con_crl[2]], progreso=aviso_roto
    )
    _sin_revocacion_pero_integras(resultado)
    assert llamadas == [0, 1, 2, 3]  # se sigue avisando: un fallo no apaga los demás avisos
    assert "la ventana se cerró" in caplog.text
