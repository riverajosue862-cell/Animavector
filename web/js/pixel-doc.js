// Editor Píxel, la parte sin pantalla: documento (capas × cuadros), dibujo y deshacer.
// Las celdas guardadas nunca se modifican: cada cambio pone una nueva. Por eso deshacer solo copia la estructura.
import { aplicarEfectos, bayer4, mezclar, rgbToOklab, oklabToRgb, limites } from "./efectos.js";

export const MAX_LADO = 512, MAX_CUADROS = 240, MAX_CAPAS = 32;
let cuenta = 0;
const nuevoId = () => `c${Date.now().toString(36)}${(cuenta++).toString(36)}`;
export const vacia = (w, h) => new Uint8ClampedArray(w * h * 4);
const iguales = (a, b) => a === b || a.length === b.length && a.every((v, i) => v === b[i]);
export const hex = (r, g, b) => "#" + [r, g, b].map(v => v.toString(16).padStart(2, "0")).join("");
export const deColor = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)).concat(255);

// ------------------------------------------------------------------ documento
// { nombre, w, h, capas: [{ id, nombre, visible, opacidad, efectos }] (la primera es la de abajo),
//   cuadros: [{ ms, celdas: { capaId: RGBA } }], pivote: { x, y }, etiquetas: [{ nombre, desde, hasta, bucle }] }
export const nuevaCapa = nombre => ({ id: nuevoId(), nombre, visible: true, opacidad: 1, efectos: [] });
export function nuevoDoc(w, h, nombre = "sprite", imagenes = [null], ms = []) {
  const capa = nuevaCapa("Capa 1");
  return { nombre, w, h, capas: [capa], pivote: { x: w / 2, y: h }, etiquetas: [],
    cuadros: imagenes.map((d, i) => ({ ms: ms[i] ?? 100, celdas: { [capa.id]: d ?? vacia(w, h) } })) };
}
export const foto = d => ({ ...d, pivote: { ...d.pivote }, etiquetas: d.etiquetas.map(e => ({ ...e })),
  capas: d.capas.map(c => ({ ...c, efectos: structuredClone(c.efectos) })), cuadros: d.cuadros.map(c => ({ ...c, celdas: { ...c.celdas } })) });

export class Historia {
  constructor(tope = 100) { this.tope = tope; this.vaciar(); }
  vaciar() { this.atras = []; this.adelante = []; this.clave = null; this.cuando = 0; }
  // `clave` junta en un solo paso los cambios seguidos de un mismo control (una barra que se arrastra).
  guardar(estado, clave = null) {
    const ahora = Date.now();
    if (!(clave && clave === this.clave && ahora - this.cuando < 1000)) {
      this.atras.push(estado);
      if (this.atras.length > this.tope) this.atras.shift();
    }
    this.adelante = []; this.clave = clave; this.cuando = ahora;
  }
  mover(de, a, actual) {
    if (!de.length) return null;
    a.push(actual); this.clave = null;
    return de.pop();
  }
  deshacer(actual) { return this.mover(this.atras, this.adelante, actual); }
  rehacer(actual) { return this.mover(this.adelante, this.atras, actual); }
}

// ------------------------------------------------------------------ componer
export function capaConEfectos(doc, capa, i, celda = doc.cuadros[i].celdas[capa.id]) {
  const de = (n, d = doc.cuadros[n]?.celdas[capa.id]) => d ? { width: doc.w, height: doc.h, data: d } : null;
  return aplicarEfectos(de(i, celda), capa.efectos, i, doc.cuadros.length, { fuente: n => n === i ? de(i, celda) : de(n), pivote: () => doc.pivote });
}
// El cuadro como se ve. Los efectos pueden salirse del lienzo: (ox, oy) dice dónde queda la esquina del resultado.
export function componer(doc, i, { capas = doc.capas, celdaDe = null } = {}) {
  const partes = capas.filter(c => c.visible && c.opacidad > 0).map(c => ({ ...capaConEfectos(doc, c, i, celdaDe?.(c)), op: c.opacidad }));
  let l = 0, t = 0, r = doc.w, b = doc.h;
  for (const p of partes) {
    if (!p.ox && !p.oy && p.width === doc.w && p.height === doc.h) continue;
    const c = limites(p);                  // solo cuenta lo que de verdad se pintó fuera
    if (!c.w) continue;
    l = Math.min(l, c.x + p.ox); t = Math.min(t, c.y + p.oy); r = Math.max(r, c.x + p.ox + c.w); b = Math.max(b, c.y + p.oy + c.h);
  }
  const img = { width: r - l, height: b - t, data: vacia(r - l, b - t), ox: l, oy: t };
  for (const p of partes) mezclar(img, p, p.ox - l, p.oy - t, p.op);
  return img;
}
// Todos los cuadros al mismo tamaño. Con `ampliar`, el lienzo crece lo que piden los efectos; sin él, se cortan en la orilla.
export function todos(doc, ampliar, componerCuadro = i => componer(doc, i)) {
  const imgs = doc.cuadros.map((_, i) => componerCuadro(i));
  const l = ampliar ? Math.min(...imgs.map(m => m.ox)) : 0, t = ampliar ? Math.min(...imgs.map(m => m.oy)) : 0;
  const r = ampliar ? Math.max(...imgs.map(m => m.ox + m.width)) : doc.w, b = ampliar ? Math.max(...imgs.map(m => m.oy + m.height)) : doc.h;
  const w = r - l, h = b - t;
  return { w, h, dx: -l, dy: -t, cuadros: imgs.map(m => encajar(m.data, m.width, m.height, w, h, m.ox - l, m.oy - t)) };
}

// ------------------------------------------------------------------ celdas
// Copia `d` (w×h) en una celda nueva de W×H, con su esquina en (dx, dy). Lo que no cabe se pierde.
export function encajar(d, w, h, W, H, dx = 0, dy = 0) {
  if (w === W && h === H && !dx && !dy) return d;
  const r = vacia(W, H), x0 = Math.max(0, -dx), x1 = Math.min(w, W - dx);
  if (x1 > x0) for (let y = Math.max(0, -dy); y < Math.min(h, H - dy); y++)
    r.set(d.subarray((y * w + x0) * 4, (y * w + x1) * 4), ((y + dy) * W + x0 + dx) * 4);
  return r;
}
export function voltear(d, w, h, enX) {
  const p = new Uint32Array(d.buffer, d.byteOffset, w * h), r = vacia(w, h), q = new Uint32Array(r.buffer);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) q[y * w + x] = p[enX ? y * w + w - 1 - x : (h - 1 - y) * w + x];
  return r;
}
export function girar(d, w, h) {           // 90° a la derecha: el resultado mide h×w
  const p = new Uint32Array(d.buffer, d.byteOffset, w * h), r = vacia(h, w), q = new Uint32Array(r.buffer);
  for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) q[x * h + h - 1 - y] = p[y * w + x];
  return r;
}
export function agrandar(d, w, h, n) {
  const p = new Uint32Array(d.buffer, d.byteOffset, w * h), r = vacia(w * n, h * n), q = new Uint32Array(r.buffer);
  for (let y = 0; y < h * n; y++) for (let x = 0; x < w * n; x++) q[y * w * n + x] = p[Math.floor(y / n) * w + Math.floor(x / n)];
  return r;
}
// Aplica fn(celda) a todas las celdas y cambia el tamaño del documento.
export function transformar(doc, w, h, fn) {
  for (const c of doc.cuadros) for (const id in c.celdas) c.celdas[id] = fn(c.celdas[id]);
  doc.w = w; doc.h = h;
}
export function caja(doc) {                // lo dibujado en cualquier capa y cuadro
  let l = doc.w, t = doc.h, r = 0, b = 0;
  for (const c of doc.cuadros) for (const id in c.celdas) {
    const m = limites({ width: doc.w, height: doc.h, data: c.celdas[id] });
    if (m.w) { l = Math.min(l, m.x); t = Math.min(t, m.y); r = Math.max(r, m.x + m.w); b = Math.max(b, m.y + m.h); }
  }
  return r > l ? { x: l, y: t, w: r - l, h: b - t } : null;
}
export function cortarHoja(d, w, h, cols, filas, quitarVacios = true) {
  const cw = Math.floor(w / cols), ch = Math.floor(h / filas), r = [];
  if (cw < 1 || ch < 1) return { cw, ch, cuadros: r };
  for (let f = 0; f < filas; f++) for (let c = 0; c < cols; c++) {
    const celda = encajar(d, w, h, cw, ch, -c * cw, -f * ch);
    if (!quitarVacios || limites({ width: cw, height: ch, data: celda }).w) r.push(celda);
  }
  return { cw, ch, cuadros: r };
}

// ------------------------------------------------------------------ dibujar (sobre una copia de la celda)
export function linea(x0, y0, x1, y1, fn) {
  const dx = Math.abs(x1 - x0), dy = -Math.abs(y1 - y0), sx = x0 < x1 ? 1 : -1, sy = y0 < y1 ? 1 : -1;
  for (let e = dx + dy; ;) {
    fn(x0, y0);
    if (x0 === x1 && y0 === y1) return;
    const e2 = 2 * e;
    if (e2 >= dy) { e += dy; x0 += sx; }
    if (e2 <= dx) { e += dx; y0 += sy; }
  }
}
export function rectangulo(x0, y0, x1, y1, lleno, fn) {
  const [l, r] = x0 < x1 ? [x0, x1] : [x1, x0], [t, b] = y0 < y1 ? [y0, y1] : [y1, y0];
  for (let y = t; y <= b; y++) for (let x = l; x <= r; x++) if (lleno || x === l || x === r || y === t || y === b) fn(x, y);
}
export function elipse(x0, y0, x1, y1, lleno, fn) {
  const [l, r] = x0 < x1 ? [x0, x1] : [x1, x0], [t, b] = y0 < y1 ? [y0, y1] : [y1, y0];
  const cx = (l + r) / 2, cy = (t + b) / 2, a = (r - l + 1) / 2, c = (b - t + 1) / 2;
  const dentro = (x, y) => ((x - cx) / a) ** 2 + ((y - cy) / c) ** 2 <= 1;
  for (let y = t; y <= b; y++) for (let x = l; x <= r; x++)
    if (dentro(x, y) && (lleno || !dentro(x - 1, y) || !dentro(x + 1, y) || !dentro(x, y - 1) || !dentro(x, y + 1))) fn(x, y);
}
// El trazo sin esquinas dobles: quita el punto que hace codo entre sus vecinos.
export function trazoLimpio(pts) {
  const r = [];
  for (const p of pts) {
    if (r.length > 1) {
      const [a, m] = r.slice(-2);
      if ((a[0] === m[0] || a[1] === m[1]) && (p[0] === m[0] || p[1] === m[1]) && a[0] !== p[0] && a[1] !== p[1]) r.pop();
    }
    if (!r.length || r.at(-1)[0] !== p[0] || r.at(-1)[1] !== p[1]) r.push(p);
  }
  return r;
}
export function brocha(n, x, y, fn) {      // redonda desde 3 px
  const o = Math.floor(n / 2), c = (n - 1) / 2;
  for (let j = 0; j < n; j++) for (let i = 0; i < n; i++)
    if (n < 3 || (i - c) ** 2 + (j - c) ** 2 <= (n / 2) ** 2 - 0.3) fn(x - o + i, y - o + j);
}
export function leerPixel(d, w, h, x, y) {
  if (x < 0 || y < 0 || x >= w || y >= h) return null;
  const i = (y * w + x) * 4;
  return [d[i], d[i + 1], d[i + 2], d[i + 3]];
}
// Llama a fn en cada píxel del mismo color que (x, y): los que se tocan, o todos.
export function mancha(d, w, h, x, y, juntos, tol, fn) {
  const o = leerPixel(d, w, h, x, y);
  if (!o) return;
  const igual = i => o[3] === 0 ? d[i + 3] === 0
    : d[i + 3] > 0 && [0, 1, 2, 3].every(c => Math.abs(d[i + c] - o[c]) <= tol);
  if (!juntos) { for (let i = 0; i < w * h; i++) if (igual(i * 4)) fn(i % w, Math.floor(i / w)); return; }
  const visto = new Uint8Array(w * h), pila = [y * w + x];
  const hallados = [];                     // fn puede cambiar `d`: primero se busca, luego se pinta
  visto[pila[0]] = 1;
  while (pila.length) {
    const i = pila.pop(), px = i % w;
    hallados.push(i);
    for (const [v, ok] of [[i - 1, px > 0], [i + 1, px < w - 1], [i - w, i >= w], [i + w, i < w * (h - 1)]])
      if (ok && !visto[v] && igual(v * 4)) { visto[v] = 1; pila.push(v); }
  }
  for (const i of hallados) fn(i % w, Math.floor(i / w));
}
// Qué tan cerca del final (0..1) está cada píxel de un degradado con trama, ya decidido: true = color final.
export function tramado(x0, y0, x1, y1) {
  const dx = x1 - x0, dy = y1 - y0, k = dx * dx + dy * dy || 1;
  return (x, y) => ((x - x0) * dx + (y - y0) * dy) / k > (bayer4(x, y) + 0.5) / 16;
}
export function aclarar([r, g, b, a], cuanto) {
  const c = rgbToOklab(r, g, b), q = oklabToRgb(Math.min(1, Math.max(0, c.l + cuanto)), c.a, c.b);
  return [q.r, q.g, q.b, a];
}

// ------------------------------------------------------------------ colores
export function coloresDe(doc, tope = 256) {     // los del dibujo, del más usado al menos
  const n = new Map(), vistas = new Set();
  for (const c of doc.cuadros) for (const k of doc.capas) {
    const d = c.celdas[k.id];
    if (vistas.has(d)) continue;
    vistas.add(d);
    const p = new Uint32Array(d.buffer, d.byteOffset, doc.w * doc.h);
    for (const v of p) if (v >>> 24) { const q = v & 0xffffff; n.set(q, (n.get(q) ?? 0) + 1); }
  }
  return [...n].sort((a, b) => b[1] - a[1]).slice(0, tope).map(([v]) => hex(v & 255, v >> 8 & 255, v >> 16 & 255));
}
export function recolorear(doc, fn) {            // fn(r, g, b) → [r, g, b] o null para dejarlo
  const hecho = new Map(), memo = new Map();
  for (const c of doc.cuadros) for (const id in c.celdas) {
    const d = c.celdas[id];
    if (!hecho.has(d)) {
      const r = d.slice();
      let cambio = false;
      for (let i = 0; i < r.length; i += 4) if (r[i + 3]) {
        const k = r[i] << 16 | r[i + 1] << 8 | r[i + 2];
        if (!memo.has(k)) memo.set(k, fn(r[i], r[i + 1], r[i + 2]));
        const q = memo.get(k);
        if (q) { r[i] = q[0]; r[i + 1] = q[1]; r[i + 2] = q[2]; cambio = true; }
      }
      hecho.set(d, cambio ? r : d);
    }
    c.celdas[id] = hecho.get(d);
  }
}
export function aPaleta(doc, colores) {
  const ps = colores.map(c => { const v = deColor(c); return { v, l: rgbToOklab(v[0], v[1], v[2]) }; });
  recolorear(doc, (r, g, b) => {
    const o = rgbToOklab(r, g, b);
    let mejor = null, dm = Infinity;
    for (const p of ps) { const d = (p.l.l - o.l) ** 2 + (p.l.a - o.a) ** 2 + (p.l.b - o.b) ** 2; if (d < dm) { dm = d; mejor = p.v; } }
    return mejor;
  });
}

// ------------------------------------------------------------------ archivo de proyecto y envío (deflate + base64)
async function pasar(datos, flujo) {
  return new Uint8Array(await new Response(new Blob([datos]).stream().pipeThrough(flujo)).arrayBuffer());
}
function aBase64(b) {
  let s = "";
  for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode(...b.subarray(i, i + 32768));
  return btoa(s);
}
const deBase64 = t => Uint8Array.from(atob(t), c => c.charCodeAt(0));
export async function comprimir(celdas) {
  const n = celdas.reduce((a, c) => a + c.length, 0), todo = new Uint8Array(n);
  let i = 0;
  for (const c of celdas) { todo.set(c, i); i += c.length; }
  return aBase64(await pasar(todo, new CompressionStream("deflate")));
}
export async function guardar(doc) {
  const celdas = [], de = new Map();             // las celdas repetidas se guardan una vez
  const n = d => { if (!de.has(d)) { de.set(d, celdas.length); celdas.push(d); } return de.get(d); };
  const cuadros = doc.cuadros.map(c => ({ ms: c.ms, celdas: doc.capas.map(k => n(c.celdas[k.id])) }));
  return JSON.stringify({ formato: "animavector-pixel", version: 1, nombre: doc.nombre, w: doc.w, h: doc.h, pivote: doc.pivote,
    etiquetas: doc.etiquetas, capas: doc.capas.map(({ id, ...c }) => c), cuadros, celdas: celdas.length, pixeles: await comprimir(celdas) });
}
export async function abrir(texto, efectoValido = () => true) {
  const mal = () => new Error("Ese archivo no es un proyecto de Píxel.");
  let j;
  try { j = JSON.parse(texto); } catch { throw mal(); }
  const entero = (v, a, b) => Number.isInteger(v) && v >= a && v <= b;
  if (j?.formato !== "animavector-pixel" || !entero(j.w, 1, MAX_LADO) || !entero(j.h, 1, MAX_LADO) || !entero(j.capas?.length, 1, MAX_CAPAS)
    || !entero(j.cuadros?.length, 1, MAX_CUADROS)) throw mal();
  const paso = j.w * j.h * 4;
  let crudo;
  try { crudo = await pasar(deBase64(j.pixeles), new DecompressionStream("deflate")); } catch { throw mal(); }
  if (crudo.length !== paso * j.celdas) throw mal();
  const celdas = Array.from({ length: j.celdas }, (_, i) => new Uint8ClampedArray(crudo.slice(i * paso, (i + 1) * paso).buffer));
  const capas = j.capas.map((c, i) => ({ ...nuevaCapa(String(c.nombre || `Capa ${i + 1}`)), visible: c.visible !== false,
    opacidad: Math.min(1, Math.max(0, +c.opacidad || 0)), efectos: (Array.isArray(c.efectos) ? c.efectos : []).filter(e => efectoValido(e.tipo)) }));
  const cuadros = j.cuadros.map(c => ({ ms: entero(c.ms, 10, 60000) ? c.ms : 100,
    celdas: Object.fromEntries(capas.map((k, i) => { if (!celdas[c.celdas?.[i]]) throw mal(); return [k.id, celdas[c.celdas[i]]]; })) }));
  const ult = cuadros.length - 1;
  return { nombre: String(j.nombre || "sprite"), w: j.w, h: j.h, capas, cuadros,
    pivote: { x: +j.pivote?.x || 0, y: +j.pivote?.y || 0 },
    etiquetas: (j.etiquetas ?? []).filter(e => entero(e.desde, 0, ult) && entero(e.hasta, e.desde, ult))
      .map(e => ({ nombre: String(e.nombre), desde: e.desde, hasta: e.hasta, bucle: e.bucle !== false })) };
}
export { iguales, limites };
