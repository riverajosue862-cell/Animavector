// Sección Píxel: editor de sprites con capas, cuadros y efectos.
import { $, $$, api, aviso, descargar, descargarEnlaces, enlace, esc, leer, marcarGrupo, resuelto, sinExt } from "./util.js";
import { E } from "./estado.js";
import { trabajo, Cancelado, crearVelo } from "./trabajos.js";
import * as D from "./pixel-doc.js";
import { EFECTOS, mezclar, usaOtrosCuadros } from "./efectos.js";
import { iniciarEfectos, pintarEfectos } from "./efectos-panel.js";

const H = new D.Historia();
export const P = {
  doc: D.nuevoDoc(32, 32), capa: null, cuadro: 0, herramienta: "lapiz",
  c1: "#142429", c2: "#ffffff", alfa: 255, tam: 1, limpio: true, juntos: true, tol: 0, lleno: false, espejoX: false, espejoY: false,
  sel: null, flota: null, porta: null, zoom: 12, px: 0, py: 0, cuadricula: true, cebolla: false, fondo: "cuadros",
  gesto: null, toca: null, tocando: false, tramo: -1, paletas: new Map(), paleta: "dibujo", origen: null, curso: null, modo: "nuevo", ampliar: true,
};
P.capa = P.doc.capas[0].id;
const doc = () => P.doc, celda = () => P.doc.cuadros[P.cuadro].celdas[P.capa], capa = () => P.doc.capas.find(c => c.id === P.capa);
const tope = (v, a, b) => Math.min(b, Math.max(a, v));
const imagenDe = (d, w, h) => new ImageData(d.length === w * h * 4 && d instanceof Uint8ClampedArray ? d : new Uint8ClampedArray(d), w, h);
function lienzoDe(m) {
  const c = Object.assign(document.createElement("canvas"), { width: m.width, height: m.height });
  c.getContext("2d").putImageData(imagenDe(m.data, m.width, m.height), 0, 0);
  return c;
}

// ------------------------------------------------------------------ cambios
// Todo lo que toca el documento pasa por aquí. `clave` junta en un paso los cambios seguidos del mismo control.
export function cambiar(fn, { clave = null, estructura = true } = {}) {
  H.guardar(D.foto(P.doc), clave);
  fn(P.doc);
  tras(estructura);
}
function tras(estructura = true) {
  const d = P.doc;
  P.cuadro = tope(P.cuadro, 0, d.cuadros.length - 1);
  if (!d.capas.some(c => c.id === P.capa)) P.capa = d.capas.at(-1).id;
  if (P.tramo >= d.etiquetas.length) P.tramo = -1;
  if (P.sel && (P.sel.x >= d.w || P.sel.y >= d.h)) P.sel = null;
  sellar();
  if (estructura) { pintarTiempo(); pintarCampos(); pintarEfectos(); } else pintarMarcas();
  pintarPaleta(); pedirLienzo(); pedirMinis(); guardarSolo();
}
function volver(a) {
  if (P.gesto) return;
  const otro = H[a](D.foto(P.doc));
  if (!otro) return aviso(a === "deshacer" ? "No hay nada que deshacer." : "No hay nada que rehacer.");
  const talla = otro.w !== P.doc.w || otro.h !== P.doc.h;
  P.doc = otro; P.flota = null;
  tras();
  if (talla) ajustar();
}
function ponerDoc(nuevo) {
  parar();
  cambiar(() => { P.doc = nuevo; P.cuadro = 0; P.capa = nuevo.capas.at(-1).id; P.sel = P.flota = null; P.tramo = -1; });
  ajustar();
}
let reloj = 0;
function guardarSolo() {                   // una copia en este navegador, por si se cierra la ventana
  clearTimeout(reloj);
  reloj = setTimeout(async () => { try { localStorage.setItem("pixel", await D.guardar(P.doc)); } catch { try { localStorage.removeItem("pixel"); } catch {} } }, 1200);
}

// ------------------------------------------------------------------ cuadros compuestos (se recalculan solo si algo suyo cambió)
const ids = new WeakMap(), hechos = new Map();
let cuentaIds = 0, sello = "";
const idDe = c => { if (!ids.has(c)) ids.set(c, ++cuentaIds); return ids.get(c); };
function sellar() {
  const d = P.doc;
  sello = [d.w, d.h, d.cuadros.length, d.pivote.x, d.pivote.y, JSON.stringify(d.capas.map(({ nombre, ...c }) => c)),
    d.capas.some(c => c.efectos.some(usaOtrosCuadros)) ? d.cuadros.flatMap(c => Object.values(c.celdas).map(idDe)).join() : ""].join("|");
}
function compuesto(i) {
  const clave = `${sello}|${i}|${P.doc.capas.map(c => idDe(P.doc.cuadros[i].celdas[c.id])).join()}`, ya = hechos.get(i);
  if (ya?.clave === clave) return ya;
  const m = D.componer(P.doc, i), r = { ...m, clave, lienzo: lienzoDe(m) };
  hechos.set(i, r);
  return r;
}

// ------------------------------------------------------------------ lienzo
let cv, cx, pedido = false;
const hueco = () => cv.parentElement.getBoundingClientRect();
export function pedirLienzo() { if (!pedido) { pedido = true; requestAnimationFrame(() => { pedido = false; pintarLienzo(); }); } }
function ajustar() {
  const r = hueco();
  if (!r.width) { P.pendiente = true; return; }
  P.pendiente = false; P.ajustado = true;       // mientras no se acerque ni se mueva, sigue al tamaño de la ventana
  const z = Math.min((r.width - 40) / P.doc.w, (r.height - 40) / P.doc.h);
  P.zoom = tope(z >= 1 ? Math.floor(z) : z, 0.25, 64);
  P.px = Math.round((r.width - P.doc.w * P.zoom) / 2); P.py = Math.round((r.height - P.doc.h * P.zoom) / 2);
  pedirLienzo();
}
function acercar(f, x, y) {
  const r = hueco();
  x ??= r.width / 2; y ??= r.height / 2;
  let z = P.zoom * f;
  if (z > 1) z = f > 1 ? Math.max(Math.round(z), Math.floor(P.zoom) + 1) : Math.min(Math.round(z), Math.ceil(P.zoom) - 1);
  z = tope(z, 0.25, 64);
  P.ajustado = false;
  P.px = Math.round(x - (x - P.px) * z / P.zoom); P.py = Math.round(y - (y - P.py) * z / P.zoom); P.zoom = z;
  pedirLienzo();
}
let cuadros8 = null;
const css = v => getComputedStyle(document.documentElement).getPropertyValue(v).trim();
function pintarLienzo() {
  const r = hueco(), dpr = devicePixelRatio || 1, d = P.doc, z = P.zoom;
  if (!r.width) return;
  const W = Math.round(r.width * dpr), Hh = Math.round(r.height * dpr);
  if (cv.width !== W || cv.height !== Hh) { cv.width = W; cv.height = Hh; }
  cx.setTransform(dpr, 0, 0, dpr, 0, 0);
  cx.clearRect(0, 0, r.width, r.height);
  cx.imageSmoothingEnabled = false;
  const w = d.w * z, h = d.h * z;
  if (P.fondo === "cuadros") {
    if (!cuadros8) {
      cuadros8 = Object.assign(document.createElement("canvas"), { width: 16, height: 16 });
      const c = cuadros8.getContext("2d");
      c.fillStyle = "#fff"; c.fillRect(0, 0, 16, 16); c.fillStyle = "#e2e2e2"; c.fillRect(0, 0, 8, 8); c.fillRect(8, 8, 8, 8);
    }
    const p = cx.createPattern(cuadros8, "repeat");
    p.setTransform(new DOMMatrix().translate(P.px, P.py));
    cx.fillStyle = p;
  } else cx.fillStyle = P.fondo === "negro" ? "#000" : "#fff";
  cx.fillRect(P.px, P.py, w, h);
  const poner = (m, a = 1) => { cx.globalAlpha = a; cx.drawImage(m.lienzo, P.px + m.ox * z, P.py + m.oy * z, m.width * z, m.height * z); cx.globalAlpha = 1; };
  if (P.cebolla && !P.tocando) {
    if (P.cuadro > 0) poner(compuesto(P.cuadro - 1), 0.28);
    if (P.cuadro < d.cuadros.length - 1) poner(compuesto(P.cuadro + 1), 0.14);
  }
  if (P.gesto?.d) {
    const m = D.componer(d, P.cuadro, { celdaDe: c => c.id === P.capa ? P.gesto.d : undefined });
    poner({ ...m, lienzo: lienzoDe(m) });
  } else poner(compuesto(P.cuadro));
  const acento = css("--acento");
  if (P.cuadricula && z >= 8 && !P.tocando) {
    cx.beginPath();
    const x0 = Math.max(0, Math.floor(-P.px / z)), x1 = Math.min(d.w, Math.ceil((r.width - P.px) / z));
    const y0 = Math.max(0, Math.floor(-P.py / z)), y1 = Math.min(d.h, Math.ceil((r.height - P.py) / z));
    for (let x = x0; x <= x1; x++) { cx.moveTo(P.px + x * z + 0.5, P.py + y0 * z); cx.lineTo(P.px + x * z + 0.5, P.py + y1 * z); }
    for (let y = y0; y <= y1; y++) { cx.moveTo(P.px + x0 * z, P.py + y * z + 0.5); cx.lineTo(P.px + x1 * z, P.py + y * z + 0.5); }
    cx.strokeStyle = "rgba(120,130,130,.28)"; cx.lineWidth = 1; cx.stroke();
  }
  cx.strokeStyle = acento; cx.lineWidth = 1;
  cx.strokeRect(P.px - 0.5, P.py - 0.5, w + 1, h + 1);
  if (P.tocando) return;
  cx.setLineDash([5, 4]);
  cx.beginPath();
  if (P.espejoX) { cx.moveTo(P.px + w / 2, P.py - 12); cx.lineTo(P.px + w / 2, P.py + h + 12); }
  if (P.espejoY) { cx.moveTo(P.px - 12, P.py + h / 2); cx.lineTo(P.px + w + 12, P.py + h / 2); }
  cx.stroke();
  const s = P.gesto?.sel ?? P.sel;
  if (s) {
    const c = [P.px + s.x * z + 0.5, P.py + s.y * z + 0.5, s.w * z, s.h * z];
    cx.setLineDash([]); cx.strokeStyle = "#fff"; cx.strokeRect(...c);
    cx.setLineDash([4, 4]); cx.strokeStyle = "#000"; cx.strokeRect(...c);
  }
  cx.setLineDash([]);
  if (pestana() === "exportar") {          // el punto de apoyo, mientras se elige
    const x = P.px + d.pivote.x * z, y = P.py + d.pivote.y * z;
    cx.lineWidth = 3; cx.strokeStyle = "#fff"; cx.beginPath(); cx.moveTo(x - 9, y); cx.lineTo(x + 9, y); cx.moveTo(x, y - 9); cx.lineTo(x, y + 9); cx.stroke();
    cx.lineWidth = 1.5; cx.strokeStyle = "#e11d48"; cx.stroke();
  }
  if (P.toca && !P.gesto && ["lapiz", "borrador", "aclarar"].includes(P.herramienta)) {
    cx.fillStyle = "rgba(120,130,130,.45)";
    D.brocha(P.tam, P.toca.x, P.toca.y, (x, y) => { if (x >= 0 && y >= 0 && x < d.w && y < d.h) cx.fillRect(P.px + x * z, P.py + y * z, z, z); });
  }
}
function pintarLugar() {
  const p = P.toca, dentro = p && p.x >= 0 && p.y >= 0 && p.x < P.doc.w && p.y < P.doc.h, s = P.gesto?.sel ?? P.sel;
  $("#piLugar").textContent = [`${P.doc.w} × ${P.doc.h}`, dentro ? `${p.x}, ${p.y}` : "", s ? `selección ${s.w} × ${s.h}` : ""].filter(Boolean).join("  ·  ");
  $("#piZoom").textContent = `${Math.round(P.zoom * 100)} %`;
}

// ------------------------------------------------------------------ herramientas
const HERRAMIENTAS = {
  lapiz: ["Lápiz", "B", '<path d="M3 13l1-4 7-7 3 3-7 7z"/>'], borrador: ["Borrador", "E", '<path d="M6 14l-4-4 7-7 5 5-6 6zM5 7l5 5M6 14h8"/>'],
  cubeta: ["Cubeta", "G", '<path d="M7 2l6 6-6 6-5-5zM2 9h10M14 11v2"/>'], linea: ["Línea", "L", '<path d="M3 13L13 3"/>'],
  rect: ["Rectángulo", "R", '<path d="M3 4h10v8H3z"/>'], elipse: ["Elipse", "O", '<ellipse cx="8" cy="8" rx="6" ry="4.5"/>'],
  degradado: ["Degradado con trama", "D", '<path d="M3 3h10v10H3zM3 6h2M3 10h2M6 4v2M6 8v2M9 6h1M9 11h1M12 9h.5"/>'],
  aclarar: ["Aclarar (clic derecho: oscurecer)", "A", '<circle cx="8" cy="8" r="3"/><path d="M8 1v2M8 13v2M1 8h2M13 8h2M3 3l1.5 1.5M11.500 11.500L13 13M13 3l-1.500 1.500M4.500 11.500L3 13"/>'],
  gotero: ["Tomar color (o Alt+clic)", "I", '<path d="M9 4l3 3-6 6H3v-3zM10 3l1-1 3 3-1 1z"/>'],
  marco: ["Seleccionar", "M", '<path d="M3 3h2M7 3h2M11 3h2v2M13 7v2M13 11v2h-2M9 13H7M5 13H3v-2M3 9V7"/>'],
  mover: ["Mover", "V", '<path d="M8 1v14M1 8h14M8 1L6 3M8 1l2 2M8 15l-2-2M8 15l2-2M1 8l2-2M1 8l2 2M15 8l-2-2M15 8l-2 2"/>'],
};
const LETRAS = Object.fromEntries(Object.entries(HERRAMIENTAS).map(([k, v]) => [v[1].toLowerCase(), k]));
function ponerHerramienta(h) {
  P.herramienta = h;
  marcarGrupo($$("#piHerr button"), b => b.dataset.h === h);
  $$("#piOpc [data-para]").forEach(e => { e.hidden = !e.dataset.para.split(" ").includes(h); });
  cv.style.cursor = h === "mover" ? "move" : "crosshair";
  pedirLienzo();
}
const enSel = (x, y) => !P.sel || x >= P.sel.x && y >= P.sel.y && x < P.sel.x + P.sel.w && y < P.sel.y + P.sel.h;
// Repite cada punto en sus espejos y descarta lo que cae fuera del lienzo o de la selección.
function conEspejo(fn) {
  const { w, h } = P.doc;
  const uno = (x, y) => { if (x >= 0 && y >= 0 && x < w && y < h && enSel(x, y)) fn(x, y, (y * w + x) * 4); };
  return (x, y) => {
    uno(x, y);
    if (P.espejoX) uno(w - 1 - x, y);
    if (P.espejoY) uno(x, h - 1 - y);
    if (P.espejoX && P.espejoY) uno(w - 1 - x, h - 1 - y);
  };
}
const colorDe = segundo => { const c = D.deColor(segundo ? P.c2 : P.c1); c[3] = P.alfa; return c; };
function tomarColor(x, y, segundo) {
  const m = compuesto(P.cuadro), c = D.leerPixel(m.data, m.width, m.height, x - m.ox, y - m.oy);
  if (c?.[3]) ponerColor(D.hex(c[0], c[1], c[2]), segundo);
}
const puntoDe = e => { const r = cv.getBoundingClientRect(); return { x: Math.floor((e.clientX - r.left - P.px) / P.zoom), y: Math.floor((e.clientY - r.top - P.py) / P.zoom) }; };

// Lo levantado de una celda. Mientras nadie más la cambie, moverlo otra vez no se lleva lo que quedó debajo.
function levantar() {
  const c = celda(), { w, h } = P.doc;
  if (P.flota?.celda === c && (!P.sel || P.sel.x === P.flota.x && P.sel.y === P.flota.y)) return P.flota;
  const s = P.sel ?? { x: 0, y: 0, w, h }, base = c.slice();
  for (let y = Math.max(0, s.y); y < Math.min(h, s.y + s.h); y++) base.fill(0, (y * w + Math.max(0, s.x)) * 4, (y * w + Math.min(w, s.x + s.w)) * 4);
  return { base, d: D.encajar(c, w, h, s.w, s.h, -s.x, -s.y), w: s.w, h: s.h, x: s.x, y: s.y, celda: c };
}
function soltarEn(f, x, y) {
  const d = f.base.slice();
  mezclar({ width: P.doc.w, height: P.doc.h, data: d }, { width: f.w, height: f.h, data: f.d }, x, y);
  return d;
}
function fijarFlota(f, x, y, d) {
  const conSel = !!P.sel || f.w !== P.doc.w || f.h !== P.doc.h;
  ponerCelda(d);
  P.flota = { ...f, x, y, celda: celda() };
  if (conSel) P.sel = { x, y, w: f.w, h: f.h };
}
function ponerCelda(d) {
  if (D.iguales(d, celda())) return pedirLienzo();
  cambiar(doc => { doc.cuadros[P.cuadro].celdas[P.capa] = d; }, { estructura: false });
}
export function mover(dx, dy) { const f = levantar(); fijarFlota(f, f.x + dx, f.y + dy, soltarEn(f, f.x + dx, f.y + dy)); }

function empezar(e) {
  cv.focus({ preventScroll: true });
  if (P.gesto) return;
  const p = puntoDe(e), der = e.button === 2;
  if (e.button === 1 || P.espacio) { P.gesto = { t: "pasear", x: e.clientX - P.px, y: e.clientY - P.py }; cv.setPointerCapture(e.pointerId); return; }
  if (P.tocando) parar();
  if (e.altKey || P.herramienta === "gotero") { P.gesto = { t: "gotero", der }; tomarColor(p.x, p.y, der); cv.setPointerCapture(e.pointerId); return; }
  const t = P.herramienta;
  if (t !== "marco" && !capa().visible) return aviso("La capa está oculta: enséñala para dibujar en ella.", true, "capa");
  resuelto("capa");
  cv.setPointerCapture(e.pointerId);
  const g = P.gesto = { t, der, o: p, base: celda(), pts: [[p.x, p.y]], color: colorDe(der) };
  if (t === "marco" && P.sel && enSel(p.x, p.y) && !e.shiftKey || t === "mover") { g.t = "mover"; g.f = levantar(); }
  if (t === "cubeta") {
    P.gesto = null;
    if (!enSel(p.x, p.y)) return;
    const { w, h } = P.doc, d = g.base.slice(), pintar = conEspejo((x, y, i) => d.set(g.color, i));
    D.mancha(g.base, w, h, p.x, p.y, P.juntos, P.tol, (x, y) => { if (enSel(x, y)) pintar(x, y); });
    return ponerCelda(d);
  }
  seguir(e);
}
function seguir(e) {
  const p = puntoDe(e), g = P.gesto, cambio = !P.toca || P.toca.x !== p.x || P.toca.y !== p.y;
  P.toca = p;
  if (g?.t === "pasear") { P.ajustado = false; P.px = e.clientX - g.x; P.py = e.clientY - g.y; return pedirLienzo(); }
  if (!cambio && g?.d) return;
  if (g) trazar(g, p, e);
  pintarLugar(); pedirLienzo();
}
function trazar(g, p, e) {
  const { w, h } = P.doc, o = g.o;
  if (g.t === "gotero") return tomarColor(p.x, p.y, g.der);
  if (g.t === "mover") {
    let dx = p.x - o.x, dy = p.y - o.y;
    if (e.shiftKey) { if (Math.abs(dx) > Math.abs(dy)) dy = 0; else dx = 0; }
    g.a = { x: g.f.x + dx, y: g.f.y + dy };
    g.d = soltarEn(g.f, g.a.x, g.a.y);
    g.sel = P.sel && { x: g.a.x, y: g.a.y, w: g.f.w, h: g.f.h };
    return;
  }
  if (g.t === "marco") {
    const x0 = tope(Math.min(o.x, p.x), 0, w), y0 = tope(Math.min(o.y, p.y), 0, h), x1 = tope(Math.max(o.x, p.x) + 1, 0, w), y1 = tope(Math.max(o.y, p.y) + 1, 0, h);
    g.sel = x1 > x0 && y1 > y0 ? { x: x0, y: y0, w: x1 - x0, h: y1 - y0 } : null;
    g.movido ||= p.x !== o.x || p.y !== o.y;
    return;
  }
  const d = g.d = g.base.slice();
  const pintar = conEspejo((x, y, i) => d.set(g.color, i));
  let q = p;
  if (e.shiftKey && g.t !== "lapiz" && g.t !== "borrador" && g.t !== "aclarar") {      // recto o cuadrado
    const dx = p.x - o.x, dy = p.y - o.y, m = Math.max(Math.abs(dx), Math.abs(dy));
    q = g.t === "linea" || g.t === "degradado" ? (Math.abs(dx) > 2 * Math.abs(dy) ? { x: p.x, y: o.y } : Math.abs(dy) > 2 * Math.abs(dx) ? { x: o.x, y: p.y }
      : { x: o.x + Math.sign(dx) * m, y: o.y + Math.sign(dy) * m }) : { x: o.x + (Math.sign(dx) || 1) * m, y: o.y + (Math.sign(dy) || 1) * m };
  }
  if (g.t === "linea") return D.linea(o.x, o.y, q.x, q.y, (x, y) => D.brocha(P.tam, x, y, pintar));
  if (g.t === "rect") return D.rectangulo(o.x, o.y, q.x, q.y, P.lleno, pintar);
  if (g.t === "elipse") return D.elipse(o.x, o.y, q.x, q.y, P.lleno, pintar);
  if (g.t === "degradado") {
    const fin = D.tramado(o.x, o.y, q.x, q.y), a = colorDe(g.der), b = colorDe(!g.der), s = P.sel ?? { x: 0, y: 0, w, h };
    for (let y = Math.max(0, s.y); y < Math.min(h, s.y + s.h); y++) for (let x = Math.max(0, s.x); x < Math.min(w, s.x + s.w); x++) d.set(fin(x, y) ? b : a, (y * w + x) * 4);
    return;
  }
  const u = g.pts.at(-1);
  D.linea(u[0], u[1], p.x, p.y, (x, y) => { const v = g.pts.at(-1); if (v[0] !== x || v[1] !== y) g.pts.push([x, y]); });
  const pts = P.limpio && P.tam === 1 && g.t === "lapiz" ? D.trazoLimpio(g.pts) : g.pts;
  const memo = new Map();
  const punto = g.t === "borrador" ? conEspejo((x, y, i) => d.fill(0, i, i + 4)) : g.t === "aclarar" ? conEspejo((x, y, i) => {
    if (!g.base[i + 3]) return;
    const c = [...g.base.subarray(i, i + 4)], k = c.join();
    if (!memo.has(k)) memo.set(k, D.aclarar(c, g.der ? -0.06 : 0.06));
    d.set(memo.get(k), i);
  }) : pintar;
  for (const [x, y] of pts) D.brocha(P.tam, x, y, punto);
}
function terminar() {
  const g = P.gesto;
  P.gesto = null;
  if (!g) return;
  if (g.t === "marco") P.sel = g.movido ? g.sel : null;
  else if (g.t === "mover") { if (g.a.x !== g.f.x || g.a.y !== g.f.y) fijarFlota(g.f, g.a.x, g.a.y, g.d); }
  else if (g.d) ponerCelda(g.d);
  pintarLugar(); pedirLienzo();
}

// ------------------------------------------------------------------ selección y portapapeles
function borrarSel() { const f = levantar(); ponerCelda(f.base); }
function copiar(cortar) {
  const f = levantar();
  P.porta = { d: f.d, w: f.w, h: f.h, x: f.x, y: f.y };
  navigator.clipboard?.writeText("Píxeles de Animavector").catch(() => {});      // que una imagen copiada antes no se cuele al pegar
  if (cortar) borrarSel();
  aviso(cortar ? "Cortado" : "Copiado");
}
export function pegar() {
  if (!P.porta) return aviso("No has copiado nada todavía.");
  const p = P.porta, { w, h } = P.doc, cabe = p.x < w && p.y < h && p.x + p.w > 0 && p.y + p.h > 0;
  const x = cabe ? p.x : Math.floor((w - p.w) / 2), y = cabe ? p.y : Math.floor((h - p.h) / 2);
  const f = { base: celda(), d: p.d, w: p.w, h: p.h };
  P.sel = { x, y, w: p.w, h: p.h };
  fijarFlota(f, x, y, soltarEn(f, x, y));
  ponerHerramienta("marco");
}
function voltear(enX) {
  const f = levantar(), d = D.voltear(f.d, f.w, f.h, enX), g = { ...f, d };
  fijarFlota(g, f.x, f.y, soltarEn(g, f.x, f.y));
}

// ------------------------------------------------------------------ línea de tiempo
function correrRangos(d, i, n) {           // n = +1: entró un cuadro en i; n = -1: salió
  const mueve = (o, a, b) => {
    if (n > 0) { if (o[a] != null && o[a] >= i) o[a]++; if (o[b] != null && o[b] >= i) o[b]++; }
    else { if (o[a] != null && o[a] > i) o[a]--; if (o[b] != null && o[b] >= i) o[b]--; }
  };
  for (const e of d.etiquetas) mueve(e, "desde", "hasta");
  d.etiquetas = d.etiquetas.filter(e => e.hasta >= e.desde);
  for (const c of d.capas) for (const e of c.efectos) {
    mueve(e, "desde", "hasta");
    if (e.hasta != null) e.hasta = Math.max(e.hasta, e.desde ?? 0);
  }
}
function agregarCuadro(copia) {
  if (P.doc.cuadros.length >= D.MAX_CUADROS) return aviso(`Caben hasta ${D.MAX_CUADROS} cuadros.`, true);
  cambiar(d => {
    const a = d.cuadros[P.cuadro], i = P.cuadro + 1;
    correrRangos(d, i, 1);
    // si el nuevo queda justo después de una animación, le pertenece
    for (const e of d.etiquetas) if (e.hasta === i - 1) e.hasta = i;
    d.cuadros.splice(i, 0, { ms: a.ms, celdas: copia ? { ...a.celdas } : Object.fromEntries(d.capas.map(c => [c.id, D.vacia(d.w, d.h)])) });
    P.cuadro = i;
  });
}
function quitarCuadro() {
  if (P.doc.cuadros.length === 1) return aviso("Tiene que quedar al menos un cuadro.");
  cambiar(d => { d.cuadros.splice(P.cuadro, 1); correrRangos(d, P.cuadro, -1); });
}
function moverCuadro(n) {
  const a = P.cuadro, b = a + n;
  if (b < 0 || b >= P.doc.cuadros.length) return;
  cambiar(d => { [d.cuadros[a], d.cuadros[b]] = [d.cuadros[b], d.cuadros[a]]; P.cuadro = b; });
}
function agregarCapa(copia) {
  if (P.doc.capas.length >= D.MAX_CAPAS) return aviso(`Caben hasta ${D.MAX_CAPAS} capas.`, true);
  cambiar(d => {
    const o = capa(), n = D.nuevaCapa(copia ? `${o.nombre} copia` : `Capa ${d.capas.length + 1}`);
    if (copia) Object.assign(n, { visible: o.visible, opacidad: o.opacidad, efectos: structuredClone(o.efectos) });
    d.capas.splice(d.capas.indexOf(o) + 1, 0, n);
    for (const c of d.cuadros) c.celdas[n.id] = copia ? c.celdas[o.id] : D.vacia(d.w, d.h);
    P.capa = n.id;
  });
}
function quitarCapa() {
  if (P.doc.capas.length === 1) return aviso("Tiene que quedar al menos una capa.");
  cambiar(d => {
    const i = d.capas.indexOf(capa());
    for (const c of d.cuadros) delete c.celdas[P.capa];
    d.capas.splice(i, 1);
    P.capa = d.capas[Math.max(0, i - 1)].id;
  });
}
function moverCapa(n) {
  const i = P.doc.capas.indexOf(capa()), j = i + n;
  if (j < 0 || j >= P.doc.capas.length) return;
  cambiar(d => { [d.capas[i], d.capas[j]] = [d.capas[j], d.capas[i]]; });
}
function unirCapa() {                      // con la de abajo; los efectos y la opacidad de las dos quedan pintados
  const d0 = P.doc, i = d0.capas.indexOf(capa());
  if (i === 0) return aviso("Debajo no hay otra capa.");
  cambiar(d => {
    const [a, b] = [d.capas[i - 1], d.capas[i]];
    const nuevas = d.cuadros.map((_, k) => { const m = D.componer(d, k, { capas: [a, b] }); return D.encajar(m.data, m.width, m.height, d.w, d.h, m.ox, m.oy); });
    d.cuadros.forEach((c, k) => { c.celdas[a.id] = nuevas[k]; delete c.celdas[b.id]; });
    Object.assign(a, { efectos: [], opacidad: 1, visible: true });
    d.capas.splice(i, 1); P.capa = a.id;
  });
}
function pintarTiempo() {
  const d = P.doc, caja = $("#piTiempo"), sx = caja.scrollLeft, sy = caja.scrollTop, n = d.cuadros.length;
  const etiqueta = i => d.etiquetas.find(e => i >= e.desde && i <= e.hasta);
  caja.style.setProperty("--n", n);
  caja.innerHTML = `<div class="pi-esq"></div>${d.cuadros.map((c, i) => { const e = etiqueta(i);
    return `<button type="button" class="pi-cuadro${e ? " con" : ""}" data-c="${i}" title="Cuadro ${i + 1} · ${c.ms} ms${e ? ` · ${esc(e.nombre)}` : ""}"><canvas width="40" height="40"></canvas><small>${i + 1}</small></button>`; }).join("")}
    ${[...d.capas].reverse().map(k => `<div class="pi-capa" data-k="${k.id}"><button type="button" class="ojo" data-ojo="${k.id}" aria-pressed="${k.visible}"
      title="${k.visible ? "Ocultar" : "Enseñar"}" aria-label="Capa visible: ${esc(k.nombre)}">${k.visible ? "◉" : "○"}</button><button type="button" class="nom" data-k="${k.id}">${esc(k.nombre)}${k.efectos.length ? ` <i>fx</i>` : ""}</button></div>
      ${d.cuadros.map((_, i) => `<button type="button" class="pi-celda" data-k="${k.id}" data-c="${i}" aria-label="${esc(k.nombre)}, cuadro ${i + 1}"></button>`).join("")}`).join("")}`;
  caja.scrollLeft = sx; caja.scrollTop = sy;
  pintarMarcas();
}
function pintarMarcas() {                  // lo elegido y qué celdas tienen dibujo
  const caja = $("#piTiempo"), d = P.doc;
  for (const b of caja.children) {
    const c = b.dataset.c === undefined ? null : +b.dataset.c, k = b.dataset.k;
    b.classList.toggle("activo", (c === null || c === P.cuadro) && (!k || k === P.capa) && (c !== null || !!k));
    if (k && c !== null) b.classList.toggle("llena", llena(d.cuadros[c].celdas[k]));
  }
  const c = d.cuadros[P.cuadro], o = capa();
  ponerValor("#piMs", c.ms); ponerValor("#piOpacidad", Math.round(o.opacidad * 100)); $("#piOpacidadN").textContent = `${Math.round(o.opacidad * 100)} %`;
  ponerValor("#piCapaNombre", o.nombre);
  $("#piCuadroN").textContent = `Cuadro ${P.cuadro + 1} de ${d.cuadros.length}`;
  pintarLugar();
}
const conDibujo = new WeakMap();
const llena = c => { if (!conDibujo.has(c)) conDibujo.set(c, c.some((v, i) => i % 4 === 3 && v)); return conDibujo.get(c); };
export function ponerValor(s, v) { const e = typeof s === "string" ? $(s) : s; if (e && e !== document.activeElement && e.value !== String(v)) e.value = v; }
let filaMinis = 0;
function pedirMinis() {                    // de a poco, para no congelar la ventana con muchos cuadros
  clearTimeout(filaMinis);
  let i = 0;
  const paso = () => {
    const fin = performance.now() + 10, bs = $$("#piTiempo .pi-cuadro");
    while (i < bs.length && performance.now() < fin) {
      const m = compuesto(i), c = $("canvas", bs[i]), g = c.getContext("2d"), k = Math.min(40 / P.doc.w, 40 / P.doc.h);
      g.clearRect(0, 0, 40, 40); g.imageSmoothingEnabled = k < 1;
      g.drawImage(m.lienzo, (40 - P.doc.w * k) / 2 + m.ox * k, (40 - P.doc.h * k) / 2 + m.oy * k, m.width * k, m.height * k);
      i++;
    }
    if (i < bs.length) filaMinis = setTimeout(paso, 0);
  };
  filaMinis = setTimeout(paso, 60);
}
function irA(i, k = P.capa) {
  const n = P.doc.cuadros.length;
  P.cuadro = (i + n) % n; P.capa = k;
  pintarMarcas(); pintarEfectos(); pedirLienzo();
  $(`#piTiempo .pi-cuadro[data-c="${P.cuadro}"]`)?.scrollIntoView({ block: "nearest", inline: "nearest" });
}

// ------------------------------------------------------------------ reproducir
let rafaga = 0;
function parar() { if (!P.tocando) return; P.tocando = false; cancelAnimationFrame(rafaga); pintarTocar(); pintarMarcas(); pintarEfectos(); pedirLienzo(); }
function pintarTocar() { const b = $("#piTocar"); b.textContent = P.tocando ? "Parar" : "Reproducir"; b.classList.toggle("activo", P.tocando); }
function tocar() {
  if (P.tocando) return parar();
  if (P.doc.cuadros.length < 2) return aviso("Agrega otro cuadro para ver el movimiento.");
  P.tocando = true; pintarTocar();
  let sigue = performance.now() + P.doc.cuadros[P.cuadro].ms;
  const paso = t => {
    if (!P.tocando) return;
    const e = P.doc.etiquetas[P.tramo], a = e?.desde ?? 0, b = e?.hasta ?? P.doc.cuadros.length - 1;
    if (t - sigue > 1000) sigue = t;       // la pestaña estuvo oculta
    let cambio = false;
    while (t >= sigue) { P.cuadro = P.cuadro >= b || P.cuadro < a ? a : P.cuadro + 1; sigue += P.doc.cuadros[P.cuadro].ms; cambio = true; }
    if (cambio) { pintarLienzo(); $$("#piTiempo .pi-cuadro").forEach((x, i) => x.classList.toggle("activo", i === P.cuadro)); $("#piCuadroN").textContent = `Cuadro ${P.cuadro + 1} de ${P.doc.cuadros.length}`; }
    rafaga = requestAnimationFrame(paso);
  };
  rafaga = requestAnimationFrame(paso);
}

// ------------------------------------------------------------------ color y paletas
export function ponerColor(c, segundo) {
  P[segundo ? "c2" : "c1"] = c;
  $("#piC1").value = P.c1; $("#piC2").value = P.c2;
  marcarColores();
}
const marcarColores = () => $$("#piPaleta .muestra").forEach(b => { b.classList.toggle("uno", b.dataset.c === P.c1); b.classList.toggle("dos", b.dataset.c === P.c2); });
const colores = () => P.paleta === "dibujo" ? D.coloresDe(P.doc) : P.paletas.get(P.paleta) ?? [];
let pintada = "", esperaPaleta = 0;
function pintarPaleta() {
  clearTimeout(esperaPaleta);
  esperaPaleta = setTimeout(() => {
    const cs = colores(), k = P.paleta + cs.join();
    if (k !== pintada) {
      pintada = k;
      $("#piPaleta").innerHTML = cs.map(c => `<button type="button" class="muestra" data-c="${c}" style="background:${c}" title="${c}" aria-label="Color ${c}"></button>`).join("")
        || '<span class="ayuda">Aún no hay colores: dibuja algo o elige otra paleta.</span>';
      $("#piPaletaN").textContent = cs.length ? `${cs.length} ${cs.length === 1 ? "color" : "colores"}` : "";
      $("#piAPaleta").disabled = P.paleta === "dibujo" || !cs.length;
    }
    marcarColores();
  }, 80);
}
function pintarPaletas() {
  $("#piPaletas").innerHTML = `<option value="dibujo">Los del dibujo</option>${[...P.paletas.keys()].map(k => `<option value="${esc(k)}">${esc(k)}</option>`).join("")}`;
  $("#piPaletas").value = P.paleta;
  const s = $("#piConvPaleta"), v = s.value;
  s.innerHTML = `<option value="">Los de la imagen</option>${[...P.paletas.keys()].map(k => `<option value="${esc(k)}">${esc(k)}</option>`).join("")}`;
  s.value = P.paletas.has(v) ? v : "";
  $("#piColoresCampo").hidden = !!s.value;
}
async function traerLospec() {
  const q = $("#piLospec").value.trim();
  if (!q) return aviso("Escribe el nombre de la paleta, por ejemplo «sweetie-16».", true, "lospec");
  try {
    const p = await (await api(`/api/paleta?lospec=${encodeURIComponent(q)}`)).json();
    resuelto("lospec");
    P.paletas.set(p.nombre, p.colores); P.paleta = p.nombre;
    try { const g = JSON.parse(localStorage.getItem("pixel.paletas") || "{}"); g[p.nombre] = p.colores; localStorage.setItem("pixel.paletas", JSON.stringify(g)); } catch {}
    pintarPaletas(); pintarPaleta();
    aviso(`Paleta ${p.nombre}${p.autor ? `, de ${p.autor}` : ""}`);
  } catch (e) { aviso(e.message, true, "lospec"); }
}

// ------------------------------------------------------------------ abrir, convertir y guardar
async function decodificar(archivo) {      // → { w, h, cuadros: [RGBA], ms: [] }
  const cv = document.createElement("canvas"), g = cv.getContext("2d", { willReadFrequently: true });
  const leerCuadro = im => { const w = im.displayWidth ?? im.width, h = im.displayHeight ?? im.height;
    cv.width = w; cv.height = h; g.drawImage(im, 0, 0); return { w, h, d: g.getImageData(0, 0, w, h).data }; };
  if (/gif|webp|png|avif/.test(archivo.type) && globalThis.ImageDecoder && await ImageDecoder.isTypeSupported(archivo.type)) {
    const dec = new ImageDecoder({ data: await archivo.arrayBuffer(), type: archivo.type });
    await dec.completed; await dec.tracks.ready;
    const total = dec.tracks.selectedTrack?.frameCount ?? 1;
    if (total > 1) {
      const r = { cuadros: [], ms: [], total };
      for (let i = 0; i < Math.min(total, D.MAX_CUADROS); i++) {
        const { image } = await dec.decode({ frameIndex: i }), c = leerCuadro(image);
        r.w = c.w; r.h = c.h; r.cuadros.push(c.d); r.ms.push(tope(Math.round((image.duration ?? 100000) / 1000), 10, 60000));
        image.close();
      }
      dec.close();
      return r;
    }
    dec.close();
  }
  const bmp = await createImageBitmap(archivo), c = leerCuadro(bmp);
  bmp.close();
  return { w: c.w, h: c.h, cuadros: [c.d], ms: [100] };
}
const datosDe = async url => { const b = await (await fetch(url)).blob(); return decodificar(b); };
function meter(r, nombre) {                // según «Al abrir»: dibujo nuevo, capa nueva o cuadros al final
  if (P.modo === "nuevo") return ponerDoc(D.nuevoDoc(r.w, r.h, nombre, r.cuadros, r.ms));
  const { w, h } = P.doc, celdas = r.cuadros.map(d => D.encajar(d, r.w, r.h, w, h, Math.floor((w - r.w) / 2), Math.floor((h - r.h) / 2)));
  if (P.modo === "cuadros") {
    const cabe = celdas.slice(0, D.MAX_CUADROS - P.doc.cuadros.length);
    if (cabe.length < celdas.length) aviso(`Caben hasta ${D.MAX_CUADROS} cuadros: entraron ${cabe.length}.`, true);
    if (!cabe.length) return;
    cambiar(d => { const i = d.cuadros.length;
      cabe.forEach((c, k) => d.cuadros.push({ ms: r.ms[k], celdas: Object.fromEntries(d.capas.map(q => [q.id, q.id === P.capa ? c : D.vacia(w, h)])) }));
      P.cuadro = i; });
  } else cambiar(d => {
    const n = D.nuevaCapa(nombre);
    d.capas.push(n);
    d.cuadros.forEach((c, i) => { const k = i - P.cuadro; c.celdas[n.id] = celdas[k] ?? D.vacia(w, h); });
    P.capa = n.id;
  });
  if (r.w > w || r.h > h) aviso(`La imagen mide ${r.w} × ${r.h} y el lienzo ${w} × ${h}: se cortó lo que no cabía.`, true);
}
export async function recibir(archivos) {
  const fs = [...archivos], proy = fs.find(f => /\.json$/i.test(f.name));      // antes de esperar: el selector se vacía enseguida
  await listo;
  try {
    if (proy) {
      const fuera = new Set();             // efectos de otra versión: se quitan, pero se dice cuáles
      ponerDoc(await D.abrir(await proy.text(), t => EFECTOS.has(t) || !fuera.add(t)));
      return aviso(fuera.size ? `Proyecto abierto sin estos efectos, que aquí no existen: ${[...fuera].join(", ")}.` : "Proyecto abierto", fuera.size > 0);
    }
    const ims = fs.filter(f => f.type.startsWith("image/")).sort((a, b) => a.name.localeCompare(b.name, "es", { numeric: true }));
    if (!ims.length) return aviso("Suelta imágenes o un proyecto de Píxel (.json).", true);
    const rs = await Promise.all(ims.map(async f => { try { return await decodificar(f); } catch { throw new Error(`No pude leer «${f.name}».`); } }));
    const nombre = sinExt(ims[0].name || "sprite"), grande = rs.some(r => Math.max(r.w, r.h) > D.MAX_LADO), sola = rs.length === 1 && rs[0].cuadros.length === 1;
    P.origen = sola ? { ...rs[0], nombre, imagen: (await leer(ims[0])).url } : null;
    pintarOrigen();
    if (grande && sola) { ponerPestana("archivo"); return convertir(); }
    if (grande) throw new Error(`Las animaciones de más de ${D.MAX_LADO} px por lado no caben en el editor.`);
    if (rs[0].total > D.MAX_CUADROS) aviso(`La animación tiene ${rs[0].total} cuadros: entraron los primeros ${D.MAX_CUADROS}.`, true);
    const w = Math.max(...rs.map(r => r.w)), h = Math.max(...rs.map(r => r.h));
    meter({ w, h, cuadros: rs.flatMap(r => r.cuadros.map(d => D.encajar(d, r.w, r.h, w, h, Math.floor((w - r.w) / 2), h - r.h))).slice(0, D.MAX_CUADROS), ms: rs.flatMap(r => r.ms) }, nombre);
  } catch (e) { aviso(e.message, true); }
}
// Una hoja de sprites de otra sección de la app: celdas cuadradas en filas de `cols`.
export async function abrirHoja(url, cuadros, cols, ms, nombre, ancho) {      // sin `ancho`, celdas cuadradas
  await listo;
  const r = await datosDe(url), filas = Math.ceil(cuadros / cols), lado = Math.floor(r.h / filas);
  const c = D.cortarHoja(r.cuadros[0], r.w, r.h, Math.floor(r.w / (ancho || lado)), filas, false);
  ponerDoc(D.nuevoDoc(c.cw, c.ch, nombre, c.cuadros.slice(0, cuadros), Array(cuadros).fill(ms)));
  aviso("Abierto en Píxel. Con Deshacer vuelves a lo que tenías.");
}
function pintarOrigen() {
  const o = P.origen;
  $("#piOrigen").hidden = !o; $("#piCand").innerHTML = "";
  if (o) { $("#piOrigenImg").src = o.imagen; $("#piOrigenTxt").textContent = `${o.nombre} · ${o.w} × ${o.h}`; }
}
function cortar() {
  const o = P.origen, c = +$("#piCols").value, f = +$("#piFilas").value;
  if (!(c >= 1 && f >= 1)) return aviso("Escribe cuántas columnas y filas tiene la hoja.", true);
  const r = D.cortarHoja(o.cuadros[0], o.w, o.h, Math.floor(c), Math.floor(f));
  if (!r.cuadros.length) return aviso("Con esas columnas y filas no queda ningún cuadro con dibujo.", true);
  if (Math.max(r.cw, r.ch) > D.MAX_LADO) return aviso(`Cada cuadro mediría ${r.cw} × ${r.ch}: el máximo es ${D.MAX_LADO} px por lado.`, true);
  if (r.cuadros.length > D.MAX_CUADROS) return aviso(`Salen ${r.cuadros.length} cuadros y caben ${D.MAX_CUADROS}.`, true);
  meter({ w: r.cw, h: r.ch, cuadros: r.cuadros, ms: r.cuadros.map(() => 100) }, o.nombre);
  aviso(`${r.cuadros.length} cuadros de ${r.cw} × ${r.ch}`);
}
async function convertir() {
  const o = P.origen, pal = P.paletas.get($("#piConvPaleta").value);
  if (!o) return;
  const r = await correr("/api/pixelar", { imagen: o.imagen, colores: +$("#piColores").value, quitar_fondo: $("#piSinFondo").checked, ...(pal ? { paleta: pal } : {}) }, "Convirtiendo…", "convertir");
  if (!r || o !== P.origen) return;
  const c = $("#piCand");
  c.innerHTML = r.candidatos.map((k, i) => `<button type="button" data-i="${i}"><img class="pix" src="data:image/png;base64,${k.png_base64}" alt="">
    <b>${esc(k.titulo)}</b><small>${k.ancho} × ${k.alto} · ${k.colores} colores</small></button>`).join("");
  $$("button", c).forEach((b, i) => b.onclick = async () => {
    marcarGrupo($$("button", c), b);
    meter(await datosDe($("img", b).src), o.nombre);
  });
  $("button", c)?.click();
}
async function correr(ruta, cuerpo, texto, de) {
  cancelar();
  const este = P.curso = trabajo(ruta, cuerpo, { alAvanzar: a => { if (este === P.curso) velo({ ...a, texto: a.texto || texto }); } });
  velo({ texto });
  try { const r = await este.promesa; resuelto(de); return r; }
  catch (e) { if (!(e instanceof Cancelado)) aviso(e.message, true, de); return null; }
  finally { if (este === P.curso) { P.curso = null; velo(null); } }
}

// ------------------------------------------------------------------ exportar
async function exportar() {
  parar();
  const d = P.doc, t = D.todos(d, $("#piAmpliar").checked, compuesto), num = (s, def) => { const v = parseFloat($(s).value); return Number.isFinite(v) ? v : def; };
  const r = await correr("/api/sprite/exportar", {
    nombre: d.nombre, ancho: t.w, alto: t.h, cuadros: t.cuadros.length, pixeles: await D.comprimir(t.cuadros), duraciones: d.cuadros.map(c => c.ms),
    etiquetas: d.etiquetas, pivote: { x: d.pivote.x + t.dx, y: d.pivote.y + t.dy }, escala: num("#piEscala", 1), columnas: num("#piHojaCols", 0), ppu: num("#piPpu", 100),
  }, "Exportando…", "exportar");
  if (!r) return;
  $("#piRes").innerHTML = `<div class="est-fila">${enlace(r.id, "zip", "<b>ZIP con todo</b>")}${enlace(r.id, "sheet", "Hoja PNG")}${enlace(r.id, "gif", "GIF")}${enlace(r.id, "apng", "APNG")}${enlace(r.id, "meta", "Unity (.meta)")}${enlace(r.id, "tres", "Godot (.tres)")}${enlace(r.id, "json", "JSON")}</div>
    <p class="ayuda">${r.cuadros} cuadros de ${r.ancho} × ${r.alto} en una hoja de ${r.hoja.columnas} × ${r.hoja.filas}. Para Unity y Godot, pon la hoja y su archivo juntos en la misma carpeta.</p>`;
  aviso("Listo para descargar");
}
async function bajarCuadro() {
  const m = $("#piAmpliar").checked ? compuesto(P.cuadro) : (c => ({ width: P.doc.w, height: P.doc.h, data: D.encajar(c.data, c.width, c.height, P.doc.w, P.doc.h, c.ox, c.oy) }))(compuesto(P.cuadro));
  const n = tope(parseInt($("#piEscala").value) || 1, 1, 32), im = { width: m.width * n, height: m.height * n, data: D.agrandar(m.data, m.width, m.height, n) };
  lienzoDe(im).toBlob(b => descargar(b, `${P.doc.nombre}_${P.cuadro + 1}.png`));
}
function pintarCampos() {
  const d = P.doc;
  ponerValor("#piNombre", d.nombre); ponerValor("#piW", d.w); ponerValor("#piH", d.h);
  ponerValor("#piPivX", d.pivote.x); ponerValor("#piPivY", d.pivote.y);
  marcarGrupo($$("#piPivotes button"), b => { const p = PIVOTES[b.dataset.p](d); return p.x === d.pivote.x && p.y === d.pivote.y; });
  $("#piEtiquetas").innerHTML = d.etiquetas.map((e, i) => `<div class="pi-etq" data-i="${i}"><input type="text" data-k="nombre" value="${esc(e.nombre)}" aria-label="Nombre de la animación">
    <input type="number" data-k="desde" min="1" max="${d.cuadros.length}" value="${e.desde + 1}" aria-label="Primer cuadro"><input type="number" data-k="hasta" min="1" max="${d.cuadros.length}" value="${e.hasta + 1}" aria-label="Último cuadro">
    <label class="check" title="Se repite"><input type="checkbox" data-k="bucle"${e.bucle ? " checked" : ""}> Repite</label><button type="button" data-q title="Quitar" aria-label="Quitar ${esc(e.nombre)}">✕</button></div>`).join("");
  $("#piTramo").innerHTML = `<option value="-1">Todos los cuadros</option>${d.etiquetas.map((e, i) => `<option value="${i}">${esc(e.nombre)}</option>`).join("")}`;
  $("#piTramo").value = P.tramo; $("#piTramo").hidden = !d.etiquetas.length;
}
const PIVOTES = { centro: d => ({ x: d.w / 2, y: d.h / 2 }), pies: d => ({ x: d.w / 2, y: d.h }), esquina: () => ({ x: 0, y: 0 }) };

// ------------------------------------------------------------------ pestañas y lienzo
const pestana = () => $("#piTabs .activo")?.dataset.t;
function ponerPestana(t) {
  marcarGrupo($$("#piTabs button"), b => b.dataset.t === t);
  $$("#pixel .pi-panel").forEach(e => { e.hidden = e.dataset.t !== t; });
  pedirLienzo();
}
function cambiarLienzo() {
  const w = Math.floor(+$("#piW").value), h = Math.floor(+$("#piH").value), d = P.doc;
  if (!(w >= 1 && h >= 1 && w <= D.MAX_LADO && h <= D.MAX_LADO)) return aviso(`El lienzo mide de 1 a ${D.MAX_LADO} px por lado.`, true, "lienzo");
  resuelto("lienzo");
  if (w === d.w && h === d.h) return;
  const pies = $("#piAncla").value === "pies", x = Math.floor((w - d.w) / 2), y = pies ? h - d.h : Math.floor((h - d.h) / 2), W = d.w, Hh = d.h;
  cambiar(q => { q.pivote = { x: q.pivote.x + x, y: q.pivote.y + y }; D.transformar(q, w, h, c => D.encajar(c, W, Hh, w, h, x, y)); });
  ajustar();
}
function recortar() {
  const c = D.caja(P.doc), { w, h } = P.doc;
  if (!c) return aviso("No hay nada dibujado.");
  if (c.w === w && c.h === h) return aviso("Ya está justo.");
  cambiar(q => { q.pivote = { x: q.pivote.x - c.x, y: q.pivote.y - c.y }; D.transformar(q, c.w, c.h, d => D.encajar(d, w, h, c.w, c.h, -c.x, -c.y)); });
  ajustar();
}
function agrandar() {
  const { w, h } = P.doc;
  if (Math.max(w, h) * 2 > D.MAX_LADO) return aviso(`Pasaría de ${D.MAX_LADO} px por lado. Para una copia grande usa el tamaño al exportar.`, true);
  cambiar(q => { q.pivote = { x: q.pivote.x * 2, y: q.pivote.y * 2 }; D.transformar(q, w * 2, h * 2, d => D.agrandar(d, w, h, 2)); });
  ajustar();
}
function girar() {
  const { w, h, pivote: p } = P.doc;
  cambiar(q => { q.pivote = { x: h - p.y, y: p.x }; D.transformar(q, h, w, d => D.girar(d, w, h)); });
  ajustar();
}
export function fijarEfectos() {
  cambiar(d => {
    const k = capa(), nuevas = d.cuadros.map((_, i) => { const m = D.capaConEfectos(d, k, i); return D.encajar(m.data instanceof Uint8ClampedArray ? m.data : Uint8ClampedArray.from(m.data), m.width, m.height, d.w, d.h, m.ox, m.oy); });
    d.cuadros.forEach((c, i) => { c.celdas[k.id] = nuevas[i]; });
    k.efectos = [];
  });
}

// ------------------------------------------------------------------ teclado
export function tecla(e, letras) {
  const enControl = e.target.matches?.("button, a, input, select, summary, [role=slider]");
  const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey;
  if (ctrl && !e.altKey) {
    if (k === "z") volver(e.shiftKey ? "rehacer" : "deshacer");
    else if (k === "y") volver("rehacer");
    else if (k === "a") { P.sel = { x: 0, y: 0, w: P.doc.w, h: P.doc.h }; ponerHerramienta("marco"); pintarLugar(); }
    else if ((k === "c" || k === "x") && getSelection().isCollapsed) copiar(k === "x");
    else if (k === "s") guardarArchivo();
    else return false;
    return true;
  }
  if (e.altKey) return false;
  if (e.key === "Escape") {
    if (P.gesto) P.gesto = null; else if (P.curso) return false; else if (P.tocando) parar(); else if (P.sel) P.sel = P.flota = null; else return false;
    pintarLugar(); pedirLienzo();
    return true;
  }
  if (e.key === "Delete" || e.key === "Backspace") { borrarSel(); return true; }
  const f = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
  if (f && !enControl) { const n = e.shiftKey ? 8 : 1; if (P.sel || P.herramienta === "mover") mover(f[0] * n, f[1] * n); else if (f[0]) irA(P.cuadro + f[0]); return true; }
  if (e.key === " ") { if (enControl || e.repeat) return false; tocar(); return true; }
  if (!letras) return false;
  if (LETRAS[k]) ponerHerramienta(LETRAS[k]);
  else if (k === "x") { [P.c1, P.c2] = [P.c2, P.c1]; ponerColor(P.c1); }
  else if (e.key === "[" || e.key === "]") { P.tam = tope(P.tam + (e.key === "]" ? 1 : -1), 1, 32); $("#piTam").value = P.tam; $("#piTamN").textContent = P.tam; pedirLienzo(); }
  else if (k === "," || k === ".") irA(P.cuadro + (k === "." ? 1 : -1));
  else if (k === "f") ajustar();
  else if (k === "+" || k === "=") acercar(1.5); else if (k === "-") acercar(1 / 1.5);
  else return false;
  return true;
}
async function guardarArchivo() { descargar(new Blob([await D.guardar(P.doc)], { type: "application/json" }), `${P.doc.nombre}.pixel.json`); aviso("Proyecto guardado en Descargas"); }

// ------------------------------------------------------------------ sección
let velo = () => {}, avisarListo;
const listo = new Promise(ok => { avisarListo = ok; });
export const trabajando = () => !!P.curso;
export function cancelar() { const c = P.curso; if (!c) return false; P.curso = null; c.cancelar(); velo(null); return true; }
export const principal = () => { ponerPestana("exportar"); exportar(); };
export function entrar() { if (P.pendiente) ajustar(); pedirLienzo(); }
export const salir = () => parar();
export const pegarImagenes = fs => recibir(fs);

export async function iniciarPixel() {
  cv = $("#piLienzo"); cx = cv.getContext("2d");
  velo = crearVelo($("#piOcupado"), () => { if (cancelar()) aviso("Cancelado"); }, () => cv);
  $("#piHerr").innerHTML = Object.entries(HERRAMIENTAS).map(([k, [n, l, p]]) => `<button type="button" data-h="${k}" title="${n} · ${l}" aria-label="${n}"><svg viewBox="0 0 16 16" aria-hidden="true">${p}</svg></button>`).join("");
  $$("#piHerr button").forEach(b => b.onclick = () => ponerHerramienta(b.dataset.h));
  cv.onpointerdown = empezar; cv.onpointermove = seguir; cv.onpointerup = terminar;
  cv.onpointercancel = () => { P.gesto = null; pedirLienzo(); };
  cv.onpointerleave = () => { if (!P.gesto) { P.toca = null; pintarLugar(); pedirLienzo(); } };
  cv.oncontextmenu = e => e.preventDefault();
  cv.addEventListener("wheel", e => { e.preventDefault(); const r = cv.getBoundingClientRect(); acercar(e.deltaY < 0 ? 1.25 : 0.8, e.clientX - r.left, e.clientY - r.top); pintarLugar(); }, { passive: false });
  new ResizeObserver(() => (P.pendiente || P.ajustado) && !P.gesto ? ajustar() : pedirLienzo()).observe(cv.parentElement);
  matchMedia("(prefers-color-scheme: dark)").addEventListener("change", pedirLienzo);

  const clic = { piDeshacer: () => volver("deshacer"), piRehacer: () => volver("rehacer"), piAjustar: ajustar, piMas: () => { acercar(1.5); pintarLugar(); }, piMenos: () => { acercar(1 / 1.5); pintarLugar(); },
    piVoltX: () => voltear(true), piVoltY: () => voltear(false), piTocar: tocar, piCuadroNuevo: () => agregarCuadro(false), piCuadroCopia: () => agregarCuadro(true), piCuadroQuitar: quitarCuadro,
    piCuadroIzq: () => moverCuadro(-1), piCuadroDer: () => moverCuadro(1), piCapaNueva: () => agregarCapa(false), piCapaCopia: () => agregarCapa(true), piCapaQuitar: quitarCapa, piCapaSube: () => moverCapa(1),
    piCapaBaja: () => moverCapa(-1), piCapaUnir: unirCapa, piMsTodos: () => cambiar(d => { const ms = d.cuadros[P.cuadro].ms; for (const c of d.cuadros) c.ms = ms; }),
    piCambiarColor: () => ponerColor(P.c2, (P.c2 = P.c1, false)), piLospecIr: traerLospec, piCortar: cortar, piConvertir: convertir, piGuardar: guardarArchivo, piExportar: exportar, piCuadroPng: bajarCuadro,
    piTalla: cambiarLienzo, piRecortar: recortar, piDoble: agrandar, piGirar: girar,
    piNuevo: () => { const w = Math.floor(+$("#piNuevoW").value), h = Math.floor(+$("#piNuevoH").value);
      if (!(w >= 1 && h >= 1 && w <= D.MAX_LADO && h <= D.MAX_LADO)) return aviso(`El lienzo mide de 1 a ${D.MAX_LADO} px por lado.`, true, "lienzo");
      resuelto("lienzo"); P.origen = null; pintarOrigen(); ponerDoc(D.nuevoDoc(w, h)); ponerPestana("dibujo"); },
    piReemplazar: () => cambiar(d => { const a = D.deColor(P.c1), b = D.deColor(P.c2); D.recolorear(d, (r, g, c) => r === a[0] && g === a[1] && c === a[2] ? b : null); }),
    piAPaleta: () => { const cs = colores(); cambiar(d => D.aPaleta(d, cs)); },
    piEtiquetaNueva: () => cambiar(d => { let n = d.etiquetas.length + 1; while (d.etiquetas.some(e => e.nombre === `animacion${n}`)) n++; d.etiquetas.push({ nombre: `animacion${n}`, desde: P.cuadro, hasta: d.cuadros.length - 1, bucle: true }); }) };
  for (const [id, fn] of Object.entries(clic)) $("#" + id).onclick = () => fn();
  $$("#piTabs button").forEach(b => b.onclick = () => ponerPestana(b.dataset.t));
  $$("#piModo button").forEach(b => b.onclick = () => { P.modo = b.dataset.m; marcarGrupo($$("#piModo button"), b); });
  $$("#piPivotes button").forEach(b => b.onclick = () => cambiar(d => { d.pivote = PIVOTES[b.dataset.p](d); }));

  const marcas = { piLimpio: "limpio", piJuntos: "juntos", piLleno: "lleno", piEspejoX: "espejoX", piEspejoY: "espejoY", piCuadricula: "cuadricula", piCebolla: "cebolla" };
  for (const [id, k] of Object.entries(marcas)) { const e = $("#" + id); e.checked = P[k]; e.onchange = () => { P[k] = e.checked; pedirLienzo(); }; }
  $("#piFondo").onchange = e => { P.fondo = e.target.value; pedirLienzo(); };
  const barra = (id, k, fn = String) => { const e = $("#" + id), n = $(`#${id}N`); e.value = P[k]; n.textContent = fn(P[k]); e.oninput = () => { P[k] = +e.value; n.textContent = fn(P[k]); pedirLienzo(); }; };
  barra("piTam", "tam"); barra("piTol", "tol"); barra("piAlfa", "alfa", v => `${Math.round(v / 2.55)} %`);
  $("#piC1").oninput = e => ponerColor(e.target.value); $("#piC2").oninput = e => ponerColor(e.target.value, true);
  ponerColor(P.c1);
  $("#piPaleta").onclick = e => { const b = e.target.closest(".muestra"); if (b) ponerColor(b.dataset.c, e.shiftKey); };
  $("#piPaleta").oncontextmenu = e => { const b = e.target.closest(".muestra"); if (b) { e.preventDefault(); ponerColor(b.dataset.c, true); } };
  $("#piPaletas").onchange = e => { P.paleta = e.target.value; pintarPaleta(); };
  $("#piConvPaleta").onchange = e => { $("#piColoresCampo").hidden = !!e.target.value; };
  $("#piColores").oninput = e => { $("#piColoresN").textContent = e.target.value; };
  $("#piLospec").onkeydown = e => { if (e.key === "Enter" && !e.ctrlKey) traerLospec(); };
  $("#piArchivo").onchange = e => { recibir(e.target.files); e.target.value = ""; };

  $("#piMs").onchange = e => { const v = Math.round(+e.target.value); if (v >= 10 && v <= 60000) cambiar(d => { d.cuadros[P.cuadro].ms = v; }); else { aviso("La duración va de 10 a 60000 ms.", true, "ms"); e.target.value = P.doc.cuadros[P.cuadro].ms; } };
  $("#piOpacidad").oninput = e => cambiar(() => { capa().opacidad = +e.target.value / 100; }, { clave: "opacidad" + P.capa, estructura: false });
  $("#piCapaNombre").onchange = e => { const v = e.target.value.trim(); if (v) cambiar(() => { capa().nombre = v; }); else e.target.value = capa().nombre; };
  $("#piNombre").onchange = e => cambiar(d => { d.nombre = e.target.value.trim() || "sprite"; });
  for (const [s, k] of [["#piPivX", "x"], ["#piPivY", "y"]]) $(s).onchange = e => { const v = parseFloat(e.target.value); if (Number.isFinite(v)) cambiar(d => { d.pivote = { ...d.pivote, [k]: v }; }); };
  $("#piTramo").onchange = e => { P.tramo = +e.target.value; const t = P.doc.etiquetas[P.tramo]; if (t && (P.cuadro < t.desde || P.cuadro > t.hasta)) irA(t.desde); };
  $("#piEtiquetas").onchange = e => {
    const i = +e.target.closest(".pi-etq").dataset.i, k = e.target.dataset.k, n = P.doc.cuadros.length;
    cambiar(d => { const t = d.etiquetas[i];
      if (k === "bucle") t.bucle = e.target.checked; else if (k === "nombre") t.nombre = e.target.value.trim() || t.nombre;
      else { t[k] = tope(Math.round(+e.target.value) || 1, 1, n) - 1; if (t.desde > t.hasta) t[k === "desde" ? "hasta" : "desde"] = t[k]; } });
  };
  $("#piEtiquetas").onclick = e => { if (e.target.closest("[data-q]")) { const i = +e.target.closest(".pi-etq").dataset.i; cambiar(d => { d.etiquetas.splice(i, 1); }); } };
  $("#piTiempo").onclick = e => {
    const o = e.target.closest("[data-ojo]"), b = e.target.closest("[data-k], [data-c]");
    if (o) return cambiar(d => { const c = d.capas.find(q => q.id === o.dataset.ojo); c.visible = !c.visible; });
    if (!b) return;
    parar();
    irA(b.dataset.c === undefined ? P.cuadro : +b.dataset.c, b.dataset.k ?? P.capa);
  };
  descargarEnlaces($("#pixel"), e => aviso(e.caducado ? "El servidor ya no guarda esa exportación: vuelve a exportar." : e.message, true));
  iniciarEfectos({ P, cambiar, capa, fijarEfectos });
  ponerPestana("dibujo"); ponerHerramienta("lapiz");

  try { const t = localStorage.getItem("pixel"); if (t) { P.doc = await D.abrir(t, k => EFECTOS.has(k)); P.capa = P.doc.capas.at(-1).id; } } catch {}
  P.pendiente = true;
  sellar(); pintarTiempo(); pintarCampos(); pintarEfectos(); pintarPaleta(); pedirMinis(); ajustar();
  avisarListo();
}
export function ponerPaletas() {           // las del servidor más las traídas de Lospec
  for (const [k, v] of Object.entries(E.info.pixel.paletas ?? {})) P.paletas.set({ wf: "White Foxies", gameboy: "Game Boy", cga: "CGA", pico8: "PICO-8", nes: "NES" }[k] ?? k, v.map(c => c.toLowerCase()));
  try { for (const [k, v] of Object.entries(JSON.parse(localStorage.getItem("pixel.paletas") || "{}"))) if (Array.isArray(v)) P.paletas.set(k, v.filter(c => /^#[0-9a-f]{6}$/.test(c))); } catch {}
  pintarPaletas(); pintarPaleta();
}
