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
)

_ESCENARIO_MOTIVO = r"""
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
const el = {
  selMotivo: { value: AUTOR, title: "", classList: { toggle: noop } },
  miniaturas: { querySelector: () => null },
};
const estado = {
  ajustes: {}, actualId: null, pagina: 1, tipo: "firma", firmando: false, info: null, caja: { x: 0, y: 0 },
  motivo: null, motivos: { firma: [AUTOR, CONFORMIDAD], visto_bueno: ["Doy V° B°"] },
  cola: [{ id: "a", paginas: 5 }, { id: "b", paginas: 3 }],
};
const copia = (v) => JSON.parse(JSON.stringify(v));
const elegir = (motivo) => { el.selMotivo.value = motivo; cambiarMotivoDelPanel(); };
const ir = (n) => { estado.pagina = n; actualizarMotivoPanel(); return el.selMotivo.value; };
const uno = () => ({ motivo: motivoDelDocumento(ajusteActual()), motivos_paginas: motivosPaginasParaPython(ajusteActual(), motivoDelDocumento(ajusteActual())) });
__FUNCIONES__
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


@pytest.mark.skipif(shutil.which("node") is None, reason="Node.js is not on PATH")
def test_el_motivo_del_panel_funciona_como_la_posicion_del_sello():
    js = _js()
    funciones = "\n".join(_fuente_funcion(js, nombre) for nombre in _FUNCIONES_MOTIVO)
    script = _ESCENARIO_MOTIVO.replace("__FUNCIONES__", funciones)
    salida = subprocess.run(
        [shutil.which("node"), "--input-type=module", "-"],
        input=script, capture_output=True, text=True, encoding="utf-8", check=False,
    )
    assert salida.returncode == 0, salida.stderr
    r = json.loads(salida.stdout)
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
function mostrarVista(v) { registro.push(["vista", v]); }
function bytesABase64() { return "QQ=="; }
function progresoLote() {}
function progresoValidacion() {}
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


# --- avance de la validación (se ejecuta en node con dobles) -------------------
#
# La sección «validación» de ui/app.js se ejecuta tal cual con un DOM mínimo y
# un `llamar` que deja cada validación pendiente hasta que la prueba la
# resuelve: así se comprueba que el avance de una validación anterior no pisa
# la que está en pantalla.

_DOBLES_VALIDACION = r"""
class Nodo {
  constructor(etiqueta, texto = "") {
    this.etiqueta = etiqueta;
    this.atributos = {};
    this.hijos = [];
    this.style = {};
    this.hidden = false;
    this.className = "";
    this.texto = texto;
  }
  setAttribute(k, v) {
    this.atributos[k] = String(v);
    if (k === "hidden") this.hidden = true;
  }
  getAttribute(k) { return this.atributos[k]; }
  append(...n) { this.hijos.push(...n); }
  replaceChildren(...n) { this.hijos = n; }
  set textContent(t) { this.texto = String(t); this.hijos = []; }
  get textContent() { return this.hidden ? "" : this.texto + this.hijos.map((x) => x.textContent).join(" "); }
}
function h(etiqueta, atributos = {}, ...hijos) {
  const nodo = new Nodo(etiqueta);
  for (const [k, v] of Object.entries(atributos)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") nodo.className = v;
    else nodo.setAttribute(k, v === true ? "" : v);
  }
  for (const hijo of hijos.flat()) {
    if (hijo === null || hijo === undefined || hijo === false) continue;
    nodo.append(hijo instanceof Nodo ? hijo : new Nodo("#texto", String(hijo)));
  }
  return nodo;
}
function icono() { return new Nodo("svg"); }
function fechaLegible(x) { return String(x); }
function buscar(nodo, clase) {
  if ((nodo.className || "").split(" ").includes(clase)) return nodo;
  for (const hijo of nodo.hijos) {
    const r = buscar(hijo, clase);
    if (r) return r;
  }
  return null;
}
const el = { resultados: new Nodo("div"), validarSub: new Nodo("p") };
const llamadas = [];
async function llamar(metodo, ...args) {
  return new Promise((resolver) => llamadas.push({ metodo, args, resolver }));
}
const vaciar = async () => { for (let i = 0; i < 20; i++) await new Promise((r) => setImmediate(r)); };
"""

_ESCENARIOS_VALIDACION = r"""
function pantalla() {
  const barra = buscar(el.resultados, "validar-progreso");
  return {
    texto: el.resultados.textContent.replace(/\s+/g, " ").trim(),
    barra: barra && !barra.hidden ? barra.hijos[0].style.width : null,
    valor: barra && !barra.hidden ? barra.getAttribute("aria-valuenow") : null,
  };
}
const sinFirmas = { ok: true, nombre: "a.pdf", ruta: "C:\\a.pdf", firmas: [] };
(async () => {
  const salida = {};
  validar();
  const primera = llamadas[0];
  salida.llamada = { metodo: primera.metodo, args: primera.args };
  salida.inicio = pantalla();
  progresoValidacion({ id: primera.args[1], hechas: 0, total: 3 });
  salida.cero = pantalla();
  progresoValidacion({ id: primera.args[1], hechas: 2, total: 3 });
  salida.dos = pantalla();

  // Otra validación empieza: el avance y el resultado de la primera ya no se muestran.
  validar();
  const segunda = llamadas[1];
  salida.ids_distintos = segunda.args[1] !== primera.args[1];
  progresoValidacion({ id: primera.args[1], hechas: 3, total: 3 });
  salida.avance_viejo = pantalla();
  primera.resolver({ ...sinFirmas, nombre: "vieja.pdf" });
  await vaciar();
  salida.resultado_viejo = { pantalla: pantalla(), sub: el.validarSub.textContent };
  progresoValidacion({ id: segunda.args[1], hechas: 1, total: 2 });
  salida.avance_nuevo = pantalla();
  segunda.resolver(sinFirmas);
  await vaciar();
  salida.resultado_nuevo = pantalla();

  // «Elegir otro PDF…»: el indicador aparece con el primer aviso de Python.
  validarOtro();
  const otra = llamadas[2];
  salida.otra = { metodo: otra.metodo, args: otra.args, antes: pantalla() };
  progresoValidacion({ id: otra.args[0], hechas: 0, total: 4 });
  salida.otra.avance = pantalla();
  otra.resolver(sinFirmas);
  await vaciar();

  // Cancelar el diálogo no deja colgada la validación que seguía en curso.
  validar();
  const curso = llamadas[3];
  validarOtro();
  const cancelada = llamadas[4];
  cancelada.resolver({ ok: false, cancelado: true });
  await vaciar();
  progresoValidacion({ id: curso.args[1], hechas: 1, total: 2 });
  salida.tras_cancelar = pantalla();
  curso.resolver(sinFirmas);
  await vaciar();
  salida.tras_cancelar_resultado = pantalla();
  process.stdout.write(JSON.stringify(salida));
})();
"""


@pytest.fixture(scope="module")
def validacion_en_node():
    if NODE is None:
        pytest.skip("Node.js no está en el PATH")
    script = "\n".join([_DOBLES_VALIDACION, _seccion(_js(), "validación", "arrastrar y soltar"), _ESCENARIOS_VALIDACION])
    proceso = subprocess.run([NODE, "-"], input=script, capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert proceso.returncode == 0, proceso.stderr
    return json.loads(proceso.stdout)


def test_validar_muestra_validando_firma_x_de_n_con_barra(validacion_en_node):
    r = validacion_en_node
    assert r["llamada"]["metodo"] == "validar" and r["llamada"]["args"][0] is None
    assert "Validando firmas…" in r["inicio"]["texto"] and r["inicio"]["barra"] is None
    assert "revocación en línea" in r["inicio"]["texto"]  # la nota de que puede tardar sigue
    assert "Validando firma 1 de 3…" in r["cero"]["texto"] and r["cero"]["barra"] == "0%"
    assert "Validando firma 3 de 3…" in r["dos"]["texto"] and r["dos"]["barra"] == "67%" and r["dos"]["valor"] == "67"
    assert "revocación en línea" in r["dos"]["texto"]


def test_el_avance_de_una_validacion_anterior_no_pisa_la_actual(validacion_en_node):
    r = validacion_en_node
    assert r["ids_distintos"] is True
    assert "Validando firmas…" in r["avance_viejo"]["texto"] and r["avance_viejo"]["barra"] is None
    assert "Validando firmas…" in r["resultado_viejo"]["pantalla"]["texto"]  # el resultado viejo no se muestra
    assert r["resultado_viejo"]["sub"] == ""
    assert "Validando firma 2 de 2…" in r["avance_nuevo"]["texto"]
    assert "no tiene firmas" in r["resultado_nuevo"]["texto"]


def test_elegir_otro_pdf_muestra_el_avance_con_su_identificador(validacion_en_node):
    r = validacion_en_node["otra"]
    assert r["metodo"] == "elegir_y_validar" and isinstance(r["args"][0], int)
    assert "no tiene firmas" in r["antes"]["texto"]  # mientras el diálogo está abierto no cambia nada
    assert "Validando firma 1 de 4…" in r["avance"]["texto"] and r["avance"]["barra"] == "0%"


def test_cancelar_elegir_otro_pdf_no_deja_colgada_la_validacion_en_curso(validacion_en_node):
    r = validacion_en_node
    assert "Validando firma 2 de 2…" in r["tras_cancelar"]["texto"]
    assert "no tiene firmas" in r["tras_cancelar_resultado"]["texto"]


def test_python_puede_enviar_el_avance_de_la_validacion():
    js = _js()
    expuesto = re.search(r"window\.firmador = \{(.*?)\n\};", js, re.S).group(1)
    assert re.search(r"^\s*progresoValidacion,?$", expuesto, re.M)
    assert 'llamar("validar", ruta, id)' in js and 'llamar("elegir_y_validar", id)' in js
