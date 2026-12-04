// Firmador DNIe — lógica de la interfaz.
// Convención del sello (igual que firma_pdf.py): su tamaño es fijo por tipo, en
// pt, y su posición (esquina inferior izquierda) va en fracciones 0..1 del marco
// de la página: `page.view` (CropBox ∩ MediaBox) girado según cómo se ve la
// página (geometria.js, giroDeSello). En una página vertical sin /Rotate el
// marco es el espacio PDF sin rotar. La conversión pantalla <-> PDF se hace con
// el viewport de pdf.js, que ya considera la rotación de la página.

import * as pdfjsLib from "./vendor/pdfjs/pdf.min.mjs";
import {
  POSICIONES_PREDETERMINADAS,
  TAMANOS_SELLO,
  giroDeSello,
  giroEnPantalla,
  posicionDeRect,
  rectDesdePixeles,
  rectEnPixeles,
  rectSello as rectSelloPdf,
  tamanoMarco,
} from "./geometria.js";

pdfjsLib.GlobalWorkerOptions.workerSrc = new URL("./vendor/pdfjs/pdf.worker.min.mjs", import.meta.url).href;
const RUTA_PDFJS = new URL("./vendor/pdfjs/", import.meta.url).href;

// Tipos de sello: mismas plantillas, tamaños máximos de letra (pt), tamaños
// fijos (pt) y posiciones predeterminadas (abajo a la derecha en A4) que
// firma_pdf.py (PLANTILLAS_SELLO, _TAM_MAXIMO, TAMANOS_SELLO, POSICIONES_PREDETERMINADAS).
const TIPOS = {
  firma: {
    plantilla: "Firmado digitalmente por:\n{firmante}\nMotivo: {motivo}\nFecha: {fecha}",
    tamMaximo: 9,
    tamano: TAMANOS_SELLO.firma,
    posicion: POSICIONES_PREDETERMINADAS.firma,
    ayuda: "Logo a la izquierda y los datos de la firma a la derecha.",
  },
  visto_bueno: {
    plantilla: "Firmado digitalmente por\n{firmante}\nMotivo: {motivo}\nFecha: {fecha}",
    tamMaximo: 8,
    tamano: TAMANOS_SELLO.visto_bueno,
    posicion: POSICIONES_PREDETERMINADAS.visto_bueno,
    ayuda: "Imagen de visto bueno arriba y los datos de la firma debajo, sin superponerse.",
  },
};
// Motivos de cada tipo (lista cerrada; el primero es el predeterminado), como
// firma_pdf.MOTIVOS_POR_TIPO. Python envía los mismos en obtener_config.
const MOTIVOS_INICIALES = {
  firma: ["Soy el autor del documento", "En señal de conformidad"],
  visto_bueno: ["Doy V° B°"],
};
const PROPORCION_LOGO = 0.38;
const PROPORCION_IMAGEN_VB = 0.55; // parte superior del visto bueno reservada a la imagen
const TAM_MINIMO = 3; // pt
const ANCHO_A4 = 595; // pt
const PASOS_ZOOM = [0.5, 0.67, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4];
const MARGEN_VISOR = 56;
// ms de seguridad: si Python no responde a un «drop» (siempre responde, con o sin
// rutas), se lee el archivo en JS. Cuenta desde que termina el evento «drop».
const ESPERA_RUTA_SOLTAR = 4000;
const TAM_SUBIDA = 512 * 1024; // bytes por fragmento al enviar un PDF arrastrado a Python

const $ = (id) => document.getElementById(id);
const el = {
  app: $("app"),
  docInfo: $("doc-info"), docNombre: $("doc-nombre"), docMeta: $("doc-meta"), chipFirmas: $("chip-firmas"),
  btnCerrarDoc: $("btn-cerrar-doc"),
  cola: $("cola"), colaTotal: $("cola-total"), listaCola: $("lista-cola"), btnAgregar: $("btn-agregar"), btnVaciar: $("btn-vaciar"),
  vacioTitulo: $("vacio-titulo"),
  txtCampoAyuda: $("txt-campo-ayuda"), btnPosicionPaginas: $("btn-posicion-paginas"), btnPosicionTodos: $("btn-posicion-todos"),
  lblGuardarComo: $("lbl-guardar-como"), btnFirmarTexto: $("btn-firmar-texto"),
  dialogoProgreso: $("dialogo-progreso"), dialogoProgresoValor: $("dialogo-progreso-valor"),
  dialogoNota: $("dialogo-nota"), dialogoLista: $("dialogo-lista"),
  dialogoPin: $("dialogo-pin"), inpPin: $("inp-pin"), txtPaginasAyuda: $("txt-paginas-ayuda"), txtAyudaPin: $("txt-ayuda-pin"),
  btnAbrir: $("btn-abrir"), btnAbrirVacio: $("btn-abrir-vacio"), btnTema: $("btn-tema"), btnInfo: $("btn-info"),
  miniaturas: $("lista-miniaturas"),
  scroll: $("lienzo-scroll"), vacio: $("vacio"), vacioTexto: $("vacio-texto"), hoja: $("hoja"), lienzo: $("lienzo"),
  cargador: $("cargador"), cargadorTexto: $("cargador-texto"), cargadorProgreso: $("cargador-progreso"),
  cargadorBarra: $("cargador-barra"),
  sello: $("sello"), selloContenido: $("sello-contenido"), selloMarca: document.querySelector(".sello-marca"),
  selloLogo: $("sello-logo"), selloIcono: $("sello-icono"), selloTexto: $("sello-texto"), selloLineas: $("sello-lineas"), selloEtiqueta: $("sello-etiqueta"), selloMedidas: $("sello-medidas"),
  btnAnt: $("btn-pag-ant"), btnSig: $("btn-pag-sig"), inpPagina: $("inp-pagina"), totalPaginas: $("total-paginas"),
  btnMenos: $("btn-zoom-menos"), btnMas: $("btn-zoom-mas"), btnAjustar: $("btn-ajustar"), btnPagina: $("btn-pagina"), zoomValor: $("zoom-valor"),
  tarjeta: $("tarjeta-dnie"), dnieEstado: $("dnie-estado"), dnieTitular: $("dnie-titular"), dnieDetalle: $("dnie-detalle"),
  dnieEmisor: $("dnie-emisor"), dnieVence: $("dnie-vence"), btnDnie: $("btn-dnie"),
  notaFirmas: $("nota-firmas"), notaFirmasTexto: $("nota-firmas-texto"),
  lblPaginaActual: $("lbl-pagina-actual"),
  txtTipoAyuda: $("txt-tipo-ayuda"), campoLogo: $("campo-logo"),
  campoImagenVb: $("campo-imagen-vb"),
  selMotivo: $("sel-motivo"), txtLugar: $("txt-lugar"),
  campoMotivoRango: $("campo-motivo-rango"), txtMotivoPaginas: $("txt-motivo-paginas"), btnMotivoRango: $("btn-motivo-rango"),
  txtMotivoRangoMensaje: $("txt-motivo-rango-mensaje"), txtMotivoRangoAyuda: $("txt-motivo-rango-ayuda"),
  chkGuardarComo: $("chk-guardar-como"), txtDestino: $("txt-destino"),
  btnFirmar: $("btn-firmar"), btnAbrirRegistro: $("btn-abrir-registro"),
  dialogoFondo: $("dialogo"), dialogo: document.querySelector(".dialogo"), dialogoTitulo: $("dialogo-titulo"),
  dialogoTexto: $("dialogo-texto"), dialogoRuta: $("dialogo-ruta"), dialogoAcciones: $("dialogo-acciones"),
  avisos: $("avisos"),
};

const estado = {
  info: null,          // datos del PDF devueltos por Python
  doc: null,           // documento de pdf.js
  pagina: 1,
  total: 0,
  zoom: { ajuste: "pagina", escala: 1 }, // ajuste: "pagina" | "ancho" | null
  caja: { ...TIPOS.firma.posicion }, // posición común { x, y } (la clave «caja» se mantiene por compatibilidad)
  tipo: "firma",       // "firma" | "visto_bueno"
  motivos: { ...MOTIVOS_INICIALES },
  motivo: null,        // motivo común a todos los documentos (null: el predeterminado del tipo)
  imagenes: { logo: null, imagen_vb: null }, // { nombre, datos (data URL) } o null
  viewport: null,
  vistaPdf: null,
  rotacionPdf: 0,      // /Rotate de la página a la vista (la que usa Python al firmar)
  ticket: 0,
  tareaRender: null,
  dnie: null,
  firmando: false,
  miniaturas: new Map(), // número de página -> { vp, view, marca }
  focoPrevio: null,
  // Cola: Python guarda los documentos; aquí solo su estado. Solo el documento
  // a la vista tiene sus bytes en JS (se cargan al elegirlo).
  cola: [],            // [{ id, nombre, ruta, paginas, firmas, docmdp, valido, estado, mensaje, salida }]
  actualId: null,      // id del documento a la vista
  // id -> { caja?: posición propia del documento { x, y }, pagina?: índice 0.. del campo («Página actual»),
  //        cajasPaginas?: { índice 0..: { x, y } } posición propia de algunas páginas,
  //        motivo?: motivo propio del documento, motivosPaginas?: { índice 0..: motivo } motivo propio
  //        de algunas páginas (los dos solo con «cada_pagina») }
  ajustes: {},
  lote: null,          // avance de la firma por lotes { total, indice, hechos, nombre, cancelando }
  carga: 0,            // descarta cargas de documentos que quedaron viejas
  sinArrastrar: false,
};

const ESTADOS_COLA = {
  pendiente: "Pendiente",
  firmando: "Firmando",
  firmado: "Firmado",
  error: "Error",
  omitido: "Omitido",
};
const NOTA_PIN_LOTE =
  "Si Windows le pide el PIN del DNIe, escríbalo en su ventana. Según la tarjeta, puede pedirlo una sola vez o en cada documento.";
// Firma real en cada página: el PIN se pide una sola vez en la propia aplicación.
const NOTA_PIN_PROPIO = "El PIN se usa solo para esta firma y no se guarda.";
const NOTA_PIN_PROVISTO = "No se volverá a pedir el PIN. Un documento largo puede tardar varios minutos.";
// El DNIe no aceptó el PIN en silencio (DNIe 3.0): Windows lo pide en cada página.
const NOTA_PIN_POR_PAGINA = "Este DNIe pide el PIN en cada página: ingréselo en la ventana de Windows.";
// Modo fijo: cada página lleva su propia firma digital. «Todas las páginas» y
// «Solo la página de firma» se muestran bloqueadas en la interfaz.
const MODO_PAGINAS = "cada_pagina";
const AYUDA_PIN_WINDOWS = "El PIN se ingresa en la ventana de Windows. Esta aplicación no lo ve ni lo guarda.";
const AYUDA_PIN_PROPIO = "El PIN se ingresa una sola vez en esta aplicación, se usa solo para esta firma y no se guarda.";

// ---------------------------------------------------------------- utilidades

const limitar = (v, min, max) => Math.min(Math.max(v, min), max);

function h(etiqueta, atributos = {}, ...hijos) {
  const nodo = document.createElement(etiqueta);
  for (const [k, v] of Object.entries(atributos)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") nodo.className = v;
    else if (k.startsWith("on")) nodo.addEventListener(k.slice(2), v);
    else nodo.setAttribute(k, v === true ? "" : v);
  }
  for (const hijo of hijos.flat()) {
    if (hijo === null || hijo === undefined || hijo === false) continue;
    nodo.append(hijo instanceof Node ? hijo : document.createTextNode(String(hijo)));
  }
  return nodo;
}

function icono(nombre, clase = "ic") {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("class", clase);
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS("http://www.w3.org/2000/svg", "use");
  use.setAttribute("href", `#i-${nombre}`);
  svg.append(use);
  return svg;
}

function leerPreferencia(clave, porDefecto) {
  try {
    const v = localStorage.getItem(`firmador.${clave}`);
    return v === null ? porDefecto : JSON.parse(v);
  } catch {
    return porDefecto;
  }
}

function guardarPreferencia(clave, valor) {
  try {
    localStorage.setItem(`firmador.${clave}`, JSON.stringify(valor));
  } catch {
    /* almacenamiento no disponible: solo se pierde la preferencia */
  }
}

async function llamar(metodo, ...args) {
  const api = window.pywebview && window.pywebview.api;
  if (!api || typeof api[metodo] !== "function") {
    return { ok: false, mensaje: "La interfaz no está conectada a la aplicación. Ábrala con «python app.py»." };
  }
  try {
    const r = await api[metodo](...args);
    return r ?? { ok: false, mensaje: "Respuesta vacía de la aplicación." };
  } catch (e) {
    return { ok: false, mensaje: (e && e.message) || String(e) };
  }
}

// Envía un evento al registro de diagnóstico (firmador.log). Sin esperar la
// respuesta y sin lanzar nunca: el registro no debe afectar a la interfaz.
function registrar(nivel, mensaje) {
  try {
    const api = window.pywebview && window.pywebview.api;
    if (!api || typeof api.registrar_evento !== "function") return;
    Promise.resolve(api.registrar_evento(nivel, String(mensaje))).catch(() => {});
  } catch {
    /* el registro es solo diagnóstico */
  }
}

async function abrirRegistro() {
  const r = await llamar("abrir_carpeta_registros");
  if (!r.ok) aviso(r.mensaje || "No se pudo abrir la carpeta del registro.", true);
}

// Acción de los diálogos de error: abre la carpeta con firmador.log.
const ACCION_ABRIR_REGISTRO = { texto: "Abrir registro", icono: "carpeta", accion: abrirRegistro };

// «Acerca de»: versión instalada y dónde queda el registro de diagnóstico.
async function mostrarInfo() {
  const r = await llamar("info_app");
  if (!r.ok) return aviso(r.mensaje || "No se pudo leer la información de la aplicación.", true);
  mostrarDialogo({
    tipo: "info",
    titulo: `Firma Perú ${r.version}`,
    texto: "Registro de diagnóstico (firmador.log):",
    ruta: r.registros,
    acciones: [ACCION_ABRIR_REGISTRO, { texto: "Cerrar", accion: cerrarDialogo, primario: true }],
  });
}

function aviso(texto, error = false) {
  if (error) registrar("warning", `Aviso de error: ${texto}`);
  const nodo = h("div", { class: `aviso${error ? " error" : ""}` }, icono(error ? "alerta" : "info"), texto);
  el.avisos.append(nodo);
  setTimeout(() => nodo.remove(), error ? 6000 : 3500);
}

function base64ABytes(b64) {
  if (typeof Uint8Array.fromBase64 === "function") return Uint8Array.fromBase64(b64);
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  return bytes;
}

function bytesABase64(bytes) {
  if (typeof bytes.toBase64 === "function") return bytes.toBase64();
  let bin = "";
  for (let i = 0; i < bytes.length; i += 0x8000) {
    bin += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
  }
  return btoa(bin);
}

function tamanoLegible(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(0)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1).replace(".", ",")} MB`;
}

function fechaLegible(iso, conHora = true) {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("es-PE", conHora ? { dateStyle: "long", timeStyle: "medium" } : { dateStyle: "long" });
}

function plural(n, uno, varios) {
  return `${n} ${n === 1 ? uno : varios}`;
}

// ---------------------------------------------------------------- tema

function temaActual() {
  const t = document.documentElement.dataset.theme;
  if (t) return t;
  return matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
}

function actualizarBotonTema() {
  const oscuro = temaActual() === "dark";
  el.btnTema.setAttribute("aria-label", oscuro ? "Cambiar a tema claro" : "Cambiar a tema oscuro");
}

// Tema claro por defecto; solo una elección guardada de «oscuro» lo cambia (el tema del sistema ya no decide).
function iniciarTema() {
  const guardado = leerPreferencia("tema", null);
  document.documentElement.dataset.theme = guardado === "dark" ? "dark" : "light";
  actualizarBotonTema();
  el.btnTema.addEventListener("click", () => {
    const nuevo = temaActual() === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = nuevo;
    guardarPreferencia("tema", nuevo);
    actualizarBotonTema();
  });
}

// ---------------------------------------------------------------- DNIe

async function consultarDnie() {
  el.tarjeta.dataset.estado = "cargando";
  el.dnieEstado.textContent = "Buscando el DNIe…";
  el.dnieTitular.textContent = "";
  el.btnDnie.disabled = true;
  const r = await llamar("estado_dnie");
  el.btnDnie.disabled = false;
  if (r.ok) {
    estado.dnie = r;
    el.tarjeta.dataset.estado = "ok";
    el.dnieEstado.textContent = "DNIe listo para firmar";
    el.dnieTitular.textContent = r.titular;
    el.dnieTitular.title = "";
    el.dnieEmisor.textContent = r.emisor || "—";
    el.dnieVence.textContent = fechaLegible(r.valido_hasta, false);
    el.dnieDetalle.hidden = false;
  } else {
    estado.dnie = null;
    el.tarjeta.dataset.estado = "error";
    el.dnieEstado.textContent = "DNIe no disponible";
    el.dnieTitular.textContent = r.mensaje || "No se pudo leer el DNIe.";
    // El código de Windows queda a mano (y en el registro) sin recargar el mensaje.
    el.dnieTitular.title = r.codigo ? `Código ${r.codigo}` : "";
    el.dnieDetalle.hidden = true;
  }
  actualizarVistaPrevia();
}

// ---------------------------------------------------------------- indicador de carga

// Se muestra tras un breve retraso para que los PDF pequeños no parpadeen.
// `fraccion` (0..1) muestra la barra de progreso; null la oculta.
// `inmediato`: sin retraso (al soltar un archivo, para que se vea en el primer pintado).
let temporizadorCarga = null;

function mostrarCarga(texto, fraccion = null, inmediato = false) {
  el.cargadorTexto.textContent = texto;
  el.cargadorProgreso.hidden = fraccion === null;
  if (fraccion !== null) el.cargadorBarra.style.width = `${Math.round(Math.min(1, Math.max(0, fraccion)) * 100)}%`;
  if (inmediato) {
    clearTimeout(temporizadorCarga);
    temporizadorCarga = null;
    el.cargador.hidden = false;
    return;
  }
  if (!el.cargador.hidden || temporizadorCarga) return;
  temporizadorCarga = setTimeout(() => {
    temporizadorCarga = null;
    el.cargador.hidden = false;
  }, 150);
}

function ocultarCarga() {
  clearTimeout(temporizadorCarga);
  temporizadorCarga = null;
  el.cargador.hidden = true;
}

const porcentaje = (f) => `${Math.round(Math.min(1, Math.max(0, f)) * 100)} %`;

// ---------------------------------------------------------------- documento

// Diálogo nativo de selección múltiple: los PDF elegidos se agregan a la cola.
async function agregarDialogo() {
  if (estado.firmando) return;
  const r = await llamar("agregar_pdfs");
  if (!r.ok) {
    if (!r.cancelado) aviso(r.mensaje, true);
    return;
  }
  await despuesDeAgregar(r);
}

async function abrirRuta(ruta) {
  if (estado.firmando) return;
  mostrarCarga("Abriendo documento…");
  const r = await llamar("abrir_ruta", ruta);
  if (!r.ok) {
    ocultarCarga();
    aviso(r.mensaje, true);
    return;
  }
  if (r.duplicado) aviso(`«${r.nombre}» ya está en la lista.`);
  await cargarDocumento(r);
}

function avisarAgregados(r) {
  const validos = r.agregados.filter((i) => i.valido);
  const malos = r.agregados.filter((i) => !i.valido);
  if (r.duplicados.length === 1) aviso(`«${r.duplicados[0]}» ya está en la lista.`);
  else if (r.duplicados.length > 1) aviso(`${r.duplicados.length} documentos ya estaban en la lista y se omitieron.`);
  if (malos.length === 1) aviso(`«${malos[0].nombre}» no se puede firmar: ${malos[0].mensaje}`, true);
  else if (malos.length > 1) aviso(`${malos.length} archivos no son PDF válidos; quedaron marcados con «Error».`, true);
  if (validos.length > 1) aviso(`Se agregaron ${validos.length} documentos a la lista.`);
}

// Tras agregar: un solo archivo se abre (como antes); con varios se abre el
// primero solo si no hay otro documento a la vista.
async function despuesDeAgregar(r) {
  aplicarCola(r.cola);
  avisarAgregados(r);
  const validos = r.agregados.filter((i) => i.valido);
  let abrir = null;
  if (r.agregados.length + r.duplicados.length === 1) abrir = validos[0]?.id || (r.ids_duplicados || [])[0] || null;
  else if (!estado.info) abrir = validos[0]?.id || null;
  if (abrir) await abrirItem(abrir);
}

async function abrirItem(id) {
  if (estado.firmando || (id === estado.actualId && estado.doc)) return;
  mostrarCarga("Abriendo documento…");
  const r = await llamar("abrir_item", id);
  if (!r.ok) {
    ocultarCarga();
    aviso(r.mensaje, true);
    return;
  }
  await cargarDocumento(r);
}

async function refrescarCola() {
  const r = await llamar("obtener_cola");
  if (r.ok) aplicarCola(r.cola);
}

// Python manda la cola completa tras cada cambio; aquí se refleja.
function aplicarCola(cola) {
  if (!Array.isArray(cola)) return;
  estado.cola = cola;
  const ids = new Set(cola.map((i) => i.id));
  for (const id of Object.keys(estado.ajustes)) if (!ids.has(id)) delete estado.ajustes[id];
  if (estado.actualId && !ids.has(estado.actualId)) vaciarVisor();
  renderizarCola();
}

function pendientes() {
  return estado.cola.filter((i) => i.valido && (i.estado === "pendiente" || i.estado === "error"));
}

// Con 2 o más documentos por firmar (o uno que no es el que está a la vista) se
// firma por lotes; si no, el documento a la vista, como siempre.
function planFirma() {
  const pend = pendientes();
  if (pend.length >= 2 || (pend.length === 1 && pend[0].id !== estado.actualId)) return { modo: "lote", n: pend.length };
  // Un documento ya firmado en esta sesión no se vuelve a firmar por accidente
  // (antes generaba un «_firmado (2).pdf» duplicado).
  if (estado.info && estado.info.docmdp !== 1 && !actualYaFirmado()) return { modo: "uno" };
  return null;
}

function actualYaFirmado() {
  const item = estado.cola.find((i) => i.id === estado.actualId);
  return !!item && item.estado === "firmado";
}

function filaCola(item) {
  const ajuste = estado.ajustes[item.id];
  const meta = [];
  if (item.valido) meta.push(plural(item.paginas, "pág.", "págs."));
  if (item.firmas > 0) meta.push("ya firmado");
  if (ajuste && (ajuste.caja || tieneCajasPaginas(ajuste))) meta.push("posición propia");
  if (tieneMotivoPropio(ajuste)) meta.push("motivo propio");
  if (ajuste && ajuste.pagina != null) meta.push(`campo en pág. ${ajuste.pagina + 1}`);
  const etiqueta = ESTADOS_COLA[item.estado] || item.estado;
  const mostrarMensaje = item.mensaje && item.estado !== "firmado";
  return h(
    "li",
    { class: "fila-cola", "data-estado": item.estado, "aria-current": item.id === estado.actualId ? "true" : null },
    h(
      "button",
      {
        class: "fila-cola-abrir",
        type: "button",
        disabled: estado.firmando,
        title: item.salida ? `Firmado: ${item.salida}` : item.ruta || item.nombre,
        "aria-label": `${item.nombre}. ${etiqueta}${mostrarMensaje ? `: ${item.mensaje}` : ""}. ${meta.join(", ")}`,
        onclick: () => abrirItem(item.id),
      },
      h("span", { class: "fila-cola-nombre" }, item.nombre),
      h("span", { class: "fila-cola-meta" }, h("span", { class: "chip-estado", "data-estado": item.estado }, etiqueta), meta.join(" · ")),
      mostrarMensaje ? h("span", { class: "fila-cola-mensaje" }, item.mensaje) : null,
    ),
    h(
      "button",
      {
        class: "btn-icono fila-cola-quitar",
        type: "button",
        disabled: estado.firmando,
        "aria-label": `Quitar ${item.nombre} de la lista`,
        title: "Quitar de la lista",
        onclick: () => quitarItem(item.id),
      },
      icono("cerrar"),
    ),
  );
}

function renderizarCola() {
  const n = estado.cola.length;
  el.cola.hidden = n === 0;
  el.colaTotal.textContent = String(n);
  el.btnAgregar.disabled = estado.firmando;
  el.btnVaciar.disabled = estado.firmando || n === 0;
  el.listaCola.replaceChildren(...estado.cola.map(filaCola));
  const actual = el.listaCola.querySelector('[aria-current="true"]');
  if (actual) actual.scrollIntoView({ block: "nearest" });
  actualizarAjustesVisibles();
  actualizarBotonFirmar();
  actualizarTextoVacio();
}

async function quitarItem(id) {
  if (estado.firmando) return;
  const r = await llamar("quitar_item", id);
  if (!r.ok) aviso(r.mensaje, true);
  aplicarCola(r.cola); // si era el documento a la vista, el visor queda vacío
}

function vaciarCola() {
  if (estado.firmando || !estado.cola.length) return;
  mostrarDialogo({
    tipo: "pregunta",
    titulo: "¿Vaciar la lista de documentos?",
    texto: `Se quitarán ${plural(estado.cola.length, "documento", "documentos")} de la lista. Los archivos no se borran.`,
    acciones: [
      {
        texto: "Vaciar cola",
        icono: "papelera",
        primario: true,
        accion: async () => {
          cerrarDialogo();
          const r = await llamar("vaciar_cola", false);
          if (!r.ok) aviso(r.mensaje, true);
          aplicarCola(r.cola);
        },
      },
      { texto: "Cancelar", accion: cerrarDialogo },
    ],
  });
}

// Cierra el documento a la vista: lo quita de la cola y deja el visor vacío
// (las opciones de firma se mantienen).
async function cerrarDocumento() {
  if (estado.firmando || !estado.info) return;
  const r = await llamar("cerrar_documento");
  if (!r.ok) {
    aviso(r.mensaje, true);
    return;
  }
  vaciarVisor();
  aplicarCola(r.cola);
  (estado.cola.length ? el.listaCola.querySelector("button") : el.btnAbrirVacio)?.focus();
}

function vaciarVisor() {
  estado.carga++;
  estado.ticket++;
  if (estado.tareaRender) estado.tareaRender.cancel();
  estado.tareaRender = null;
  if (observador) observador.disconnect();
  observador = null;
  liberarDocumento(estado.doc);
  Object.assign(estado, { doc: null, info: null, actualId: null, total: 0, pagina: 1, viewport: null, vistaPdf: null });
  estado.miniaturas.clear();
  el.miniaturas.replaceChildren();
  el.app.dataset.estado = "vacio";
  el.vacio.hidden = false;
  el.hoja.hidden = true;
  el.docInfo.hidden = true;
  el.chipFirmas.hidden = true;
  el.notaFirmas.hidden = true;
  el.totalPaginas.textContent = "0";
  marcarOpcionPaginas(false);
  document.querySelector('input[name="pagina-firma"][value="ultima"]').checked = true;
  actualizarTextoVacio();
  actualizarAjustesVisibles();
  actualizarMotivoPanel();
  actualizarBotonFirmar();
}

function actualizarTextoVacio() {
  el.btnAbrirVacio.querySelector("span").textContent = estado.cola.length ? "Agregar PDFs" : "Abrir PDF";
  if (estado.cola.length) {
    el.vacioTitulo.textContent = "Elija un documento de la lista";
    el.vacioTexto.textContent = "Haga clic en un documento de la izquierda para verlo, o agregue más PDF.";
  } else {
    el.vacioTitulo.textContent = "Firme sus PDF con su DNIe";
    el.vacioTexto.textContent = estado.sinArrastrar
      ? "Abra uno o varios documentos PDF desde su equipo."
      : "Arrastre uno o varios documentos PDF a esta ventana o ábralos desde su equipo.";
  }
}

async function descargar(info, alProgreso = null) {
  const partes = [];
  let inicio = 0;
  for (;;) {
    const r = await llamar("leer_fragmento", info.token, inicio);
    if (!r.ok) throw new Error(r.mensaje);
    const bytes = base64ABytes(r.datos);
    partes.push(bytes);
    inicio += bytes.length;
    if (alProgreso && info.tamano) alProgreso(inicio / info.tamano);
    if (r.fin || bytes.length === 0) break;
  }
  const todo = new Uint8Array(inicio);
  let pos = 0;
  for (const p of partes) {
    todo.set(p, pos);
    pos += p.length;
  }
  return todo;
}

// Libera el documento de pdf.js (y su worker). En pdf.js 6 lo hace la tarea de carga.
function liberarDocumento(doc) {
  if (!doc) return;
  try {
    const tarea = typeof doc.destroy === "function" ? doc.destroy() : doc.loadingTask && doc.loadingTask.destroy();
    if (tarea && typeof tarea.catch === "function") tarea.catch(() => {});
  } catch {
    /* ya liberado */
  }
}

async function cargarDocumento(info) {
  const carga = ++estado.carga;
  el.hoja.classList.add("cargando");
  mostrarCarga(`Cargando «${info.nombre}»… 0 %`, 0);
  let doc;
  try {
    const datos = await descargar(info, (f) => {
      if (carga === estado.carga) mostrarCarga(`Cargando «${info.nombre}»… ${porcentaje(f)}`, f);
    });
    if (carga !== estado.carga) return; // se eligió otro documento mientras tanto
    mostrarCarga(`Preparando la vista de ${plural(info.paginas || 0, "página", "páginas")}…`);
    doc = await pdfjsLib.getDocument({
      data: datos,
      cMapUrl: `${RUTA_PDFJS}cmaps/`,
      cMapPacked: true,
      standardFontDataUrl: `${RUTA_PDFJS}standard_fonts/`,
      wasmUrl: `${RUTA_PDFJS}wasm/`,
      iccUrl: `${RUTA_PDFJS}iccs/`,
      isEvalSupported: false,
    }).promise;
  } catch (e) {
    if (carga !== estado.carga) return;
    el.hoja.classList.remove("cargando");
    ocultarCarga();
    aviso(`No se pudo mostrar el PDF: ${e.message || e}`, true);
    return;
  }
  if (carga !== estado.carga) {
    liberarDocumento(doc);
    return;
  }
  liberarDocumento(estado.doc);
  estado.doc = doc;
  estado.info = info;
  estado.actualId = info.id || null;
  estado.total = doc.numPages;
  estado.pagina = 1;
  estado.miniaturas.clear();
  mostrarMensajeRango(""); // el mensaje de «Aplicar motivo» era del documento anterior
  aplicarAjustesDelDocumento();

  el.app.dataset.estado = "documento";
  el.vacio.hidden = true;
  el.hoja.hidden = false;
  el.docInfo.hidden = false;
  el.docNombre.textContent = info.nombre;
  el.docNombre.title = info.ruta || info.nombre;
  el.docMeta.textContent = `${plural(estado.total, "página", "páginas")} · ${tamanoLegible(info.tamano)}`;
  el.totalPaginas.textContent = String(estado.total);
  el.inpPagina.max = String(estado.total);

  configurarSegunFirmas();
  actualizarDestino();
  construirMiniaturas();
  renderizarCola();
  await renderizar();
  el.hoja.classList.remove("cargando");
  if (carga === estado.carga) ocultarCarga(); // si hay otra carga en curso, ella lo cierra
  actualizarBotonFirmar();
  refrescarCola(); // la apertura pudo agregar el documento a la cola
}

// ---------------------------------------------------------------- ajustes por documento

function ajusteActual() {
  return estado.actualId ? estado.ajustes[estado.actualId] || null : null;
}

function ajusteEditable() {
  if (!estado.actualId) return null;
  if (!estado.ajustes[estado.actualId]) estado.ajustes[estado.actualId] = {};
  return estado.ajustes[estado.actualId];
}

function tieneCajasPaginas(a) {
  return Boolean(a && a.cajasPaginas && Object.keys(a.cajasPaginas).length);
}

function tieneMotivosPaginas(a) {
  return Boolean(a && a.motivosPaginas && Object.keys(a.motivosPaginas).length);
}

// El documento tiene motivo propio (el suyo o el de alguna página).
function tieneMotivoPropio(a) {
  return Boolean(a && (a.motivo != null || tieneMotivosPaginas(a)));
}

// Un ajuste sin nada propio (posición, «Página actual», posiciones ni motivos) sobra.
function ajusteVacio(a) {
  return a.caja == null && a.pagina == null && !tieneCajasPaginas(a) && !tieneMotivoPropio(a);
}

function limpiarAjuste() {
  const a = ajusteActual();
  if (a && ajusteVacio(a)) delete estado.ajustes[estado.actualId];
}

// Posición del documento a la vista: la propia del documento o la común a todos.
function cajaDocumento() {
  const a = ajusteActual();
  return (a && a.caja) || estado.caja;
}

// Posición del sello en la página n (desde 1): la propia de esa página, si el
// sello se movió en ella, o la del documento.
function cajaDePagina(n) {
  const a = ajusteActual();
  return (a && a.cajasPaginas && a.cajasPaginas[n - 1]) || cajaDocumento();
}

// La posición que se ve y se firma en la página a la vista.
function cajaVisible() {
  return cajaDePagina(estado.pagina);
}

// Al abrir un documento se refleja su «Página actual» (y se va a esa página);
// su posición propia, si la tiene, la muestra cajaVisible().
function aplicarAjustesDelDocumento() {
  const a = ajusteActual();
  const conPagina = Boolean(a && a.pagina != null);
  if (conPagina) {
    a.pagina = limitar(a.pagina, 0, estado.total - 1);
    estado.pagina = a.pagina + 1;
  }
  document.querySelector(`input[name="pagina-firma"][value="${conPagina ? "actual" : "ultima"}"]`).checked = true;
  actualizarAjustesVisibles();
}

function actualizarAjustesVisibles() {
  const varios = estado.cola.length >= 2 && Boolean(estado.info);
  el.txtCampoAyuda.textContent = varios
    ? "Arrastre el sello para ubicarlo; su tamaño es fijo. La posición y el motivo se aplican solo a esta página de este documento; " +
      "«Aplicar a todas las páginas» los usa en todo el documento y «Aplicar a todos los documentos», en todos los de la lista. " +
      "El campo de firma va en la última página de cada documento; «Página actual» solo se aplica a este."
    : "Arrastre el sello sobre la página para ubicarlo; su tamaño es fijo. La posición y el motivo se aplican solo a esta página; " +
      "«Aplicar a todas las páginas» los usa en todo el documento y «Aplicar a todos los documentos» además deja la posición como predeterminada.";
}

// La posición y el motivo de la página a la vista pasan a ser los del documento
// y las demás páginas dejan su posición y su motivo propios. Los otros
// documentos no cambian. Sin «cada_pagina» el motivo es el común y no se toca.
function aplicarATodasLasPaginas() {
  if (estado.firmando || !estado.info || !estado.actualId) return;
  const caja = { ...cajaVisible() };
  const motivo = motivoDePagina(estado.pagina);
  const a = ajusteEditable();
  a.caja = caja;
  delete a.cajasPaginas;
  if (opcionPaginas() === MODO_PAGINAS) {
    if (motivo === motivoComun()) delete a.motivo;
    else a.motivo = motivo;
    delete a.motivosPaginas;
  }
  registrar("info", `Aplicar a todas las páginas: la posición y el motivo de la página ${estado.pagina} pasan a todo el documento.`);
  posicionarSello();
  actualizarMarcas();
  actualizarMarcasPropias();
  actualizarMotivoPanel();
  renderizarCola();
  aviso("Posición y motivo aplicados a todas las páginas.");
}

// La posición y el motivo de la página a la vista pasan a ser los comunes (la
// posición, además, queda como preferencia guardada) y todos los documentos
// dejan sus posiciones y motivos propios (del documento y de cada página);
// «Página actual» de cada uno se mantiene.
function aplicarPosicionATodos() {
  if (estado.firmando || !estado.info || !estado.actualId) return;
  const motivo = motivoDePagina(estado.pagina);
  estado.caja = { ...cajaVisible() };
  guardarPreferencia("caja", estado.caja);
  estado.motivo = motivo;
  for (const [id, a] of Object.entries(estado.ajustes)) {
    delete a.caja;
    delete a.cajasPaginas;
    delete a.motivo;
    delete a.motivosPaginas;
    if (ajusteVacio(a)) delete estado.ajustes[id];
  }
  registrar("info", `Aplicar a todos los documentos: la posición y el motivo de la página ${estado.pagina} pasan a todos los documentos.`);
  posicionarSello();
  actualizarMarcas();
  actualizarMarcasPropias();
  actualizarMotivoPanel();
  renderizarCola();
  aviso("Posición y motivo aplicados a todos los documentos.");
}

// Posiciones propias por página para Python: { "índice": { x, y } }, índice desde 0.
function posicionesPaginasParaPython(a) {
  return tieneCajasPaginas(a) ? { ...a.cajasPaginas } : {};
}

// Motivos por página para Python: { "índice": motivo } (índice desde 0) de las
// páginas cuyo motivo no es `base`, el que Python usa en las demás. Python solo
// los usa con «cada_pagina» (una firma por página). En el lote `base` es el
// común y se pasa `total` (las páginas del documento): si el documento tiene
// motivo propio, llega como el motivo de cada una de sus páginas.
function motivosPaginasParaPython(a, base, total = 0) {
  const salida = {};
  if (!a) return salida;
  const propios = a.motivosPaginas || {};
  const indices = a.motivo != null && total > 0 ? Array.from({ length: total }, (_, i) => String(i)) : Object.keys(propios);
  for (const indice of indices) {
    const motivo = propios[indice] || motivoGuardadoDelDocumento(a);
    if (motivo !== base) salida[indice] = motivo;
  }
  return salida;
}

function ajustesParaPython() {
  const salida = {};
  for (const [id, a] of Object.entries(estado.ajustes)) {
    const ajuste = {};
    if (a.caja) ajuste.caja = a.caja;
    if (a.pagina != null) ajuste.pagina_firma = a.pagina;
    if (tieneCajasPaginas(a)) ajuste.posiciones_paginas = posicionesPaginasParaPython(a);
    // Python usa un solo motivo común en el lote: van las páginas con otro.
    const item = estado.cola.find((i) => i.id === id);
    const motivos = motivosPaginasParaPython(a, motivoComun(), (item && item.paginas) || 0);
    if (Object.keys(motivos).length) ajuste.motivos_paginas = motivos;
    if (Object.keys(ajuste).length) salida[id] = ajuste;
  }
  return salida;
}

// Un documento certificado (DocMDP 2 o 3) solo admite el sello en el campo de
// firma; con firmas de aprobación previas se sella igual que sin firmas.
function soloCampoDeFirma() {
  return Boolean(estado.info) && estado.info.docmdp != null;
}

function configurarSegunFirmas() {
  const n = estado.info.firmas.length;
  const certificadoSinCambios = estado.info.docmdp === 1;
  const soloCampo = soloCampoDeFirma();

  el.chipFirmas.hidden = n === 0;
  el.chipFirmas.replaceChildren(icono("escudo"), plural(n, "firma", "firmas"));

  el.notaFirmas.hidden = n === 0 && !certificadoSinCambios;
  el.notaFirmas.classList.toggle("nota-peligro", certificadoSinCambios);
  el.notaFirmas.classList.toggle("nota-aviso", !certificadoSinCambios);
  if (certificadoSinCambios) {
    el.notaFirmasTexto.textContent =
      "Este documento está certificado y no admite cambios. No se puede firmar sin invalidar su certificación.";
  } else if (soloCampo) {
    el.notaFirmasTexto.textContent =
      "Este documento está certificado. Para no invalidar su certificación, " +
      "el sello se colocará solo en el campo de la nueva firma.";
  } else if (n > 0) {
    el.notaFirmasTexto.textContent =
      `Este PDF ya tiene ${plural(n, "firma", "firmas")}. La nueva firma se agrega con su sello ` +
      `sin invalidar ${n === 1 ? "la anterior" : "las anteriores"}.`;
  }
  marcarOpcionPaginas(soloCampo);
}

// Opción de páginas: siempre «cada_pagina», sin importar la preferencia guardada.
// También vale en un documento certificado (`soloCampo`): cada página recibe su
// propio campo de firma, un cambio que la certificación permite.
function opcionPaginasPreferida(soloCampo) {
  return MODO_PAGINAS;
}

function marcarOpcionPaginas(soloCampo) {
  document.querySelector(`input[name="paginas"][value="${opcionPaginasPreferida(soloCampo)}"]`).checked = true;
  actualizarAyudaPaginas();
}

function opcionPaginas() {
  return document.querySelector('input[name="paginas"]:checked').value;
}

function actualizarAyudaPaginas() {
  const cadaPagina = opcionPaginas() === "cada_pagina";
  el.txtPaginasAyuda.hidden = !cadaPagina;
  el.txtAyudaPin.textContent = cadaPagina ? AYUDA_PIN_PROPIO : AYUDA_PIN_WINDOWS;
}

// ---------------------------------------------------------------- render

let temporizadorRender = null;
function programarRender() {
  clearTimeout(temporizadorRender);
  temporizadorRender = setTimeout(renderizar, 60);
}

async function renderizar() {
  if (!estado.doc) return;
  const ticket = ++estado.ticket;
  const pagina = await estado.doc.getPage(estado.pagina);
  if (ticket !== estado.ticket) return;

  const base = pagina.getViewport({ scale: 1 });
  if (estado.zoom.ajuste) {
    const porAncho = (el.scroll.clientWidth - MARGEN_VISOR) / base.width;
    const porAlto = (el.scroll.clientHeight - MARGEN_VISOR) / base.height;
    const escala = estado.zoom.ajuste === "pagina" ? Math.min(porAncho, porAlto) : porAncho;
    estado.zoom.escala = limitar(escala, 0.25, 4);
  }
  const vp = pagina.getViewport({ scale: estado.zoom.escala });
  estado.viewport = vp;
  estado.vistaPdf = pagina.view;
  estado.rotacionPdf = rotacionDePagina(estado.pagina, vp);

  el.hoja.style.width = `${Math.floor(vp.width)}px`;
  el.hoja.style.height = `${Math.floor(vp.height)}px`;
  posicionarSello();
  actualizarControles();

  const dpr = window.devicePixelRatio || 1;
  const lienzo = document.createElement("canvas");
  lienzo.id = "lienzo";
  lienzo.width = Math.floor(vp.width * dpr);
  lienzo.height = Math.floor(vp.height * dpr);
  lienzo.style.width = `${Math.floor(vp.width)}px`;
  lienzo.style.height = `${Math.floor(vp.height)}px`;
  lienzo.setAttribute("aria-label", `Página ${estado.pagina} de ${estado.total}`);
  lienzo.setAttribute("role", "img");

  if (estado.tareaRender) estado.tareaRender.cancel();
  const tarea = pagina.render({
    canvas: lienzo,
    viewport: vp,
    transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined,
  });
  estado.tareaRender = tarea;
  try {
    await tarea.promise;
  } catch (e) {
    if (e && e.name === "RenderingCancelledException") return;
    aviso(`No se pudo dibujar la página: ${e.message || e}`, true);
    return;
  }
  if (ticket !== estado.ticket) return;
  el.lienzo.replaceWith(lienzo);
  el.lienzo = lienzo;
}

function actualizarControles() {
  el.inpPagina.value = String(estado.pagina);
  el.btnAnt.disabled = estado.pagina <= 1;
  el.btnSig.disabled = estado.pagina >= estado.total;
  el.zoomValor.textContent = `${Math.round(estado.zoom.escala * 100)} %`;
  el.btnAjustar.setAttribute("aria-pressed", String(estado.zoom.ajuste === "ancho"));
  el.btnPagina.setAttribute("aria-pressed", String(estado.zoom.ajuste === "pagina"));
  el.lblPaginaActual.textContent = `Página actual (${estado.pagina})`;
  for (const boton of el.miniaturas.querySelectorAll(".miniatura")) {
    const actual = Number(boton.dataset.pagina) === estado.pagina;
    if (actual) boton.setAttribute("aria-current", "page");
    else boton.removeAttribute("aria-current");
  }
  actualizarEtiquetaSello();
  actualizarMarcas();
  actualizarMotivoPanel(); // el panel muestra el motivo de la página a la vista
  actualizarVistaPrevia();
}

function irAPagina(n) {
  if (!estado.doc) return;
  const nueva = limitar(Math.round(n) || 1, 1, estado.total);
  if (nueva === estado.pagina) {
    actualizarControles();
    return;
  }
  estado.pagina = nueva;
  const ajuste = ajusteActual();
  if (ajuste && ajuste.pagina != null) {
    ajuste.pagina = nueva - 1; // «Página actual» sigue a la página a la vista
    renderizarCola();
  }
  renderizar();
  const actual = el.miniaturas.querySelector(`[data-pagina="${nueva}"]`);
  if (actual) actual.scrollIntoView({ block: "nearest" });
}

function cambiarZoom(direccion) {
  if (!estado.doc) return;
  const actual = estado.zoom.escala;
  let siguiente;
  if (direccion > 0) siguiente = PASOS_ZOOM.find((p) => p > actual + 0.001) ?? PASOS_ZOOM.at(-1);
  else siguiente = [...PASOS_ZOOM].reverse().find((p) => p < actual - 0.001) ?? PASOS_ZOOM[0];
  estado.zoom = { ajuste: null, escala: siguiente };
  renderizar();
}

// Ctrl + rueda sobre la vista previa: zoom por pasos, como los botones + y −.
// El desplazamiento se acumula para que un panel táctil (muchos eventos
// pequeños) no salte un paso por evento. Sin Ctrl la rueda desplaza la página.
// Con Ctrl siempre se evita el zoom de toda la ventana, haya documento o no.
let ruedaZoomAcumulada = 0;

function zoomConRueda(e) {
  const RUEDA_POR_PASO = 50;
  const PIXELES_POR_LINEA = 40;
  if (!(e.ctrlKey || e.metaKey)) return;
  e.preventDefault();
  if (!estado.doc) return;
  const delta = e.deltaMode === 0 ? e.deltaY : e.deltaY * PIXELES_POR_LINEA;
  if (Math.sign(delta) !== Math.sign(ruedaZoomAcumulada)) ruedaZoomAcumulada = 0;
  ruedaZoomAcumulada += delta;
  if (Math.abs(ruedaZoomAcumulada) < RUEDA_POR_PASO) return;
  cambiarZoom(ruedaZoomAcumulada < 0 ? 1 : -1);
  ruedaZoomAcumulada = 0;
}

function ajustarAncho() {
  if (!estado.doc) return;
  estado.zoom.ajuste = "ancho";
  renderizar();
}

function ajustarPagina() {
  if (!estado.doc) return;
  estado.zoom.ajuste = "pagina";
  renderizar();
}

// ---------------------------------------------------------------- miniaturas

let observador = null;
let colaMiniaturas = Promise.resolve();

function construirMiniaturas() {
  if (observador) observador.disconnect();
  el.miniaturas.replaceChildren();
  const doc = estado.doc;
  observador = new IntersectionObserver(
    (entradas) => {
      for (const entrada of entradas) {
        if (!entrada.isIntersecting) continue;
        observador.unobserve(entrada.target);
        const n = Number(entrada.target.dataset.pagina);
        colaMiniaturas = colaMiniaturas.then(() => dibujarMiniatura(doc, n, entrada.target)).catch(() => {});
      }
    },
    { root: el.miniaturas, rootMargin: "200px" },
  );
  for (let n = 1; n <= estado.total; n++) {
    const hoja = h("span", { class: "miniatura-hoja", style: "aspect-ratio: 0.707" });
    const boton = h(
      "button",
      { class: "miniatura", type: "button", "data-pagina": n, "aria-label": `Ir a la página ${n}`, onclick: () => irAPagina(n) },
      hoja,
      h("span", { class: "miniatura-num" }, String(n)),
    );
    actualizarMarcaPropia(boton);
    el.miniaturas.append(h("li", {}, boton));
    observador.observe(boton);
  }
}

// Las páginas cuyo sello tiene posición propia llevan un punto junto al número;
// las que tienen motivo propio, un cuadrito.
function actualizarMarcaPropia(boton) {
  const a = ajusteActual();
  const n = Number(boton.dataset.pagina);
  const propia = Boolean(a && a.cajasPaginas && a.cajasPaginas[n - 1]);
  const motivo = Boolean(a && a.motivosPaginas && a.motivosPaginas[n - 1]);
  boton.classList.toggle("posicion-propia", propia);
  boton.classList.toggle("motivo-propio", motivo);
  const detalles = [propia ? "sello con posición propia" : null, motivo ? "motivo propio" : null].filter(Boolean);
  boton.setAttribute("aria-label", detalles.length ? `Ir a la página ${n} (${detalles.join(", ")})` : `Ir a la página ${n}`);
  if (detalles.length) boton.title = `Esta página tiene ${propia ? "su propia posición del sello" : ""}${propia && motivo ? " y " : ""}${motivo ? "su propio motivo" : ""}`;
  else boton.removeAttribute("title");
}

function actualizarMarcasPropias() {
  for (const boton of el.miniaturas.querySelectorAll(".miniatura")) actualizarMarcaPropia(boton);
}

async function dibujarMiniatura(doc, n, boton) {
  if (doc !== estado.doc) return;
  const pagina = await doc.getPage(n);
  const base = pagina.getViewport({ scale: 1 });
  const ancho = 120;
  const vp = pagina.getViewport({ scale: ancho / base.width });
  const dpr = window.devicePixelRatio || 1;
  const lienzo = document.createElement("canvas");
  lienzo.width = Math.floor(vp.width * dpr);
  lienzo.height = Math.floor(vp.height * dpr);
  await pagina.render({ canvas: lienzo, viewport: vp, transform: dpr !== 1 ? [dpr, 0, 0, dpr, 0, 0] : undefined }).promise;
  if (doc !== estado.doc) return;
  const hoja = boton.querySelector(".miniatura-hoja");
  hoja.style.aspectRatio = `${vp.width} / ${vp.height}`;
  const marca = h("span", { class: "miniatura-marca", hidden: true });
  hoja.replaceChildren(lienzo, marca);
  estado.miniaturas.set(n, { vp, view: pagina.view, marca });
  actualizarMarca(n);
}

function paginaDelCampo() {
  const a = ajusteActual();
  return a && a.pagina != null ? a.pagina + 1 : estado.total;
}

function paginasConSello() {
  const campo = paginaDelCampo();
  const valor = opcionPaginas();
  // «cada_pagina»: un sello (con su propia firma) en cada página, también en un documento certificado.
  return { campo, todas: valor === "cada_pagina" || (valor === "todas" && !soloCampoDeFirma()) };
}

function actualizarMarca(n) {
  const datos = estado.miniaturas.get(n);
  if (!datos) return;
  const { campo, todas } = paginasConSello();
  const visible = todas || n === campo;
  datos.marca.hidden = !visible;
  datos.marca.classList.toggle("es-campo", n === campo);
  if (!visible) return;
  const r = cajaAPixeles(datos.vp, datos.view, cajaDePagina(n), rotacionDePagina(n, datos.vp));
  Object.assign(datos.marca.style, {
    left: `${(r.left / datos.vp.width) * 100}%`,
    top: `${(r.top / datos.vp.height) * 100}%`,
    width: `${(r.width / datos.vp.width) * 100}%`,
    height: `${(r.height / datos.vp.height) * 100}%`,
  });
}

function actualizarMarcas() {
  for (const n of estado.miniaturas.keys()) actualizarMarca(n);
}

// ---------------------------------------------------------------- sello

// /Rotate of page n (from 1) as Python reads it when signing (`rotaciones`
// of the document); pdf.js's own value when Python did not send it.
function rotacionDePagina(n, vp) {
  const r = estado.info && Array.isArray(estado.info.rotaciones) ? estado.info.rotaciones[n - 1] : undefined;
  return Number.isFinite(r) ? r : vp.rotation;
}

// Pixel box of the stamp that firma_pdf.rect_sello will sign on this page:
// fixed size, laid out in the page's frame (turned on landscape-displayed or
// rotated pages) and shifted to fit inside.
function cajaAPixeles(vp, view, caja = cajaVisible(), rotacion = estado.rotacionPdf) {
  return rectEnPixeles(vp, rectSelloPdf(caja, view, estado.tipo, rotacion));
}

// Position { x, y } in frame fractions of a pixel box (its lower-left corner in
// the frame); the size is not stored. Python's rect_sello turns it back into
// that same box.
function pixelesACaja(r, vp = estado.viewport, view = estado.vistaPdf, rotacion = estado.rotacionPdf) {
  return posicionDeRect(rectDesdePixeles(vp, r), view, rotacion);
}

// Posición guardada (preferencia «caja» o posición propia) sin el tamaño de
// versiones anteriores: de una caja antigua { x, y, ancho, alto } se conserva
// su esquina inferior derecha (referida a A4) y el sello toma el tamaño fijo.
function posicionGuardada(c, tipo = estado.tipo) {
  const numero = (v) => typeof v === "number" && Number.isFinite(v);
  if (!c || !numero(c.x) || !numero(c.y)) return { ...TIPOS[tipo].posicion };
  const x = numero(c.ancho) ? c.x + c.ancho - TIPOS[tipo].tamano.ancho / ANCHO_A4 : c.x;
  return { x: limitar(x, 0, 1), y: limitar(c.y, 0, 1) };
}

function rectSello() {
  return {
    left: parseFloat(el.sello.style.left) || 0,
    top: parseFloat(el.sello.style.top) || 0,
    width: parseFloat(el.sello.style.width) || 0,
    height: parseFloat(el.sello.style.height) || 0,
  };
}

function aplicarRect(r) {
  el.sello.style.left = `${r.left}px`;
  el.sello.style.top = `${r.top}px`;
  el.sello.style.width = `${r.width}px`;
  el.sello.style.height = `${r.height}px`;
  actualizarMedidasSello();
  ajustarTextoSello();
}

// Ancho x alto del sello en puntos PDF: el tamaño fijo del tipo.
function actualizarMedidasSello() {
  const { ancho, alto } = TIPOS[estado.tipo].tamano;
  el.selloMedidas.textContent = `${ancho} × ${alto} pt`;
}

function posicionarSello() {
  if (!estado.viewport) return;
  aplicarRect(cajaAPixeles(estado.viewport, estado.vistaPdf));
}

// Mover el sello cambia solo la posición de la página a la vista en este
// documento; «Aplicar a todas las páginas» la extiende al documento y
// «Aplicar a todos los documentos», a todos. Se guarda en fracciones del marco:
// el mismo lugar relativo en toda página que se vea con la misma orientación.
function confirmarCaja() {
  const a = ajusteEditable();
  if (!a) return;
  const primeraVez = !a.caja && !tieneCajasPaginas(a);
  if (!a.cajasPaginas) a.cajasPaginas = {};
  a.cajasPaginas[estado.pagina - 1] = pixelesACaja(rectSello());
  actualizarMarca(estado.pagina);
  const boton = el.miniaturas.querySelector(`[data-pagina="${estado.pagina}"]`);
  if (boton) actualizarMarcaPropia(boton);
  if (primeraVez) renderizarCola(); // marca «posición propia» en la lista
}

function mover(r, dx, dy) {
  const W = estado.viewport.width;
  const H = estado.viewport.height;
  return { ...r, left: limitar(r.left + dx, 0, W - r.width), top: limitar(r.top + dy, 0, H - r.height) };
}

function iniciarArrastreSello() {
  let arrastre = null;
  el.sello.addEventListener("pointerdown", (e) => {
    if (e.button !== 0 || !estado.viewport) return;
    arrastre = { x: e.clientX, y: e.clientY, r: rectSello() };
    el.sello.setPointerCapture(e.pointerId);
    el.sello.classList.add("activo");
    el.sello.focus({ preventScroll: true });
    e.preventDefault();
  });
  el.sello.addEventListener("pointermove", (e) => {
    if (!arrastre) return;
    const dx = e.clientX - arrastre.x;
    const dy = e.clientY - arrastre.y;
    aplicarRect(mover(arrastre.r, dx, dy));
  });
  const terminar = () => {
    if (!arrastre) return;
    arrastre = null;
    el.sello.classList.remove("activo");
    confirmarCaja();
  };
  el.sello.addEventListener("pointerup", terminar);
  el.sello.addEventListener("pointercancel", terminar);
  el.sello.addEventListener("keydown", (e) => {
    const direcciones = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };
    const d = direcciones[e.key];
    if (!d || !estado.viewport) return;
    e.preventDefault();
    e.stopPropagation();
    const paso = e.shiftKey ? 10 : 2;
    aplicarRect(mover(rectSello(), d[0] * paso, d[1] * paso));
    confirmarCaja();
  });
}

function actualizarEtiquetaSello() {
  if (!estado.info) return;
  const { campo, todas } = paginasConSello();
  const esCampo = estado.pagina === campo;
  el.selloEtiqueta.textContent = esCampo ? "Campo de firma" : todas ? "Sello" : "Sin sello en esta página";
  el.sello.style.opacity = esCampo || todas ? "1" : "0.45";
  el.sello.style.borderStyle = esCampo || todas ? "solid" : "dashed";
}

// ---------------------------------------------------------------- texto del sello

const dos = (n) => String(n).padStart(2, "0");

function desfaseHorario(d, conDosPuntos) {
  const minutos = -d.getTimezoneOffset();
  const signo = minutos >= 0 ? "+" : "-";
  const hh = dos(Math.floor(Math.abs(minutos) / 60));
  const mm = dos(Math.abs(minutos) % 60);
  return conDosPuntos ? `${signo}${hh}:${mm}` : `${signo}${hh}${mm}`;
}

// Mismos formatos que firma_pdf.FORMATOS_FECHA.
function fechaSello(tipo, d = new Date()) {
  const hora = `${dos(d.getHours())}:${dos(d.getMinutes())}:${dos(d.getSeconds())}`;
  if (tipo === "visto_bueno") {
    return `${dos(d.getDate())}.${dos(d.getMonth() + 1)}.${d.getFullYear()} ${hora} ${desfaseHorario(d, true)}`;
  }
  return `${d.getFullYear()}/${dos(d.getMonth() + 1)}/${dos(d.getDate())} ${hora}${desfaseHorario(d, false)}`;
}

// ---------------------------------------------------------------- motivo

// El «Motivo» del panel funciona como la posición del sello. Sin documento
// abierto es el común a todos los documentos. Con uno abierto y «Firma real en
// cada página» (cada página es su propia firma) cambia solo la página a la
// vista; «Aplicar a todas las páginas» lo lleva a todo el documento y «Aplicar
// a todos los documentos», a todos. Con una sola firma por documento solo vale
// el común.

// Motivo común a todos los documentos: el elegido o el predeterminado del tipo.
function motivoComun() {
  return estado.motivo || estado.motivos[estado.tipo][0];
}

// Motivo guardado del documento (su ajuste `a`): el propio o el común.
function motivoGuardadoDelDocumento(a) {
  return (a && a.motivo) || motivoComun();
}

// Motivo con que se firma el documento: el suyo solo con «cada_pagina».
function motivoDelDocumento(a) {
  return opcionPaginas() === MODO_PAGINAS ? motivoGuardadoDelDocumento(a) : motivoComun();
}

// Motivo de la página n (desde 1) del documento a la vista: el propio de esa
// página, el del documento o el común.
function motivoDePagina(n) {
  const a = ajusteActual();
  const propio = opcionPaginas() === MODO_PAGINAS && a && a.motivosPaginas ? a.motivosPaginas[n - 1] : undefined;
  return propio || motivoDelDocumento(a);
}

// El panel muestra el motivo de la página a la vista (o el común, sin documento
// o sin «cada_pagina») y se resalta si es propio de la página o del documento.
function actualizarMotivoPanel() {
  const porPagina = Boolean(estado.info && estado.actualId) && opcionPaginas() === MODO_PAGINAS;
  el.selMotivo.value = porPagina ? motivoDePagina(estado.pagina) : motivoComun();
  const a = porPagina ? ajusteActual() : null;
  const dePagina = Boolean(a && a.motivosPaginas && a.motivosPaginas[estado.pagina - 1]);
  const delDocumento = !dePagina && Boolean(a && a.motivo != null);
  el.selMotivo.classList.toggle("propio", dePagina || delDocumento);
  el.selMotivo.title = !porPagina
    ? "Motivo de todos los documentos"
    : dePagina
      ? `Motivo propio de la página ${estado.pagina}`
      : delDocumento
        ? `Motivo de este documento (página ${estado.pagina})`
        : `Motivo de todos los documentos (página ${estado.pagina})`;
  actualizarRangoMotivo();
}

// La fila «Páginas» / «Aplicar motivo» se ve cuando el «Motivo» del panel
// cambia páginas (documento abierto y «cada_pagina») y no se usa al firmar.
function actualizarRangoMotivo() {
  const porPagina = Boolean(estado.info && estado.actualId) && opcionPaginas() === MODO_PAGINAS;
  el.campoMotivoRango.hidden = !porPagina;
  const bloqueado = estado.firmando || !porPagina;
  el.txtMotivoPaginas.disabled = bloqueado;
  el.btnMotivoRango.disabled = bloqueado;
  // En una parte de un expediente, «Páginas» lleva la numeración del expediente.
  const exp = porPagina ? expedienteActual() : null;
  el.txtMotivoRangoAyuda.textContent = exp ? `Esta parte: hojas ${exp.desde}-${exp.hasta} del expediente.` : "";
  el.txtMotivoRangoAyuda.hidden = !exp;
  el.txtMotivoPaginas.placeholder = exp ? "Ej.: 300-310" : "Ej.: 3-7, 10";
  el.btnMotivoRango.title = exp
    ? "Aplica el motivo elegido a las páginas escritas del expediente, en cada parte de la lista que las contiene"
    : "Aplica el motivo elegido a las páginas escritas de este documento";
}

// Parte de un expediente que la aplicación dividió, según el nombre del archivo:
// «<raíz>_parteNNdeMM» con los sufijos de cada firma («_firmado», «_vb»), quizá
// « (2)», y «.pdf». Devuelve { raiz, numero, total } o null si no es una parte.
function parteDeExpediente(nombre) {
  const m = /^(.+)_parte(\d{2,})de(\d{2,})(?:_firmado|_vb| \(\d+\))*\.pdf$/i.exec(String(nombre || ""));
  if (!m) return null;
  const numero = Number(m[2]);
  const total = Number(m[3]);
  if (numero < 1 || numero > total) return null;
  return { raiz: m[1], numero, total };
}

// El expediente del documento a la vista, si este es una de sus partes:
// { total (de partes), porParte, partes (las de la cola: id, numero, paginas),
// desde y hasta (hojas del expediente de la parte a la vista) }, o null.
// Una «parte» con más páginas que una parte no lo es (archivo renombrado).
function expedienteActual() {
  const porParte = estado.info && estado.info.paginas_por_parte;
  const parte = porParte && estado.actualId ? parteDeExpediente(estado.info.nombre) : null;
  if (!parte || estado.total > porParte) return null;
  const raiz = parte.raiz.toLowerCase();
  const partes = [];
  for (const item of estado.cola) {
    const p = item.id === estado.actualId ? parte : parteDeExpediente(item.nombre);
    const paginas = item.id === estado.actualId ? estado.total : item.paginas || 0;
    if (p && p.total === parte.total && p.raiz.toLowerCase() === raiz && paginas <= porParte) {
      partes.push({ id: item.id, numero: p.numero, paginas });
    }
  }
  if (!partes.some((p) => p.id === estado.actualId)) partes.push({ id: estado.actualId, numero: parte.numero, paginas: estado.total });
  const desde = (parte.numero - 1) * porParte + 1;
  return { total: parte.total, porParte, partes, desde, hasta: desde + estado.total - 1 };
}

// Hojas `texto` del expediente `exp` repartidas en sus partes de la cola:
// { partes: [{ id, numero, indices }], paginas } o { error } si alguna está
// fuera del expediente o en una parte que no está en la lista.
function hojasDelExpediente(texto, exp) {
  // Sin la última parte en la lista no se sabe cuántas páginas tiene el expediente.
  const ultima = exp.partes.find((p) => p.numero === exp.total);
  const paginas = (exp.total - 1) * exp.porParte + (ultima ? ultima.paginas : exp.porParte);
  const fueraDe = ultima
    ? `del expediente: las páginas van de 1 a ${paginas}`
    : `del expediente: tiene ${exp.total} partes de hasta ${exp.porParte} páginas`;
  const rango = paginasDeRango(texto, paginas, fueraDe);
  if (rango.error) return rango;
  const porId = new Map();
  for (const indice of rango.indices) {
    const numero = Math.floor(indice / exp.porParte) + 1;
    const local = indice % exp.porParte;
    const partes = exp.partes.filter((p) => p.numero === numero);
    if (!partes.length) {
      return { error: `La página ${indice + 1} está en la parte ${numero} de ${exp.total}, que no está en la lista. Agregue esa parte o quite esa página del rango.` };
    }
    for (const p of partes) {
      if (local >= p.paginas) return { error: `La página ${indice + 1} no está en la parte ${numero}: esa parte tiene ${p.paginas} páginas.` };
      if (!porId.has(p.id)) porId.set(p.id, { id: p.id, numero, indices: [] });
      porId.get(p.id).indices.push(local);
    }
  }
  return { partes: [...porId.values()], paginas: rango.indices.length };
}

// «Aplicar motivo» en una parte: las páginas escritas son del expediente y el
// motivo pasa a cada parte de la cola que las contiene, como si se eligiera a
// mano en cada página de esa parte. Si alguna página no se puede, nada cambia.
function aplicarMotivoAlExpediente(exp) {
  const hojas = hojasDelExpediente(el.txtMotivoPaginas.value, exp);
  if (hojas.error) {
    mostrarMensajeRango(hojas.error, true);
    return;
  }
  const motivo = el.selMotivo.value;
  let cambiaLista = false;
  for (const { id, indices } of hojas.partes) {
    const a = estado.ajustes[id] || (estado.ajustes[id] = {});
    const antes = tieneMotivoPropio(a);
    fijarMotivoDePaginas(a, indices, motivo);
    if (ajusteVacio(a)) delete estado.ajustes[id];
    if (antes !== tieneMotivoPropio(estado.ajustes[id])) cambiaLista = true;
  }
  const paginas = plural(hojas.paginas, "página", "páginas");
  const partes = plural(new Set(hojas.partes.map((p) => p.numero)).size, "parte", "partes");
  registrar("info", `Motivo aplicado a ${paginas} del expediente en ${partes}.`);
  actualizarMarcasPropias();
  if (cambiaLista) renderizarCola(); // marca «motivo propio» en la lista
  actualizarMotivoPanel();
  actualizarVistaPrevia();
  mostrarMensajeRango(`Motivo aplicado a ${paginas} en ${partes}.`);
}

// Da `motivo` a las páginas `indices` (desde 0) del ajuste `a`, como al elegirlo
// a mano en cada una: si es el motivo del documento, la página deja el propio.
// Devuelve si quedó como propio y cuántas páginas del documento tienen motivo propio.
function fijarMotivoDePaginas(a, indices, motivo) {
  const propio = motivo !== motivoGuardadoDelDocumento(a);
  if (!a.motivosPaginas) a.motivosPaginas = {};
  for (const indice of indices) {
    if (propio) a.motivosPaginas[indice] = motivo;
    else delete a.motivosPaginas[indice];
  }
  const total = Object.keys(a.motivosPaginas).length;
  if (!total) delete a.motivosPaginas;
  return { propio, total };
}

// El firmante cambia el «Motivo» del panel. Con un documento abierto y
// «cada_pagina» cambia solo la página a la vista: elegir el motivo del
// documento le quita el propio. Si no, cambia el común.
function cambiarMotivoDelPanel() {
  const motivo = el.selMotivo.value;
  const a = estado.info && opcionPaginas() === MODO_PAGINAS ? ajusteEditable() : null;
  if (!a) {
    estado.motivo = motivo;
    const quitados = depurarMotivos();
    registrar(
      "info",
      `Motivo común cambiado${quitados ? ` (${plural(quitados, "motivo propio quedó igual y se quitó", "motivos propios quedaron iguales y se quitaron")})` : ""}.`,
    );
  } else {
    const antes = tieneMotivoPropio(a);
    const { propio, total } = fijarMotivoDePaginas(a, [estado.pagina - 1], motivo);
    registrar(
      "info",
      `Motivo de la página ${estado.pagina}: ${propio ? "propio" : "el del documento"} (${plural(total, "página", "páginas")} con motivo propio en este documento).`,
    );
    limpiarAjuste();
    const boton = el.miniaturas.querySelector(`[data-pagina="${estado.pagina}"]`);
    if (boton) actualizarMarcaPropia(boton);
    if (antes !== tieneMotivoPropio(ajusteActual())) renderizarCola(); // marca «motivo propio» en la lista
  }
  actualizarMotivoPanel();
  actualizarVistaPrevia();
}

// Páginas de `texto` («3-7, 10»: números y rangos desde 1, separados por comas)
// en un documento de `total` páginas. Devuelve { indices } (desde 0, ordenados
// y sin repetir) o { error } con el mensaje para el firmante; `fueraDe` completa
// el mensaje de una página fuera de rango.
function paginasDeRango(texto, total, fueraDe = `del documento: las páginas van de 1 a ${total}`) {
  const EJEMPLO_RANGO = "Use números de página y rangos separados por comas, por ejemplo: 3-7, 10.";
  const partes = String(texto || "").split(",").map((parte) => parte.trim());
  if (partes.every((parte) => !parte)) return { error: `Escriba las páginas. ${EJEMPLO_RANGO}` };
  const indices = new Set();
  for (const parte of partes) {
    if (!parte) return { error: `Hay una coma sin página. ${EJEMPLO_RANGO}` };
    const m = /^(\d+)(?:\s*-\s*(\d+))?$/.exec(parte);
    if (!m) return { error: `«${parte}» no es una página ni un rango. ${EJEMPLO_RANGO}` };
    const desde = Number(m[1]);
    const hasta = m[2] === undefined ? desde : Number(m[2]);
    if (desde > hasta) return { error: `El rango ${parte} está invertido: escríbalo de menor a mayor (${hasta}-${desde}).` };
    if (desde < 1 || hasta > total) return { error: `«${parte}» está fuera ${fueraDe}.` };
    for (let n = desde; n <= hasta; n++) indices.add(n - 1);
  }
  return { indices: [...indices].sort((x, y) => x - y) };
}

function mostrarMensajeRango(texto, error = false) {
  el.txtMotivoRangoMensaje.textContent = texto;
  el.txtMotivoRangoMensaje.hidden = !texto;
  el.txtMotivoRangoMensaje.classList.toggle("error", error);
}

// «Aplicar motivo»: el motivo elegido en el panel pasa a las páginas escritas
// en «Páginas» del documento a la vista, igual que si se eligiera a mano en
// cada una (en una parte de un expediente, páginas del expediente). La posición
// del sello no cambia. Un texto inválido no cambia nada.
function aplicarMotivoARango() {
  if (estado.firmando || !estado.info || !estado.actualId || opcionPaginas() !== MODO_PAGINAS) return;
  const exp = expedienteActual();
  if (exp) {
    aplicarMotivoAlExpediente(exp);
    return;
  }
  const rango = paginasDeRango(el.txtMotivoPaginas.value, estado.total);
  if (rango.error) {
    mostrarMensajeRango(rango.error, true);
    return;
  }
  const a = ajusteEditable();
  const antes = tieneMotivoPropio(a);
  const { total } = fijarMotivoDePaginas(a, rango.indices, el.selMotivo.value);
  const paginas = plural(rango.indices.length, "página", "páginas");
  registrar("info", `Motivo aplicado a ${paginas} (${plural(total, "página", "páginas")} con motivo propio en este documento).`);
  limpiarAjuste();
  actualizarMarcasPropias();
  if (antes !== tieneMotivoPropio(ajusteActual())) renderizarCola(); // marca «motivo propio» en la lista
  actualizarMotivoPanel();
  actualizarVistaPrevia();
  mostrarMensajeRango(`Motivo aplicado a ${paginas}.`);
}

// Quita, en todos los documentos, los motivos propios que ya no lo son: el del
// documento igual al común y los de página iguales al del documento; o todos
// (`todos`, al cambiar de tipo: la lista cerrada es otra). Devuelve cuántos quitó.
function depurarMotivos(todos = false) {
  const comun = motivoComun();
  let quitados = 0;
  for (const [id, a] of Object.entries(estado.ajustes)) {
    if (a.motivo != null && (todos || a.motivo === comun)) {
      delete a.motivo;
      quitados++;
    }
    const base = motivoGuardadoDelDocumento(a);
    for (const [indice, motivo] of Object.entries(a.motivosPaginas || {})) {
      if (todos || motivo === base) {
        delete a.motivosPaginas[indice];
        quitados++;
      }
    }
    if (a.motivosPaginas && !tieneMotivosPaginas(a)) delete a.motivosPaginas;
    if (ajusteVacio(a)) delete estado.ajustes[id];
  }
  if (quitados) {
    actualizarMarcasPropias();
    renderizarCola();
  }
  return quitados;
}

function textoSello() {
  const valores = {
    firmante: estado.dnie ? estado.dnie.titular : "NOMBRE DEL TITULAR",
    motivo: motivoDePagina(estado.pagina),
    fecha: fechaSello(estado.tipo),
  };
  return TIPOS[estado.tipo].plantilla.replace(/\{(\w+)\}/g, (_, clave) => valores[clave]);
}

const px = (v) => `${v}px`;

// Reproduce la composición de firma_pdf.estilo_sello en píxeles (1 pt = viewport.scale px).
function ajustarTextoSello() {
  const r = rectSello();
  // The signed appearance is turned by θ against the page's /Rotate: upright on
  // pages displayed in portrait, vertical (reads upward) on pages displayed in
  // landscape. The preview turns its content the same way.
  const rot = estado.viewport
    ? giroEnPantalla(estado.vistaPdf, estado.rotacionPdf, estado.viewport.rotation)
    : 0;
  const girado = rot === 90 || rot === 270;
  const W = girado ? r.height : r.width;
  const H = girado ? r.width : r.height;
  Object.assign(el.selloContenido.style, {
    width: px(W),
    height: px(H),
    transform: `translate(-50%, -50%) rotate(${rot}deg)`,
  });
  const s = estado.viewport ? estado.viewport.scale : 1;
  const margen = Math.max(2 * s, Math.min(W, H) * 0.06);
  let area;
  if (estado.tipo === "visto_bueno") {
    // Igual que firma_pdf.geometria_sello: imagen en el 55 % superior, alineada
    // a la izquierda y apoyada sobre el texto; el texto, debajo y sin superponerse.
    const separacion = Math.max(1 * s, H * 0.03);
    const limite = H * PROPORCION_IMAGEN_VB;
    const zona = { x0: margen, y0: margen, x1: W - margen, y1: limite - separacion / 2 };
    const icono = el.selloIcono;
    const conImagen = Boolean(estado.imagenes.imagen_vb) && icono.naturalWidth > 0;
    icono.hidden = !conImagen;
    el.selloMarca.toggleAttribute("hidden", conImagen);
    const [ancho0, alto0] = conImagen ? [icono.naturalWidth, icono.naturalHeight] : [100, 100];
    const escala = Math.max(0, Math.min((zona.x1 - zona.x0) / ancho0, (zona.y1 - zona.y0) / alto0));
    const ancho = ancho0 * escala;
    const alto = alto0 * escala;
    Object.assign((conImagen ? icono : el.selloMarca).style, {
      width: px(ancho),
      height: px(alto),
      left: px(zona.x0),
      top: px(zona.y1 - alto),
    });
    area = { izquierda: margen, derecha: margen, arriba: limite + separacion / 2, abajo: margen };
  } else {
    let izquierda = margen;
    const img = el.selloLogo;
    const conLogo = Boolean(estado.imagenes.logo) && img.naturalWidth > 0;
    img.hidden = !conLogo;
    if (conLogo) {
      const anchoLogo = W * PROPORCION_LOGO;
      const escala = Math.max(0, Math.min((anchoLogo - margen) / img.naturalWidth, (H - 2 * margen) / img.naturalHeight));
      const ancho = img.naturalWidth * escala;
      const alto = img.naturalHeight * escala;
      Object.assign(img.style, { width: px(ancho), height: px(alto), left: px(margen), top: px((H - alto) / 2) });
      izquierda = margen + ancho + margen;
    }
    area = { izquierda, derecha: margen, arriba: margen, abajo: margen };
  }
  const anchoArea = Math.max(1, W - area.izquierda - area.derecha);
  const altoArea = Math.max(1, H - area.arriba - area.abajo);
  Object.assign(el.selloTexto.style, {
    left: px(area.izquierda),
    top: px(area.arriba),
    width: px(anchoArea),
    height: px(altoArea),
  });
  // El mayor tamaño de letra (hasta el máximo del tipo) con el que el texto cabe.
  const lineas = el.selloLineas;
  const cabe = (tam) => {
    lineas.style.fontSize = px(tam);
    return lineas.scrollHeight <= altoArea + 0.5;
  };
  const maximo = TIPOS[estado.tipo].tamMaximo * s;
  if (!cabe(maximo)) {
    let menor = TAM_MINIMO * s;
    let mayor = maximo;
    while (mayor - menor > 0.2 * s) {
      const medio = (menor + mayor) / 2;
      if (cabe(medio)) menor = medio;
      else mayor = medio;
    }
    cabe(menor);
  }
}

function actualizarVistaPrevia() {
  el.selloLineas.textContent = textoSello();
  ajustarTextoSello();
}

// ---------------------------------------------------------------- tipo de sello y logo

// Al cambiar de tipo el sello cambia de tamaño: se mantiene su esquina inferior
// derecha en el marco (referida a la página a la vista, o a A4 si no hay documento).
function posicionAjustadaAlTipo(c, anterior, tipo) {
  const view = estado.vistaPdf || [0, 0, ANCHO_A4, 842];
  const [anchoMarco] = tamanoMarco(view, giroDeSello(view, estado.vistaPdf ? estado.rotacionPdf : 0));
  const diferencia = (TIPOS[anterior].tamano.ancho - TIPOS[tipo].tamano.ancho) / anchoMarco;
  return { x: limitar(c.x + diferencia, 0, 1), y: c.y };
}

function cajaDelTipo(anterior, tipo) {
  estado.caja = posicionAjustadaAlTipo(estado.caja, anterior, tipo);
  for (const a of Object.values(estado.ajustes)) {
    if (a.caja) a.caja = posicionAjustadaAlTipo(a.caja, anterior, tipo);
    for (const [i, c] of Object.entries(a.cajasPaginas || {})) a.cajasPaginas[i] = posicionAjustadaAlTipo(c, anterior, tipo);
  }
  guardarPreferencia("caja", estado.caja);
}

function aplicarTipo(tipo, { cambiarCaja = false, guardar = false } = {}) {
  if (!TIPOS[tipo]) tipo = "firma";
  const anterior = estado.tipo;
  estado.tipo = tipo;
  for (const radio of document.querySelectorAll('input[name="tipo"]')) radio.checked = radio.value === tipo;
  el.sello.dataset.tipo = tipo;
  el.campoLogo.hidden = tipo !== "firma";
  el.campoImagenVb.hidden = tipo !== "visto_bueno";
  el.txtTipoAyuda.textContent = TIPOS[tipo].ayuda;
  // Se ofrecen los motivos del tipo y se elige el predeterminado (el primero).
  el.selMotivo.replaceChildren(...estado.motivos[tipo].map((motivo) => h("option", { value: motivo }, motivo)));
  // El común vuelve al predeterminado. Otro tipo, otra lista cerrada: se quitan
  // los motivos propios de documentos y páginas. Con el mismo tipo sobran los
  // que quedan iguales.
  estado.motivo = null;
  if (anterior !== tipo) {
    const quitados = depurarMotivos(true);
    if (quitados) registrar("info", `Cambio de tipo de sello: ${plural(quitados, "motivo propio quitado", "motivos propios quitados")}.`);
  } else depurarMotivos();
  actualizarMotivoPanel();
  if (cambiarCaja && anterior !== tipo) cajaDelTipo(anterior, tipo);
  posicionarSello(); // el sello toma el tamaño fijo del tipo
  actualizarMarcas();
  if (estado.info) actualizarDestino(); // el nombre sugerido cambia con el tipo (_firmado / _vb)
  if (guardar) {
    llamar("guardar_tipo", tipo).then((r) => {
      if (!r.ok) aviso(r.mensaje, true);
    });
  }
  actualizarVistaPrevia();
}

// Imágenes del sello: logo («Firma»; `fija`: es siempre el logo inicial del
// programa, solo se muestra) e imagen de arriba («Visto bueno»; se elige y
// `quitar` es su botón «Quitar imagen»).
const SELECTORES = {
  logo: { prefijo: "logo", sello: "sello-logo", fija: true },
  imagen_vb: {
    prefijo: "imagen-vb", sello: "sello-icono", api: "imagen_vb", nombre: "imagen", quitar: "btn-quitar-imagen-vb",
    elegir: "Elegir imagen…", cambiar: "Cambiar imagen…",
    guardado: "Imagen guardada. Se usará en sus próximos vistos buenos.",
  },
};

function mostrarImagen(clave, imagen) {
  const c = SELECTORES[clave];
  estado.imagenes[clave] = imagen || null;
  const hay = Boolean(estado.imagenes[clave]);
  const vista = $(`${c.prefijo}-img`);
  const sello = $(c.sello);
  vista.hidden = !hay;
  $(`${c.prefijo}-vacio`).toggleAttribute("hidden", hay);
  $(`${c.prefijo}-vista`).classList.toggle("con-logo", hay);
  if (c.quitar) $(c.quitar).hidden = !hay;
  if (!c.fija) $(`btn-${c.prefijo}-texto`).textContent = hay ? c.cambiar : c.elegir;
  if (hay) {
    vista.src = imagen.datos;
    sello.src = imagen.datos;
  } else {
    vista.removeAttribute("src");
    sello.removeAttribute("src");
  }
  actualizarVistaPrevia();
}

async function cargarConfig() {
  const r = await llamar("obtener_config");
  if (!r.ok) return;
  for (const tipo of Object.keys(MOTIVOS_INICIALES)) {
    const lista = r.motivos && r.motivos[tipo];
    if (Array.isArray(lista) && lista.length) estado.motivos[tipo] = lista;
  }
  // Una caja guardada por versiones anteriores se convierte con el tamaño del tipo guardado.
  const guardada = leerPreferencia("caja", null);
  if (guardada !== null) estado.caja = posicionGuardada(guardada, TIPOS[r.tipo] ? r.tipo : "firma");
  aplicarTipo(r.tipo, { cambiarCaja: guardada === null && r.tipo !== estado.tipo });
  mostrarImagen("logo", r.logo);
  mostrarImagen("imagen_vb", r.imagen_vb);
}

async function elegirImagen(clave) {
  const c = SELECTORES[clave];
  const r = await llamar(`elegir_${c.api}`);
  if (!r.ok) {
    if (!r.cancelado) aviso(r.mensaje, true);
    return;
  }
  mostrarImagen(clave, r[clave]);
  aviso(c.guardado);
}

async function quitarImagen(clave) {
  const r = await llamar(`quitar_${SELECTORES[clave].api}`);
  if (!r.ok) {
    aviso(r.mensaje, true);
    return;
  }
  mostrarImagen(clave, null);
}

function actualizarDestino() {
  const plan = planFirma();
  const lote = Boolean(plan && plan.modo === "lote");
  el.lblGuardarComo.textContent = lote ? "Guardar todos en una carpeta" : "Elegir dónde guardar";
  if (lote) {
    const sinCarpeta = pendientes().some((i) => !i.ruta);
    if (el.chkGuardarComo.checked) {
      el.txtDestino.textContent = "Al empezar se le pedirá una carpeta, una sola vez; todos los documentos firmados se guardarán allí.";
    } else if (sinCarpeta) {
      el.txtDestino.textContent =
        "Cada documento se guardará junto a su original como «…_firmado.pdf». Para los arrastrados sin carpeta de origen se le pedirá una carpeta, una sola vez.";
    } else {
      el.txtDestino.textContent = "Cada documento se guardará junto a su original como «…_firmado.pdf», sin reemplazar archivos.";
    }
    return;
  }
  if (!estado.info) {
    el.txtDestino.textContent = "Se guardará junto al original.";
    return;
  }
  if (!estado.info.ruta) {
    // Abierto como bytes (arrastrado sin ruta): no hay carpeta del original.
    el.txtDestino.textContent = "Se le preguntará dónde guardar al firmar (por defecto, en Descargas).";
  } else if (el.chkGuardarComo.checked) {
    el.txtDestino.textContent = "Se le preguntará dónde guardar al firmar.";
  } else {
    const sugeridas = estado.info.salidas_sugeridas || {};
    const nombre = (sugeridas[estado.tipo] || estado.info.salida_sugerida).split(/[\\/]/).pop();
    el.txtDestino.textContent = `Se guardará como «${nombre}» junto al original.`;
  }
}

// Por qué el botón «Firmar» está desactivado (null si está activo).
function motivoBotonDesactivado(plan) {
  if (estado.firmando) return "firma en curso";
  if (plan) return null;
  if (!estado.info) return "sin documento abierto";
  if (estado.info.docmdp === 1) return "documento certificado (DocMDP 1)";
  if (actualYaFirmado()) return "documento ya firmado en esta sesión";
  return "sin documentos pendientes";
}

let ultimoMotivoBloqueo; // undefined: aún no se registró nada

function actualizarBotonFirmar() {
  const plan = planFirma();
  const motivo = motivoBotonDesactivado(plan);
  if (motivo !== ultimoMotivoBloqueo) {
    // Solo cuando cambia el motivo, no en cada actualización.
    if (motivo) registrar("info", `Botón Firmar desactivado: ${motivo}.`);
    else if (ultimoMotivoBloqueo) registrar("info", `Botón Firmar activo (modo ${plan.modo}).`);
    ultimoMotivoBloqueo = motivo;
  }
  el.btnFirmarTexto.textContent = estado.firmando
    ? "Firmando…"
    : plan && plan.modo === "lote"
      ? `Firmar ${plural(plan.n, "documento", "documentos")}`
      : !plan && actualYaFirmado()
        ? "Documento ya firmado"
        : "Firmar documento";
  el.btnFirmar.disabled = !plan || estado.firmando;
  el.btnCerrarDoc.disabled = estado.firmando;
  el.btnAbrir.disabled = estado.firmando;
  el.btnAbrirVacio.disabled = estado.firmando;
  const sinDocumento = estado.firmando || !estado.info || !estado.actualId;
  el.btnPosicionPaginas.disabled = sinDocumento;
  el.btnPosicionTodos.disabled = sinDocumento;
  actualizarRangoMotivo();
  actualizarDestino();
}

// ---------------------------------------------------------------- diálogo

function ponerProgreso(fraccion) {
  const porcentaje = Math.round(limitar(fraccion, 0, 1) * 100);
  el.dialogoProgresoValor.style.width = `${porcentaje}%`;
  el.dialogoProgreso.setAttribute("aria-valuenow", String(porcentaje));
}

function mostrarDialogo({ tipo, titulo, texto, ruta = null, acciones = [], progreso = null, nota = null, lista = [], pin = false }) {
  if (tipo === "error") registrar("error", `Diálogo de error «${titulo}»: ${texto}`);
  if (el.dialogoFondo.hidden) estado.focoPrevio = document.activeElement;
  el.dialogo.dataset.tipo = tipo;
  el.inpPin.value = "";
  el.dialogoPin.hidden = !pin;
  el.dialogoTitulo.textContent = titulo;
  el.dialogoTexto.textContent = texto;
  el.dialogoRuta.hidden = !ruta;
  el.dialogoRuta.textContent = ruta || "";
  el.dialogoProgreso.hidden = progreso === null;
  if (progreso !== null) ponerProgreso(progreso);
  el.dialogoNota.hidden = !nota;
  el.dialogoNota.textContent = nota || "";
  el.dialogoLista.hidden = !lista.length;
  el.dialogoLista.replaceChildren(...lista.map((t) => (t instanceof Node ? t : h("li", {}, t))));
  el.dialogoAcciones.replaceChildren(
    ...acciones.map((a) =>
      h(
        "button",
        { class: `btn ${a.primario ? "btn-primario" : "btn-secundario"}`, type: "button", onclick: a.accion },
        a.icono ? icono(a.icono) : null,
        h("span", {}, a.texto),
      ),
    ),
  );
  el.dialogoFondo.hidden = false;
  const primero = el.dialogoAcciones.querySelector("button");
  (pin ? el.inpPin : primero || el.dialogo).focus();
}

function cerrarDialogo() {
  if (el.dialogo.dataset.tipo === "pin" && estado.firmando) return;
  el.inpPin.value = "";
  el.dialogoPin.hidden = true;
  el.dialogoFondo.hidden = true;
  if (estado.focoPrevio && estado.focoPrevio.focus) estado.focoPrevio.focus();
  // Cerrar el diálogo del PIN (Cancelar, Escape) equivale a no darlo.
  const resolver = resolverPin;
  resolverPin = null;
  if (resolver) resolver(null);
}

// ---------------------------------------------------------------- PIN propio

// Promesa pendiente de `pedirPin`. El PIN nunca se guarda en `estado`: vive
// solo en el campo (que se vacía al cerrar) y en la variable local de quien
// firma, hasta enviarlo a Python.
let resolverPin = null;

// Pide el PIN del DNIe en la aplicación («Firma real en cada página»).
// Devuelve el PIN, o null si el usuario cancela.
function pedirPin(texto) {
  return new Promise((resolver) => {
    mostrarDialogo({
      tipo: "clave",
      titulo: "PIN del DNIe",
      texto,
      nota: NOTA_PIN_PROPIO,
      pin: true,
      acciones: [
        { texto: "Firmar", icono: "pluma", primario: true, accion: aceptarPin },
        { texto: "Cancelar", accion: cerrarDialogo },
      ],
    });
    resolverPin = resolver;
  });
}

function aceptarPin() {
  const pin = el.inpPin.value;
  el.inpPin.value = "";
  if (!pin) {
    el.inpPin.focus();
    return;
  }
  const resolver = resolverPin;
  resolverPin = null;
  cerrarDialogo();
  if (resolver) resolver(pin);
}

function atraparFoco(e) {
  if (el.dialogoFondo.hidden || e.key !== "Tab") return;
  const enfocables = [...el.dialogo.querySelectorAll("button, input")].filter((n) => !n.closest("[hidden]") && !n.disabled);
  if (!enfocables.length) {
    e.preventDefault();
    return;
  }
  const primero = enfocables[0];
  const ultimo = enfocables.at(-1);
  if (e.shiftKey && document.activeElement === primero) {
    e.preventDefault();
    ultimo.focus();
  } else if (!e.shiftKey && document.activeElement === ultimo) {
    e.preventDefault();
    primero.focus();
  }
}

// ---------------------------------------------------------------- firma

function opcionesComunes() {
  return { tipo: estado.tipo, motivo: motivoComun(), lugar: el.txtLugar.value };
}

async function firmar() {
  if (estado.firmando || el.btnFirmar.disabled) return;
  const plan = planFirma();
  registrar("info", `Clic en Firmar: plan ${plan ? `${plan.modo}${plan.n ? ` (${plan.n} documentos)` : ""}` : "ninguno"}.`);
  if (!plan) return;
  if (plan.modo === "lote") {
    await firmarLote();
    return;
  }
  let destino = null;
  if (el.chkGuardarComo.checked || !estado.info.ruta) {
    registrar("info", `Firmar: se pide dónde guardar (${estado.info.ruta ? "«Elegir dónde guardar» marcado" : "PDF sin ruta de origen"}).`);
    const r = await llamar("elegir_destino", estado.tipo);
    if (!r.ok) {
      registrar("info", `Firmar: «Guardar como» ${r.cancelado ? "cancelado" : `falló: ${r.mensaje}`}.`);
      if (!r.cancelado) aviso(r.mensaje, true);
      return;
    }
    destino = r.ruta;
  }
  const ajuste = ajusteActual();
  const paginas = opcionPaginas();
  const opciones = {
    ...opcionesComunes(),
    // El motivo del documento y, aparte, las páginas con otro (solo con una firma por página).
    motivo: motivoDelDocumento(ajuste),
    caja: cajaDocumento(),
    posiciones_paginas: posicionesPaginasParaPython(ajuste),
    motivos_paginas: paginas === MODO_PAGINAS ? motivosPaginasParaPython(ajuste, motivoDelDocumento(ajuste)) : {},
    paginas,
    pagina_firma: ajuste && ajuste.pagina != null ? ajuste.pagina : -1,
    destino,
  };

  // «Firma real en cada página»: el PIN se pide UNA vez aquí y no se guarda.
  let pin = null;
  if (opciones.paginas === "cada_pagina") {
    if (estado.info.no_dividir) {
      // Ya tiene firmas y es demasiado largo para dividirlo: se avisa sin pedir el PIN.
      registrar("info", "Firmar: el PDF ya tiene firmas y supera el límite de páginas por parte; no se pide el PIN.");
      mostrarDialogo({
        tipo: "error",
        titulo: "No se puede firmar",
        texto: estado.info.no_dividir,
        acciones: [{ texto: "Cerrar", primario: true, accion: cerrarDialogo }],
      });
      return;
    }
    registrar("info", "Firmar: se pide el PIN en la aplicación (firma real en cada página).");
    pin = await pedirPin(
      `Se firmará cada una de las ${plural(estado.total, "página", "páginas")} con su propia firma digital.${textoPartes(estado.total)} Escriba el PIN una sola vez.`,
    );
    if (pin === null) {
      registrar("info", "Firmar: ingreso del PIN cancelado; no se firma.");
      return;
    }
  }

  estado.firmando = true;
  actualizarBotonFirmar();
  if (pin === null) {
    mostrarDialogo({
      tipo: "pin",
      titulo: "Confirme el PIN en la ventana de Windows",
      texto: "Windows abrirá su propio cuadro de diálogo para el PIN del DNIe. Si no lo ve, revise la barra de tareas.",
    });
  } else {
    // Avance página por página (eventos "paginas" de progresoLote) con «Cancelar».
    estado.lote = { total: 1, indice: 1, hechos: 0, nombre: estado.info.nombre, cancelando: false, unico: true, pinProvisto: true };
    mostrarDialogoLote();
  }
  const r = await llamar("firmar", pin === null ? opciones : { ...opciones, pin });
  pin = null;
  estado.lote = null;
  estado.firmando = false;
  actualizarBotonFirmar();
  refrescarCola(); // el documento queda «Firmado» (o «Error») en la lista

  if (!r.ok && r.cancelado) {
    // El usuario canceló «Guardar como» o la firma página por página: sin error.
    cerrarDialogo();
    if (r.mensaje) aviso(r.mensaje);
    return;
  }
  if (r.ok && r.partes && r.partes.length) {
    // Documento largo dividido en partes: una carpeta con un PDF por parte.
    mostrarDialogo({
      tipo: "ok",
      titulo: "Documento firmado en partes",
      texto: `${plural(r.paginas_selladas.length, "página firmada", "páginas firmadas")}, cada una con su propia firma digital, en ${plural(r.partes.length, "parte", "partes")}. Guardadas en:`,
      ruta: r.carpeta,
      acciones: [
        { texto: "Abrir carpeta", icono: "carpeta", primario: true, accion: () => mostrarEnCarpeta(r.partes[0]) },
        { texto: "Cerrar", accion: cerrarDialogo },
      ],
    });
  } else if (r.ok) {
    const previas = r.firmas_previas > 0 ? ` El PDF ya tenía ${plural(r.firmas_previas, "firma", "firmas")}.` : "";
    const sellos =
      opciones.paginas === "cada_pagina"
        ? `${plural(r.paginas_selladas.length, "página firmada", "páginas firmadas")}, cada una con su propia firma digital.${previas}`
        : r.modo === "solo_campo"
          ? `El documento está certificado; el sello se colocó solo en el campo de firma (página ${r.pagina_firma + 1}).`
          : `Sello en ${plural(r.paginas_selladas.length, "página", "páginas")} de ${r.total_paginas} y 1 firma digital.${previas}`;
    mostrarDialogo({
      tipo: "ok",
      titulo: "Documento firmado",
      texto: sellos,
      ruta: r.salida,
      acciones: [
        { texto: "Abrir PDF firmado", icono: "doc", primario: true, accion: () => abrirGenerado(r.salida) },
        { texto: "Mostrar en carpeta", icono: "carpeta", accion: () => mostrarEnCarpeta(r.salida) },
        { texto: "Cerrar", accion: cerrarDialogo },
      ],
    });
  } else {
    mostrarDialogo({
      tipo: "error",
      titulo: "No se pudo firmar",
      texto: r.mensaje || "Error desconocido.",
      acciones: [
        { texto: "Reintentar", primario: true, accion: () => { cerrarDialogo(); firmar(); } },
        ACCION_ABRIR_REGISTRO,
        { texto: "Cerrar", accion: cerrarDialogo },
      ],
    });
    consultarDnie();
  }
}

// ---------------------------------------------------------------- firma por lotes

// Firma todos los pendientes en Python, uno tras otro y con una sola sesión del
// DNIe. El avance llega por window.firmador.progresoLote; al final, el resumen.
async function firmarLote() {
  const opciones = {
    ...opcionesComunes(),
    caja: estado.caja,
    // Opción común: no se toma del control, que en un PDF certificado se fuerza a «solo la página de firma».
    paginas: opcionPaginasPreferida(false),
    en_carpeta: el.chkGuardarComo.checked,
    ajustes: ajustesParaPython(),
  };
  // «Firma real en cada página»: un solo PIN para todos los documentos del lote.
  let pin = null;
  if (opciones.paginas === "cada_pagina") {
    registrar("info", "Lote: se pide el PIN en la aplicación, una vez para todos los documentos.");
    pin = await pedirPin(
      `Se firmará cada página de ${plural(pendientes().length, "documento", "documentos")} con su propia firma digital. Escriba el PIN una sola vez para todos.`,
    );
    if (pin === null) {
      registrar("info", "Lote: ingreso del PIN cancelado; no se firma.");
      return;
    }
  }
  estado.firmando = true;
  estado.lote = null;
  renderizarCola();
  const r = await llamar("firmar_lote", pin === null ? opciones : { ...opciones, pin });
  pin = null;
  estado.firmando = false;
  estado.lote = null;
  if (r.cola) aplicarCola(r.cola);
  else refrescarCola();
  renderizarCola();
  if (!r.ok && r.cancelado) {
    if (!el.dialogoFondo.hidden) cerrarDialogo(); // canceló la elección de carpeta
    return;
  }
  if (!r.ok) {
    mostrarDialogo({
      tipo: "error",
      titulo: "No se pudo firmar",
      texto: r.mensaje || "Error desconocido.",
      acciones: [ACCION_ABRIR_REGISTRO, { texto: "Cerrar", accion: cerrarDialogo }],
    });
    return;
  }
  mostrarResumenLote(r);
  if (r.detenido === "tarjeta") consultarDnie();
}

function mostrarDialogoLote() {
  mostrarDialogo({
    tipo: "pin",
    titulo: "Preparando la firma…",
    texto: "Abriendo el DNIe.",
    progreso: 0,
    nota: notaDialogoLote(estado.lote),
    acciones: [{ texto: "Cancelar", accion: cancelarLote }],
  });
  actualizarDialogoLote();
}

function notaDialogoLote(l) {
  if (!l) return NOTA_PIN_LOTE;
  return l.pinPorPagina ? NOTA_PIN_POR_PAGINA : l.pinProvisto ? NOTA_PIN_PROVISTO : NOTA_PIN_LOTE;
}

// «Firmando página X de N» de la firma real en cada página (null si no aplica);
// en un documento dividido, «Parte X de Y · Firmando página A de B».
function textoPaginas(l) {
  const p = l.paginas;
  if (!p || !p.total) return null;
  const pagina = `Firmando página ${Math.min(p.hechas + 1, p.total)} de ${p.total}`;
  return p.partes > 1 ? `Parte ${p.parte} de ${p.partes} · ${pagina}` : pagina;
}

// Aviso del diálogo del PIN cuando el documento se dividirá en partes ("" si no).
function textoPartes(paginas) {
  const porParte = estado.info && estado.info.paginas_por_parte;
  if (!porParte || paginas <= porParte) return "";
  const partes = Math.ceil(paginas / porParte);
  return ` Como tiene más de ${porParte} páginas, se guardará en ${partes} partes de hasta ${porParte} páginas, dentro de una carpeta.`;
}

function actualizarDialogoLote() {
  const l = estado.lote;
  if (!l || el.dialogo.dataset.tipo !== "pin") return;
  const p = l.paginas;
  const fraccionPaginas = p && p.total ? p.hechas / p.total : 0;
  if (l.unico) {
    // Un documento, página por página.
    el.dialogoTitulo.textContent = textoPaginas(l) || "Preparando la firma…";
    el.dialogoTexto.textContent = l.cancelando ? "Cancelando: no se guardará ningún archivo." : l.nombre || "Abriendo el DNIe.";
    ponerProgreso(fraccionPaginas);
    return;
  }
  el.dialogoTitulo.textContent = l.indice ? `Firmando ${l.indice} de ${l.total}` : "Preparando la firma…";
  const detalle = textoPaginas(l);
  if (l.cancelando) {
    el.dialogoTexto.textContent = p
      ? `${l.nombre || "Documento actual"}: se detendrá sin guardar este documento.`
      : `${l.nombre || "Documento actual"}: se detendrá al terminar este documento.`;
  } else {
    el.dialogoTexto.textContent = l.nombre ? (detalle ? `${l.nombre}: ${detalle.toLowerCase()}` : l.nombre) : "Abriendo el DNIe.";
  }
  ponerProgreso(l.total ? (l.hechos + fraccionPaginas) / l.total : 0);
}

async function cancelarLote() {
  const l = estado.lote;
  if (!l || l.cancelando) return;
  l.cancelando = true;
  const boton = el.dialogoAcciones.querySelector("button");
  if (boton) {
    boton.disabled = true;
    boton.querySelector("span").textContent = "Cancelando…";
  }
  actualizarDialogoLote();
  await llamar("cancelar_lote");
}

function progresoLote(evento) {
  if (!evento) return;
  if (evento.evento === "inicio") {
    estado.lote = { total: evento.total, indice: 0, hechos: 0, nombre: "", cancelando: false, pinProvisto: Boolean(evento.pin_provisto) };
    mostrarDialogoLote();
    return;
  }
  if (evento.evento === "pin_por_pagina") {
    // El DNIe no aceptó el PIN en silencio: Windows lo pedirá en cada página (y en
    // cada documento que sigue en el lote). Se avisa en la nota del diálogo de avance.
    if (estado.lote) estado.lote.pinPorPagina = true;
    registrar("info", "El DNIe pide el PIN en cada página: Windows mostrará su cuadro del PIN.");
    if (el.dialogo.dataset.tipo === "pin") {
      el.dialogoNota.textContent = NOTA_PIN_POR_PAGINA;
      el.dialogoNota.hidden = false;
    }
    return;
  }
  if (evento.evento === "paginas") {
    // Firma real en cada página: avance dentro del documento en curso.
    if (estado.lote) {
      estado.lote.paginas = { hechas: evento.hechas, total: evento.total, parte: evento.parte, partes: evento.partes };
      actualizarDialogoLote();
    }
    return;
  }
  if (evento.evento !== "archivo") return;
  const item = estado.cola.find((i) => i.id === evento.id);
  if (item) {
    item.estado = evento.estado;
    item.mensaje = evento.mensaje || null;
    if (evento.salida) item.salida = evento.salida;
  }
  if (estado.lote) {
    estado.lote.indice = evento.indice;
    estado.lote.nombre = evento.nombre;
    estado.lote.paginas = null; // otro documento: su avance por página empieza de nuevo
    if (evento.estado !== "firmando") estado.lote.hechos = evento.indice;
  }
  renderizarCola();
  actualizarDialogoLote();
}

function mostrarResumenLote(r) {
  const n = r.firmados.length;
  const m = r.errores.length;
  const k = r.omitidos.length;
  let texto = `${plural(n, "firmado", "firmados")}, ${m} con error, ${plural(k, "omitido", "omitidos")}.`;
  if (r.pendientes) texto += ` ${plural(r.pendientes, "documento quedó pendiente", "documentos quedaron pendientes")}.`;
  if (r.mensaje) texto = `${r.mensaje} ${texto}`;
  // Dónde quedó cada documento firmado, y luego los problemas.
  const lista = [
    ...r.firmados.map((f) =>
      h(
        "li",
        { class: "salida-lote" },
        h("strong", {}, f.partes && f.partes.length ? `${f.nombre} (${plural(f.partes.length, "parte", "partes")})` : f.nombre),
        h("span", { class: "salida-ruta" }, f.salida),
      ),
    ),
    ...[...r.errores, ...r.omitidos].map((e) => h("li", { class: "salida-error" }, `${e.nombre}: ${e.mensaje}`)),
  ];
  // «Abrir carpeta» solo tiene sentido si todos se guardaron en la misma carpeta.
  const carpetas = new Set(r.firmados.map((f) => f.salida.replace(/[\\/][^\\/]*$/, "").toLowerCase()));
  const carpetaUnica = n && carpetas.size === 1 ? r.firmados[0].salida.replace(/[\\/][^\\/]*$/, "") : null;
  const acciones = [];
  if (carpetaUnica) {
    acciones.push({ texto: "Abrir carpeta", icono: "carpeta", primario: true, accion: () => mostrarEnCarpeta(r.firmados[0].salida) });
  }
  if (r.pendientes && r.detenido !== "tarjeta") {
    acciones.push({ texto: "Continuar con los pendientes", icono: "pluma", primario: !n, accion: () => { cerrarDialogo(); firmar(); } });
  }
  acciones.push({ texto: "Firmar más documentos", icono: "mas", accion: firmarMas });
  const conProblemas = r.detenido === "tarjeta" || r.detenido === "pin_cancelado" || n === 0;
  if (conProblemas || m) acciones.push(ACCION_ABRIR_REGISTRO);
  acciones.push({ texto: "Cerrar", accion: cerrarDialogo });
  mostrarDialogo({
    // Con errores parciales se usa el ícono de advertencia, no el check de éxito.
    tipo: conProblemas ? "error" : m || r.detenido ? "pregunta" : "ok",
    titulo: r.detenido ? "Firma detenida" : m ? "Firma terminada con errores" : "Documentos firmados",
    texto: carpetaUnica ? `${texto} Guardados en:` : texto,
    ruta: carpetaUnica,
    lista,
    acciones,
  });
}

// Quita de la lista los ya firmados para seguir con otros documentos.
async function firmarMas() {
  cerrarDialogo();
  const r = await llamar("vaciar_cola", true);
  if (!r.ok) {
    aviso(r.mensaje, true);
    return;
  }
  aplicarCola(r.cola);
  const siguiente = pendientes()[0];
  if (!estado.info && siguiente) await abrirItem(siguiente.id);
  else if (!estado.cola.length) agregarDialogo();
}

async function abrirGenerado(ruta) {
  const r = await llamar("abrir_archivo", ruta);
  if (!r.ok) aviso(r.mensaje, true);
}

async function mostrarEnCarpeta(ruta) {
  const r = await llamar("mostrar_en_carpeta", ruta);
  if (!r.ok) aviso(r.mensaje, true);
}

// ---------------------------------------------------------------- arrastrar y soltar

// Cada «drop» pasa por: "esperando" (la respuesta de Python) -> "ruta" (Python
// respondió: lo que tiene ruta se abre o agrega por ruta y el resto se lee por
// bytes) o "bytes" (Python no respondió a tiempo: cada File se lee en JS y se
// envía a Python). Así el mismo archivo nunca se abre dos veces.
//
// Python responde a cada «drop» con window.firmador.alSoltar(rutas), también
// con [] si pywebview no dio ninguna ruta. No basta un temporizador corto:
// pywebview serializa el evento completo en este mismo «drop» (bloquea el hilo
// de la interfaz) y solo después lo envía a Python, así que un temporizador
// armado al soltar podía vencer antes de que llegara la ruta, y el PDF se abría
// por bytes (lento con documentos grandes) aunque Python tuviera la ruta.
let soltado = null; // { fase, temporizador, archivos }
let subiendo = false;

const nombreDeRuta = (ruta) => String(ruta).split(/[\\/]/).pop().toLowerCase();

function soltarArchivo(e) {
  if (soltado) clearTimeout(soltado.temporizador);
  soltado = null;
  const archivos = [...((e.dataTransfer && e.dataTransfer.files) || [])];
  if (!archivos.length) return; // sin File en JS: quedan solo las rutas que entregue Python
  const pdfs = archivos.filter((a) => /\.pdf$/i.test(a.name));
  let rechazo = null;
  if (estado.firmando) rechazo = ["Espere a que termine la firma para agregar documentos.", false];
  else if (subiendo) rechazo = ["Espere a que terminen de abrirse los documentos anteriores.", false];
  else if (!pdfs.length) rechazo = ["Solo se pueden abrir archivos PDF.", true];
  if (rechazo) {
    soltado = { fase: "rechazado", temporizador: null, archivos: [] }; // también se ignoran las rutas de Python
    aviso(...rechazo);
    return;
  }
  if (pdfs.length < archivos.length) {
    aviso(`Se omitieron ${plural(archivos.length - pdfs.length, "archivo que no es PDF", "archivos que no son PDF")}.`);
  }
  const actual = { fase: "esperando", temporizador: null, archivos: pdfs };
  soltado = actual;
  // El indicador se ve desde el primer pintado tras soltar (la capa ya se quitó)
  // y sigue mientras llega la ruta, se lee el archivo y Python lo analiza.
  mostrarCarga(pdfs.length === 1 ? `Abriendo «${pdfs[0].name}»…` : `Abriendo ${pdfs.length} documentos…`, null, true);
  if (estado.sinArrastrar) {
    leerSoltadoPorBytes(actual); // pywebview no entrega rutas: no hay nada que esperar
    return;
  }
  // La espera empieza cuando termina el «drop» (y la serialización de pywebview).
  setTimeout(() => {
    if (soltado !== actual || actual.fase !== "esperando") return;
    actual.temporizador = setTimeout(() => leerSoltadoPorBytes(actual), ESPERA_RUTA_SOLTAR);
  }, 0);
}

function leerSoltadoPorBytes(actual) {
  if (soltado !== actual || actual.fase !== "esperando") return;
  actual.fase = "bytes";
  agregarSoltados([], actual.archivos);
}

// Envía un File a Python por fragmentos. `abrir`: abrirlo (uno solo) o solo agregarlo a la cola.
async function subirArchivo(archivo, abrir) {
  let datos;
  try {
    datos = new Uint8Array(await archivo.arrayBuffer());
  } catch {
    return { ok: false, mensaje: `No se pudo leer «${archivo.name}». Use el botón «Agregar PDFs».` };
  }
  const inicio = await llamar("abrir_bytes_inicio", archivo.name, datos.length);
  if (!inicio.ok) return inicio;
  for (let pos = 0; pos < datos.length; pos += TAM_SUBIDA) {
    mostrarCarga(`Leyendo «${archivo.name}»… ${porcentaje(pos / datos.length)}`, pos / datos.length);
    const r = await llamar("abrir_bytes_fragmento", inicio.token, bytesABase64(datos.subarray(pos, pos + TAM_SUBIDA)));
    if (!r.ok) return r;
  }
  mostrarCarga(`Analizando «${archivo.name}»…`);
  return llamar("abrir_bytes_fin", inicio.token, abrir);
}

// Alternativa sin ruta: un archivo se abre como antes; varios se agregan a la cola.
async function abrirArchivosSoltados(archivos) {
  if (estado.firmando || subiendo || !archivos.length) return;
  subiendo = true;
  const cargaAntesDeSoltar = estado.carga;
  try {
    if (archivos.length === 1) {
      const r = await subirArchivo(archivos[0], true);
      if (!r.ok) {
        aviso(r.mensaje, true);
        return;
      }
      if (estado.firmando) return;
      if (r.duplicado) aviso(`«${r.nombre}» ya está en la lista.`);
      await cargarDocumento(r);
      return;
    }
    const resultado = { agregados: [], duplicados: [], ids_duplicados: [], cola: null };
    for (const archivo of archivos) {
      const r = await subirArchivo(archivo, false);
      if (!r.ok) {
        aviso(r.mensaje, true);
        continue;
      }
      resultado.cola = r.cola;
      if (r.duplicado) {
        resultado.duplicados.push(r.item.nombre);
        resultado.ids_duplicados.push(r.item.id);
      } else {
        resultado.agregados.push(r.item);
      }
    }
    if (resultado.cola) await despuesDeAgregar(resultado);
  } finally {
    subiendo = false;
    // Si no se llegó a abrir ningún documento (error o solo se agregaron a la
    // cola), se cierra aquí; si se abrió, cargarDocumento ya lo cerró.
    if (estado.carga === cargaAntesDeSoltar) ocultarCarga();
  }
}

// Rutas soltadas (de pywebview) y, si hubo Files sin ruta, esos por bytes.
// Cierra el indicador si al final no se llegó a cargar ningún documento.
async function agregarSoltados(rutas, archivosSinRuta) {
  const cargaAntesDeSoltar = estado.carga;
  try {
    if (!rutas.length) {
      await abrirArchivosSoltados(archivosSinRuta);
      return;
    }
    if (rutas.length === 1 && !archivosSinRuta.length) {
      await abrirRuta(rutas[0]);
      return;
    }
    const r = await llamar("agregar_rutas", rutas);
    if (!r.ok) {
      aviso(r.mensaje, true);
      return;
    }
    await despuesDeAgregar(r);
    if (archivosSinRuta.length) await abrirArchivosSoltados(archivosSinRuta);
  } finally {
    if (estado.carga === cargaAntesDeSoltar) ocultarCarga();
  }
}

function iniciarArrastrarSoltar() {
  let contador = 0;
  let seguridad = null;
  const terminar = () => {
    contador = 0;
    clearTimeout(seguridad);
    el.app.classList.remove("arrastrando");
  };
  // Fase de captura (true): se ejecuta antes que cualquier listener que
  // detenga la propagación, así el aviso de arrastre nunca queda congelado.
  window.addEventListener(
    "dragenter",
    (e) => {
      if (!e.dataTransfer || ![...e.dataTransfer.types].includes("Files")) return;
      contador++;
      el.app.classList.add("arrastrando");
    },
    true,
  );
  window.addEventListener(
    "dragleave",
    () => {
      contador = Math.max(0, contador - 1);
      if (!contador) terminar();
    },
    true,
  );
  window.addEventListener(
    "dragover",
    (e) => {
      e.preventDefault();
      // Si el arrastre se cancela fuera de la ventana no llega «dragleave»:
      // sin «dragover» durante 1 s se quita el aviso.
      clearTimeout(seguridad);
      seguridad = setTimeout(terminar, 1000);
    },
    true,
  );
  window.addEventListener(
    "drop",
    (e) => {
      e.preventDefault();
      terminar();
      // El File se toma ahora (sincrónicamente): dataTransfer deja de ser
      // legible cuando termina el evento. Se prefiere la ruta completa que
      // entrega Python (pywebview) con window.firmador.alSoltar.
      soltarArchivo(e);
    },
    true,
  );
  window.addEventListener("dragend", terminar, true);
}

window.firmador = {
  // Python responde a cada «drop» con las rutas completas de los PDF soltados
  // (una, varias o ninguna: [] si pywebview no dio rutas).
  alSoltar: (rutas) => {
    rutas = (Array.isArray(rutas) ? rutas : [rutas]).filter(Boolean);
    let sinRuta = [];
    if (soltado) {
      if (soltado.fase !== "esperando") return; // rechazado o ya se abre por bytes
      clearTimeout(soltado.temporizador);
      soltado.fase = "ruta";
      const conRuta = new Set(rutas.map(nombreDeRuta));
      sinRuta = soltado.archivos.filter((a) => !conRuta.has(a.name.toLowerCase()));
    }
    if (!rutas.length && !sinRuta.length) return;
    if (estado.firmando || subiendo) {
      ocultarCarga();
      return;
    }
    agregarSoltados(rutas, sinRuta);
  },
  alSoltarInvalido: () => {
    if (soltado) clearTimeout(soltado.temporizador);
    soltado = null;
    aviso("Solo se pueden abrir archivos PDF.", true);
  },
  sinArrastrar: () => {
    estado.sinArrastrar = true;
    actualizarTextoVacio();
  },
  progresoLote,
};

// ---------------------------------------------------------------- atajos

function escribiendo(e) {
  const t = e.target;
  return t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement || t instanceof HTMLSelectElement;
}

function atajos(e) {
  atraparFoco(e);
  if (e.key === "Escape" && !el.dialogoFondo.hidden) {
    cerrarDialogo();
    return;
  }
  if (!el.dialogoFondo.hidden) return;
  const ctrl = e.ctrlKey || e.metaKey;
  if (ctrl && e.key.toLowerCase() === "o") {
    e.preventDefault();
    agregarDialogo();
  } else if (ctrl && e.key.toLowerCase() === "w") {
    e.preventDefault();
    cerrarDocumento();
  } else if (ctrl && e.key === "Enter") {
    e.preventDefault();
    firmar();
  } else if (ctrl && (e.key === "+" || e.key === "=")) {
    e.preventDefault();
    cambiarZoom(1);
  } else if (ctrl && e.key === "-") {
    e.preventDefault();
    cambiarZoom(-1);
  } else if (ctrl && e.key === "0") {
    e.preventDefault();
    ajustarAncho();
  } else if (ctrl && e.key === "9") {
    e.preventDefault();
    ajustarPagina();
  } else if (!ctrl && !escribiendo(e) && estado.doc && e.target !== el.sello) {
    const saltos = { PageDown: 1, PageUp: -1, ArrowRight: 1, ArrowLeft: -1 };
    if (e.key in saltos) {
      e.preventDefault();
      irAPagina(estado.pagina + saltos[e.key]);
    } else if (e.key === "Home") {
      e.preventDefault();
      irAPagina(1);
    } else if (e.key === "End") {
      e.preventDefault();
      irAPagina(estado.total);
    }
  }
}

// ---------------------------------------------------------------- inicio

function iniciar() {
  iniciarTema();
  estado.caja = posicionGuardada(leerPreferencia("caja", null), "firma");
  el.txtLugar.value = leerPreferencia("lugar", "");
  aplicarTipo("firma");
  el.chkGuardarComo.checked = Boolean(leerPreferencia("guardarComo", false));
  actualizarVistaPrevia();
  actualizarDestino();

  el.btnAbrir.addEventListener("click", agregarDialogo);
  el.btnAbrirVacio.addEventListener("click", agregarDialogo);
  el.btnAgregar.addEventListener("click", agregarDialogo);
  el.btnVaciar.addEventListener("click", vaciarCola);
  el.btnCerrarDoc.addEventListener("click", cerrarDocumento);
  el.btnPosicionPaginas.addEventListener("click", aplicarATodasLasPaginas);
  el.btnPosicionTodos.addEventListener("click", aplicarPosicionATodos);

  el.btnAnt.addEventListener("click", () => irAPagina(estado.pagina - 1));
  el.btnSig.addEventListener("click", () => irAPagina(estado.pagina + 1));
  el.inpPagina.addEventListener("change", () => irAPagina(Number(el.inpPagina.value)));
  el.btnMenos.addEventListener("click", () => cambiarZoom(-1));
  el.btnMas.addEventListener("click", () => cambiarZoom(1));
  el.btnAjustar.addEventListener("click", ajustarAncho);
  el.btnPagina.addEventListener("click", ajustarPagina);
  el.scroll.addEventListener("wheel", zoomConRueda, { passive: false });
  new ResizeObserver(() => {
    if (estado.zoom.ajuste) programarRender();
  }).observe(el.scroll);

  el.btnDnie.addEventListener("click", consultarDnie);
  el.btnAbrirRegistro.addEventListener("click", abrirRegistro);
  el.btnInfo.addEventListener("click", mostrarInfo);
  for (const radio of document.querySelectorAll('input[name="paginas"], input[name="pagina-firma"]')) {
    radio.addEventListener("change", () => {
      if (radio.name === "paginas") {
        guardarPreferencia("paginas", radio.value);
        actualizarAyudaPaginas();
        actualizarMotivoPanel();
        actualizarVistaPrevia();
      }
      if (radio.name === "pagina-firma") {
        // «Página actual» es un ajuste de este documento; los demás siguen en su última página.
        const a = ajusteEditable();
        if (a) {
          if (radio.value === "actual") a.pagina = estado.pagina - 1;
          else delete a.pagina;
          limpiarAjuste();
          renderizarCola();
        }
      }
      actualizarEtiquetaSello();
      actualizarMarcas();
    });
  }
  for (const radio of document.querySelectorAll('input[name="tipo"]')) {
    radio.addEventListener("change", () => {
      if (radio.checked) aplicarTipo(radio.value, { cambiarCaja: true, guardar: true });
    });
  }
  el.selMotivo.addEventListener("change", cambiarMotivoDelPanel);
  el.btnMotivoRango.addEventListener("click", aplicarMotivoARango);
  // Enter en «Páginas» equivale a «Aplicar motivo»; al escribir se borra el mensaje anterior.
  el.txtMotivoPaginas.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      aplicarMotivoARango();
    }
  });
  el.txtMotivoPaginas.addEventListener("input", () => mostrarMensajeRango(""));
  el.txtLugar.addEventListener("input", () => guardarPreferencia("lugar", el.txtLugar.value));
  for (const [clave, c] of Object.entries(SELECTORES)) {
    if (!c.fija) $(`btn-${c.prefijo}`).addEventListener("click", () => elegirImagen(clave));
    if (c.quitar) $(c.quitar).addEventListener("click", () => quitarImagen(clave));
    $(c.sello).addEventListener("load", ajustarTextoSello);
  }
  el.chkGuardarComo.addEventListener("change", () => {
    guardarPreferencia("guardarComo", el.chkGuardarComo.checked);
    actualizarDestino();
  });
  el.btnFirmar.addEventListener("click", firmar);
  // Enter en el campo del PIN equivale a «Firmar» (Escape lo cierra, ver `atajos`).
  el.inpPin.addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      aceptarPin();
    }
  });

  iniciarArrastreSello();
  iniciarArrastrarSoltar();
  document.addEventListener("keydown", atajos);

  const conectar = () => {
    cargarConfig();
    consultarDnie();
    refrescarCola();
  };
  if (window.pywebview && window.pywebview.api) conectar();
  else window.addEventListener("pywebviewready", conectar, { once: true });
}

iniciar();
