// Sección Vectorizar: lista de imágenes, pedidos, resultado y descargas.
import { $, $$, api, aviso, descargar, imagenesDe, leer, resuelto, SIN_SERVIDOR } from "./util.js";
import { Cancelado, crearVelo, trabajo } from "./trabajos.js";
import { E, it } from "./estado.js";
import { pintarCampos } from "./ajustes.js";
import { iniciarLienzo, montarLienzos, pintarError, vaciarLienzos } from "./lienzo.js";

const clase = p => p >= 85 ? "bien" : p >= 72 ? "medio" : "mal";
const alDia = x => !!x?.res && !x.trabajo && !x.sucio;
let velo = () => {};
let zip = null;          // trabajo del ZIP en curso
let lote = null;         // {parar} mientras corre «Vectorizar todas»

// ------------------------------------------------------------------ imágenes
export async function agregar(archivos) {
  const nuevos = imagenesDe(archivos);
  if (!nuevos.length) return aviso("Eso no parece una imagen.", true);
  if (!E.info) return aviso(SIN_SERVIDOR, true);
  const antes = E.items.length;
  for (const f of nuevos) {
    try {
      const d = await leer(f);
      const presetIni = $("#preset").value || "logo_color";
      E.items.push({ ...d, opciones: { ...E.info.defecto, ...E.info.presets[presetIni] }, preset: presetIni,
        borrar: [], recortar: null, res: null, estado: "nueva",
        n: 0, trabajo: "", sucio: false, espera: null });   // n = último pedido; sucio = res no corresponde a los ajustes
    } catch (e) { aviso(e.message, true); }
  }
  if (E.items.length === antes) return;
  if (E.actual < 0 || !it()) seleccionar(antes);
  else seleccionar(E.items.length - 1);
}
function pintarLista() {
  const l = $("#lista"), activo = l.contains(document.activeElement) ? document.activeElement : null;
  const foco = activo?.className, filaFoco = activo ? [...l.children].indexOf(activo.closest("li")) : -1;
  l.innerHTML = "";
  E.items.forEach((x, i) => {
    const f = document.createElement("li");
    f.className = "fila" + (i === E.actual ? " sel" : "");
    const p = x.res?.metricas?.puntaje;
    const [txt, cls] = x.estado === "trabajando" ? ["…", ""] : x.estado === "error" ? ["error", "mal"]
      : x.estado === "cancelada" ? ["cancelada", ""] : p != null ? [p, clase(p)] : ["nueva", ""];
    f.innerHTML = `<button type="button" class="elegir"><img alt=""><span class="n"></span><span class="chip ${cls}"></span></button>
      <button type="button" class="x">✕</button>`;
    const el = $(".elegir", f), chip = $(".chip", f), quitarla = $(".x", f);
    chip.textContent = txt; chip.title = x.estado === "error" ? x.error || "" : "";
    if (i === E.actual) el.setAttribute("aria-current", "true");
    $("img", f).src = x.url; $(".n", f).textContent = $(".n", f).title = x.nombre;
    quitarla.title = `Quitar ${x.nombre}`; quitarla.setAttribute("aria-label", quitarla.title);
    el.onclick = () => seleccionar(i);
    quitarla.onclick = () => quitar(i);
    l.appendChild(f);
  });
  if (foco && E.items.length) $(`.${foco}`, l.children[Math.min(filaFoco, E.items.length - 1)])?.focus({ preventScroll: true });
  $("#lote").hidden = E.items.length < 2;
  pintarEstado();
}
function teclasLista(e) {
  const paso = { ArrowUp: -1, ArrowDown: 1 }[e.key];
  if (e.ctrlKey || e.altKey || e.metaKey) return;
  if (paso) {
    e.preventDefault();
    const i = Math.min(E.items.length - 1, Math.max(0, E.actual + paso));
    if (i !== E.actual) seleccionar(i, true);
    $(".sel .elegir", $("#lista"))?.focus();
  } else if (e.key === "Delete") {
    const i = [...$("#lista").children].indexOf(e.target.closest("li"));     // la que tiene el foco, no la elegida
    e.preventDefault();
    if (i < 0 || e.repeat) return;
    quitar(i);
    if (!E.items.length) $("#archivo").focus();
  }
}
// Velo y botones salen siempre del estado de la imagen elegida, no de qué pedido terminó al último.
function pintarEstado() {
  const x = it(), listo = alDia(x);
  velo(zip ? { texto: "Armando el ZIP…", ...zip.avance } : x?.trabajo ? { texto: x.trabajo, ...x.avance } : null);
  $("#btnVectorizar").disabled = !x;
  $("#btnVectorizar").classList.toggle("pendiente", !!x?.sucio && !x.trabajo);
  if (x?.auto && document.activeElement === $("#btnAuto")) $("#btnVectorizar").focus();
  $("#btnAuto").disabled = !x || !!x.auto;
  $("#vectorizarTodas").textContent = lote ? "Detener" : "Vectorizar todas";
  $$(".descargas [data-fmt]").forEach(b => {
    b.disabled = !listo;
    b.title = x?.res && !listo ? "Este resultado no corresponde a tus ajustes: pulsa «Vectorizar»"
      : b.dataset.fmt === "png" ? "Hoja de comparación" : "";
  });
  $("#btnZip").disabled = !!zip || !E.items.some(alDia);
}
function olvidarPedido(x) {
  ++x.n; clearTimeout(x.espera);
  x.cancelar?.();                    // el servidor deja de trabajar en algo que ya nadie quiere
  x.cancelar = x.avance = null; x.trabajo = ""; x.auto = false;
}
function quitar(i) {
  olvidarPedido(E.items[i]); resuelto(E.items[i]);
  E.items.splice(i, 1);
  if (i < E.actual || E.actual >= E.items.length) E.actual--;
  seleccionar(E.actual);
}
function seleccionar(i, depasada = false) {
  E.actual = i;
  pintarLista();
  const x = it();
  $("#vacio").style.display = x ? "none" : "";
  if (!x) { vaciarLienzos(); pintarResultado(); return; }
  $("#preset").value = x.preset || "";
  pintarCampos();
  montarLienzos(true);
  pintarResultado();
  if (x.res || x.estado !== "nueva") return;
  if (!depasada) return vectorizar();
  clearTimeout(x.espera);                 // con las flechas se pasa por muchas: solo se trabaja en la que se queda
  x.espera = setTimeout(() => { if (x === it() && !x.res && x.estado === "nueva") vectorizar(x); }, 350);
}
export function cambio() {
  const x = it(); if (!x) return;
  x.sucio = true;
  clearTimeout(x.espera);
  if ($("#vivo").checked) x.espera = setTimeout(() => vectorizar(x), 350);
  pintarEstado();
}

// ------------------------------------------------------------------ trabajo
function cuerpo(x) {
  return { nombre: x.nombre, imagen: x.b64, opciones: x.opciones,
    borrar: x.borrar.map(b => [b.x0, b.y0, b.x1, b.y1]),
    recortar: x.recortar ? [x.recortar.x0, x.recortar.y0, x.recortar.x1, x.recortar.y1] : null };
}
// Cada imagen lleva su propio número de pedido: si llega la respuesta de uno anterior, se descarta.
async function pedir(x, ruta, texto, alTerminar) {
  const valia = alDia(x);
  olvidarPedido(x);
  const n = x.n;
  x.trabajo = texto; x.auto = ruta === "/api/autoajustar"; x.sucio = false; x.estado = "trabajando"; x.error = "";
  const t = trabajo(ruta, cuerpo(x), { alAvanzar: a => {
    if (n !== x.n) return;
    x.avance = { hecho: a.hecho, total: a.total, segundos: a.segundos, ...(a.texto ? { texto: a.texto } : {}) };
    if (x === it()) pintarEstado();
  } });
  x.cancelar = t.cancelar;
  pintarLista();
  let r = null, error = null;
  try { r = await t.promesa; } catch (e) { error = e; }
  if (n !== x.n) return;
  x.trabajo = ""; x.auto = false; x.cancelar = x.avance = null;
  if (error instanceof Cancelado) {
    // el resultado anterior sigue a la vista; solo vale si ya era de estos ajustes
    x.estado = x.res ? "lista" : "cancelada"; x.sucio ||= !valia;
  } else if (error) {
    x.estado = "error"; x.error = error.message; x.sucio = true;
    resuelto(x); aviso(`${x.nombre}: ${error.message}`, true, x);
  } else { resuelto(x); x.res = r; x.estado = "lista"; alTerminar(r); }
  pintarLista();
  if (x === it()) { montarLienzos(false); pintarResultado(); }
}
export async function vectorizar(x = it()) {
  if (x) await pedir(x, "/api/vectorizar", "Vectorizando…", () => { x.variantes = null; });
}
async function autoajustar() {
  const x = it(); if (!x) return;
  await pedir(x, "/api/autoajustar", "Probando variantes…", r => {
    x.variantes = r.variantes;
    aviso(`Ganó «${r.ganador}» con ${r.metricas.puntaje} puntos`);
    if (x.sucio) return;      // cambió un ajuste mientras tanto: ese cambio manda
    x.opciones = { ...r.opciones }; x.preset = "";
    if (x === it()) { $("#preset").value = ""; pintarCampos(); }
  });
}
async function vectorizarTodas() {
  if (lote) return pararLote();
  const este = lote = { parar: false };
  const van = E.items.filter(x => !x.trabajo && !alDia(x));
  for (const x of van) {
    if (este.parar) break;
    if (E.items.includes(x) && !x.trabajo && !alDia(x)) { este.x = x; await vectorizar(x); }
  }
  lote = null; pintarEstado();
  if (este.parar) return aviso("Lote detenido");
  const mal = van.filter(x => x.estado === "error").length;
  resuelto("zip");
  if (mal) aviso(`${mal} de ${van.length} no se pudieron vectorizar.`, true, "zip");
  else aviso("Listas todas");
}
function pararLote() { lote.parar = true; lote.x?.cancelar?.(); }
// Cancela lo que tapa el lienzo. Devuelve si había algo que cancelar.
export function cancelar() {
  if (zip) { zip.cancelar(); return true; }
  const x = it();
  if (!x?.trabajo) return false;
  if (lote?.x === x) lote.parar = true;
  clearTimeout(x.espera);
  x.cancelar?.();
  aviso("Cancelado");
  return true;
}
export const trabajando = () => !!zip || !!lote || E.items.some(x => x.trabajo);

// ------------------------------------------------------------------ resultado
function pintarResultado() {
  const x = it(), r = x?.res, m = r?.metricas;
  pintarEstado();
  $("#nPunt").textContent = m ? m.puntaje : "—";
  $("#nPunt").style.color = m ? `var(--${clase(m.puntaje)})` : "";
  $("#nVer").textContent = m ? m.veredicto : "puntaje";
  const met = $("#metricas"); met.innerHTML = "";
  if (m) {
    const add = (t, v, tip) => { const d = document.createElement("div"); d.title = tip;
      d.innerHTML = `<small></small><strong></strong>`; $("small", d).textContent = t; $("strong", d).textContent = v; met.appendChild(d); };
    add("ΔE color", m.de_medio, "Diferencia de color media (≤4 bien). Con paleta fija es normal que suba.");
    add("Bordes", m.borde_f, "Coincidencia de contornos (≥0.97 bien)");
    add("Silueta", m.iou_silueta, "Forma exterior (≥0.93 bien)");
    add("Nodos", m.nodos.toLocaleString("es-MX"), "Puntos del trazo: menos = archivo más limpio");
    add("Formas", m.formas, "Subtrazos");
    add("Astillas", m.astillas, "Formas diminutas que estorban al cortar o bordar (<10 bien)");
    add("Peso", m.kb + " KB", "Tamaño del SVG");
    add("Tiempo", r.stats.segundos + " s", "");
    if (r.stats.ancho_mm) add("Tamaño", `${r.stats.ancho_mm}×${r.stats.alto_mm} mm`, "");
    const cols = document.createElement("div"); cols.className = "colores-res";
    for (const c of r.stats.colores) {
      const s = document.createElement("button"); s.type = "button"; s.className = "muestra copiar"; s.style.background = c;
      s.title = `Copiar ${c}`; s.setAttribute("aria-label", s.title);
      s.onclick = () => navigator.clipboard?.writeText(c).then(() => aviso(`Copiado ${c}`));
      cols.appendChild(s);
    }
    const d = document.createElement("div"); d.innerHTML = "<small>Colores</small>"; d.appendChild(cols); met.appendChild(d);
  }
  $("#consejo").textContent = m ? consejo(m, x.opciones) : "";
  pintarVariantes(x);
  $("#etqVec").textContent = r ? `Vector · ${r.stats.capas} ${r.stats.capas === 1 ? "capa" : "capas"}` : "Vector";
  if (E.vista === "error") pintarError();
}
function consejo(m, o) {
  if (m.astillas > 25) return "Muchas astillas: sube «Detalle mínimo» o «Aplanar textura», o usa Autoajustar.";
  if (m.borde_f < 0.93) return "Los contornos no coinciden bien: prueba «Suavizado» más bajo (esquinas) o Sobremuestreo ×4.";
  if (m.iou_silueta < 0.9) return "La silueta difiere: revisa el fondo (Tolerancia del fondo) o recorta la imagen.";
  if (m.pct_malos > 1 && !o.paleta) return "Hay zonas con color equivocado: sube «Colores» o fija la paleta de marca.";
  if (m.de_medio > 6 && o.paleta) return "El ΔE sube por la paleta fija (corrige el color de la imagen); juzga por bordes y silueta.";
  if (m.puntaje >= 85) return "Se ve bien. Revisa de todos modos el «Mapa de error» y el zoom en detalles finos.";
  return "Prueba Autoajustar para comparar variantes.";
}
function pintarVariantes(x) {
  const v = $("#variantes");
  if (!x?.variantes) { v.innerHTML = ""; return; }
  v.innerHTML = `<table><thead><tr><th>Variante</th><th>Ajustado</th><th>Puntaje</th><th>ΔE</th><th>Bordes</th>
    <th>Nodos</th><th>Astillas</th><th>s</th></tr></thead><tbody></tbody></table>`;
  const tb = $("tbody", v);
  x.variantes.forEach((f, i) => {
    const tr = document.createElement("tr");
    if (i === 0) tr.className = "gana";
    tr.innerHTML = `<td><button type="button" class="enlace" title="Usar esta variante">${f.nombre}</button></td>`
      + [f.ajustado, f.puntaje, f.de_medio, f.borde_f, f.nodos, f.astillas, f.segundos].map(c => `<td>${c}</td>`).join("");
    tr.onclick = () => { x.opciones = { ...E.info.defecto, ...f.opciones }; x.preset = ""; $("#preset").value = "";
      pintarCampos(); vectorizar(); };
    tb.appendChild(tr);
  });
}

// ------------------------------------------------------------------ descargas
async function descargarFormato(f) {
  const x = it(); if (!x?.res) return;
  try {
    const url = f === "png" ? `/api/hoja?id=${x.res.id}&descargar=1` : `/api/exportar?id=${x.res.id}&formato=${f}`;
    const r = await api(url);
    descargar(await r.blob(), f === "png" ? `${x.res.nombre}_comparacion.png` : `${x.res.nombre}.${f}`);
  } catch (e) { if (e.caducado) caducar(x); else aviso(e.message, true); }
}
export function caducar(x) {
  x.sucio = true; pintarEstado();
  aviso(`${x.nombre}: el servidor ya no guarda ese resultado. Pulsa «Vectorizar» para rehacerlo.`, true, x);
}
async function descargarZip() {
  const van = E.items.filter(alDia), ids = van.map(x => x.res.id);
  let fuera = E.items.filter(x => !alDia(x));
  resuelto("zip");
  zip = trabajo("/api/zip", { ids, formatos: ["svg", "pdf", "dxf", "png"] }, {
    leer: async r => ({ blob: await r.blob(), faltan: (r.headers.get("X-Faltantes") || "").split(",") }),
    alAvanzar: a => { if (zip) { zip.avance = { hecho: a.hecho, total: a.total, segundos: a.segundos }; pintarEstado(); } } });
  pintarEstado();
  try {
    const { blob, faltan } = await zip.promesa;
    const perdidas = van.filter((x, i) => faltan.includes(ids[i]));
    perdidas.forEach(x => { if (faltan.includes(x.res?.id)) x.sucio = true; });
    fuera = fuera.concat(perdidas);
    descargar(blob, "vectores.zip");
    if (fuera.length) aviso(`El ZIP no incluye ${fuera.map(x => x.nombre).join(", ")}: pulsa «Vectorizar todas» y vuelve a descargarlo.`, true, "zip");
  } catch (e) {
    if (e.caducado) van.forEach((x, i) => { if (x.res?.id === ids[i]) x.sucio = true; });
    if (e instanceof Cancelado) aviso("Cancelado"); else aviso(e.message, true);
  }
  zip = null; pintarEstado();
}

// ------------------------------------------------------------------ arranque
export function iniciarVectorizar() {
  velo = crearVelo($("#ocupado"), cancelar, () => $("#btnVectorizar"));
  iniciarLienzo();
  $("#archivo").onchange = e => { agregar(e.target.files); e.target.value = ""; };
  $("#lista").addEventListener("keydown", teclasLista);
  $("#btnVectorizar").onclick = () => vectorizar();
  $("#btnAuto").onclick = autoajustar;
  $("#vectorizarTodas").onclick = vectorizarTodas;
  $("#aplicarTodas").onclick = () => {
    const x = it(); if (!x) return;
    for (const y of E.items) if (y !== x) { y.opciones = { ...x.opciones }; y.preset = x.preset;
      olvidarPedido(y); y.res = y.variantes = null; y.sucio = false; y.estado = "nueva"; }
    pintarLista(); aviso("Ajustes copiados. Pulsa «Vectorizar todas».");
  };
  $$(".descargas [data-fmt]").forEach(b => b.onclick = () => descargarFormato(b.dataset.fmt));
  $("#btnZip").onclick = descargarZip;
}
