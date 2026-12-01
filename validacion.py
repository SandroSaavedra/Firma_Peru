"""
Validación de las firmas embebidas en un PDF.

Para cada firma informa: firmante, fecha, integridad (si el contenido firmado
cambió), cobertura, modificaciones posteriores (y si son permitidas), y la
confianza en el certificado usando como raíces el almacén ROOT de Windows.
La revocación se consulta en modo "soft-fail": si no hay red, no se marca la
firma como inválida solo por eso.

Consultas en línea de revocación (CRL/OCSP):
  - Todas las firmas de un documento se validan en UN solo bucle de asyncio.
    pyHanko (`validate_pdf_signature`) abre un `asyncio.run` por firma, pero
    los descargadores del contexto guardan, por URL, el evento asyncio de la
    descarga en curso; si una descarga se cancela al cerrar ese bucle (por
    ejemplo, cuando otra URL venció el tiempo), su evento queda registrado y
    nunca se marca: la firma siguiente que pide esa URL espera para siempre o
    falla con «bound to a different event loop».
  - pyHanko solo tolera (soft-fail) los errores de descarga que convierte en
    CRLFetchError/OCSPFetchError; un `asyncio.TimeoutError` al leer la
    respuesta se escapa. Aquí cualquier falla de la validación en línea se
    reintenta sin red: si así funciona, la firma conserva sus resultados de
    integridad, criptografía, confianza y modificaciones, y la revocación se
    informa como no consultada. Desde ahí el resto del documento se valida
    sin red, así una URL caída no se vuelve a pedir para cada firma.
  - Tiempo acotado: ESPERA_POR_CONSULTA segundos por descarga (pyHanko usa
    10) y LIMITE_EN_LINEA segundos de validación en línea para todo el
    documento.
  - OCSP primero: RENIEC firma cada respuesta OCSP en el momento y la da por
    válida 1 s (thisUpdate → nextUpdate), pero el instante de validación de
    pyHanko se fija al crear el contexto, segundos antes (el análisis de
    diferencias va primero). Sin más, pyHanko la descarta («OCSP response is
    too recent») y recurre a la CRL. Por eso el contexto en línea acepta
    respuestas emitidas después de ese instante (`retroactive_revinfo`): una
    respuesta más nueva solo puede saber más, y una revocación que informe
    se respeta igual.
  - CRL con tope de tamaño (TAMANO_MAXIMO_CRL): la de «ECEP-RENIEC CA Class 2
    II» ocupa más de 100 MB (2,9 millones de entradas). Se descarga en pocos
    segundos, pero pyHanko la recorre dentro del bucle de asyncio, sin
    ningún await: medido, 82 s con el bucle bloqueado (ningún límite de
    tiempo puede actuar) y 5,5 GB de memoria con sus dos copias (crl y
    crl2). Una CRL más grande que el tope no se descarga: es una falla de
    descarga tolerada (soft-fail) y, si OCSP tampoco respondió, la
    revocación se informa como no consultada.
  - No se valida en otro hilo para que el límite de tiempo «corte» un bucle
    bloqueado: un hilo de Python no se puede detener (seguiría ocupando CPU
    y memoria) y compartiría los objetos de pyHanko con el reintento sin red.
    Lo que se acota es el trabajo: el tamaño de las CRL.

Cambios posteriores a una firma (análisis de diferencias de pyHanko):
  - La política predeterminada de pyHanko (DEFAULT_DIFF_POLICY) solo admite,
    en una página, anotaciones nuevas que sean widgets de campos de firma
    nuevos: `SigFieldCreationRule` recorre las /Annots de cada página y
    rechaza cualquier otra («The newly added annotations ... were not
    recognised.»). Por eso, cuando una firma posterior pone su sello con
    «todas» (/Stamp + /Link en las páginas que no son la de firma, ver
    firma_pdf.py), pyHanko clasificaba la firma anterior como OTHER
    (docmdp_ok=False), aunque Acrobat la da por válida: Acrobat permite
    agregar comentarios (anotaciones) y firmas después de una firma de
    aprobación. pyHanko 0.38 no trae una regla para anotaciones (es un TODO
    en su código), así que aquí se agrega una mínima.
  - En documentos SIN certificación (sin DocMDP) se usa POLITICA_SIN_CERTIFICACION:
    la de pyHanko con `SigFieldCreationRule` cambiada por
    `_FirmasYAnotacionesNuevas`, que acepta además anotaciones NUEVAS que no
    sean widgets (objetos creados en esa revisión) y las clasifica como
    ANNOTATIONS. Sigue siendo una modificación permitida solo porque no hay
    DocMDP; el resto de reglas no cambia.
  - Se sigue reportando como no permitido: cambiar el contenido o cualquier
    otra clave de una página, quitar anotaciones, modificar anotaciones ya
    existentes (por ejemplo, mover un sello firmado) o la apariencia de una
    firma anterior, y agregar widgets que no sean de campos de firma nuevos.
  - Documentos certificados (DocMDP): POLITICA_CERTIFICADO, la de pyHanko
    con un solo cambio: acepta campos de firma VISIBLES nuevos
    (`allow_new_visible_after_certify`). pyHanko los rechaza por omisión
    después de una certificación («más estricto que Acrobat», dice su propia
    documentación); Acrobat los admite con DocMDP 2 o 3 como llenado de
    formulario. Las firmas que se agregan a un documento certificado (una sola
    o una por página con «cada_pagina») son campos de firma visibles. Las
    anotaciones que no son widgets siguen sin admitirse.
"""
from __future__ import annotations

import asyncio
import functools
import logging
import time

import aiohttp
from asn1crypto import crl, pem, x509
from pyhanko.pdf_utils import generic, misc
from pyhanko.pdf_utils.reader import PdfFileReader, RawPdfPath
from pyhanko.sign.diff_analysis import (
    DEFAULT_DIFF_POLICY,
    FormUpdate,
    FormUpdatingRule,
    GenericFieldModificationRule,
    ModificationLevel,
    SigFieldCreationRule,
    SigFieldModificationRule,
    StandardDiffPolicy,
    SuspiciousModification,
)
from pyhanko.sign.diff_analysis.commons import compare_dicts
from pyhanko.sign.diff_analysis.rules_api import RelativeContext
from pyhanko.sign.validation import async_validate_pdf_signature, async_validate_pdf_timestamp
from pyhanko.sign.validation.pdf_embedded import read_certification_data
from pyhanko.sign.validation.settings import KeyUsageConstraints
from pyhanko.sign.validation.status import SignatureCoverageLevel
from pyhanko_certvalidator import ValidationContext, errors
from pyhanko_certvalidator.fetchers import Fetchers, OwnedFetcherBackend
from pyhanko_certvalidator.fetchers.aiohttp_fetchers import AIOHttpFetcherBackend
from pyhanko_certvalidator.fetchers.aiohttp_fetchers.cert_fetch_client import AIOHttpCertificateFetcher
from pyhanko_certvalidator.fetchers.aiohttp_fetchers.crl_client import AIOHttpCRLFetcher
from pyhanko_certvalidator.fetchers.aiohttp_fetchers.ocsp_client import AIOHttpOCSPFetcher
from pyhanko_certvalidator.fetchers.common_utils import FetchBudget, FetchKind

logger = logging.getLogger(__name__)

_USOS_DE_FIRMA = KeyUsageConstraints(key_usage={"non_repudiation", "digital_signature"})

# Segundos por descarga de CRL/OCSP (pyHanko usa 10).
ESPERA_POR_CONSULTA = 30
# Segundos de validación en línea para todo el documento; después se valida sin red.
LIMITE_EN_LINEA = 90
# Bytes como máximo por CRL (~50.000 entradas, menos de 1 s y ~50 MB al recorrerla).
TAMANO_MAXIMO_CRL = 2 * 1024 * 1024
_TROZO_CRL = 64 * 1024
# Segundos para esperar los hilos de DNS al cerrar el bucle (asyncio.run espera hasta 300).
_ESPERA_AL_CERRAR = 2


def _referencias(arreglo) -> list:
    arreglo = arreglo.get_object()
    if not isinstance(arreglo, generic.ArrayObject) or not all(
        isinstance(v, generic.IndirectObject) for v in arreglo
    ):
        raise SuspiciousModification("/Annots o /Kids no es un arreglo de referencias indirectas.")
    return [v.reference for v in arreglo]


def _anotaciones_de(pagina):
    """(refs de /Annots, ref del arreglo si es indirecto) de una página."""
    if "/Annots" not in pagina:
        return set(), None
    valor = pagina.raw_get("/Annots")
    ref = valor.reference if isinstance(valor, generic.IndirectObject) else None
    return set(_referencias(valor)), ref


class _FirmasYAnotacionesNuevas(SigFieldCreationRule):
    """
    `SigFieldCreationRule` de pyHanko (campos de firma nuevos) más anotaciones
    nuevas en las páginas. pyHanko recorre las /Annots solo para los widgets de
    los campos de firma nuevos (`approve_widget_bindings`) y rechaza cualquier
    otra anotación; aquí ese recorrido se reemplaza por uno que además acepta,
    en el nivel ANNOTATIONS, anotaciones que no son widgets y que se crearon en
    la revisión analizada (con sus objetos nuevos, p. ej. su apariencia).
    """

    def __init__(self):
        super().__init__(approve_widget_bindings=False)

    def apply(self, context):
        yield from super().apply(context)
        widgets = self._widgets_de_firmas_nuevas(context)
        yield from self._recorrer(context, context.old.root["/Pages"], context.new.root["/Pages"], widgets, set())

    @staticmethod
    def _widgets_de_firmas_nuevas(context) -> dict:
        widgets = {}
        for nombre, spec in context.field_specs.items():
            if spec.field_type != "/Sig" or spec.old_field_ref or spec.new_field_ref is None:
                continue
            campo = spec.new_field_ref.get_object()
            if "/Kids" in campo:
                for hijo in _referencias(campo.raw_get("/Kids")):
                    if "/T" not in hijo.get_object():
                        widgets[hijo] = nombre
            else:
                widgets[spec.new_field_ref] = nombre
        return widgets

    def _recorrer(self, context, viejo, nuevo, widgets, vistos):
        hijos_viejos = _referencias(viejo["/Kids"])
        hijos_nuevos = _referencias(nuevo["/Kids"])
        if hijos_viejos != hijos_nuevos:
            raise SuspiciousModification("Cambió la estructura del árbol de páginas.")
        for ref in hijos_viejos:
            if ref in vistos:
                raise misc.PdfReadError("Referencia circular en el árbol de páginas.")
            pagina_vieja = context.old(ref)
            pagina_nueva = context.new(ref)
            if pagina_vieja.get("/Type") == "/Pages":
                yield from self._recorrer(context, pagina_vieja, pagina_nueva, widgets, vistos | {ref})
            else:
                yield from self._revisar_pagina(context, ref, pagina_vieja, pagina_nueva, widgets)

    @staticmethod
    def _revisar_pagina(context, ref, pagina_vieja, pagina_nueva, widgets):
        viejas, ref_viejas = _anotaciones_de(pagina_vieja)
        nuevas, ref_nuevas = _anotaciones_de(pagina_nueva)
        if viejas == nuevas:
            return
        if viejas - nuevas:
            raise SuspiciousModification(f"Se quitaron las anotaciones {viejas - nuevas}.")
        nivel = ModificationLevel.LTA_UPDATES
        for anot in nuevas - viejas:
            if anot in widgets:
                continue  # widget de un campo de firma nuevo (como en pyHanko)
            objeto = anot.get_object()
            if not context.old.is_ref_unassignable(anot) or objeto.get("/Subtype") == "/Widget":
                raise SuspiciousModification(f"La anotación agregada {anot} no está permitida.")
            nivel = ModificationLevel.ANNOTATIONS
            yield nivel, FormUpdate(updated_ref=anot)
            for dep in context.new.collect_dependencies(objeto, since_revision=context.old.revision + 1):
                yield nivel, FormUpdate(updated_ref=dep)
        # Fuera de /Annots, la página debe quedar igual.
        compare_dicts(pagina_vieja, pagina_nueva, frozenset(["/Annots"]))
        yield nivel, FormUpdate(updated_ref=ref, context_checked=None)
        if ref_nuevas and (ref_nuevas == ref_viejas or context.old.is_ref_unassignable(ref_nuevas)):
            yield nivel, FormUpdate(
                updated_ref=ref_nuevas, context_checked=RelativeContext(ref, RawPdfPath("/Annots"))
            )


POLITICA_SIN_CERTIFICACION = StandardDiffPolicy(
    global_rules=DEFAULT_DIFF_POLICY.global_rules,
    form_rule=FormUpdatingRule(
        field_rules=[_FirmasYAnotacionesNuevas(), SigFieldModificationRule(), GenericFieldModificationRule()],
    ),
)


POLITICA_CERTIFICADO = StandardDiffPolicy(
    global_rules=DEFAULT_DIFF_POLICY.global_rules,
    form_rule=FormUpdatingRule(
        field_rules=[
            SigFieldCreationRule(allow_new_visible_after_certify=True),
            SigFieldModificationRule(),
            GenericFieldModificationRule(),
        ],
    ),
)


def politica_de_cambios(reader) -> StandardDiffPolicy:
    """Política de diferencias: POLITICA_CERTIFICADO si el documento está certificado (DocMDP)."""
    return POLITICA_CERTIFICADO if read_certification_data(reader) is not None else POLITICA_SIN_CERTIFICACION


@functools.lru_cache(maxsize=1)
def _certs_windows() -> tuple[tuple[x509.Certificate, ...], tuple[x509.Certificate, ...]]:
    """(raíces, intermedios) de los almacenes ROOT y CA de Windows."""
    try:
        import dnie_cng

        return tuple(dnie_cng.certificados_de_almacen("ROOT")), tuple(dnie_cng.certificados_de_almacen("CA"))
    except Exception as e:  # noqa: BLE001 - sin almacén solo se pierde la confianza
        logger.warning("No se pudieron leer los almacenes de Windows: %s", e)
        return (), ()


def _crl_demasiado_grande(url: str, tamano: str) -> errors.CRLFetchError:
    logger.warning(
        "CRL de %s descartada por demasiado grande (%s; máximo %d bytes): "
        "la revocación se consulta por OCSP o queda como no consultada.",
        url,
        tamano,
        TAMANO_MAXIMO_CRL,
    )
    return errors.CRLFetchError(f"La CRL de {url} es demasiado grande ({tamano}; máximo {TAMANO_MAXIMO_CRL} bytes).")


async def _descargar_crl(url, *, user_agent, session, timeout):
    """
    Como `_grab_crl` de pyHanko, pero sin pasar de TAMANO_MAXIMO_CRL bytes: se
    rechaza por `Content-Length` sin leer el cuerpo o, si el servidor no lo
    informa, al pasar el tope mientras se lee. El rechazo, un tiempo vencido o
    una respuesta ilegible son CRLFetchError (falla tolerada por soft-fail).
    """
    try:
        logger.info("Pidiendo la CRL de %s…", url)
        cabeceras = {"Accept": "application/pkix-crl", "User-Agent": user_agent}
        async with session.get(
            url=url, headers=cabeceras, timeout=aiohttp.ClientTimeout(total=timeout), raise_for_status=True
        ) as respuesta:
            if respuesta.content_length is not None and respuesta.content_length > TAMANO_MAXIMO_CRL:
                raise _crl_demasiado_grande(url, f"{respuesta.content_length} bytes")
            datos = bytearray()
            async for trozo in respuesta.content.iter_chunked(_TROZO_CRL):
                datos += trozo
                if len(datos) > TAMANO_MAXIMO_CRL:
                    raise _crl_demasiado_grande(url, f"más de {TAMANO_MAXIMO_CRL} bytes")
        datos = bytes(datos)
        if pem.detect(datos):
            _, _, datos = pem.unarmor(datos)
        return crl.CertificateList.load(datos)
    except errors.CRLFetchError:
        raise
    except (ValueError, aiohttp.ClientError, asyncio.TimeoutError) as e:
        raise errors.CRLFetchError(f"No se pudo descargar la CRL de {url}: {type(e).__name__} {e}") from e


class _DescargadorCRL(AIOHttpCRLFetcher):
    """El descargador de CRL de pyHanko (con su caché por URL) usando `_descargar_crl`."""

    async def _single_fetch(self, url):
        async def tarea():
            self._charge(FetchKind.CRL)
            return await _descargar_crl(
                url, user_agent=self.user_agent, session=self.get_session(), timeout=self.per_request_timeout
            )

        return await self._post_fetch_task(url, tarea)


class _Descargas(AIOHttpFetcherBackend):
    """Los descargadores aiohttp de pyHanko, con `_DescargadorCRL` para las CRL."""

    def get_fetchers(self) -> Fetchers:
        presupuesto = FetchBudget(self.limits)
        espera = self.per_request_timeout
        return Fetchers(
            ocsp_fetcher=AIOHttpOCSPFetcher(self.session, per_request_timeout=espera, budget=presupuesto),
            crl_fetcher=_DescargadorCRL(self.session, per_request_timeout=espera, budget=presupuesto),
            cert_fetcher=AIOHttpCertificateFetcher(self.session, per_request_timeout=espera, budget=presupuesto),
        )


def _contexto(permitir_red: bool, raices_extra) -> ValidationContext:
    raices, intermedios = _certs_windows()
    en_linea = {}
    if permitir_red:
        # «Owned»: `aclose()` del contexto cierra la sesión HTTP al terminar.
        en_linea["fetcher_backend"] = OwnedFetcherBackend(_Descargas(per_request_timeout=ESPERA_POR_CONSULTA))
        # Respuestas OCSP/CRL emitidas después del instante de validación (RENIEC: OCSP válido 1 s).
        en_linea["retroactive_revinfo"] = True
    return ValidationContext(
        trust_roots=list(raices) + list(raices_extra or ()),
        other_certs=list(intermedios),
        allow_fetching=permitir_red,
        revocation_mode="soft-fail",
        **en_linea,
    )


def _nombre(nombre: x509.Name | None) -> str:
    if nombre is None:
        return ""
    datos = nombre.native
    return datos.get("common_name") or datos.get("organization_name") or nombre.human_friendly


def _fecha(dt) -> str | None:
    return dt.isoformat() if dt else None


def _cobertura(estado) -> tuple[str, bool]:
    if estado.coverage == SignatureCoverageLevel.ENTIRE_FILE:
        return "documento_completo", True
    if estado.coverage == SignatureCoverageLevel.ENTIRE_REVISION:
        return "revision_completa", False
    return "parcial", False


def _modificaciones(estado, cubre_todo: bool) -> str:
    if cubre_todo:
        return "ninguna"
    nivel = getattr(estado, "modification_level", None)
    if nivel is None:
        return "desconocidas"
    if nivel == ModificationLevel.NONE:
        return "ninguna"
    return "permitidas" if estado.docmdp_ok else "no_permitidas"


def _resumen(d: dict) -> str:
    quien = d["firmante"] or "firmante desconocido"
    if d["integridad"] != "intacta":
        return f"Firma de {quien}: el contenido firmado fue alterado. La firma NO es válida."
    if not d["criptografia_valida"]:
        return f"Firma de {quien}: la firma criptográfica no es válida."
    if d["modificaciones"] == "no_permitidas":
        return f"Firma de {quien}: el documento tiene cambios posteriores no permitidos por esta firma."
    partes = [f"Firma de {quien} íntegra."]
    if d["modificaciones"] == "permitidas":
        if d["nivel_modificacion"] == ModificationLevel.ANNOTATIONS.name:
            partes.append("Después se agregaron cambios permitidos: otras firmas o anotaciones (como sus sellos).")
        else:
            partes.append("Después se agregaron cambios permitidos (por ejemplo, otras firmas).")
    elif d["modificaciones"] == "ninguna":
        partes.append("El documento no cambió después de firmar.")
    if d["confianza"] == "confiable":
        partes.append("El certificado es de confianza.")
        if d["revocacion"] == "no_consultada":
            partes.append(
                "No se pudo consultar en línea la revocación del certificado "
                "(sin conexión o sin respuesta a tiempo); por eso no se marca como inválida."
            )
    elif d["confianza"] == "revocado":
        partes.append("El certificado está REVOCADO.")
    else:
        partes.append("No se pudo confirmar la confianza del certificado en este equipo.")
    return " ".join(partes)


def _estado_general(d: dict) -> str:
    if (
        d["integridad"] != "intacta"
        or not d["criptografia_valida"]
        or d["modificaciones"] == "no_permitidas"
        or d["confianza"] == "revocado"
    ):
        return "invalida"
    if d["confianza"] != "confiable" or d["modificaciones"] == "desconocidas":
        return "advertencia"
    return "valida"


async def _estado_de(emb, contexto, politica):
    """Estado de pyHanko. Reusa el análisis de diferencias si ya se hizo (es lo más lento)."""
    saltar_diferencias = getattr(emb, "diff_result", None) is not None
    if emb.sig_object_type == "/DocTimeStamp":
        return await async_validate_pdf_timestamp(
            emb, validation_context=contexto, diff_policy=politica, skip_diff=saltar_diferencias
        )
    return await async_validate_pdf_signature(
        emb,
        contexto,
        diff_policy=politica,
        key_usage_settings=_USOS_DE_FIRMA,
        skip_diff=saltar_diferencias,
    )


def _describir(emb, estado, revocacion_consultada: bool) -> dict:
    es_sello_tiempo = emb.sig_object_type == "/DocTimeStamp"
    cobertura, cubre_todo = _cobertura(estado)
    cert = estado.signing_cert
    sello = getattr(estado, "timestamp_validity", None)
    if es_sello_tiempo:
        fecha, origen = estado.timestamp, "sello_de_tiempo"
    elif sello is not None:
        fecha, origen = sello.timestamp, "sello_de_tiempo"
    else:
        fecha, origen = getattr(estado, "signer_reported_dt", None), "reloj_del_firmante"

    if getattr(estado, "revoked", False):
        confianza = "revocado"
    elif estado.trusted:
        confianza = "confiable"
    else:
        confianza = "no_confiable"

    d = {
        "campo": emb.field_name,
        "tipo": "sello_de_tiempo" if es_sello_tiempo else "firma",
        "firmante": _nombre(cert.subject) if cert else "",
        "emisor": _nombre(cert.issuer) if cert else "",
        "fecha_firma": _fecha(fecha),
        "origen_fecha": origen,
        "integridad": "intacta" if estado.intact else "modificada",
        "criptografia_valida": bool(estado.valid),
        "cobertura": cobertura,
        "cubre_todo": cubre_todo,
        "nivel_modificacion": getattr(getattr(estado, "modification_level", None), "name", None),
        "docmdp_ok": getattr(estado, "docmdp_ok", None),
        "confianza": confianza,
        # Solo cuenta como consultada si se llegó a confiar (o a ver revocado) el certificado.
        "revocacion": "consultada" if revocacion_consultada and confianza != "no_confiable" else "no_consultada",
        "subfilter": str(emb.sig_object.get("/SubFilter", "")),
        "error": None,
    }
    d["modificaciones"] = _modificaciones(estado, cubre_todo)
    d["estado"] = _estado_general(d)
    d["resumen"] = _resumen(d)
    return d


def _con_error(emb, error: Exception) -> dict:
    return {
        "campo": getattr(emb, "field_name", ""),
        "tipo": "firma",
        "firmante": "",
        "emisor": "",
        "fecha_firma": None,
        "origen_fecha": None,
        "integridad": "modificada",
        "criptografia_valida": False,
        "cobertura": "parcial",
        "cubre_todo": False,
        "nivel_modificacion": None,
        "docmdp_ok": None,
        "confianza": "no_confiable",
        "revocacion": "no_consultada",
        "subfilter": "",
        "modificaciones": "desconocidas",
        "estado": "invalida",
        "resumen": f"No se pudo validar esta firma: {error}",
        "error": str(error),
    }


class _Validador:
    """
    Valida las firmas de un documento, en orden, dentro de un solo bucle de
    asyncio. Usa el contexto en línea mientras funcione y quede tiempo
    (LIMITE_EN_LINEA); ante cualquier falla en línea reintenta la firma sin
    red y, si así se valida, sigue sin red con el resto del documento.
    """

    def __init__(self, politica, permitir_red: bool, raices_extra, progreso=None):
        self.politica = politica
        self.sin_red = _contexto(False, raices_extra)
        self.en_linea = _contexto(True, raices_extra) if permitir_red else None
        self.limite = time.monotonic() + LIMITE_EN_LINEA
        self.progreso = progreso

    def _avisar(self, hechas: int, total: int) -> None:
        """Informa el avance (`progreso(hechas, total)`); un aviso que falla no detiene la validación."""
        if self.progreso is None:
            return
        try:
            self.progreso(hechas, total)
        except Exception as e:  # noqa: BLE001 - el avance es informativo
            logger.warning("No se pudo informar el avance de la validación (%d de %d): %s", hechas, total, e)

    def _tiempo_en_linea(self) -> float | None:
        """Segundos que quedan para validar en línea, o None si ya se valida sin red."""
        if not self.en_linea_activa:
            return None
        restante = self.limite - time.monotonic()
        if restante <= 0:
            self._dejar_la_red(f"se agotaron los {LIMITE_EN_LINEA} s de consultas en línea")
            return None
        return restante

    def _dejar_la_red(self, motivo: str) -> None:
        logger.warning("Revocación en línea desactivada para el resto del documento: %s", motivo)
        self.en_linea_activa = False

    async def validar(self, firmas) -> list[dict]:
        self.en_linea_activa = self.en_linea is not None
        total = len(firmas)
        resultados = []
        try:
            self._avisar(0, total)
            for emb in firmas:
                resultados.append(await self._una(emb))
                self._avisar(len(resultados), total)
            return resultados
        finally:
            if self.en_linea is not None:
                await self.en_linea.aclose()

    async def _una(self, emb) -> dict:
        nombre = getattr(emb, "field_name", "?")
        falla_en_linea = None
        restante = self._tiempo_en_linea()
        if restante is not None:
            avisos = len(self.en_linea.soft_fail_exceptions)
            try:
                estado = await asyncio.wait_for(_estado_de(emb, self.en_linea, self.politica), restante)
            except Exception as e:  # noqa: BLE001 - incluye TimeoutError: se reintenta sin red
                falla_en_linea = e
            else:
                # soft-fail: pyHanko tolera algunas descargas fallidas y solo las anota.
                consultada = len(self.en_linea.soft_fail_exceptions) == avisos
                return _describir(emb, estado, revocacion_consultada=consultada)
        try:
            estado = await _estado_de(emb, self.sin_red, self.politica)
        except Exception as e:  # noqa: BLE001 - una firma rota no debe ocultar las demás
            logger.exception("Error al validar la firma %s", nombre)
            return _con_error(emb, e)
        if falla_en_linea is not None:
            # Sin red sí se validó: la falla era de la consulta en línea.
            self._dejar_la_red(
                f"la firma {nombre} falló en línea ({type(falla_en_linea).__name__}: {falla_en_linea}) "
                "y sin red se validó bien"
            )
        return _describir(emb, estado, revocacion_consultada=False)


def _ejecutar(corrutina):
    """
    Como `asyncio.run`, pero sin esperar hasta 300 s a los hilos de DNS que
    sigan colgados al cerrar (una consulta abandonada no debe frenar el
    resultado).
    """
    bucle = asyncio.new_event_loop()
    try:
        return bucle.run_until_complete(corrutina)
    finally:
        try:
            pendientes = asyncio.all_tasks(bucle)
            for tarea in pendientes:
                tarea.cancel()
            if pendientes:
                bucle.run_until_complete(asyncio.gather(*pendientes, return_exceptions=True))
            bucle.run_until_complete(bucle.shutdown_asyncgens())
            bucle.run_until_complete(bucle.shutdown_default_executor(_ESPERA_AL_CERRAR))
        finally:
            bucle.close()


def validar_pdf(ruta, permitir_red: bool = True, raices_extra=None, progreso=None) -> list[dict]:
    """
    Valida cada firma embebida. Devuelve [] si el PDF no tiene firmas.
    `permitir_red=False` evita consultas OCSP/CRL (útil sin conexión y en pruebas).
    Cada firma informa `revocacion`: "consultada" o "no_consultada".
    `progreso(hechas, total)`, si se indica, se llama antes de la primera firma
    (0, N) y después de cada una; si falla, se registra y la validación sigue.
    """
    with open(ruta, "rb") as f:
        reader = PdfFileReader(f, strict=False)
        if reader.encrypted:
            reader.decrypt("")
        firmas = reader.embedded_signatures
        if not firmas:
            return []
        inicio = time.monotonic()
        validador = _Validador(politica_de_cambios(reader), permitir_red, raices_extra, progreso)
        resultado = _ejecutar(validador.validar(firmas))
        logger.info("Validación terminada: %d firma(s) en %.1f s.", len(resultado), time.monotonic() - inicio)
        return resultado
