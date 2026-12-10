"""Pruebas de `dnie_cng` que no necesitan la tarjeta."""
import asyncio
import ctypes
import hashlib
import logging

import pytest

import dnie_cng


def test_hwnd_se_asigna_a_la_llave_antes_de_firmar(monkeypatch, material_prueba):
    llamadas = []

    def _set_property(handle, nombre, valor, tam, flags):
        puntero = ctypes.cast(valor, ctypes.POINTER(ctypes.c_void_p))
        llamadas.append((handle, nombre, puntero.contents.value, tam, flags))
        return 0

    monkeypatch.setattr(dnie_cng, "_SetProperty", _set_property)
    monkeypatch.setattr(dnie_cng, "cadena_intermedia", lambda c: [])
    llave = dnie_cng.LlaveTarjeta("llave", 0, material_prueba[1])

    dnie_cng.FirmanteCNG(llave, hwnd=0x1234)._asignar_ventana(7)
    dnie_cng.FirmanteCNG(llave)._asignar_ventana(7)

    assert llamadas == [(7, "HWND Handle", 0x1234, ctypes.sizeof(ctypes.c_void_p), 0)]


def test_error_al_asignar_hwnd_no_impide_firmar(monkeypatch, material_prueba):
    monkeypatch.setattr(dnie_cng, "_SetProperty", lambda *a: 0x80090029)  # NTE_NOT_SUPPORTED
    monkeypatch.setattr(dnie_cng, "cadena_intermedia", lambda c: [])
    llave = dnie_cng.LlaveTarjeta("llave", 0, material_prueba[1])
    dnie_cng.FirmanteCNG(llave, hwnd=0x1234)._asignar_ventana(7)  # no lanza


# --- sesión de firma: proveedor y llave abiertos una sola vez ---------------------


class _CngFalso:
    """Registra las llamadas a los envoltorios de ncrypt sin tocar la tarjeta."""

    def __init__(self, monkeypatch):
        self.proveedores = 0
        self.llaves = 0
        self.liberados = []
        self.ventanas = []
        self.firmas = []
        monkeypatch.setattr(dnie_cng, "_abrir_proveedor", self._abrir_proveedor)
        monkeypatch.setattr(dnie_cng, "_abrir_llave", self._abrir_llave)
        monkeypatch.setattr(dnie_cng, "_FreeObject", lambda h: self.liberados.append(int(h)) or 0)
        monkeypatch.setattr(dnie_cng, "_SetProperty", self._set_property)
        monkeypatch.setattr(dnie_cng, "cadena_intermedia", lambda c: [])
        # Función (no método ligado) para que reciba el firmante como `self`.
        monkeypatch.setattr(
            dnie_cng.FirmanteCNG, "_firmar_con_handle", lambda firmante, *a: self._firmar(firmante, *a)
        )

    def _abrir_proveedor(self):
        self.proveedores += 1
        return 100 + self.proveedores

    def _abrir_llave(self, proveedor, llave, flags=0):
        self.llaves += 1
        return 200 + self.llaves

    def _set_property(self, handle, nombre, valor, tam, flags):
        self.ventanas.append((int(handle), nombre))
        return 0

    def _firmar(self, firmante, handle, resumen, algoritmo):
        self.firmas.append(int(handle))
        return b"firma"


def test_sesion_abre_proveedor_y_llave_una_vez(monkeypatch, material_prueba):
    cng = _CngFalso(monkeypatch)
    llave = dnie_cng.LlaveTarjeta("llave", 0, material_prueba[1])
    with dnie_cng.SesionFirma(llave, hwnd=0x1234) as firmante:
        assert isinstance(firmante, dnie_cng.FirmanteCNG)
        for _ in range(3):
            assert firmante._firmar_resumen(b"\x00" * 32, "sha256") == b"firma"
        assert firmante.sesion.firmas == 3
    assert (cng.proveedores, cng.llaves) == (1, 1)
    assert cng.firmas == [201, 201, 201]  # siempre la misma llave abierta
    assert cng.ventanas == [(201, "HWND Handle")]  # la ventana se asigna una sola vez
    assert sorted(cng.liberados) == [101, 201]  # llave y proveedor liberados al salir
    try:
        firmante._firmar_resumen(b"\x00" * 32, "sha256")
    except dnie_cng.ErrorCNG:
        pass
    else:
        raise AssertionError("una sesión cerrada no debe firmar")


def test_sesion_libera_los_handles_aunque_falle_la_firma(monkeypatch, material_prueba):
    cng = _CngFalso(monkeypatch)

    def _falla(firmante, handle, resumen, algoritmo):
        raise dnie_cng.ErrorCNG("NCryptSignHash falló (0x8010006E) cancelado")

    monkeypatch.setattr(dnie_cng.FirmanteCNG, "_firmar_con_handle", _falla)
    llave = dnie_cng.LlaveTarjeta("llave", 0, material_prueba[1])
    sesion = dnie_cng.SesionFirma(llave)
    try:
        with sesion as firmante:
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
    except dnie_cng.ErrorCNG:
        pass
    assert sorted(cng.liberados) == [101, 201]
    assert (sesion.firmas, sesion.fallidas) == (0, 1)
    assert cng.ventanas == []  # sin HWND no se asigna ventana


def test_firmante_de_un_uso_abre_y_libera_en_cada_firma(monkeypatch, material_prueba):
    cng = _CngFalso(monkeypatch)
    firmante = dnie_cng.FirmanteCNG(dnie_cng.LlaveTarjeta("llave", 0, material_prueba[1]))
    firmante._firmar_resumen(b"\x00" * 32, "sha256")
    firmante._firmar_resumen(b"\x00" * 32, "sha256")
    assert (cng.proveedores, cng.llaves) == (2, 2)
    assert len(cng.liberados) == 4


# --- PIN provisto por la aplicación (un solo PIN para muchas firmas) --------------

PIN = "975310"


class _NcryptFalso:
    """
    Simula NCryptSetProperty y NCryptSignHash (con el `_firmar_con_handle` real)
    y registra el orden de las llamadas. `fallo_firma` / `fallo_pin`: código que
    devuelve NCryptSignHash o la asignación del PIN. `respuestas`: códigos que
    devuelven, en orden, los primeros NCryptSignHash (después, `fallo_firma`).
    `respuestas_pin`: lo mismo para las asignaciones del PIN (después, `fallo_pin`).
    No duerme ni consulta los lectores: `pausas` y `consultas_lectores` lo registran.
    """

    def __init__(self, monkeypatch, fallo_firma=0, fallo_pin=0, respuestas=(), respuestas_pin=()):
        self.llamadas = []
        self.pines = []  # bytes que recibió NCryptSetProperty("SmartCardPin")
        self.resumenes = []  # resumen que recibió cada NCryptSignHash (la firma, no el tamaño)
        self.fallo_firma = fallo_firma
        self.fallo_pin = fallo_pin
        self.respuestas = list(respuestas)
        self.respuestas_pin = list(respuestas_pin)
        self.pausas = []
        self.consultas_lectores = 0
        monkeypatch.setattr(dnie_cng, "_abrir_proveedor", lambda: 101)
        monkeypatch.setattr(dnie_cng, "_abrir_llave", lambda proveedor, llave, flags=0: 201)
        monkeypatch.setattr(dnie_cng, "_FreeObject", lambda h: 0)
        monkeypatch.setattr(dnie_cng, "_SetProperty", self._set_property)
        monkeypatch.setattr(dnie_cng, "_SignHash", self._sign_hash)
        monkeypatch.setattr(dnie_cng, "cadena_intermedia", lambda c: [])
        monkeypatch.setattr(dnie_cng, "_dormir", self.pausas.append)
        monkeypatch.setattr(dnie_cng, "_recolectar_hechos", self._recolectar_hechos)

    def _recolectar_hechos(self):
        self.consultas_lectores += 1
        return {"error_lectores": None, "lectores": []}

    def _set_property(self, handle, nombre, valor, tam, flags):
        if nombre == "SmartCardPin":
            self.pines.append(ctypes.string_at(ctypes.addressof(valor._obj), tam))
            self.llamadas.append(("pin", int(handle), flags))
            return self.respuestas_pin.pop(0) if self.respuestas_pin else self.fallo_pin
        self.llamadas.append((nombre, int(handle), flags))
        return 0

    def _sign_hash(self, handle, relleno, resumen, largo, salida, tam, p_tam, flags):
        if salida is None:
            p_tam._obj.value = 4
            self.llamadas.append(("tamaño", int(handle), flags))
            return 0
        self.llamadas.append(("firma", int(handle), flags))
        self.resumenes.append(bytes(resumen))
        codigo = self.respuestas.pop(0) if self.respuestas else self.fallo_firma
        if codigo:
            return codigo
        ctypes.memmove(salida, b"FIRM", 4)
        return 0


def _sesion(material_prueba, pin):
    return dnie_cng.SesionFirma(dnie_cng.LlaveTarjeta("llave", 0, material_prueba[1]), pin=pin)


def test_con_pin_se_asigna_antes_de_cada_firma_y_firma_en_silencio(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch)
    with _sesion(material_prueba, PIN) as firmante:
        assert firmante._firmar_resumen(b"\x00" * 32, "sha256") == b"FIRM"
        assert firmante._firmar_resumen(b"\x00" * 32, "sha256") == b"FIRM"

    silencioso = dnie_cng._BCRYPT_PAD_PKCS1 | dnie_cng._NCRYPT_SILENT_FLAG
    una_firma = [("pin", 201, 0), ("tamaño", 201, silencioso), ("firma", 201, silencioso)]
    assert cng.llamadas == una_firma * 2
    # UTF-16LE con el terminador nulo incluido
    assert cng.pines == [PIN.encode("utf-16-le") + b"\x00\x00"] * 2


def test_sin_pin_no_cambia_nada(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch)
    with _sesion(material_prueba, None) as firmante:
        firmante._firmar_resumen(b"\x00" * 32, "sha256")
    # sin «SmartCardPin» y sin NCRYPT_SILENT_FLAG: Windows muestra su cuadro del PIN
    assert cng.llamadas == [("tamaño", 201, dnie_cng._BCRYPT_PAD_PKCS1), ("firma", 201, dnie_cng._BCRYPT_PAD_PKCS1)]
    assert cng.pines == []


def test_el_pin_se_borra_de_la_memoria_al_cerrar(monkeypatch, material_prueba):
    _NcryptFalso(monkeypatch)
    sesion = _sesion(material_prueba, PIN)
    buffer = sesion._pin
    with sesion as firmante:
        firmante._firmar_resumen(b"\x00" * 32, "sha256")
    assert sesion._pin is None
    assert ctypes.string_at(ctypes.addressof(buffer), ctypes.sizeof(buffer)) == bytes(ctypes.sizeof(buffer))


def test_el_pin_se_borra_si_no_se_puede_abrir_la_llave(monkeypatch, material_prueba):
    _NcryptFalso(monkeypatch)

    def _sin_llave(proveedor, llave, flags=0):
        raise dnie_cng.ErrorCNG("NCryptOpenKey falló (0x80090016)", codigo=0x80090016)

    monkeypatch.setattr(dnie_cng, "_abrir_llave", _sin_llave)
    sesion = _sesion(material_prueba, PIN)
    buffer = sesion._pin
    with pytest.raises(dnie_cng.ErrorCNG):
        with sesion:
            pass
    assert sesion._pin is None
    assert ctypes.string_at(ctypes.addressof(buffer), ctypes.sizeof(buffer)) == bytes(ctypes.sizeof(buffer))


@pytest.mark.parametrize("codigo", [0x8010006B, 0x8010006C, 0x80090033])
def test_pin_incorrecto_al_firmar_detiene_sin_reintentar(monkeypatch, material_prueba, caplog, codigo):
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(monkeypatch, fallo_firma=codigo)
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
        assert error.value.codigo == codigo
        # la sesión queda detenida: ni otra firma ni otro intento del PIN
        with pytest.raises(dnie_cng.ErrorCNG) as otra:
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
        assert otra.value.codigo == codigo
    assert [c[0] for c in cng.llamadas].count("firma") == 1
    assert [c[0] for c in cng.llamadas].count("pin") == 1
    assert sesion._pin is None  # se borra en cuanto el PIN falla
    assert PIN not in str(error.value) and PIN not in str(otra.value)
    assert PIN not in caplog.text


def test_pin_rechazado_al_asignarlo_no_llega_a_firmar(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, fallo_pin=0x8010006B)
    with _sesion(material_prueba, PIN) as firmante:
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
        with pytest.raises(dnie_cng.ErrorCNG):
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
    assert error.value.codigo == 0x8010006B
    assert cng.llamadas == [("pin", 201, 0)]  # una sola vez y sin NCryptSignHash


def test_otro_error_de_firma_no_detiene_la_sesion(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, fallo_firma=0x80100069)  # se retiró la tarjeta
    with _sesion(material_prueba, PIN) as firmante:
        for _ in range(2):
            with pytest.raises(dnie_cng.ErrorCNG):
                firmante._firmar_resumen(b"\x00" * 32, "sha256")
    # no es un error del PIN: quien llama decide; la sesión no lo reintenta por su cuenta
    assert [c[0] for c in cng.llamadas].count("firma") == 2


def test_la_sesion_no_guarda_el_pin_como_texto(monkeypatch, material_prueba):
    _NcryptFalso(monkeypatch)
    sesion = _sesion(material_prueba, PIN)
    assert all(valor != PIN for valor in vars(sesion).values())
    assert PIN not in repr(vars(sesion))


# --- PIN rechazado a mitad de la sesión, después de aceptarlo: un solo reintento ---

WRONG_CHV = 0x8010006B
CHV_BLOCKED = 0x8010006C
INCORRECT_PASSWORD = 0x80090033


def _llaves_contadas(monkeypatch):
    """`_abrir_llave` y `_FreeObject` que devuelven y registran handles 201, 202, ..."""
    abiertas, liberadas = [], []
    monkeypatch.setattr(
        dnie_cng, "_abrir_llave", lambda proveedor, llave, flags=0: abiertas.append(1) or 200 + len(abiertas)
    )
    monkeypatch.setattr(dnie_cng, "_FreeObject", lambda h: liberadas.append(int(h)) or 0)
    return abiertas, liberadas


def _firmar_n(firmante, n, desde=1):
    return [firmante._firmar_resumen(bytes([i]) * 32, "sha256") for i in range(desde, desde + n)]


@pytest.mark.parametrize("codigo", [WRONG_CHV, INCORRECT_PASSWORD])
@pytest.mark.parametrize("donde", ["pin", "firma"])
def test_pin_rechazado_tras_aceptarlo_se_reintenta_una_vez_con_la_llave_reabierta(
    monkeypatch, material_prueba, caplog, codigo, donde
):
    caplog.set_level(logging.DEBUG)
    if donde == "pin":  # NCryptSetProperty (PIN) falla en la 3.ª firma
        cng = _NcryptFalso(monkeypatch, respuestas_pin=[0, 0, codigo])
    else:  # NCryptSignHash falla en la 3.ª firma
        cng = _NcryptFalso(monkeypatch, respuestas=[0, 0, codigo])
    abiertas, liberadas = _llaves_contadas(monkeypatch)
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        assert _firmar_n(firmante, 4) == [b"FIRM"] * 4
        assert 201 in liberadas  # la llave que recibió el PIN rechazado se suelta
        assert sesion._pin is not None  # la sesión sigue con el PIN de la aplicación
    assert len(abiertas) == 2  # se reabrió una sola vez
    assert cng.pausas == [dnie_cng.PAUSA_REINTENTO_PIN]
    assert (sesion.firmas, sesion.fallidas, sesion.reintentos_pin) == (4, 0, 1)
    assert [c[0] for c in cng.llamadas].count("pin") == 5
    # el reintento firma el mismo resumen, con la llave nueva, y la sesión sigue con ella
    firmados = [r[0] for r in cng.resumenes]
    assert firmados == ([1, 2, 3, 3, 4] if donde == "firma" else [1, 2, 3, 4])
    assert [h for (op, h, _) in cng.llamadas if op in ("pin", "firma")][-4:] == [202, 202, 202, 202]
    assert cng.consultas_lectores == 1  # estado de los lectores en el registro, solo ante el rechazo
    assert "firma n.º 3" in caplog.text and "se reintenta una vez" in caplog.text
    assert "(reintento 1 de 3)" in caplog.text
    assert "Reintento del PIN: firma n.º 3 completada" in caplog.text
    assert "1 reintento(s) del PIN y 0 por pérdida del contenedor de la llave" in caplog.text  # al cerrar
    assert sesion.reintentos_contenedor == 0
    assert PIN not in caplog.text


def test_reintento_del_pin_que_tambien_falla_detiene_la_sesion(monkeypatch, material_prueba, caplog):
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(monkeypatch, respuestas_pin=[0, 0, WRONG_CHV, WRONG_CHV])
    sesion = _sesion(material_prueba, PIN)
    buffer = sesion._pin
    with sesion as firmante:
        _firmar_n(firmante, 2)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x03" * 32, "sha256")
        assert error.value.codigo == WRONG_CHV
        assert error.value.pin_aceptado_antes == 2 and error.value.pin_reintentado
        # detenida: la firma siguiente no toca la tarjeta y dice lo mismo
        with pytest.raises(dnie_cng.ErrorCNG) as otra:
            firmante._firmar_resumen(b"\x04" * 32, "sha256")
        assert otra.value.codigo == WRONG_CHV
        assert otra.value.pin_aceptado_antes == 2 and otra.value.pin_reintentado
    assert [c[0] for c in cng.llamadas].count("pin") == 4  # 2 aceptadas + rechazo + un solo reintento
    assert cng.pausas == [dnie_cng.PAUSA_REINTENTO_PIN]
    assert (sesion.firmas, sesion.fallidas, sesion.reintentos_pin) == (2, 1, 1)
    assert sesion._pin is None
    assert ctypes.string_at(ctypes.addressof(buffer), ctypes.sizeof(buffer)) == bytes(ctypes.sizeof(buffer))
    assert "Reintento del PIN: firma n.º 3 falló" in caplog.text
    assert PIN not in caplog.text and PIN not in str(error.value)


@pytest.mark.parametrize("codigo_reintento", [0x80100068, 0x8010002F, dnie_cng.NTE_SILENT_CONTEXT])
def test_reintento_que_falla_por_otra_causa_tambien_detiene_la_sesion(
    monkeypatch, material_prueba, caplog, codigo_reintento
):
    # SCARD_W_RESET_CARD, SCARD_E_COMM_DATA_LOST o NTE_SILENT_CONTEXT en el reintento: el PIN
    # no se vuelve a presentar (en un lote, el documento siguiente comparte la sesión).
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(monkeypatch, respuestas_pin=[0, 0, WRONG_CHV, codigo_reintento])
    sesion = _sesion(material_prueba, PIN)
    buffer = sesion._pin
    with sesion as firmante:
        _firmar_n(firmante, 2)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x03" * 32, "sha256")
        assert error.value.codigo == WRONG_CHV
        assert error.value.pin_aceptado_antes == 2 and error.value.pin_reintentado
        with pytest.raises(dnie_cng.ErrorCNG) as otra:
            firmante._firmar_resumen(b"\x04" * 32, "sha256")
        assert otra.value.codigo == WRONG_CHV
    assert [c[0] for c in cng.llamadas].count("pin") == 4  # 2 aceptadas + rechazo + un solo reintento
    assert sesion._pin is None
    assert ctypes.string_at(ctypes.addressof(buffer), ctypes.sizeof(buffer)) == bytes(ctypes.sizeof(buffer))
    assert PIN not in caplog.text and PIN not in str(error.value)


def test_reintento_que_no_puede_reabrir_la_llave_detiene_la_sesion(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, respuestas_pin=[0, WRONG_CHV])
    abiertas = []

    def abrir(proveedor, llave, flags=0):
        abiertas.append(1)
        if len(abiertas) > 1:
            raise dnie_cng.ErrorCNG("NCryptOpenKey falló (0x80100069)", codigo=0x80100069)
        return 201

    monkeypatch.setattr(dnie_cng, "_abrir_llave", abrir)
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        _firmar_n(firmante, 1)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x02" * 32, "sha256")
        assert error.value.codigo == WRONG_CHV and error.value.pin_reintentado
        with pytest.raises(dnie_cng.ErrorCNG):
            firmante._firmar_resumen(b"\x03" * 32, "sha256")
    assert [c[0] for c in cng.llamadas].count("pin") == 2  # el reintento no llegó a presentar el PIN
    assert sesion._pin is None


def test_pin_bloqueado_tras_aceptarlo_no_se_reintenta(monkeypatch, material_prueba, caplog):
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(monkeypatch, respuestas_pin=[0, CHV_BLOCKED])
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        _firmar_n(firmante, 1)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x02" * 32, "sha256")
    assert error.value.codigo == CHV_BLOCKED
    assert error.value.pin_aceptado_antes == 1 and not error.value.pin_reintentado
    assert [c[0] for c in cng.llamadas].count("pin") == 2
    assert cng.pausas == [] and sesion.reintentos_pin == 0
    assert "no se reintenta" in caplog.text


def test_rechazos_separados_por_firmas_aceptadas_se_reintentan_cada_uno(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, respuestas_pin=[0, WRONG_CHV, 0, 0, INCORRECT_PASSWORD, 0])
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        assert _firmar_n(firmante, 5) == [b"FIRM"] * 5
    assert (sesion.firmas, sesion.fallidas, sesion.reintentos_pin) == (5, 0, 2)
    assert len(cng.pausas) == 2
    assert [c[0] for c in cng.llamadas].count("pin") == 7


def test_el_tope_de_reintentos_del_pin_por_sesion_se_respeta(monkeypatch, material_prueba, caplog):
    caplog.set_level(logging.DEBUG)
    tope = dnie_cng.MAX_REINTENTOS_PIN
    # firma 1 aceptada; luego cada firma se rechaza y su reintento pasa, hasta agotar el tope
    cng = _NcryptFalso(monkeypatch, respuestas_pin=[0] + [WRONG_CHV, 0] * tope + [WRONG_CHV])
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        assert _firmar_n(firmante, 1 + tope) == [b"FIRM"] * (1 + tope)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\xff" * 32, "sha256")
    assert error.value.codigo == WRONG_CHV
    assert error.value.pin_aceptado_antes == 1 + tope and not error.value.pin_reintentado
    assert sesion.reintentos_pin == tope and len(cng.pausas) == tope
    assert sesion.reintentos_contenedor == 0
    assert [c[0] for c in cng.llamadas].count("pin") == 1 + 2 * tope + 1
    assert f"(reintento {tope} de {tope})" in caplog.text
    assert f"tope de {tope} reintento(s) del PIN" in caplog.text


def test_rechazo_en_la_primera_firma_no_se_reintenta_ni_cuenta_como_aceptado(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, respuestas_pin=[WRONG_CHV, 0])
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x01" * 32, "sha256")
    assert error.value.pin_aceptado_antes == 0 and not error.value.pin_reintentado
    assert cng.pausas == [] and [c[0] for c in cng.llamadas].count("pin") == 1


def test_pin_incorrecto_en_el_cuadro_de_windows_tras_firmas_no_se_reintenta(monkeypatch, material_prueba):
    # el DNIe exige su cuadro: el PIN lo escribe el usuario en Windows, no es el de la aplicación
    cng = _NcryptFalso(monkeypatch, respuestas=[NTE_SILENT_CONTEXT, 0, WRONG_CHV])
    sesion = _sesion_con_aviso(material_prueba, PIN, [])
    with sesion as firmante:
        _firmar_n(firmante, 1)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x02" * 32, "sha256")
    assert error.value.codigo == WRONG_CHV
    assert error.value.pin_aceptado_antes == 0 and not error.value.pin_reintentado
    assert cng.pausas == [] and sesion.reintentos_pin == 0


def test_una_consulta_de_lectores_que_falla_no_impide_el_reintento(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, respuestas_pin=[0, WRONG_CHV])

    def _roto():
        raise OSError("WinSCard no responde")

    monkeypatch.setattr(dnie_cng, "_recolectar_hechos", _roto)
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        assert _firmar_n(firmante, 2) == [b"FIRM"] * 2
    assert sesion.reintentos_pin == 1 and len(cng.pausas) == 1


# --- El DNIe pierde el contenedor de la llave a mitad de la sesión: un solo reintento ---

NO_KEY_CONTAINER = 0x80100030  # SCARD_E_NO_KEY_CONTAINER


def test_contenedor_perdido_tras_firmas_aceptadas_se_reintenta_una_vez(monkeypatch, material_prueba, caplog):
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(monkeypatch, respuestas=[0, 0, NO_KEY_CONTAINER])
    abiertas, liberadas = _llaves_contadas(monkeypatch)
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        assert _firmar_n(firmante, 4) == [b"FIRM"] * 4
        assert 201 in liberadas  # la llave que perdió su contenedor se suelta
        assert sesion._pin is not None
    assert len(abiertas) == 2
    assert cng.pausas == [dnie_cng.PAUSA_REINTENTO_PIN]
    assert (sesion.firmas, sesion.fallidas, sesion.reintentos_pin, sesion.reintentos_contenedor) == (4, 0, 0, 1)
    # el reintento vuelve a asignar el PIN y firma el mismo resumen con la llave nueva
    assert [r[0] for r in cng.resumenes] == [1, 2, 3, 3, 4]
    assert [c[0] for c in cng.llamadas].count("pin") == 5
    assert [h for (op, h, _) in cng.llamadas if op in ("pin", "firma")][-4:] == [202, 202, 202, 202]
    assert cng.consultas_lectores == 1
    assert "perdió el contenedor de la llave (0x80100030) en la firma n.º 3" in caplog.text
    assert "se reintenta una vez (reintento 1 del contenedor)" in caplog.text
    assert "firma n.º 3 completada" in caplog.text
    assert "rechazó el PIN" not in caplog.text and " de 3)" not in caplog.text
    assert "0 reintento(s) del PIN y 1 por pérdida del contenedor de la llave" in caplog.text  # al cerrar
    assert PIN not in caplog.text


def test_contenedor_perdido_en_la_primera_firma_no_se_reintenta(monkeypatch, material_prueba, caplog):
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(monkeypatch, respuestas=[NO_KEY_CONTAINER])
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x01" * 32, "sha256")
        assert error.value.codigo == NO_KEY_CONTAINER
        # no es un rechazo del PIN: la sesión no se detiene
        assert firmante._firmar_resumen(b"\x02" * 32, "sha256") == b"FIRM"
    assert cng.pausas == [] and sesion.reintentos_pin == sesion.reintentos_contenedor == 0
    assert [c[0] for c in cng.llamadas].count("firma") == 2
    assert "no se reintenta" in caplog.text


def test_contenedor_perdido_otra_vez_en_el_reintento_lanza_el_error_original(monkeypatch, material_prueba, caplog):
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(monkeypatch, respuestas=[0, 0, NO_KEY_CONTAINER, NO_KEY_CONTAINER])
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        _firmar_n(firmante, 2)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x03" * 32, "sha256")
        assert error.value.codigo == NO_KEY_CONTAINER
        assert error.value.pin_aceptado_antes == 0 and not error.value.pin_reintentado
        # sin tercer intento y sin detener la sesión por el PIN: la firma siguiente vuelve a la tarjeta
        assert [c[0] for c in cng.llamadas].count("firma") == 4
        assert sesion._error_pin is None and sesion._pin is not None
        assert firmante._firmar_resumen(b"\x04" * 32, "sha256") == b"FIRM"
    assert cng.pausas == [dnie_cng.PAUSA_REINTENTO_PIN]
    assert (sesion.firmas, sesion.fallidas, sesion.reintentos_pin, sesion.reintentos_contenedor) == (3, 1, 0, 1)
    assert "firma n.º 3 falló" in caplog.text
    assert PIN not in caplog.text and PIN not in str(error.value)


def test_contenedor_perdido_y_pin_rechazado_en_el_reintento_detiene_la_sesion(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, respuestas=[0, 0, NO_KEY_CONTAINER], respuestas_pin=[0, 0, 0, WRONG_CHV])
    sesion = _sesion(material_prueba, PIN)
    buffer = sesion._pin
    with sesion as firmante:
        _firmar_n(firmante, 2)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x03" * 32, "sha256")
        assert error.value.codigo == WRONG_CHV
        assert error.value.pin_aceptado_antes == 2 and error.value.pin_reintentado
        with pytest.raises(dnie_cng.ErrorCNG) as otra:
            firmante._firmar_resumen(b"\x04" * 32, "sha256")
        assert otra.value.codigo == WRONG_CHV
    assert [c[0] for c in cng.llamadas].count("pin") == 4  # 3 aceptados + el del reintento
    assert sesion._pin is None
    assert ctypes.string_at(ctypes.addressof(buffer), ctypes.sizeof(buffer)) == bytes(ctypes.sizeof(buffer))


def test_dos_reintentos_seguidos_sin_firma_aceptada_no_se_permiten(monkeypatch, material_prueba, caplog):
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(monkeypatch, respuestas=[0, NO_KEY_CONTAINER, NO_KEY_CONTAINER, NO_KEY_CONTAINER])
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        _firmar_n(firmante, 1)
        for numero in (2, 3):
            with pytest.raises(dnie_cng.ErrorCNG) as error:
                firmante._firmar_resumen(bytes([numero]) * 32, "sha256")
            assert error.value.codigo == NO_KEY_CONTAINER
    assert cng.pausas == [dnie_cng.PAUSA_REINTENTO_PIN] and sesion.reintentos_contenedor == 1
    assert [c[0] for c in cng.llamadas].count("firma") == 4  # 1 + (falla + reintento) + falla sin reintento
    assert "no hubo una firma aceptada desde el reintento anterior" in caplog.text


def test_pin_rechazado_justo_despues_de_un_reintento_del_contenedor_fallido_no_se_reintenta(
    monkeypatch, material_prueba, caplog
):
    # la regla «nunca dos reintentos sin una firma aceptada en medio» vale entre ambos tipos,
    # aunque al PIN todavía le quede todo su tope
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(
        monkeypatch, respuestas=[0, NO_KEY_CONTAINER, NO_KEY_CONTAINER], respuestas_pin=[0, 0, 0, WRONG_CHV]
    )
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        _firmar_n(firmante, 1)
        with pytest.raises(dnie_cng.ErrorCNG) as perdido:
            firmante._firmar_resumen(b"\x02" * 32, "sha256")
        assert perdido.value.codigo == NO_KEY_CONTAINER
        with pytest.raises(dnie_cng.ErrorCNG) as rechazo:
            firmante._firmar_resumen(b"\x03" * 32, "sha256")
    assert rechazo.value.codigo == WRONG_CHV and not rechazo.value.pin_reintentado
    assert (sesion.reintentos_pin, sesion.reintentos_contenedor) == (0, 1)
    assert cng.pausas == [dnie_cng.PAUSA_REINTENTO_PIN]
    assert [c[0] for c in cng.llamadas].count("pin") == 4  # sin un segundo intento del PIN
    assert sesion._pin is None
    assert "no hubo una firma aceptada desde el reintento anterior" in caplog.text


def test_la_perdida_del_contenedor_no_tiene_tope_por_sesion(monkeypatch, material_prueba, caplog):
    # cada pérdida, separada de la anterior por una firma aceptada, se reintenta: más que el tope del PIN
    caplog.set_level(logging.DEBUG)
    perdidas = dnie_cng.MAX_REINTENTOS_PIN + 2
    cng = _NcryptFalso(monkeypatch, respuestas=[0] + [NO_KEY_CONTAINER, 0] * perdidas + [0])
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        assert _firmar_n(firmante, perdidas + 2) == [b"FIRM"] * (perdidas + 2)
    assert (sesion.firmas, sesion.fallidas) == (perdidas + 2, 0)
    assert (sesion.reintentos_pin, sesion.reintentos_contenedor) == (0, perdidas)
    assert len(cng.pausas) == perdidas
    assert f"(reintento {perdidas} del contenedor)" in caplog.text
    assert "tope" not in caplog.text and " de 3)" not in caplog.text
    assert f"0 reintento(s) del PIN y {perdidas} por pérdida del contenedor de la llave" in caplog.text


def test_el_tope_del_pin_no_frena_los_reintentos_del_contenedor(monkeypatch, material_prueba, caplog):
    # firma 1 aceptada; el PIN se rechaza y se recupera hasta agotar su tope; después el contenedor
    # se pierde dos veces y se recupera igual; un nuevo rechazo del PIN ya no se reintenta
    caplog.set_level(logging.DEBUG)
    tope = dnie_cng.MAX_REINTENTOS_PIN
    pines = [0] + [WRONG_CHV, 0] * tope + [0, 0] * 2 + [WRONG_CHV]
    firmas = [0] + [0] * tope + [NO_KEY_CONTAINER, 0] * 2
    cng = _NcryptFalso(monkeypatch, respuestas=firmas, respuestas_pin=pines)
    sesion = _sesion(material_prueba, PIN)
    with sesion as firmante:
        assert _firmar_n(firmante, 1 + tope + 2) == [b"FIRM"] * (1 + tope + 2)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\xff" * 32, "sha256")
    assert error.value.codigo == WRONG_CHV and not error.value.pin_reintentado
    assert error.value.pin_aceptado_antes == 1 + tope + 2
    assert (sesion.reintentos_pin, sesion.reintentos_contenedor) == (tope, 2)
    assert len(cng.pausas) == tope + 2
    assert "(reintento 2 del contenedor)" in caplog.text
    assert f"tope de {tope} reintento(s) del PIN" in caplog.text
    assert f"{tope} reintento(s) del PIN y 2 por pérdida del contenedor de la llave" in caplog.text


@pytest.mark.parametrize("modo", ["sin_pin", "cuadro_de_windows"])
def test_contenedor_perdido_con_el_pin_de_windows_no_se_reintenta(monkeypatch, material_prueba, modo):
    if modo == "sin_pin":
        cng = _NcryptFalso(monkeypatch, respuestas=[0, 0, NO_KEY_CONTAINER])
        sesion = _sesion(material_prueba, None)
    else:  # el DNIe exigió su cuadro: la sesión pasó al PIN de Windows por página
        cng = _NcryptFalso(monkeypatch, respuestas=[NTE_SILENT_CONTEXT, 0, 0, NO_KEY_CONTAINER])
        sesion = _sesion_con_aviso(material_prueba, PIN, [])
    with sesion as firmante:
        _firmar_n(firmante, 2)
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x03" * 32, "sha256")
    assert error.value.codigo == NO_KEY_CONTAINER
    assert cng.pausas == [] and sesion.reintentos_pin == sesion.reintentos_contenedor == 0


def test_error_cng_sin_datos_del_pin_por_omision():
    error = dnie_cng.ErrorCNG("NCryptSignHash falló (0x8010006B)", codigo=WRONG_CHV)
    assert error.pin_aceptado_antes == 0 and error.pin_reintentado is False


# --- DNIe que no acepta el PIN en silencio (DNIe 3.0): el cuadro de Windows en cada firma

NTE_SILENT_CONTEXT = 0x80090022
SILENCIOSO = dnie_cng._BCRYPT_PAD_PKCS1 | dnie_cng._NCRYPT_SILENT_FLAG
INTERACTIVO = dnie_cng._BCRYPT_PAD_PKCS1


def _sesion_con_aviso(material_prueba, pin, avisos):
    return dnie_cng.SesionFirma(
        dnie_cng.LlaveTarjeta("llave", 0, material_prueba[1]),
        hwnd=0x1234,
        pin=pin,
        al_pedir_pin_por_firma=lambda: avisos.append(True),
    )


def test_rechazo_silencioso_reintenta_la_misma_firma_con_el_cuadro_de_windows(monkeypatch, material_prueba, caplog):
    caplog.set_level(logging.DEBUG)
    cng = _NcryptFalso(monkeypatch, respuestas=[NTE_SILENT_CONTEXT])
    avisos = []
    sesion = _sesion_con_aviso(material_prueba, PIN, avisos)
    buffer = sesion._pin
    with sesion as firmante:
        assert not sesion.pin_por_firma
        assert firmante._firmar_resumen(b"\x01" * 32, "sha256") == b"FIRM"
        # la sesión pasa a pedir el PIN a Windows y borra el PIN de inmediato
        assert sesion.pin_por_firma
        assert sesion._pin is None
        assert ctypes.string_at(ctypes.addressof(buffer), ctypes.sizeof(buffer)) == bytes(ctypes.sizeof(buffer))
        # las firmas siguientes ya son con el cuadro de Windows, sin «SmartCardPin»
        assert firmante._firmar_resumen(b"\x02" * 32, "sha256") == b"FIRM"

    assert cng.llamadas == [
        ("HWND Handle", 201, 0),
        ("pin", 201, 0),
        ("tamaño", 201, SILENCIOSO),
        ("firma", 201, SILENCIOSO),
        ("HWND Handle", 201, 0),  # llave reabierta limpia, con la misma ventana
        ("tamaño", 201, INTERACTIVO),
        ("firma", 201, INTERACTIVO),
        ("tamaño", 201, INTERACTIVO),
        ("firma", 201, INTERACTIVO),
    ]
    # el reintento firma el mismo resumen: la tarjeta no llegó a tocarse
    assert cng.resumenes == [b"\x01" * 32, b"\x01" * 32, b"\x02" * 32]
    assert avisos == [True]  # se avisa una sola vez
    assert (sesion.firmas, sesion.fallidas) == (2, 0)
    assert "el DNIe exige su propio cuadro del PIN en cada firma" in caplog.text
    assert PIN not in caplog.text


def test_pin_por_firma_es_de_solo_lectura(monkeypatch, material_prueba):
    _NcryptFalso(monkeypatch)
    sesion = _sesion(material_prueba, PIN)
    with pytest.raises(AttributeError):
        sesion.pin_por_firma = True


def test_sin_rechazo_silencioso_todo_sigue_igual(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch)
    avisos = []
    sesion = _sesion_con_aviso(material_prueba, PIN, avisos)
    with sesion as firmante:
        for _ in range(3):
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
    assert not sesion.pin_por_firma and avisos == []
    assert [c for c in cng.llamadas if c[0] == "firma"] == [("firma", 201, SILENCIOSO)] * 3
    assert [c[0] for c in cng.llamadas].count("pin") == 3


def test_cancelar_el_cuadro_de_windows_tras_el_rechazo_silencioso(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, respuestas=[NTE_SILENT_CONTEXT, 0x8010006E])  # SCARD_W_CANCELLED_BY_USER
    sesion = _sesion_con_aviso(material_prueba, PIN, [])
    with sesion as firmante:
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
    assert error.value.codigo == 0x8010006E
    assert [c for c in cng.llamadas if c[0] == "firma"] == [("firma", 201, SILENCIOSO), ("firma", 201, INTERACTIVO)]
    assert sesion._pin is None


@pytest.mark.parametrize("codigo", [0x8010006B, 0x8010006C, 0x80090033])
def test_pin_incorrecto_en_el_cuadro_de_windows_detiene_la_sesion(monkeypatch, material_prueba, codigo):
    cng = _NcryptFalso(monkeypatch, respuestas=[NTE_SILENT_CONTEXT, codigo])
    sesion = _sesion_con_aviso(material_prueba, PIN, [])
    with sesion as firmante:
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
        assert error.value.codigo == codigo
        # detenida: la firma siguiente no toca la tarjeta
        with pytest.raises(dnie_cng.ErrorCNG) as otra:
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
        assert otra.value.codigo == codigo
    assert [c[0] for c in cng.llamadas].count("firma") == 2
    assert sesion.fallidas == 1


def test_un_segundo_rechazo_silencioso_no_se_reintenta(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, respuestas=[NTE_SILENT_CONTEXT, NTE_SILENT_CONTEXT])
    with _sesion_con_aviso(material_prueba, PIN, []) as firmante:
        with pytest.raises(dnie_cng.ErrorCNG) as error:
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
    assert error.value.codigo == NTE_SILENT_CONTEXT
    assert [c[0] for c in cng.llamadas].count("firma") == 2


def test_sin_pin_un_rechazo_silencioso_no_se_reintenta(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, respuestas=[NTE_SILENT_CONTEXT])
    avisos = []
    sesion = _sesion_con_aviso(material_prueba, None, avisos)
    with sesion as firmante:
        with pytest.raises(dnie_cng.ErrorCNG):
            firmante._firmar_resumen(b"\x00" * 32, "sha256")
    assert [c[0] for c in cng.llamadas].count("firma") == 1
    assert not sesion.pin_por_firma and avisos == []


def test_un_aviso_que_falla_no_impide_firmar(monkeypatch, material_prueba):
    _NcryptFalso(monkeypatch, respuestas=[NTE_SILENT_CONTEXT])

    def _aviso_roto():
        raise RuntimeError("sin interfaz")

    sesion = dnie_cng.SesionFirma(
        dnie_cng.LlaveTarjeta("llave", 0, material_prueba[1]), pin=PIN, al_pedir_pin_por_firma=_aviso_roto
    )
    with sesion as firmante:
        assert firmante._firmar_resumen(b"\x00" * 32, "sha256") == b"FIRM"
    assert sesion.pin_por_firma


def test_rechazo_silencioso_reabre_la_llave_sin_el_pin_antes_del_cuadro_de_windows(monkeypatch, material_prueba):
    cng = _NcryptFalso(monkeypatch, respuestas=[NTE_SILENT_CONTEXT])
    abiertas, liberadas = [], []
    monkeypatch.setattr(dnie_cng, "_abrir_llave", lambda proveedor, llave, flags=0: abiertas.append(1) or 200 + len(abiertas))
    monkeypatch.setattr(dnie_cng, "_FreeObject", lambda h: liberadas.append(int(h)) or 0)
    sesion = _sesion_con_aviso(material_prueba, PIN, [])
    with sesion as firmante:
        firmante._firmar_resumen(b"" * 32, "sha256")
        firmante._firmar_resumen(b"" * 32, "sha256")
        assert 201 in liberadas  # la llave que recibió el PIN se suelta antes del reintento
    # el reintento y las firmas siguientes usan la llave nueva (202), con su ventana asignada
    assert [h for (_, h, f) in cng.llamadas if f == INTERACTIVO] == [202, 202, 202, 202]
    assert ("HWND Handle", 202, 0) in cng.llamadas
    assert ("pin", 202, 0) not in cng.llamadas
    assert len(abiertas) == 2


# --- respaldo de firma enchufable (CNG o PKCS#11) --------------------------------


def test_el_firmante_de_sesion_delega_la_firma_en_su_respaldo(monkeypatch, material_prueba):
    monkeypatch.setattr(dnie_cng, "cadena_intermedia", lambda c: [])
    recibido = []

    class _Respaldo:
        def _firmar(self, firmante, resumen, algoritmo):
            recibido.append((firmante, resumen, algoritmo))
            return b"FIRMA"

    respaldo = _Respaldo()
    firmante = dnie_cng.FirmanteDeSesion(dnie_cng.LlaveTarjeta("llave", 0, material_prueba[1]), None, respaldo)
    assert asyncio.run(firmante.async_sign_raw(b"datos", "sha256")) == b"FIRMA"
    assert recibido == [(firmante, hashlib.sha256(b"datos").digest(), "sha256")]
    assert firmante.sesion is respaldo
