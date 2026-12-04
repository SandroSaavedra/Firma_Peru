"""
Comprobaciones estáticas de la interfaz (ui/index.html y ui/app.js): se
revisan los identificadores y los controles. Solo el escenario de los motivos
por página ejecuta, con node, algunas funciones de app.js (sin DOM).
"""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

UI = Path(__file__).resolve().parent.parent / "ui"


def _html() -> str:
    return (UI / "index.html").read_text(encoding="utf-8")


def _js() -> str:
    return (UI / "app.js").read_text(encoding="utf-8")


def _ids_html() -> set[str]:
    return set(re.findall(r'\bid="([^"]+)"', _html()))


def test_cada_id_usado_en_app_js_existe_en_index_html():
    usados = set(re.findall(r'\$\("([^"]+)"\)', _js()))
    assert usados and usados <= _ids_html(), usados - _ids_html()


def test_el_tema_claro_es_el_predeterminado_sin_seguir_al_sistema():
    # La página arranca en claro (sin parpadeo oscuro) y solo una elección
    # guardada de «oscuro» la cambia; el tema de Windows ya no decide.
    assert re.search(r'<html[^>]*\bdata-theme="light"', _html())
    js = _js()
    inicio = js.index("function iniciarTema()")
    cuerpo = js[inicio : js.index("\n}\n", inicio)]
    assert 'guardado === "dark" ? "dark" : "light"' in cuerpo
    assert "prefers-color-scheme" not in cuerpo


def test_el_logo_se_muestra_pero_no_se_puede_cambiar():
    ids = _ids_html()
    assert {"campo-logo", "logo-vista", "logo-img", "logo-vacio", "sello-logo"} <= ids
    assert "btn-logo" not in ids and "btn-logo-texto" not in ids and "btn-quitar-logo" not in ids
    html, js = _html(), _js()
    for texto in ("Elegir logo", "Cambiar logo", "Quitar logo"):
        assert texto not in html and texto not in js
    assert "elegir_logo" not in js and "quitar_logo" not in js


def test_la_imagen_de_visto_bueno_se_puede_elegir_y_quitar():
    assert {"btn-imagen-vb", "btn-imagen-vb-texto", "btn-quitar-imagen-vb", "imagen-vb-img"} <= _ids_html()


def test_ya_no_existe_el_interruptor_de_posicion_propia():
    html, js = _html(), _js()
    assert "chk-posicion-propia" not in html and "campo-posicion-propia" not in html
    assert "Posición propia para este documento" not in html
    assert "chkPosicionPropia" not in js and "campoPosicionPropia" not in js


def _boton(html: str, id_: str) -> str:
    boton = re.search(rf'<button[^>]*\bid="{id_}"[^>]*>(.*?)</button>', html, re.S)
    assert boton, f"falta el botón {id_}"
    return boton.group(1).strip()


def test_boton_aplicar_a_todos_los_documentos_existe_y_esta_conectado():
    html, js = _html(), _js()
    assert _boton(html, "btn-posicion-todos") == "Aplicar a todos los documentos"
    assert '$("btn-posicion-todos")' in js
    assert re.search(r"el\.btnPosicionTodos\.addEventListener\(\s*\"click\"", js)


def test_boton_aplicar_a_todas_las_paginas_existe_y_esta_conectado():
    html, js = _html(), _js()
    assert _boton(html, "btn-posicion-paginas") == "Aplicar a todas las páginas"
    assert '$("btn-posicion-paginas")' in js
    assert re.search(r"el\.btnPosicionPaginas\.addEventListener\(\s*\"click\"", js)
    # Ambos botones se desactivan mientras se firma o sin documento abierto.
    cuerpo = re.search(r"function actualizarBotonFirmar\(\) \{(.*?)\n\}", js, re.S).group(1)
    assert "el.btnPosicionPaginas.disabled" in cuerpo and "el.btnPosicionTodos.disabled" in cuerpo


def test_ya_no_existe_el_texto_aplicar_esta_posicion_a_todos():
    html, js = _html(), _js()
    assert "Aplicar esta posición a todos" not in html and "Aplicar esta posición a todos" not in js


def test_posiciones_por_pagina_se_envian_a_python_en_ambas_firmas():
    js = _js()
    lote = re.search(r"function ajustesParaPython\(\) \{(.*?)\n\}", js, re.S).group(1)
    assert "posiciones_paginas" in lote
    uno = re.search(r"async function firmar\(\) \{(.*?)\n\}", js, re.S).group(1)
    assert "posiciones_paginas" in uno


def test_mover_el_sello_solo_cambia_la_posicion_del_documento_abierto():
    js = _js()
    cuerpo = re.search(r"function confirmarCaja\(\) \{(.*?)\n\}", js, re.S)
    assert cuerpo, "falta confirmarCaja"
    assert "estado.caja" not in cuerpo.group(1)
    assert "guardarPreferencia" not in cuerpo.group(1)
    assert "ajusteEditable()" in cuerpo.group(1)


def test_mover_el_sello_solo_cambia_la_posicion_de_la_pagina_a_la_vista():
    js = _js()
    cuerpo = re.search(r"function confirmarCaja\(\) \{(.*?)\n\}", js, re.S).group(1)
    assert "cajasPaginas" in cuerpo and "estado.pagina" in cuerpo
    assert ".caja =" not in cuerpo  # la posición del documento no cambia


# --- registro de diagnóstico ----------------------------------------------------


def test_enlace_abrir_registro_existe_y_esta_conectado():
    html, js = _html(), _js()
    assert _boton(html, "btn-abrir-registro") == "Abrir registro de diagnóstico"
    assert '$("btn-abrir-registro")' in js
    assert re.search(r"el\.btnAbrirRegistro\.addEventListener\(\s*\"click\",\s*abrirRegistro", js)
    cuerpo = re.search(r"async function abrirRegistro\(\) \{(.*?)\n\}", js, re.S).group(1)
    assert 'llamar("abrir_carpeta_registros")' in cuerpo


def test_los_dialogos_de_error_ofrecen_abrir_registro():
    js = _js()
    assert re.search(r'const ACCION_ABRIR_REGISTRO = \{ texto: "Abrir registro", icono: "\w+", accion: abrirRegistro \}', js)
    uno = re.search(r"async function firmar\(\) \{(.*?)\n\}", js, re.S).group(1)
    lote = re.search(r"async function firmarLote\(\) \{(.*?)\n\}", js, re.S).group(1)
    resumen = re.search(r"function mostrarResumenLote\(r\) \{(.*?)\n\}", js, re.S).group(1)
    for cuerpo in (uno, lote, resumen):
        assert "ACCION_ABRIR_REGISTRO" in cuerpo


def test_la_interfaz_envia_eventos_al_registro_sin_romperse():
    js = _js()
    cuerpo = re.search(r"function registrar\(nivel, mensaje\) \{(.*?)\n\}", js, re.S).group(1)
    assert "registrar_evento" in cuerpo and "try" in cuerpo and "catch" in cuerpo
    # Clic en Firmar con el modo del plan.
    uno = re.search(r"async function firmar\(\) \{(.*?)\n\}", js, re.S).group(1)
    assert re.search(r'registrar\("info", `Clic en Firmar', uno)
    # Botón desactivado: solo cuando cambia el motivo.
    boton = re.search(r"function actualizarBotonFirmar\(\) \{(.*?)\n\}", js, re.S).group(1)
    assert "motivoBotonDesactivado(plan)" in boton and "ultimoMotivoBloqueo" in boton
    motivos = re.search(r"function motivoBotonDesactivado\(plan\) \{(.*?)\n\}", js, re.S).group(1)
    for texto in ("estado.firmando", "!estado.info", "docmdp === 1", "actualYaFirmado()"):
        assert texto in motivos
    # Cada diálogo de error queda registrado con su mensaje.
    dialogo = re.search(r"function mostrarDialogo\(.*?\) \{(.*?)\n\}", js, re.S).group(1)
    assert re.search(r'tipo === "error"\) registrar\("error"', dialogo)


# --- firma real en cada página (un solo PIN) ---------------------------------


def _funcion(js: str, firma: str) -> str:
    cuerpo = re.search(rf"{re.escape(firma)} \{{(.*?)\n\}}", js, re.S)
    assert cuerpo, f"falta {firma}"
    return cuerpo.group(1)


def test_tercera_opcion_firma_real_en_cada_pagina():
    html = _html()
    assert re.search(
        r'<input type="radio" name="paginas" value="cada_pagina"[^>]*><span>Firma real en cada página</span>', html
    )
    assert "Una firma digital por página; pide el PIN una sola vez." in html
    js = _js()
    assert '"cada_pagina"' in js
    # el aviso corto se muestra solo con esa opción
    assert '$("txt-paginas-ayuda")' in js and 'id="txt-paginas-ayuda"' in html


def test_dialogo_del_pin_es_un_campo_de_contrasena():
    html, js = _html(), _js()
    campo = re.search(r'<input[^>]*\bid="inp-pin"[^>]*>', html)
    assert campo, "falta el campo del PIN"
    assert 'type="password"' in campo.group(0) and 'autocomplete="off"' in campo.group(0)
    assert {"dialogo-pin", "inp-pin"} <= _ids_html()
    # Enter confirma; Cancelar / Escape cierran; el campo se vacía siempre.
    assert re.search(r'el\.inpPin\.addEventListener\(\s*"keydown".{0,200}?"Enter".{0,200}?aceptarPin\(\)', js, re.S)
    assert 'el.inpPin.value = ""' in _funcion(js, "function cerrarDialogo()")
    assert 'el.inpPin.value = ""' in _funcion(js, "function aceptarPin()")


def test_el_pin_no_se_guarda_en_la_interfaz():
    js = _js()
    assert not re.search(r"estado\.pin\b", js)
    assert not re.search(r"guardarPreferencia\([^)]*pin", js, re.I)
    assert not re.search(r"registrar\([^)]*\bpin\b[^)]*\)", _funcion(js, "async function firmar()"))
    # el PIN solo viaja dentro de la llamada a Python, con «cada_pagina»
    assert re.search(r'llamar\("firmar", pin === null \? opciones : \{ \.\.\.opciones, pin \}\)', js)
    assert re.search(r'llamar\("firmar_lote", pin === null \? opciones : \{ \.\.\.opciones, pin \}\)', js)


def test_el_pin_se_pide_una_vez_por_documento_o_por_lote():
    js = _js()
    for firma in ("async function firmar()", "async function firmarLote()"):
        cuerpo = _funcion(js, firma)
        assert cuerpo.count("pedirPin(") == 1, firma
        assert '"cada_pagina"' in cuerpo, firma


def test_avance_por_pagina_con_cancelar():
    js = _js()
    assert 'evento.evento === "paginas"' in _funcion(js, "function progresoLote(evento)")
    assert "Firmando página ${" in js
    dialogo = _funcion(js, "function mostrarDialogoLote()")
    assert "Cancelar" in dialogo and "cancelarLote" in dialogo
    assert 'llamar("cancelar_lote")' in js


def test_boton_info_muestra_version_y_registro():
    html, js = _html(), _js()
    assert re.search(r'<button[^>]*\bid="btn-info"[^>]*aria-label="Acerca de Firma Perú"', html)
    assert '<use href="#i-info"/>' in _boton(html, "btn-info")
    assert '$("btn-info")' in js
    assert re.search(r"el\.btnInfo\.addEventListener\(\s*\"click\",\s*mostrarInfo", js)
    cuerpo = re.search(r"async function mostrarInfo\(\) \{(.*?)\n\}", js, re.S).group(1)
    assert 'llamar("info_app")' in cuerpo
    assert "ACCION_ABRIR_REGISTRO" in cuerpo
    assert 'tipo: "info"' in cuerpo


def test_firma_real_en_cada_pagina_es_fija_y_las_demas_estan_bloqueadas():
    html, js = _html(), _js()
    # la opción nueva va primero, marcada por defecto
    radios = re.findall(r'<input type="radio" name="paginas" value="(\w+)"([^>]*)>', html)
    assert [v for v, _ in radios] == ["cada_pagina", "todas", "ultima"]
    attrs = dict(radios)
    assert "checked" in attrs["cada_pagina"] and "disabled" not in attrs["cada_pagina"]
    for valor in ("todas", "ultima"):
        assert "disabled" in attrs[valor] and "checked" not in attrs[valor]
        bloque = re.search(rf'<label[^>]*>\s*<input type="radio" name="paginas" value="{valor}".*?</label>', html, re.S).group(0)
        assert 'class="bloqueado"' in bloque and "#i-candado" in bloque
    # ninguna preferencia guardada ni documento certificado la cambia ni desbloquea las otras
    assert 'return MODO_PAGINAS;' in _funcion(js, "function opcionPaginasPreferida(soloCampo)")
    assert 'const MODO_PAGINAS = "cada_pagina";' in js
    assert 'value="todas"]\').disabled = ' not in js and "radioTodas.disabled" not in js
    # el texto del PIN dice quién lo pide
    assert 'id="txt-ayuda-pin"' in html and '$("txt-ayuda-pin")' in js
    assert "el.txtAyudaPin" in _funcion(js, "function actualizarAyudaPaginas()")


def test_aviso_de_pin_en_cada_pagina_esta_conectado():
    js = _js()
    nota = "Este DNIe pide el PIN en cada página: ingréselo en la ventana de Windows."
    assert f'const NOTA_PIN_POR_PAGINA = "{nota}";' in js
    # el evento de Python cambia la nota del diálogo de avance
    assert 'evento.evento === "pin_por_pagina"' in js
    assert re.search(r"el\.dialogoNota\.textContent\s*=\s*NOTA_PIN_POR_PAGINA", js)
    # y el diálogo del lote la conserva si se vuelve a dibujar
    assert re.search(r"pinPorPagina\s*\?\s*NOTA_PIN_POR_PAGINA", js)


# --- firma real en cada página por partes ---------------------------------------


def test_avance_por_partes_muestra_la_parte_y_la_pagina():
    js = _js()
    texto = _funcion(js, "function textoPaginas(l)")
    assert "Parte ${p.parte} de ${p.partes} · ${pagina}" in texto and "Firmando página ${" in texto
    cuerpo = _funcion(js, "function progresoLote(evento)")
    assert "parte: evento.parte" in cuerpo and "partes: evento.partes" in cuerpo


def test_documento_firmado_largo_se_rechaza_antes_de_pedir_el_pin():
    cuerpo = _funcion(_js(), "async function firmar()")
    rechazo = cuerpo.index("estado.info.no_dividir")
    assert rechazo < cuerpo.index("pedirPin(")
    assert re.search(r'titulo: "No se puede firmar",\s*texto: estado\.info\.no_dividir', cuerpo)


def test_resultado_por_partes_muestra_la_carpeta_y_abrir_carpeta():
    js = _js()
    cuerpo = _funcion(js, "async function firmar()")
    assert "r.partes.length" in cuerpo and "ruta: r.carpeta" in cuerpo
    assert re.search(r'texto: "Abrir carpeta", icono: "carpeta", primario: true, accion: \(\) => mostrarEnCarpeta\(r\.partes\[0\]\)', cuerpo)
    # En el lote, un documento dividido cuenta como uno, con su número de partes.
    resumen = _funcion(js, "function mostrarResumenLote(r)")
    assert "f.partes" in resumen and '"partes"' in resumen


# --- motivo de cada página («Firma real en cada página») ----------------------
# Un solo control, el «Motivo» del panel, que funciona como la posición del
# sello: cambia solo la página a la vista; «Aplicar a todas las páginas» y
# «Aplicar a todos los documentos» lo extienden.


def test_el_motivo_se_elige_solo_en_el_panel():
    html, js = _html(), _js()
    # Ya no hay «Motivo de esta página» sobre la vista previa.
    assert 'id="motivo-pagina"' not in html and 'id="sel-motivo-pagina"' not in html
    assert "Motivo de esta página" not in html
    assert "sel-motivo-pagina" not in js and "selMotivoPagina" not in js and "motivoPagina" not in js
    assert re.search(r'el\.selMotivo\.addEventListener\(\s*"change",\s*cambiarMotivoDelPanel\)', js)
    # La ayuda del panel explica que afecta solo a la página a la vista.
    campo = re.search(r'<label class="etiqueta" for="sel-motivo">Motivo</label>(.*?)</div>', html, re.S)
    assert campo, "falta el campo «Motivo» del panel"
    assert "página a la vista" in campo.group(1) and "Aplicar a todas las páginas" in campo.group(1)


def test_el_panel_muestra_el_motivo_de_la_pagina_a_la_vista():
    js = _js()
    cuerpo = _funcion(js, "function actualizarMotivoPanel()")
    assert "MODO_PAGINAS" in cuerpo and "motivoDePagina(estado.pagina)" in cuerpo and "el.selMotivo.value" in cuerpo
    controles = _funcion(js, "function actualizarControles()")
    assert "actualizarMotivoPanel()" in controles and "actualizarVistaPrevia()" in controles


def test_la_vista_previa_muestra_el_motivo_de_la_pagina_a_la_vista():
    assert "motivo: motivoDePagina(estado.pagina)" in _funcion(_js(), "function textoSello()")


def test_los_botones_de_aplicar_llevan_la_posicion_y_el_motivo():
    html = _html()
    for id_ in ("btn-posicion-paginas", "btn-posicion-todos"):
        boton = re.search(rf'<button[^>]*\bid="{id_}"[^>]*>', html, re.S)
        assert boton and "motivo" in boton.group(0), f"{id_}: el título no menciona el motivo"


def test_motivos_por_pagina_se_envian_a_python_en_ambas_firmas():
    js = _js()
    uno = _funcion(js, "async function firmar()")
    assert "motivo: motivoDelDocumento(ajuste)" in uno
    assert re.search(
        r"motivos_paginas: paginas === MODO_PAGINAS \? motivosPaginasParaPython\(ajuste, motivoDelDocumento\(ajuste\)\) : \{\}",
        uno,
    )
    lote = _funcion(js, "function ajustesParaPython()")
    assert "motivosPaginasParaPython(a, motivoComun()" in lote


def test_la_cola_marca_los_documentos_con_motivo_propio():
    assert re.search(r'tieneMotivoPropio\(ajuste\)\) meta\.push\("motivo propio"\)', _funcion(_js(), "function filaCola(item)"))


def test_cambiar_el_tipo_quita_los_motivos_propios():
    cuerpo = _funcion(_js(), "function aplicarTipo(tipo, { cambiarCaja = false, guardar = false } = {})")
    assert re.search(r"if \(anterior !== tipo\) \{.{0,80}?depurarMotivos\(true\)", cuerpo, re.S)


def _fuente_funcion(js: str, nombre: str) -> str:
    fuente = re.search(rf"^(?:async )?function {nombre}\(.*?^\}}", js, re.S | re.M)
    assert fuente, f"falta {nombre}"
    return fuente.group(0)


# Funciones de app.js que se ejecutan tal cual con node; lo demás (DOM, dibujo) son stubs.
_FUNCIONES_MOTIVO = (
    "ajusteActual", "ajusteEditable", "tieneCajasPaginas", "tieneMotivosPaginas", "tieneMotivoPropio", "ajusteVacio",
    "limpiarAjuste", "motivoComun", "motivoGuardadoDelDocumento", "motivoDelDocumento", "motivoDePagina",
    "actualizarMotivoPanel", "cambiarMotivoDelPanel", "depurarMotivos", "aplicarATodasLasPaginas",
    "aplicarPosicionATodos", "posicionesPaginasParaPython", "motivosPaginasParaPython", "ajustesParaPython",
    "fijarMotivoDePaginas", "actualizarRangoMotivo", "paginasDeRango", "mostrarMensajeRango", "aplicarMotivoARango",
    "parteDeExpediente", "expedienteActual", "hojasDelExpediente", "aplicarMotivoAlExpediente",
)

# Dobles comunes a los escenarios del motivo: DOM, dibujo y registro.
_DOBLES_MOTIVO = r"""
const MODO_PAGINAS = "cada_pagina";
const AUTOR = "Soy el autor del documento";
const CONFORMIDAD = "En señal de conformidad";
const registros = [];
const registrar = (nivel, mensaje) => registros.push(mensaje);
const noop = () => {};
const actualizarVistaPrevia = noop, renderizarCola = noop, actualizarMarcasPropias = noop,
  actualizarMarcaPropia = noop, posicionarSello = noop, actualizarMarcas = noop, aviso = noop, guardarPreferencia = noop;
const cajaVisible = () => ({ x: 0.5, y: 0.1 });
let modo = MODO_PAGINAS;
const opcionPaginas = () => modo;
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;
const clasesMensaje = {};
const el = {
  selMotivo: { value: AUTOR, title: "", classList: { toggle: noop } },
  miniaturas: { querySelector: () => null },
  campoMotivoRango: { hidden: true },
  txtMotivoPaginas: { value: "", disabled: false, placeholder: "" },
  btnMotivoRango: { disabled: false, title: "" },
  txtMotivoRangoMensaje: { textContent: "", hidden: true, classList: { toggle: (c, v) => { clasesMensaje[c] = v; } } },
  txtMotivoRangoAyuda: { textContent: "", hidden: true },
};
const estado = {
  ajustes: {}, actualId: null, pagina: 1, total: 5, tipo: "firma", firmando: false, info: null, caja: { x: 0, y: 0 },
  motivo: null, motivos: { firma: [AUTOR, CONFORMIDAD], visto_bueno: ["Doy V° B°"] },
  cola: [{ id: "a", paginas: 5 }, { id: "b", paginas: 3 }],
};
const copia = (v) => JSON.parse(JSON.stringify(v));
const elegir = (motivo) => { el.selMotivo.value = motivo; cambiarMotivoDelPanel(); };
const ir = (n) => { estado.pagina = n; actualizarMotivoPanel(); return el.selMotivo.value; };
const uno = () => ({ motivo: motivoDelDocumento(ajusteActual()), motivos_paginas: motivosPaginasParaPython(ajusteActual(), motivoDelDocumento(ajusteActual())) });
__FUNCIONES__
"""

_ESCENARIO_MOTIVO = _DOBLES_MOTIVO + r"""
const r = {};
// Sin documento abierto: el panel es el motivo común.
elegir(CONFORMIDAD);
r.comunSinDocumento = motivoComun();
r.ajustesSinDocumento = copia(estado.ajustes);
elegir(AUTOR);
// Con el documento «a» abierto, en la página 3: solo cambia esa página.
estado.actualId = "a"; estado.info = {};
ir(3);
elegir(CONFORMIDAD);
r.trasElegir = copia(estado.ajustes);
r.comunTrasElegir = motivoComun();
r.panelPagina1 = ir(1);
r.panelPagina3 = ir(3);
r.unoTrasElegir = copia(uno());
r.loteTrasElegir = copia(ajustesParaPython());
// Volver al motivo del documento quita la entrada (y el ajuste vacío).
elegir(AUTOR);
r.trasVolver = copia(estado.ajustes);
// El flujo del usuario: en la página 2 elige «conformidad» y lo aplica a todas
// las páginas; luego la página 4 vuelve a «autor» sin tocar las demás.
ir(2);
elegir(CONFORMIDAD);
aplicarATodasLasPaginas();
r.trasTodasLasPaginas = copia(estado.ajustes);
ir(4);
elegir(AUTOR);
r.trasPagina4 = copia(estado.ajustes);
r.paginas = [1, 2, 3, 4, 5].map((n) => motivoDePagina(n));
r.unoFlujo = copia(uno());
estado.ajustes.b = { motivosPaginas: { 0: CONFORMIDAD } };
r.loteFlujo = copia(ajustesParaPython());
// «Aplicar a todos los documentos» desde la página 1 («conformidad»): pasa a ser el
// común y nadie conserva motivos propios; «Página actual» se mantiene.
estado.ajustes.b = { pagina: 0, motivosPaginas: { 0: AUTOR } };
ir(1);
aplicarPosicionATodos();
r.trasTodos = copia(estado.ajustes);
r.comunTrasTodos = motivoComun();
r.loteTrasTodos = copia(ajustesParaPython());
// Un motivo del documento igual al nuevo común sobra.
estado.ajustes.a = { motivo: AUTOR };
estado.actualId = null; estado.info = null;
elegir(AUTOR);
r.trasComun = copia(estado.ajustes);
// Sin «cada_pagina» el panel sigue siendo el motivo común: no crea motivos por página.
estado.actualId = "a"; estado.info = {}; modo = "todas";
estado.ajustes.a = { motivosPaginas: { 0: CONFORMIDAD } };
ir(1);
r.panelSinModo = el.selMotivo.value;
estado.ajustes.a = { pagina: 0 };
elegir(CONFORMIDAD);
r.comunSinModo = motivoComun();
r.ajustesSinModo = copia(estado.ajustes);
modo = MODO_PAGINAS;
// Cambiar de tipo los quita todos; «Página actual» se mantiene.
estado.ajustes.a = { pagina: 0, motivo: AUTOR, motivosPaginas: { 4: CONFORMIDAD } };
r.quitadosTipo = depurarMotivos(true);
r.trasTipo = copia(estado.ajustes);
r.registros = registros;
console.log(JSON.stringify(r));
"""


def _correr_escenario_motivo(escenario: str) -> dict:
    js = _js()
    funciones = "\n".join(_fuente_funcion(js, nombre) for nombre in _FUNCIONES_MOTIVO)
    salida = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-"],
        input=escenario.replace("__FUNCIONES__", funciones), capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert salida.returncode == 0, salida.stderr
    return json.loads(salida.stdout)


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not on PATH")
def test_el_motivo_del_panel_funciona_como_la_posicion_del_sello():
    r = _correr_escenario_motivo(_ESCENARIO_MOTIVO)
    autor, conformidad = "Soy el autor del documento", "En señal de conformidad"
    caja = {"x": 0.5, "y": 0.1}
    # Sin documento abierto, el panel cambia el motivo común.
    assert r["comunSinDocumento"] == conformidad and r["ajustesSinDocumento"] == {}
    # Con un documento, solo cambia la página a la vista; el común sigue igual.
    assert r["trasElegir"] == {"a": {"motivosPaginas": {"2": conformidad}}}
    assert r["comunTrasElegir"] == autor
    # Al navegar, el panel muestra el motivo de cada página.
    assert r["panelPagina1"] == autor and r["panelPagina3"] == conformidad
    assert r["unoTrasElegir"] == {"motivo": autor, "motivos_paginas": {"2": conformidad}}
    assert r["loteTrasElegir"] == {"a": {"motivos_paginas": {"2": conformidad}}}
    assert r["trasVolver"] == {}
    # «Aplicar a todas las páginas» lleva la posición y el motivo al documento.
    assert r["trasTodasLasPaginas"] == {"a": {"caja": caja, "motivo": conformidad}}
    assert r["trasPagina4"] == {"a": {"caja": caja, "motivo": conformidad, "motivosPaginas": {"3": autor}}}
    assert r["paginas"] == [conformidad, conformidad, conformidad, autor, conformidad]
    # Un documento: su motivo y las páginas que difieren.
    assert r["unoFlujo"] == {"motivo": conformidad, "motivos_paginas": {"3": autor}}
    # Lote (un solo motivo común): cada página que difiere del común.
    assert r["loteFlujo"] == {
        "a": {"caja": caja, "motivos_paginas": {"0": conformidad, "1": conformidad, "2": conformidad, "4": conformidad}},
        "b": {"motivos_paginas": {"0": conformidad}},
    }
    # «Aplicar a todos los documentos» deja ese motivo como común y quita los propios.
    assert r["trasTodos"] == {"b": {"pagina": 0}}
    assert r["comunTrasTodos"] == conformidad
    assert r["loteTrasTodos"] == {"b": {"pagina_firma": 0}}
    assert r["trasComun"] == {"b": {"pagina": 0}}
    # Sin «cada_pagina»: el panel muestra y cambia el común, sin motivos por página.
    assert r["panelSinModo"] == autor
    assert r["comunSinModo"] == conformidad and r["ajustesSinModo"] == {"a": {"pagina": 0}, "b": {"pagina": 0}}
    # Cambiar de tipo quita el motivo del documento y los de cada página.
    assert r["quitadosTipo"] == 2 and r["trasTipo"] == {"a": {"pagina": 0}, "b": {"pagina": 0}}
    # El registro dice páginas y cuántas, nunca el motivo.
    assert any("página 3" in m for m in r["registros"])
    assert not any("conformidad" in m or "autor" in m for m in r["registros"])


# «Aplicar motivo» a un rango de páginas: el motivo del panel pasa a las páginas
# escritas en «Páginas», como si se eligiera a mano en cada una.


def test_el_rango_de_paginas_del_motivo_esta_en_el_panel_y_conectado():
    html, js = _html(), _js()
    campo = re.search(r'<div class="motivo-rango" id="campo-motivo-rango" hidden>(.*?)</p>\s*</div>', html, re.S)
    assert campo, "falta la fila «Páginas» / «Aplicar motivo» bajo el «Motivo» del panel"
    fila = campo.group(1)
    assert re.search(r'<label[^>]*for="txt-motivo-paginas"[^>]*>Páginas</label>', fila)
    assert re.search(r'<input id="txt-motivo-paginas" type="text"[^>]*placeholder="Ej\.: 3-7, 10"', fila)
    assert re.search(r'<button[^>]*id="btn-motivo-rango"[^>]*>Aplicar motivo</button>', fila)
    assert 'id="txt-motivo-rango-mensaje"' in fila and 'aria-live="polite"' in fila
    # Va justo después del «Motivo» del panel, antes de «Lugar».
    assert html.index('id="sel-motivo"') < html.index('id="campo-motivo-rango"') < html.index('id="txt-lugar"')
    assert re.search(r'el\.btnMotivoRango\.addEventListener\(\s*"click",\s*aplicarMotivoARango\)', js)
    enter = re.search(r'el\.txtMotivoPaginas\.addEventListener\(\s*"keydown",(.*?)\}\);', js, re.S)
    assert enter and 'e.key === "Enter"' in enter.group(1) and "aplicarMotivoARango()" in enter.group(1)
    # Visible y activo como el «Motivo»: se actualiza con el panel y al firmar.
    assert "actualizarRangoMotivo()" in _funcion(js, "function actualizarMotivoPanel()")
    assert "actualizarRangoMotivo()" in _funcion(js, "function actualizarBotonFirmar()")


_ESCENARIO_RANGO = _DOBLES_MOTIVO + r"""
const REVISADO = "He revisado el documento";
estado.motivos.firma.push(REVISADO);
estado.cola = [{ id: "a", paginas: 30 }, { id: "b", paginas: 3 }];
const r = {};
const aplicar = (texto) => {
  el.txtMotivoPaginas.value = texto;
  aplicarMotivoARango();
  return { mensaje: el.txtMotivoRangoMensaje.textContent, visible: !el.txtMotivoRangoMensaje.hidden, error: Boolean(clasesMensaje.error) };
};
// Lectura del rango.
r.rangos = {
  espacios: paginasDeRango(" 3 - 5 ,1, 4,3", 10),
  uno: paginasDeRango("7", 7),
  invertido: paginasDeRango("5-3", 30),
  cero: paginasDeRango("0", 30),
  fuera: paginasDeRango("31", 30),
  texto: paginasDeRango("abc", 30),
  vacio: paginasDeRango("  ", 30),
  comaDeMas: paginasDeRango("3,,5", 30),
  incompleto: paginasDeRango("3-", 30),
};
// Sin documento abierto la fila no se ve y no hace nada.
actualizarMotivoPanel();
r.ocultaSinDocumento = el.campoMotivoRango.hidden;
el.txtMotivoPaginas.value = "1-2"; aplicarMotivoARango();
r.ajustesSinDocumento = copia(estado.ajustes);
// Documento «a» de 30 páginas en «cada_pagina»: se ve y está activa.
estado.actualId = "a"; estado.info = {}; estado.total = 30;
ir(3); elegir(REVISADO);   // página 3: propia, fuera del rango
ir(15); elegir(REVISADO);  // página 15: propia, dentro del rango
r.visibleConDocumento = !el.campoMotivoRango.hidden && !el.txtMotivoPaginas.disabled && !el.btnMotivoRango.disabled;
// En la página 10 elige «conformidad» y la aplica a «10-20, 25».
ir(10); elegir(CONFORMIDAD);
registros.length = 0;
r.aplicado = aplicar("10-20, 25");
r.campoTrasAplicar = el.txtMotivoPaginas.value;
r.trasRango = copia(estado.ajustes);
r.paginas = Array.from({ length: 30 }, (_, i) => motivoDePagina(i + 1));
r.unoTrasRango = copia(uno());
r.loteTrasRango = copia(ajustesParaPython());
r.registrosRango = registros.slice();
// Entradas inválidas: mensaje y nada cambia.
r.invalidos = {};
for (const texto of ["5-3", "0", "31", "abc", ""]) {
  const antes = JSON.stringify(estado.ajustes);
  r.invalidos[texto] = { ...aplicar(texto), sinCambios: JSON.stringify(estado.ajustes) === antes };
}
// El motivo del documento quita el propio de esas páginas (como a mano).
ir(1);
r.aplicadoDocumento = aplicar("10-12, 15");
r.trasMotivoDocumento = copia(estado.ajustes.a.motivosPaginas);
// Todo vuelve al motivo del documento: el ajuste vacío sobra.
ir(1);
aplicar("1-30");
r.trasTodoDocumento = copia(estado.ajustes);
// Mientras se firma, desactivada y sin efecto.
estado.firmando = true;
actualizarRangoMotivo();
r.desactivadaFirmando = el.txtMotivoPaginas.disabled && el.btnMotivoRango.disabled;
el.selMotivo.value = CONFORMIDAD; el.txtMotivoPaginas.value = "1"; aplicarMotivoARango();
r.ajustesFirmando = copia(estado.ajustes);
estado.firmando = false;
// Sin «cada_pagina» la fila no se ve y no hace nada.
modo = "todas";
actualizarMotivoPanel();
r.ocultaSinModo = el.campoMotivoRango.hidden;
el.selMotivo.value = CONFORMIDAD; el.txtMotivoPaginas.value = "1"; aplicarMotivoARango();
r.ajustesSinModo = copia(estado.ajustes);
r.registros = registros;
console.log(JSON.stringify(r));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not on PATH")
def test_aplicar_motivo_a_un_rango_de_paginas():
    r = _correr_escenario_motivo(_ESCENARIO_RANGO)
    autor, conformidad, revisado = "Soy el autor del documento", "En señal de conformidad", "He revisado el documento"
    # Lectura: números y rangos desde 1, con espacios; índices desde 0, ordenados y sin repetir.
    assert r["rangos"]["espacios"] == {"indices": [0, 2, 3, 4]}
    assert r["rangos"]["uno"] == {"indices": [6]}
    for clave in ("invertido", "cero", "fuera", "texto", "vacio", "comaDeMas", "incompleto"):
        assert set(r["rangos"][clave]) == {"error"} and r["rangos"][clave]["error"], clave
    # Sin documento abierto no se ve ni cambia nada.
    assert r["ocultaSinDocumento"] is True and r["ajustesSinDocumento"] == {}
    assert r["visibleConDocumento"] is True
    # «10-20, 25» con «conformidad»: exactamente las páginas 10..20 y 25; la 3 conserva la suya.
    rango = {str(i): conformidad for i in [*range(9, 20), 24]}
    assert r["trasRango"] == {"a": {"motivosPaginas": {"2": revisado, **rango}}}
    esperadas = [autor] * 30
    esperadas[2] = revisado
    for i in [*range(9, 20), 24]:
        esperadas[i] = conformidad
    assert r["paginas"] == esperadas
    # La firma lleva esas páginas (un documento y lote).
    assert r["unoTrasRango"] == {"motivo": autor, "motivos_paginas": {"2": revisado, **rango}}
    assert r["loteTrasRango"] == {"a": {"motivos_paginas": {"2": revisado, **rango}}}
    assert r["aplicado"] == {"mensaje": "Motivo aplicado a 12 páginas.", "visible": True, "error": False}
    assert r["campoTrasAplicar"] == "10-20, 25"
    # El registro dice cuántas páginas, nunca el motivo.
    assert any("12 páginas" in m for m in r["registrosRango"])
    assert not any(m_ in m for m in r["registros"] for m_ in ("conformidad", "autor", "revisado"))
    # Entradas inválidas: mensaje de error y ningún cambio.
    for texto, res in r["invalidos"].items():
        assert res["visible"] and res["error"] and res["mensaje"] and res["sinCambios"], texto
    assert "30" in r["invalidos"]["31"]["mensaje"]
    # Con el motivo del documento, esas páginas dejan el propio.
    assert r["aplicadoDocumento"]["mensaje"] == "Motivo aplicado a 4 páginas."
    assert r["trasMotivoDocumento"] == {
        "2": revisado, **{str(i): conformidad for i in [12, 13, 15, 16, 17, 18, 19, 24]},
    }
    assert r["trasTodoDocumento"] == {}
    # Mientras se firma: desactivada y sin efecto. Sin «cada_pagina»: oculta y sin efecto.
    assert r["desactivadaFirmando"] is True and r["ajustesFirmando"] == {}
    assert r["ocultaSinModo"] is True and r["ajustesSinModo"] == {}


# «Páginas» en las partes de un expediente dividido: se escriben las páginas del
# expediente y el motivo pasa a cada parte de la cola que las contiene.


def test_el_rango_de_un_expediente_tiene_su_ayuda_bajo_el_campo():
    html = _html()
    campo = re.search(r'<div class="motivo-rango" id="campo-motivo-rango" hidden>(.*?)</p>\s*</div>', html, re.S)
    assert campo
    fila = campo.group(1)
    assert re.search(r'<p class="ayuda motivo-rango-ayuda" id="txt-motivo-rango-ayuda" hidden></p>', fila)
    assert re.search(r'aria-describedby="txt-motivo-rango-ayuda txt-motivo-rango-mensaje"', fila)
    assert re.search(r'txtMotivoRangoAyuda: \$\("txt-motivo-rango-ayuda"\)', _js())


_ESCENARIO_EXPEDIENTE = _DOBLES_MOTIVO + r"""
const REVISADO = "He revisado el documento";
estado.motivos.firma.push(REVISADO);
const PARTES = [
  { id: "p1", nombre: "exp_parte01de03_firmado.pdf", paginas: 75 },
  { id: "p2", nombre: "exp_parte02de03_firmado.pdf", paginas: 75 },
  { id: "p3", nombre: "exp_parte03de03_firmado.pdf", paginas: 30 },
];
const AJENOS = [
  { id: "otro", nombre: "otro_parte02de03_firmado.pdf", paginas: 75 },  // otra raíz
  { id: "cuatro", nombre: "exp_parte02de04_firmado.pdf", paginas: 75 },  // otro total de partes
  { id: "x", nombre: "informe.pdf", paginas: 10 },
];
estado.cola = [...PARTES, ...AJENOS];
const r = {};
const abrir = (id) => {
  const item = estado.cola.find((i) => i.id === id);
  estado.actualId = id; estado.info = { nombre: item.nombre, paginas_por_parte: 75 };
  estado.total = item.paginas; estado.pagina = 1;
  actualizarMotivoPanel();
};
const aplicar = (texto) => {
  el.txtMotivoPaginas.value = texto;
  aplicarMotivoARango();
  return { mensaje: el.txtMotivoRangoMensaje.textContent, visible: !el.txtMotivoRangoMensaje.hidden, error: Boolean(clasesMensaje.error) };
};
const sinCambios = (texto) => {
  const antes = JSON.stringify(estado.ajustes);
  return { ...aplicar(texto), sinCambios: JSON.stringify(estado.ajustes) === antes };
};
// Nombres de las partes.
r.nombres = Object.fromEntries([
  "exp_parte04de09_firmado.pdf", "EXP_PARTE04DE09_FIRMADO_FIRMADO.pdf", "exp_parte04de09_firmado (2).pdf",
  "exp_parte004de120_vb.pdf", "mi expediente_parte01de02.pdf", "exp_parte10de09_firmado.pdf",
  "exp_parte00de09_firmado.pdf", "expediente.pdf", "exp_parte04de09_firmado.docx",
].map((nombre) => [nombre, parteDeExpediente(nombre)]));
// A la vista la parte 2: la ayuda dice qué hojas del expediente tiene.
abrir("p2");
r.ayudaParte = { texto: el.txtMotivoRangoAyuda.textContent, visible: !el.txtMotivoRangoAyuda.hidden };
r.placeholderParte = el.txtMotivoPaginas.placeholder;
// «conformidad» a «70-80, 151»: hojas de las partes 1, 2 y 3.
el.selMotivo.value = CONFORMIDAD;
registros.length = 0;
r.aplicado = aplicar("70-80, 151");
r.trasRango = copia(estado.ajustes);
r.loteTrasRango = copia(ajustesParaPython());
r.registrosRango = registros.slice();
r.panelPagina1 = (() => { estado.pagina = 1; actualizarMotivoPanel(); return el.selMotivo.value; })();
// Fuera del expediente o en una parte que no está en la lista: mensaje y nada cambia.
el.selMotivo.value = REVISADO;
r.fuera = sinCambios("181");
r.cero = sinCambios("0");
r.mezcla = sinCambios("1, 181");
estado.cola = [PARTES[0], PARTES[1], ...AJENOS];  // sin la parte 3 (la última)
r.faltaUltima = sinCambios("151");
r.faltaUltimaMezcla = sinCambios("1-2, 160");
r.masAllaSinUltima = sinCambios("300");
estado.cola = [PARTES[1], PARTES[2], ...AJENOS];  // sin la parte 1
r.faltaPrimera = sinCambios("74-76");
estado.cola = [...PARTES, ...AJENOS];
// El motivo de cada parte quita el propio (como a mano): la parte 1 queda sin ajuste.
el.selMotivo.value = AUTOR;
r.aplicadoDocumento = aplicar("70-76");
r.trasMotivoDocumento = copia(estado.ajustes);
// La parte 3 con motivo propio del documento: elegir ese motivo no crea entradas.
estado.ajustes.p3 = { motivo: REVISADO };
el.selMotivo.value = REVISADO;
r.aplicadoConMotivoDeParte = aplicar("151-152, 77");
r.trasMotivoDeParte = copia(estado.ajustes);
// Un documento que no es parte: numeración propia y sin ayuda.
abrir("x");
r.ayudaNoParte = { texto: el.txtMotivoRangoAyuda.textContent, visible: !el.txtMotivoRangoAyuda.hidden };
r.placeholderNoParte = el.txtMotivoPaginas.placeholder;
el.selMotivo.value = CONFORMIDAD;
r.aplicadoNoParte = aplicar("2");
r.trasNoParte = copia(estado.ajustes.x);
r.fueraNoParte = sinCambios("11");
// Una «parte» con más páginas que las de una parte no es parte (archivo renombrado).
estado.cola.push({ id: "grande", nombre: "exp_parte01de02_firmado.pdf", paginas: 120 });
abrir("grande");
r.ayudaGrande = !el.txtMotivoRangoAyuda.hidden;
r.registros = registros;
console.log(JSON.stringify(r));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not on PATH")
def test_aplicar_motivo_a_paginas_del_expediente_en_sus_partes():
    r = _correr_escenario_motivo(_ESCENARIO_EXPEDIENTE)
    autor, conformidad, revisado = "Soy el autor del documento", "En señal de conformidad", "He revisado el documento"
    # Nombres: «<raíz>_parteNNdeMM» con sufijos de firma y quizá « (n)».
    assert r["nombres"] == {
        "exp_parte04de09_firmado.pdf": {"raiz": "exp", "numero": 4, "total": 9},
        "EXP_PARTE04DE09_FIRMADO_FIRMADO.pdf": {"raiz": "EXP", "numero": 4, "total": 9},
        "exp_parte04de09_firmado (2).pdf": {"raiz": "exp", "numero": 4, "total": 9},
        "exp_parte004de120_vb.pdf": {"raiz": "exp", "numero": 4, "total": 120},
        "mi expediente_parte01de02.pdf": {"raiz": "mi expediente", "numero": 1, "total": 2},
        "exp_parte10de09_firmado.pdf": None,
        "exp_parte00de09_firmado.pdf": None,
        "expediente.pdf": None,
        "exp_parte04de09_firmado.docx": None,
    }
    # La parte 2 cubre las hojas 76-150 del expediente.
    assert r["ayudaParte"] == {"texto": "Esta parte: hojas 76-150 del expediente.", "visible": True}
    assert r["placeholderParte"] == "Ej.: 300-310"
    # «70-80, 151»: parte 1 índices 69..74, parte 2 índices 0..4, parte 3 índice 0; nadie más.
    parte1 = {str(i): conformidad for i in range(69, 75)}
    parte2 = {str(i): conformidad for i in range(0, 5)}
    assert r["trasRango"] == {
        "p1": {"motivosPaginas": parte1}, "p2": {"motivosPaginas": parte2}, "p3": {"motivosPaginas": {"0": conformidad}},
    }
    # La firma por lotes lleva esas páginas en cada parte.
    assert r["loteTrasRango"] == {
        "p1": {"motivos_paginas": parte1}, "p2": {"motivos_paginas": parte2}, "p3": {"motivos_paginas": {"0": conformidad}},
    }
    assert r["aplicado"] == {"mensaje": "Motivo aplicado a 12 páginas en 3 partes.", "visible": True, "error": False}
    assert r["panelPagina1"] == conformidad
    # El registro dice cuántas, nunca el motivo ni el nombre.
    assert any("12 páginas" in m and "3 partes" in m for m in r["registrosRango"])
    assert not any(t in m for m in r["registros"] for t in ("conformidad", "autor", "revisado", "exp_", ".pdf"))
    # Fuera del expediente (180 páginas) o en una parte que no está en la lista: mensaje y nada cambia.
    for clave in ("fuera", "cero", "mezcla", "faltaUltima", "faltaUltimaMezcla", "masAllaSinUltima", "faltaPrimera"):
        res = r[clave]
        assert res["visible"] and res["error"] and res["mensaje"] and res["sinCambios"], clave
    assert "180" in r["fuera"]["mensaje"] and "expediente" in r["fuera"]["mensaje"]
    assert "181" in r["mezcla"]["mensaje"]
    for clave in ("faltaUltima", "faltaUltimaMezcla"):
        assert "parte 3" in r[clave]["mensaje"] and "no está en la lista" in r[clave]["mensaje"], clave
    assert "parte 1" in r["faltaPrimera"]["mensaje"] and "no está en la lista" in r["faltaPrimera"]["mensaje"]
    assert "expediente" in r["masAllaSinUltima"]["mensaje"]
    # El motivo de cada parte quita el propio de esas hojas; la parte 1 queda sin ajuste.
    assert r["aplicadoDocumento"]["mensaje"] == "Motivo aplicado a 7 páginas en 2 partes."
    assert r["trasMotivoDocumento"] == {
        "p2": {"motivosPaginas": {str(i): conformidad for i in range(1, 5)}}, "p3": {"motivosPaginas": {"0": conformidad}},
    }
    # La parte 3 tiene «revisado» como motivo propio: sus hojas lo toman sin entrada propia.
    assert r["aplicadoConMotivoDeParte"]["mensaje"] == "Motivo aplicado a 3 páginas en 2 partes."
    assert r["trasMotivoDeParte"] == {
        "p2": {"motivosPaginas": {"1": revisado, **{str(i): conformidad for i in range(2, 5)}}},
        "p3": {"motivo": revisado},
    }
    # Un documento que no es parte conserva la numeración propia y no muestra la ayuda.
    assert r["ayudaNoParte"] == {"texto": "", "visible": False}
    assert r["placeholderNoParte"] == "Ej.: 3-7, 10"
    assert r["aplicadoNoParte"]["mensaje"] == "Motivo aplicado a 1 página."
    assert r["trasNoParte"] == {"motivosPaginas": {"1": conformidad}}
    assert r["fueraNoParte"]["sinCambios"] and "10" in r["fueraNoParte"]["mensaje"]
    assert r["ayudaGrande"] is False


# --- arrastrar y soltar (se ejecuta en node con dobles) -------------------------
#
# Se toman de ui/app.js las secciones «indicador de carga» y «arrastrar y
# soltar» tal cual y se ejecutan en node con un reloj simulado, una ventana
# falsa y `llamar` registrado: así se comprueba el orden real entre el «drop»
# de JavaScript y la respuesta de Python (window.firmador.alSoltar).

NODE = shutil.which("node")


def _seccion(js: str, desde: str, hasta: str) -> str:
    inicio = js.index(f"// {'-' * 64} {desde}")
    return js[inicio : js.index(f"// {'-' * 64} {hasta}", inicio)]


_DOBLES_SOLTAR = r"""
let reloj = 0;
const temporizadores = [];
function setTimeout(fn, ms = 0) {
  const t = { fn, en: reloj + ms, id: temporizadores.length + 1, vivo: true };
  temporizadores.push(t);
  return t.id;
}
function clearTimeout(id) {
  const t = temporizadores.find((x) => x.id === id);
  if (t) t.vivo = false;
}
const vaciar = async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r)); };
async function avanzar(ms) {
  const fin = reloj + ms;
  for (;;) {
    const t = temporizadores.filter((x) => x.vivo && x.en <= fin).sort((a, b) => a.en - b.en || a.id - b.id)[0];
    if (!t) break;
    reloj = t.en;
    t.vivo = false;
    t.fn();
    await vaciar();
  }
  reloj = fin;
  await vaciar();
}
let registro = [];
const estado = { firmando: false, carga: 0, sinArrastrar: false, info: null };
const clases = new Set();
const el = {
  app: { classList: { add: (c) => clases.add(c), remove: (c) => clases.delete(c) } },
  cargador: { hidden: true },
  cargadorTexto: { textContent: "" },
  cargadorProgreso: { hidden: true },
  cargadorBarra: { style: {} },
};
const TAM_SUBIDA = 512 * 1024;
function aviso(texto) { registro.push(["aviso", texto]); }
function plural(n, uno, varios) { return `${n} ${n === 1 ? uno : varios}`; }
function bytesABase64() { return "QQ=="; }
function progresoLote() {}
async function llamar(metodo, ...args) {
  registro.push(["llamar", metodo, reloj]);
  if (metodo === "abrir_bytes_inicio") return { ok: true, token: "t" };
  if (metodo === "abrir_bytes_fin") return { ok: true, id: "1", nombre: "a.pdf" };
  if (metodo === "agregar_rutas") return { ok: true, cola: [], agregados: [], duplicados: [] };
  return { ok: true };
}
async function abrirRuta(ruta) { registro.push(["abrirRuta", ruta, reloj]); estado.carga++; }
async function cargarDocumento(r) { registro.push(["cargarDocumento", r.nombre, reloj]); estado.carga++; }
async function despuesDeAgregar() { registro.push(["despuesDeAgregar"]); }
const oyentes = {};
const window = { addEventListener: (tipo, fn) => { oyentes[tipo] = fn; } };
"""

_ESCENARIOS_SOLTAR = r"""
iniciarArrastrarSoltar();
function soltar(nombres) {
  const files = nombres.map((name) => ({ name, arrayBuffer: async () => new ArrayBuffer(4) }));
  oyentes.dragenter({ dataTransfer: { types: ["Files"] } });
  oyentes.drop({ preventDefault() {}, dataTransfer: { files, types: ["Files"] } });
  return { capa: clases.has("arrastrando"), cargadorVisible: !el.cargador.hidden };
}
const usos = (metodo) => registro.filter((r) => r[0] === "llamar" && r[1] === metodo);
async function escenario(preparar) {
  registro = [];
  reloj = 0;
  temporizadores.length = 0;
  soltado = null;
  subiendo = false;
  estado.sinArrastrar = false;
  el.cargador.hidden = true;
  clases.clear();
  return preparar();
}
(async () => {
  const salida = {};
  // Python tarda más que la espera original (pywebview serializa el evento antes de enviarlo).
  salida.ruta_tardia = await escenario(async () => {
    const alSoltar = soltar(["a.pdf"]);
    await avanzar(1500);
    window.firmador.alSoltar(["C:\\x\\a.pdf"]);
    await vaciar();
    return { ...alSoltar, abrirRuta: registro.filter((r) => r[0] === "abrirRuta").map((r) => r[1]), bytes: usos("abrir_bytes_inicio").length };
  });
  // Python responde que no hay ruta: se lee por bytes enseguida.
  salida.sin_ruta = await escenario(async () => {
    soltar(["a.pdf"]);
    await avanzar(0);
    window.firmador.alSoltar([]);
    await vaciar();
    const inicio = usos("abrir_bytes_inicio");
    return { bytes: inicio.length, en: inicio.length ? inicio[0][2] : null, fin: usos("abrir_bytes_fin").length };
  });
  // Python nunca responde: se lee por bytes al vencer la espera de seguridad.
  salida.sin_respuesta = await escenario(async () => {
    soltar(["a.pdf"]);
    await avanzar(30000);
    return { bytes: usos("abrir_bytes_inicio").length, cargarDocumento: registro.filter((r) => r[0] === "cargarDocumento").length };
  });
  // Sin controlador de pywebview (sinArrastrar) no se espera nada.
  salida.sin_arrastrar = await escenario(async () => {
    estado.sinArrastrar = true;
    soltar(["a.pdf"]);
    await avanzar(0);
    const inicio = usos("abrir_bytes_inicio");
    return { bytes: inicio.length, en: inicio.length ? inicio[0][2] : null };
  });
  // Llega la ruta mientras se firma: no se abre nada y el indicador se cierra.
  salida.ocupado = await escenario(async () => {
    soltar(["a.pdf"]);
    estado.firmando = true;
    window.firmador.alSoltar(["C:\\x\\a.pdf"]);
    await vaciar();
    estado.firmando = false;
    return { cargadorVisible: !el.cargador.hidden, abrirRuta: registro.filter((r) => r[0] === "abrirRuta").length };
  });
  process.stdout.write(JSON.stringify(salida));
})();
"""


@pytest.fixture(scope="module")
def soltar_en_node():
    if NODE is None:
        pytest.skip("Node.js no está en el PATH")
    js = _js()
    espera = re.search(r"const ESPERA_RUTA_SOLTAR = [^\n]*", js).group(0)
    script = "\n".join(
        [
            _DOBLES_SOLTAR,
            espera,
            _seccion(js, "indicador de carga", "documento"),
            _seccion(js, "arrastrar y soltar", "atajos"),
            _ESCENARIOS_SOLTAR,
        ]
    )
    proceso = subprocess.run([NODE, "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert proceso.returncode == 0, proceso.stderr
    return json.loads(proceso.stdout)


def test_soltar_quita_la_capa_y_muestra_el_indicador_enseguida(soltar_en_node):
    r = soltar_en_node["ruta_tardia"]
    assert r["capa"] is False
    assert r["cargadorVisible"] is True  # sin el retraso de 150 ms: antes de esperar la ruta


def test_soltar_usa_la_ruta_de_python_aunque_llegue_tarde(soltar_en_node):
    r = soltar_en_node["ruta_tardia"]
    assert r["abrirRuta"] == ["C:\\x\\a.pdf"]
    assert r["bytes"] == 0


def test_soltar_sin_ruta_lee_por_bytes_sin_esperar(soltar_en_node):
    r = soltar_en_node["sin_ruta"]
    assert r["bytes"] == 1 and r["en"] == 0 and r["fin"] == 1


def test_soltar_sin_respuesta_de_python_lee_por_bytes_tras_la_espera(soltar_en_node):
    r = soltar_en_node["sin_respuesta"]
    assert r["bytes"] == 1 and r["cargarDocumento"] == 1


def test_soltar_sin_controlador_de_pywebview_no_espera(soltar_en_node):
    r = soltar_en_node["sin_arrastrar"]
    assert r["bytes"] == 1 and r["en"] == 0


def test_soltar_mientras_se_firma_cierra_el_indicador(soltar_en_node):
    r = soltar_en_node["ocupado"]
    assert r["abrirRuta"] == 0 and r["cargadorVisible"] is False


def test_la_capa_de_soltar_recibe_el_drop_durante_el_arrastre():
    """La capa cubre la ventana al arrastrar: el «drop» cae en ella (pywebview escucha ahí)."""
    css = (UI / "estilos.css").read_text(encoding="utf-8")
    regla = re.search(r"\.app\.arrastrando \.capa-soltar \{([^}]*)\}", css)
    assert regla and "pointer-events: auto" in regla.group(1)


# --- sin validación de firmas en la aplicación ----------------------------------
#
# Validar una parte de 150 firmas tardaba 25-30 minutos (unos 11 s por firma en
# el análisis de cambios de pyHanko): la vista «Validar firmas» se quitó.
# `validacion.py` sigue como biblioteca (con sus pruebas) por si vuelve.


def test_la_interfaz_ya_no_ofrece_validar_firmas():
    html, js = _html(), _js()
    for texto in ("Validar firmas", "Validar el PDF abierto", "Elegir otro PDF", "Validar firma"):
        assert texto not in html and texto not in js, texto
    for id_ in ("tab-firmar", "tab-validar", "vista-validar", "btn-validar-abierto", "btn-validar-otro", "resultados"):
        assert id_ not in _ids_html(), id_
    assert 'role="tablist"' not in html and 'role="tab"' not in html
    assert 'llamar("validar"' not in js and 'llamar("elegir_y_validar"' not in js
    assert "mostrarVista" not in js and "vistaActual" not in js
    assert "// " + "-" * 64 + " validación" not in js


def test_python_ya_no_envia_el_avance_de_la_validacion():
    expuesto = re.search(r"window\.firmador = \{(.*?)\n\};", _js(), re.S).group(1)
    assert "progresoValidacion" not in expuesto
    assert "progresoValidacion" not in _js()


def test_las_firmas_previas_del_documento_son_solo_informativas():
    # El indicador «N firmas» junto al nombre ya no abre ninguna vista.
    assert re.search(r'<span class="chip chip-firmas" id="chip-firmas"', _html())
    assert "chipFirmas.addEventListener" not in _js()


# --- zoom con Ctrl + rueda (se ejecuta en node con dobles) ------------------------

def test_ctrl_rueda_sobre_la_vista_previa_esta_conectada():
    # passive: false, para que preventDefault evite el zoom de toda la ventana.
    cuerpo = _fuente_funcion(_js(), "iniciar")
    assert re.search(r'el\.scroll\.addEventListener\("wheel", zoomConRueda, \{ passive: false \}\)', cuerpo)


_ESCENARIO_RUEDA = r"""
const estado = { doc: {} };
const pasos = [];
function cambiarZoom(direccion) { pasos.push(direccion); }
let ruedaZoomAcumulada = 0;
__FUNCION__
function rueda(deltaY, ctrl, deltaMode = 0) {
  const e = { deltaY, deltaMode, ctrlKey: ctrl, metaKey: false, prevenido: false, preventDefault() { this.prevenido = true; } };
  zoomConRueda(e);
  return e.prevenido;
}
const r = {};
r.sinCtrlPrevenido = rueda(-100, false);
r.pasosSinCtrl = pasos.length;
r.ctrlPrevenido = rueda(-100, true);
rueda(100, true);
r.pasosRaton = pasos.splice(0);
for (let i = 0; i < 10; i++) rueda(-10, true);
r.pasosTactil = pasos.splice(0);
rueda(-3, true, 1);
r.pasosLineas = pasos.splice(0);
estado.doc = null;
r.sinDocPrevenido = rueda(-100, true);
r.pasosSinDoc = pasos.length;
console.log(JSON.stringify(r));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not on PATH")
def test_ctrl_rueda_acerca_y_aleja_por_pasos():
    script = _ESCENARIO_RUEDA.replace("__FUNCION__", _fuente_funcion(_js(), "zoomConRueda"))
    salida = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-"],
        input=script, capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert salida.returncode == 0, salida.stderr
    r = json.loads(salida.stdout)
    # Sin Ctrl la rueda desplaza la página como siempre.
    assert r["sinCtrlPrevenido"] is False and r["pasosSinCtrl"] == 0
    # Una muesca del ratón hacia arriba acerca un paso; hacia abajo aleja uno.
    assert r["ctrlPrevenido"] is True
    assert r["pasosRaton"] == [1, -1]
    # Un panel táctil (muchos eventos pequeños) no salta un paso por evento.
    assert r["pasosTactil"] == [1, 1]
    # Desplazamiento en líneas (deltaMode 1) también cuenta.
    assert r["pasosLineas"] == [1]
    # Sin documento no hay zoom, pero tampoco se agranda toda la ventana.
    assert r["sinDocPrevenido"] is True and r["pasosSinDoc"] == 0
