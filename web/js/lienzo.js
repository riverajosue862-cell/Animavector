// Lienzos de Vectorizar: zoom, arrastre, borrar/recortar, cortina y mapa de error.
import { $, $$, aviso, marcarGrupo } from "./util.js";
import { E, it } from "./estado.js";
import { caducar, cambio } from "./vectorizar.js";

const zoom = { s: 1, x: 0, y: 0 };
let cortina = 0.5;

export function montarLienzos(ajustarZoom) {
  const x = it(), lo = $("#lOrig"), lv = $("#lVec");
  if (!x) return;
  lo.style.width = lv.style.width = x.w + "px";
  lo.style.height = lv.style.height = x.h + "px";
  if (lo._x !== x) {
    lo.innerHTML = ""; const im = new Image(); im.className = "orig"; im.src = x.url; im.alt = `Original: ${x.nombre}`;
    im.width = x.w; im.height = x.h; lo.appendChild(im); lo._x = x;
  }
  $$(".caja", lo).forEach(c => c.remove());
  x.borrar.forEach((b, i) => lo.appendChild(caja(b, false, () => { x.borrar.splice(i, 1); montarLienzos(); cambio(); })));
  if (x.recortar) lo.appendChild(caja(x.recortar, true, () => { x.recortar = null; montarLienzos(); cambio(); }));
  lv.innerHTML = "";
  if (x.res) {
    const im = new Image(); im.alt = `Vector: ${x.nombre}`;
    if (lv._url) URL.revokeObjectURL(lv._url);
    lv._url = im.src = URL.createObjectURL(new Blob([x.res.svg], { type: "image/svg+xml" }));
    const rc = x.recortar;
    const w = rc ? Math.abs(rc.x1 - rc.x0) : x.w, h = rc ? Math.abs(rc.y1 - rc.y0) : x.h;
    im.style.width = w + "px"; im.style.height = h + "px";
    if (rc) { im.style.left = Math.min(rc.x0, rc.x1) + "px"; im.style.top = Math.min(rc.y0, rc.y1) + "px"; }
    lv.appendChild(im);
  }
  if (E.vista === "cortina") montarCortina();
  if (ajustarZoom) ajustar(); else aplicarZoom();
}
export function vaciarLienzos() {
  $("#lOrig").innerHTML = $("#lVec").innerHTML = ""; $("#lOrig")._x = null;
  $$(".hoja-img", $("#pVec")).forEach(i => i.remove());
}
const medidas = b => ({ left: Math.min(b.x0, b.x1) + "px", top: Math.min(b.y0, b.y1) + "px",
  width: Math.abs(b.x1 - b.x0) + "px", height: Math.abs(b.y1 - b.y0) + "px" });
function caja(b, esRecorte, quitarla) {
  const d = document.createElement("div");
  d.className = "caja" + (esRecorte ? " recorte" : "");
  Object.assign(d.style, medidas(b));
  const bt = document.createElement("button"); bt.type = "button"; bt.textContent = "×";
  bt.title = esRecorte ? "Quitar el recorte" : "Quitar esta zona borrada"; bt.setAttribute("aria-label", bt.title);
  bt.onmousedown = e => e.stopPropagation(); bt.onclick = quitarla;
  d.appendChild(bt);
  return d;
}

// ------------------------------------------------------------------ zoom
function aplicarZoom() {
  const t = `translate(${zoom.x}px, ${zoom.y}px) scale(${zoom.s})`;
  $("#lOrig").style.transform = $("#lVec").style.transform = t;
  $("#vista").classList.toggle("pixelado", zoom.s > 3);
  $$(".caja button").forEach(b => b.style.scale = 1 / zoom.s);
  if (E.vista === "cortina" && $(".corte")) recortarCortina();
}
const visible = () => E.vista === "error" ? $("#pVec") : $("#pOrig");
let pendiente = false;
export function ajustar() {
  const x = it(), p = visible().getBoundingClientRect();
  if (!x) return;
  pendiente = !p.width;                             // con la sección oculta no hay medidas: se ajusta al volver
  if (pendiente) return;
  zoom.s = Math.max(0.01, Math.min((p.width - 40) / x.w, (p.height - 40) / x.h, 4));
  zoom.x = (p.width - x.w * zoom.s) / 2; zoom.y = (p.height - x.h * zoom.s) / 2;
  aplicarZoom();
}
// Al volver a la sección: respeta el zoom que hubiera, salvo que quedara un ajuste sin hacer.
export function ajustarPendiente() { if (pendiente) ajustar(); }
function zoomEn(px, py, factor) {
  const s2 = Math.min(40, Math.max(0.05, zoom.s * factor));
  zoom.x = px - (px - zoom.x) * (s2 / zoom.s); zoom.y = py - (py - zoom.y) * (s2 / zoom.s); zoom.s = s2;
  aplicarZoom();
}
export function zoomCentro(factor) {
  if (!it()) return;
  const p = visible().getBoundingClientRect();
  zoomEn(p.width / 2, p.height / 2, factor);
}
export const tamanoReal = () => zoomCentro(1 / zoom.s);

// ------------------------------------------------------------------ ratón y flechas
function aImagen(panel, e) {
  const r = panel.getBoundingClientRect(), x = it();
  return { x: Math.round(Math.min(x.w, Math.max(0, (e.clientX - r.left - zoom.x) / zoom.s))),
    y: Math.round(Math.min(x.h, Math.max(0, (e.clientY - r.top - zoom.y) / zoom.s))) };
}
function arrastrar(mover, alSoltar) {
  const soltar = () => { removeEventListener("mousemove", mover); removeEventListener("mouseup", soltar); alSoltar?.(); };
  addEventListener("mousemove", mover); addEventListener("mouseup", soltar);
}
function dibujarCaja(panel, e) {
  const ini = aImagen(panel, e), x = it(), recorte = E.herramienta === "recortar";
  const b = { x0: ini.x, y0: ini.y, x1: ini.x, y1: ini.y };
  const el = caja(b, recorte, () => {});
  $("#lOrig").appendChild(el);
  arrastrar(ev => { const p = aImagen(panel, ev); b.x1 = p.x; b.y1 = p.y; Object.assign(el.style, medidas(b)); }, () => {
    if (Math.abs(b.x1 - b.x0) < 3 || Math.abs(b.y1 - b.y0) < 3) { el.remove(); return; }
    if (recorte) x.recortar = b; else x.borrar.push(b);
    if (x !== it()) return;
    montarLienzos(); cambio();
  });
}
const FLECHAS = { ArrowLeft: [1, 0], ArrowRight: [-1, 0], ArrowUp: [0, 1], ArrowDown: [0, -1] };
function iniciarPanel(panel) {
  panel.addEventListener("wheel", e => {
    e.preventDefault();
    const r = panel.getBoundingClientRect();
    zoomEn(e.clientX - r.left, e.clientY - r.top, e.deltaY < 0 ? 1.18 : 1 / 1.18);
  }, { passive: false });
  panel.addEventListener("dblclick", ajustar);
  panel.addEventListener("keydown", e => {
    const f = FLECHAS[e.key];
    if (!f || e.target !== panel || !it() || e.ctrlKey || e.altKey || e.metaKey) return;
    e.preventDefault();
    const paso = e.shiftKey ? 160 : 40;
    zoom.x += f[0] * paso; zoom.y += f[1] * paso; aplicarZoom();
  });
  panel.addEventListener("mousedown", e => {
    if (e.button !== 0 || !it() || e.target.closest(".corte")) return;
    if (E.herramienta !== "mover" && panel.id === "pOrig" && E.vista !== "cortina") return dibujarCaja(panel, e);
    const x0 = e.clientX - zoom.x, y0 = e.clientY - zoom.y;
    panel.classList.add("arrastrando");
    arrastrar(ev => { zoom.x = ev.clientX - x0; zoom.y = ev.clientY - y0; aplicarZoom(); },
      () => panel.classList.remove("arrastrando"));
  });
}

// ------------------------------------------------------------------ cortina
// El vector se dibuja encima del original y se recorta con una línea móvil.
function montarCortina() {
  const po = $("#pOrig"), lv = $("#lVec");
  if (lv.parentElement !== po) po.appendChild(lv);
  let c = $(".corte", po);
  if (!c) {
    c = document.createElement("div"); c.className = "corte"; c.tabIndex = 0;
    c.setAttribute("role", "slider"); c.setAttribute("aria-label", "Posición de la cortina");
    c.setAttribute("aria-valuemin", 0); c.setAttribute("aria-valuemax", 100);
    c.addEventListener("mousedown", e => {
      e.stopPropagation(); e.preventDefault(); c.focus({ preventScroll: true });
      arrastrar(ev => { const r = po.getBoundingClientRect(); moverCortina((ev.clientX - r.left) / r.width); });
    });
    c.addEventListener("keydown", e => {
      const paso = { ArrowLeft: -0.02, ArrowDown: -0.02, ArrowRight: 0.02, ArrowUp: 0.02, Home: -1, End: 1 }[e.key];
      if (!paso) return;
      e.preventDefault(); e.stopPropagation(); moverCortina(cortina + paso * (e.shiftKey ? 5 : 1));
    });
    po.appendChild(c);
  }
  recortarCortina();
}
function moverCortina(v) { cortina = Math.min(1, Math.max(0, v)); recortarCortina(); }
export function recortarCortina() {
  const po = $("#pOrig"), r = po.getBoundingClientRect(), c = $(".corte", po);
  if (!c) return;
  c.style.left = cortina * r.width + "px"; c.setAttribute("aria-valuenow", Math.round(cortina * 100));
  // clip en coordenadas del panel: se traduce a coordenadas del lienzo (antes del transform)
  const xLienzo = (cortina * r.width - zoom.x) / zoom.s;
  $("#lVec").style.clipPath = `inset(-100000px -100000px -100000px ${xLienzo}px)`;
  // y el original solo a la izquierda: si no, se transparenta debajo del vector (que no tiene fondo)
  $("#lOrig").style.clipPath = `inset(-100000px ${(it()?.w || 0) - xLienzo}px -100000px -100000px)`;
}

// ------------------------------------------------------------------ vistas y herramientas
export function pintarError() {
  const x = it(), pv = $("#pVec");
  $$(".hoja-img", pv).forEach(i => i.remove());
  if (!x?.res) return;
  const im = new Image(); im.className = "hoja-img"; im.alt = "Mapa de error";
  im.onerror = () => { im.remove(); if (x === it()) caducar(x); };
  im.src = `/api/hoja?id=${x.res.id}&t=${Date.now()}`;
  pv.appendChild(im);
}
export function ponerVista(v) {
  E.vista = v;
  marcarGrupo($$("#vistas button"), b => b.dataset.v === v);
  const po = $("#pOrig"), pv = $("#pVec"), lv = $("#lVec");
  $(".corte", po)?.remove();
  if (lv.parentElement !== pv) pv.insertBefore(lv, pv.children[1]);
  lv.style.clipPath = $("#lOrig").style.clipPath = "";
  $$(".hoja-img", pv).forEach(i => i.remove());
  $("#vista").classList.toggle("unica", v !== "lado");
  po.style.display = v === "error" ? "none" : "";
  pv.style.display = v === "cortina" ? "none" : "";
  lv.style.visibility = v === "error" ? "hidden" : "";
  $(".etq", pv).style.display = v === "error" ? "none" : "";
  if (v === "cortina" && E.herramienta !== "mover") ponerHerramienta("mover");
  requestAnimationFrame(() => {
    if (v === "cortina") montarCortina();
    if (v === "error") pintarError();
    ajustar();
  });
}
export function ponerHerramienta(h) {
  E.herramienta = h;
  marcarGrupo($$("#herramientas button"), b => b.dataset.h === h);
  $("#pOrig").classList.toggle("dibujar", h !== "mover");
  if (h !== "mover" && E.vista !== "lado") ponerVista("lado");
  if (h === "borrar") aviso("Dibuja un rectángulo sobre el original (marca de agua, firma…)");
  if (h === "recortar") aviso("Dibuja el área que quieres conservar");
}
export function iniciarLienzo() {
  iniciarPanel($("#pOrig")); iniciarPanel($("#pVec"));
  $$("#vistas button").forEach(b => b.onclick = () => ponerVista(b.dataset.v));
  $$("#herramientas button").forEach(b => b.onclick = () => ponerHerramienta(b.dataset.h));
  $$("#fondos button").forEach(b => b.onclick = () => {
    marcarGrupo($$("#fondos button"), b);
    const v = $("#vista"); v.classList.remove("fondo-cuadros", "fondo-blanco", "fondo-negro"); v.classList.add("fondo-" + b.dataset.f);
  });
  for (const g of ["#vistas", "#herramientas", "#fondos"]) marcarGrupo($$(`${g} button`), b => b.classList.contains("activo"));
  $("#ajustar").onclick = ajustar;
  $("#z100").onclick = tamanoReal;
  addEventListener("resize", () => { if (E.vista === "cortina") recortarCortina(); });
}
