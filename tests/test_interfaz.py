"""
Comprobaciones estáticas de la interfaz (ui/index.html y ui/app.js): no se
ejecuta JavaScript, solo se revisan los identificadores y los controles.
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
