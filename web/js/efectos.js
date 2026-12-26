// Efectos del editor Píxel. Se calculan al mostrar la capa: su dibujo nunca cambia.
// Una imagen es { width, height, data, ox, oy }: `data` son sus RGBA y (ox, oy) el lugar de su esquina en el lienzo, así que
// puede salirse de él. Ninguna función modifica la imagen que recibe, salvo mezclar(), que pinta sobre la primera.

const VUELTA = Math.PI * 2;
const entre = (v, min, max) => Math.min(max, Math.max(min, v));
const lienzo = (w, h, ox = 0, oy = 0) => ({ width: w, height: h, data: new Uint8ClampedArray(w * h * 4), ox, oy });

// ------------------------------------------------------------------ color
export const deHex = c => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
const LINEAL = Float64Array.from({ length: 256 }, (_, i) => i <= 10 ? i / 255 / 12.92 : ((i / 255 + 0.055) / 1.055) ** 2.4);
const aByte = v => entre(Math.round((v <= 0.0031308 ? v * 12.92 : 1.055 * v ** (1 / 2.4) - 0.055) * 255), 0, 255);
// Oklab (Björn Ottosson, dominio público): `l` es la luz de 0 a 1; `a` y `b`, el color.
export function rgbToOklab(r, g, b) {
  const R = LINEAL[r], G = LINEAL[g], B = LINEAL[b];
  const x = Math.cbrt(0.4122214708 * R + 0.5363325363 * G + 0.0514459929 * B);
  const y = Math.cbrt(0.2119034982 * R + 0.6806995451 * G + 0.1073969566 * B);
  const z = Math.cbrt(0.0883024619 * R + 0.2817188376 * G + 0.6299787005 * B);
  return { l: 0.2104542553 * x + 0.793617785 * y - 0.0040720468 * z, a: 1.9779984951 * x - 2.428592205 * y + 0.4505937099 * z,
    b: 0.0259040371 * x + 0.7827717662 * y - 0.808675766 * z };
}
export function oklabToRgb(l, a, b) {
  const x = (l + 0.3963377774 * a + 0.2158037573 * b) ** 3, y = (l - 0.1055613458 * a - 0.0638541728 * b) ** 3, z = (l - 0.0894841775 * a - 1.291485548 * b) ** 3;
  return { r: aByte(4.0767416621 * x - 3.3077115913 * y + 0.2309699292 * z), g: aByte(-1.2684380046 * x + 2.6097574011 * y - 0.3413193965 * z),
    b: aByte(-0.0041960863 * x - 0.7034186147 * y + 1.707614701 * z) };
}
const conTono = (l, croma, angulo) => { const q = oklabToRgb(entre(l, 0, 1), croma * Math.cos(angulo), croma * Math.sin(angulo)); return [q.r, q.g, q.b]; };
const hacia = (a, b, q) => a.map((v, i) => v + (b[i] - v) * q);

// ------------------------------------------------------------------ píxeles
const enOrigen = ({ width, height, data }) => ({ width, height, data, ox: 0, oy: 0 });     // sirve también para un ImageData
// Trama ordenada de 4×4: un número de 0 a 15 por lugar.
const TRAMA = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5];
export const bayer4 = (x, y) => TRAMA[(y & 3) * 4 + (x & 3)];
const enTrama = (x, y, cuanto) => (bayer4(x, y) + 0.5) / 16 < cuanto;
// Un número de 0 a 1 que siempre es el mismo para los mismos datos.
function azar(a, b = 0, c = 0) {
  let n = Math.imul(a + 1, 374761393) ^ Math.imul(b + 1, 668265263) ^ Math.imul(c + 1, 1274126177);
  n = Math.imul(n ^ n >>> 15, 2246822519); n = Math.imul(n ^ n >>> 13, 3266489917);
  return ((n ^ n >>> 16) >>> 0) / 4294967296;
}
function poner(d, i, r, g, b, a) {         // a: 0 a 255, encima de lo que haya
  const abajo = d[i + 3];
  if (a <= 0) return;
  if (a >= 255 || !abajo) { d[i] = r; d[i + 1] = g; d[i + 2] = b; d[i + 3] = a; return; }
  const f = a / 255, q = abajo / 255 * (1 - f), t = f + q;
  d[i] = (r * f + d[i] * q) / t; d[i + 1] = (g * f + d[i + 1] * q) / t; d[i + 2] = (b * f + d[i + 2] * q) / t; d[i + 3] = t * 255;
}
// Pinta `encima` sobre `base`, con su esquina en (x, y) de `base`. Lo que no cabe se pierde.
export function mezclar(base, encima, x = 0, y = 0, opacidad = 1) {
  const { width: W, height: H, data: b } = base, { width: w, height: h, data: e } = encima;
  for (let j = Math.max(0, -y); j < Math.min(h, H - y); j++) for (let i = Math.max(0, -x); i < Math.min(w, W - x); i++) {
    const p = (j * w + i) * 4;
    poner(b, ((j + y) * W + i + x) * 4, e[p], e[p + 1], e[p + 2], e[p + 3] * opacidad);
  }
  return base;
}
// El rectángulo que ocupa lo pintado; w = 0 si no hay nada.
export function limites({ width: w, height: h, data: d }) {
  let l = w, t = h, r = 0, b = 0;
  for (let y = 0, i = 3; y < h; y++) for (let x = 0; x < w; x++, i += 4) if (d[i]) {
    if (x < l) l = x; if (x >= r) r = x + 1; if (y < t) t = y; b = y + 1;
  }
  return r > l ? { x: l, y: t, w: r - l, h: b - t } : { x: 0, y: 0, w: 0, h: 0 };
}
const enLienzo = img => { const c = limites(img); return { ...c, x: c.x + img.ox, y: c.y + img.oy }; };
function juntar(...imgs) {                 // de abajo a arriba, en una imagen donde caben todas
  const l = Math.min(...imgs.map(m => m.ox)), t = Math.min(...imgs.map(m => m.oy));
  const s = lienzo(Math.max(...imgs.map(m => m.ox + m.width)) - l, Math.max(...imgs.map(m => m.oy + m.height)) - t, l, t);
  for (const m of imgs) mezclar(s, m, m.ox - l, m.oy - t);
  return s;
}
const conMargen = (img, n) => mezclar(lienzo(img.width + 2 * n, img.height + 2 * n, img.ox - n, img.oy - n), img, n, n);
const pintado = (img, x, y) => x >= 0 && y >= 0 && x < img.width && y < img.height && img.data[(y * img.width + x) * 4 + 3] > 0;
// Cambia cada píxel pintado: fn([r, g, b], x, y, a) → [r, g, b, a?], con (x, y) en el lienzo.
function porPixel(img, fn) {
  const d = img.data.slice();
  for (let y = 0, i = 0; y < img.height; y++) for (let x = 0; x < img.width; x++, i += 4) if (d[i + 3]) {
    const q = fn([d[i], d[i + 1], d[i + 2]], x + img.ox, y + img.oy, d[i + 3]);
    d[i] = q[0]; d[i + 1] = q[1]; d[i + 2] = q[2]; if (q.length > 3) d[i + 3] = q[3];
  }
  return { ...img, data: d };
}
function porColor(img, fn) {               // igual, si solo depende del color: cada uno se calcula una vez
  const hechos = new Map();
  return porPixel(img, c => {
    const k = c[0] << 16 | c[1] << 8 | c[2];
    if (!hechos.has(k)) hechos.set(k, fn(c));
    return hechos.get(k);
  });
}
const deUnColor = (img, color, opacidad) => porPixel(img, (_, x, y, a) => [...color, a * opacidad]);
// Mueve los píxeles sin inventar colores: `origen(x, y)` dice de qué punto del lienzo sale cada uno.
function deformar(img, l, t, r, b, origen) {
  l = Math.floor(l + 1e-6); t = Math.floor(t + 1e-6);
  const s = lienzo(Math.max(1, Math.ceil(r - 1e-6) - l), Math.max(1, Math.ceil(b - 1e-6) - t), l, t);
  const de = new Uint32Array(img.data.buffer, img.data.byteOffset, img.width * img.height), a = new Uint32Array(s.data.buffer);
  for (let y = 0; y < s.height; y++) for (let x = 0; x < s.width; x++) {
    const [u, v] = origen(x + l + 0.5, y + t + 0.5), i = Math.floor(u - img.ox), j = Math.floor(v - img.oy);
    if (i >= 0 && j >= 0 && i < img.width && j < img.height) a[y * s.width + x] = de[j * img.width + i];
  }
  return s;
}
// Los lugares a `n` píxeles o menos, del más cercano al más lejano. Con `esquinas` el borde queda más cuadrado.
function alrededor(n, esquinas) {
  const r = [];
  for (let y = -n; y <= n; y++) for (let x = -n; x <= n; x++) if ((x || y) && x * x + y * y <= n * n + (esquinas ? n : 0)) r.push([x, y, Math.hypot(x, y)]);
  return r.sort((a, b) => a[2] - b[2]);
}
const ORILLA = [[1, 0], [-1, 0], [0, 1], [0, -1]];
function cadaVacioCerca(img, lugares, fn) {   // fn(x, y, distancia): puede llegar varias veces al mismo lugar
  for (let y = 0; y < img.height; y++) for (let x = 0; x < img.width; x++)
    if (pintado(img, x, y) && ORILLA.some(([i, j]) => !pintado(img, x + i, y + j)))
      for (const [i, j, d] of lugares) if (!pintado(img, x + i, y + j)) fn(x + i, y + j, d);
}
// Qué tan adelante está cada punto en una dirección, de 0 a 1 dentro del dibujo. 0° apunta a la derecha y 90° hacia arriba.
function alLargo(caja, grados) {
  const dx = Math.cos(grados * Math.PI / 180), dy = -Math.sin(grados * Math.PI / 180);
  const largo = Math.abs(dx) * caja.w + Math.abs(dy) * caja.h, cx = caja.x + caja.w / 2, cy = caja.y + caja.h / 2;
  return { largo, de: (x, y) => ((x + 0.5 - cx) * dx + (y + 0.5 - cy) * dy) / largo + 0.5 };
}

// ------------------------------------------------------------------ ajustes
const num = (clave, nombre, inicial, min, max, paso = 1) => ({ clave, nombre, tipo: "numero", inicial, min, max, paso });
const pct = (clave, nombre, inicial, min = 0, max = 100) => num(clave, `${nombre} (%)`, inicial, min, max);
const col = (clave, nombre, inicial) => ({ clave, nombre, tipo: "color", inicial });
const si = (clave, nombre, inicial = false) => ({ clave, nombre, tipo: "si", inicial });
const uno = (clave, nombre, opciones) => ({ clave, nombre, tipo: "opcion", inicial: Object.keys(opciones)[0], opciones });
const VECES = num("veces", "Veces", 1, 1, 8);

// aplicar(img, v, c): `v` son los valores y `c` el momento:
//   k y n: cuadro y total del tramo · ciclo: 0 a 1 sin llegar, para que la animación cierre · avance: 0 a 1 completo
//   centro y apoyo: puntos del lienzo · otro(k): el dibujo original de otro cuadro del tramo, o null
const LISTA = [
  // ---------------------------------------------------------------- fijos
  { id: "contorno", nombre: "Contorno", descripcion: "Una línea alrededor del dibujo o por dentro de su orilla.",
    ajustes: [col("color", "Color", "#142429"), num("grosor", "Grosor", 1, 1, 6), uno("lado", "Lugar", { fuera: "Por fuera", dentro: "Por dentro" }), si("esquinas", "Llenar las esquinas")],
    aplicar(img, v) {
      const c = deHex(v.color), lugares = alrededor(v.grosor, v.esquinas);
      if (v.lado === "dentro") return porPixel(img, (o, x, y) => lugares.some(([i, j]) => !pintado(img, x - img.ox + i, y - img.oy + j)) ? c : o);
      const s = conMargen(img, v.grosor);
      cadaVacioCerca(img, lugares, (x, y) => poner(s.data, ((y + v.grosor) * s.width + x + v.grosor) * 4, ...c, 255));
      return s;
    } },
  { id: "resplandor", nombre: "Resplandor", descripcion: "Luz que sale del dibujo y se apaga al alejarse.",
    ajustes: [col("color", "Color", "#39d5d2"), num("radio", "Alcance", 4, 1, 12), pct("opacidad", "Opacidad", 80), si("trama", "Con trama, sin transparencias")],
    aplicar(img, v) {
      const c = deHex(v.color), n = v.radio, s = lienzo(img.width + 2 * n, img.height + 2 * n, img.ox - n, img.oy - n), cerca = new Float32Array(s.width * s.height).fill(Infinity);
      cadaVacioCerca(img, alrededor(n, false), (x, y, d) => { const i = (y + n) * s.width + x + n; if (d < cerca[i]) cerca[i] = d; });
      cerca.forEach((d, i) => {
        if (d === Infinity) return;
        const q = (1 - d / (n + 1)) * v.opacidad / 100;
        if (!v.trama) poner(s.data, i * 4, ...c, q * 255);
        else if (enTrama(i % s.width + s.ox, Math.floor(i / s.width) + s.oy, q)) poner(s.data, i * 4, ...c, 255);
      });
      return mezclar(s, img, n, n);
    } },
  { id: "sombra", nombre: "Sombra", descripcion: "La silueta del dibujo, corrida detrás de él.",
    ajustes: [col("color", "Color", "#142429"), num("dx", "A la derecha", 2, -32, 32), num("dy", "Hacia abajo", 2, -32, 32), pct("opacidad", "Opacidad", 50)],
    aplicar: (img, v) => juntar({ ...deUnColor(img, deHex(v.color), v.opacidad / 100), ox: img.ox + v.dx, oy: img.oy + v.dy }, img) },
  { id: "piso", nombre: "Sombra en el piso", descripcion: "Un óvalo bajo el punto de apoyo.",
    ajustes: [col("color", "Color", "#142429"), pct("ancho", "Ancho", 80, 10, 200), num("alto", "Alto", 4, 1, 32), pct("opacidad", "Opacidad", 40)],
    aplicar(img, v, c) {
      const w = Math.max(1, Math.round(limites(img).w * v.ancho / 100)), h = v.alto, color = deHex(v.color);
      const s = lienzo(w, h, Math.round(c.apoyo.x - w / 2), Math.round(c.apoyo.y - h / 2));
      for (let y = 0; y < h; y++) for (let x = 0; x < w; x++)
        if (((x + 0.5) * 2 / w - 1) ** 2 + ((y + 0.5) * 2 / h - 1) ** 2 <= 1) poner(s.data, (y * w + x) * 4, ...color, v.opacidad * 2.55);
      return juntar(s, img);
    } },
  { id: "luz", nombre: "Luz de lado", descripcion: "Aclara la orilla que mira hacia la luz.",
    ajustes: [col("color", "Color", "#ffffff"), num("angulo", "De dónde viene (°)", 135, 0, 360), num("grosor", "Grosor", 1, 1, 6), pct("opacidad", "Fuerza", 70)],
    aplicar(img, v) {
      const c = deHex(v.color), dx = Math.cos(v.angulo * Math.PI / 180), dy = -Math.sin(v.angulo * Math.PI / 180);
      const pasos = Array.from({ length: v.grosor }, (_, i) => [Math.round(dx * (i + 1)), Math.round(dy * (i + 1))]);
      return porPixel(img, (o, x, y) => pasos.some(([i, j]) => !pintado(img, x - img.ox + i, y - img.oy + j)) ? hacia(o, c, v.opacidad / 100) : o);
    } },
  { id: "degradado", nombre: "Degradado", descripcion: "Pinta el dibujo de un color a otro.",
    ajustes: [col("color1", "Empieza en", "#0b7279"), col("color2", "Termina en", "#39d5d2"), num("angulo", "Dirección (°)", 90, 0, 360), pct("opacidad", "Fuerza", 100), si("trama", "Con trama, solo dos colores")],
    aplicar(img, v) {
      const a = deHex(v.color1), b = deHex(v.color2), caja = enLienzo(img);
      if (!caja.w) return img;
      const eje = alLargo(caja, v.angulo);
      return porPixel(img, (o, x, y) => { const q = entre(eje.de(x, y), 0, 1); return hacia(o, v.trama ? enTrama(x, y, q) ? b : a : hacia(a, b, q), v.opacidad / 100); });
    } },
  { id: "color", nombre: "Ajustar color", descripcion: "Cambia el tono, la viveza, la luz y el contraste.",
    ajustes: [num("tono", "Tono (°)", 0, -180, 180), pct("viveza", "Viveza", 0, -100), pct("brillo", "Luz", 0, -100), pct("contraste", "Contraste", 0, -100)],
    aplicar(img, v) {
      if (!v.tono && !v.viveza && !v.brillo && !v.contraste) return img;
      return porColor(img, c => {
        const o = rgbToOklab(...c);
        return conTono((o.l - 0.5) * (1 + v.contraste / 100) + 0.5 + v.brillo / 200, Math.hypot(o.a, o.b) * (1 + v.viveza / 100), Math.atan2(o.b, o.a) + v.tono * Math.PI / 180);
      });
    } },
  { id: "tenir", nombre: "Teñir", descripcion: "Acerca todo el dibujo a un solo color.",
    ajustes: [col("color", "Color", "#e8574a"), pct("cuanto", "Cuánto", 60), si("luces", "Conservar luces y sombras", true)],
    aplicar(img, v) {
      const c = deHex(v.color), t = rgbToOklab(...c);
      return porColor(img, o => { const q = oklabToRgb(rgbToOklab(...o).l, t.a, t.b); return hacia(o, v.luces ? [q.r, q.g, q.b] : c, v.cuanto / 100); });
    } },
  { id: "cambiar", nombre: "Cambiar un color", descripcion: "Pasa un color, y si quieres los parecidos, a otro.",
    ajustes: [col("de", "Color de origen", "#142429"), col("a", "Color nuevo", "#e8574a"), num("tolerancia", "Parecidos", 0, 0, 50), si("luces", "Conservar luces y sombras", true)],
    aplicar(img, v) {
      const de = deHex(v.de), a = deHex(v.a), od = rgbToOklab(...de), oa = rgbToOklab(...a);
      return porColor(img, c => {
        if (c.every((x, i) => x === de[i])) return a;
        const o = rgbToOklab(...c);
        if (Math.hypot(o.l - od.l, o.a - od.a, o.b - od.b) * 100 > v.tolerancia) return c;
        const q = oklabToRgb(entre(oa.l + o.l - od.l, 0, 1), oa.a, oa.b);
        return v.luces ? [q.r, q.g, q.b] : a;
      });
    } },
  { id: "tonos", nombre: "Menos tonos", descripcion: "Deja pocos niveles de cada color, como en una consola vieja.",
    ajustes: [num("niveles", "Niveles", 4, 2, 16), si("trama", "Con trama")],
    aplicar(img, v) {
      const n = v.niveles - 1;
      return porPixel(img, (c, x, y) => { const e = v.trama ? (bayer4(x, y) + 0.5) / 16 - 0.5 : 0; return c.map(k => Math.round(entre(k / 255 * n + e, 0, n)) / n * 255); });
    } },
  { id: "reflejo", nombre: "Reflejo", descripcion: "El dibujo de cabeza debajo de sí mismo, como en el agua.",
    ajustes: [pct("alto", "Alto", 50, 10, 100), num("separacion", "Separación", 0, 0, 32), pct("opacidad", "Opacidad", 50)],
    aplicar(img, v) {
      const c = limites(img);
      if (!c.w) return img;
      const h = Math.max(1, Math.round(c.h * v.alto / 100)), s = lienzo(img.width, h, img.ox, img.oy + c.y + c.h + v.separacion);
      for (let y = 0; y < h; y++) {
        const fila = (c.y + c.h - 1 - y) * img.width * 4;
        s.data.set(img.data.subarray(fila, fila + img.width * 4), y * img.width * 4);
        for (let x = 0; x < img.width; x++) s.data[(y * img.width + x) * 4 + 3] *= v.opacidad / 100 * (1 - y / h);
      }
      return juntar(s, img);
    } },
  // ---------------------------------------------------------------- con movimiento
  { id: "flotar", nombre: "Flotar", animado: true, descripcion: "Sube y baja con suavidad.",
    ajustes: [num("alto", "Cuánto sube", 4, 0, 64), num("lados", "Cuánto va a los lados", 0, 0, 64), VECES],
    aplicar(img, v, c) { const g = VUELTA * c.ciclo * v.veces; return { ...img, ox: img.ox + Math.round(v.lados * Math.sin(g)), oy: img.oy - Math.round(v.alto * (1 - Math.cos(g)) / 2) }; } },
  { id: "latir", nombre: "Estirar y aplastar", animado: true, descripcion: "Se estira y se aplasta sobre su punto de apoyo.",
    ajustes: [pct("cuanto", "Cuánto", 15, 1, 60), si("compensa", "Se adelgaza al estirarse", true), VECES],
    aplicar(img, v, c) {
      const sy = 1 + v.cuanto / 100 * Math.sin(VUELTA * c.ciclo * v.veces), sx = v.compensa ? 1 / sy : sy, { x: px, y: py } = c.apoyo;
      return deformar(img, px + (img.ox - px) * sx, py + (img.oy - py) * sy, px + (img.ox + img.width - px) * sx, py + (img.oy + img.height - py) * sy,
        (x, y) => [px + (x - px) / sx, py + (y - py) / sy]);
    } },
  { id: "girar", nombre: "Girar", animado: true, descripcion: "Da vueltas o se mece.",
    ajustes: [uno("modo", "Cómo", { derecha: "Vueltas a la derecha", izquierda: "Vueltas a la izquierda", vaiven: "Se mece" }), num("grados", "Cuánto se mece (°)", 15, 1, 180),
      uno("eje", "Alrededor de", { centro: "El centro del lienzo", apoyo: "El punto de apoyo" }), VECES],
    aplicar(img, v, c) {
      const q = c.ciclo * v.veces, g = (v.modo === "vaiven" ? v.grados * Math.sin(VUELTA * q) : (v.modo === "derecha" ? 360 : -360) * q) * Math.PI / 180;
      const { x: px, y: py } = c[v.eje], co = Math.cos(g), se = Math.sin(g);
      const esq = [[img.ox, img.oy], [img.ox + img.width, img.oy], [img.ox, img.oy + img.height], [img.ox + img.width, img.oy + img.height]]
        .map(([x, y]) => [px + (x - px) * co - (y - py) * se, py + (x - px) * se + (y - py) * co]);
      const xs = esq.map(e => e[0]), ys = esq.map(e => e[1]);
      return deformar(img, Math.min(...xs), Math.min(...ys), Math.max(...xs), Math.max(...ys),
        (x, y) => [px + (x - px) * co + (y - py) * se, py - (x - px) * se + (y - py) * co]);
    } },
  { id: "temblar", nombre: "Temblar", animado: true, descripcion: "Se sacude al azar en cada cuadro.",
    ajustes: [num("fuerza", "Fuerza", 2, 1, 32), si("calma", "Se va calmando"), num("semilla", "Variante", 1, 1, 99)],
    aplicar(img, v, c) {
      const f = v.fuerza * (v.calma ? 1 - c.avance : 1), va = eje => Math.round((azar(c.k, eje, v.semilla) * 2 - 1) * f);
      return { ...img, ox: img.ox + va(0), oy: img.oy + va(1) };
    } },
  { id: "onda", nombre: "Ondular", animado: true, descripcion: "Ondea como bandera o como algo bajo el agua.",
    ajustes: [num("fuerza", "Fuerza", 2, 1, 32), num("largo", "Largo de la onda", 16, 4, 128), uno("eje", "Se mueven", { filas: "Las filas", columnas: "Las columnas" }), VECES],
    aplicar(img, v, c) {
      const corre = p => Math.round(v.fuerza * Math.sin(VUELTA * (Math.floor(p) / v.largo + c.ciclo * v.veces))), filas = v.eje === "filas", m = filas ? [v.fuerza, 0] : [0, v.fuerza];
      return deformar(img, img.ox - m[0], img.oy - m[1], img.ox + img.width + m[0], img.oy + img.height + m[1], (x, y) => filas ? [x - corre(y), y] : [x, y - corre(x)]);
    } },
  { id: "parpadear", nombre: "Parpadear", animado: true, descripcion: "Aparece y desaparece cada tantos cuadros.",
    ajustes: [num("visible", "Cuadros visible", 1, 1, 60), num("oculto", "Cuadros oculto", 1, 1, 60), pct("opacidad", "Opacidad al ocultarse", 0)],
    aplicar: (img, v, c) => c.k % (v.visible + v.oculto) < v.visible ? img : porPixel(img, (o, x, y, a) => [...o, a * v.opacidad / 100]) },
  { id: "destello", nombre: "Destello", animado: true, descripcion: "Se pinta de golpe de un color y vuelve, como al recibir un golpe.",
    ajustes: [col("color", "Color", "#ffffff"), pct("cuanto", "Fuerza", 100), VECES],
    aplicar(img, v, c) { const q = v.cuanto / 100 * Math.max(0, 1 - 2 * (c.ciclo * v.veces % 1)), color = deHex(v.color); return q ? porColor(img, o => hacia(o, color, q)) : img; } },
  { id: "barrido", nombre: "Barrido de luz", animado: true, descripcion: "Una franja de luz cruza el dibujo.",
    ajustes: [col("color", "Color", "#ffffff"), num("ancho", "Ancho", 4, 1, 64), num("angulo", "Dirección (°)", 330, 0, 360), pct("opacidad", "Fuerza", 80)],
    aplicar(img, v, c) {
      const caja = enLienzo(img), color = deHex(v.color);
      if (!caja.w) return img;
      const eje = alLargo(caja, v.angulo), media = v.ancho / 2, va = -media + (eje.largo + v.ancho) * c.avance;
      return porPixel(img, (o, x, y) => Math.abs(eje.de(x, y) * eje.largo - va) < media ? hacia(o, color, v.opacidad / 100) : o);
    } },
  { id: "arcoiris", nombre: "Arcoíris", animado: true, descripcion: "El color recorre todos los tonos.",
    ajustes: [pct("fuerza", "Color en lo gris", 50), num("reparto", "Cambio por píxel (°)", 0, 0, 90), VECES],
    aplicar(img, v, c) {
      const cambia = (o, x, y) => { const q = rgbToOklab(...o); return conTono(q.l, Math.max(Math.hypot(q.a, q.b), v.fuerza / 100 * 0.18), Math.atan2(q.b, q.a) + VUELTA * c.ciclo * v.veces + (x + y) * v.reparto * Math.PI / 180); };
      return v.reparto ? porPixel(img, cambia) : porColor(img, o => cambia(o, 0, 0));
    } },
  { id: "aparecer", nombre: "Aparecer o desaparecer", animado: true, descripcion: "El dibujo llega o se va poco a poco.",
    ajustes: [uno("sentido", "Qué hace", { entra: "Aparece", sale: "Desaparece" }), uno("modo", "Cómo", { trama: "Con trama", suave: "Con transparencia", abajo: "De abajo hacia arriba", lado: "De izquierda a derecha" })],
    aplicar(img, v, c) {
      const q = v.sentido === "entra" ? c.avance : 1 - c.avance, b = enLienzo(img);
      if (q >= 1) return img;
      const queda = { trama: (x, y) => enTrama(x, y, q), abajo: (x, y) => y >= b.y + b.h - Math.round(b.h * q), lado: x => x < b.x + Math.round(b.w * q) }[v.modo];
      return porPixel(img, (o, x, y, a) => [...o, queda ? queda(x, y) ? a : 0 : a * q]);
    } },
  { id: "estela", nombre: "Estela", animado: true, usaOtros: true, descripcion: "Deja detrás los cuadros anteriores, cada vez más tenues.",
    ajustes: [num("cuantas", "Copias", 3, 1, 8), num("cada", "Cuadros entre copias", 1, 1, 8), num("dx", "Corrimiento a la derecha", 0, -16, 16), num("dy", "Corrimiento hacia abajo", 0, -16, 16),
      pct("opacidad", "Opacidad", 60), si("tenir", "De un solo color"), col("color", "Color", "#39d5d2"), si("vuelta", "Sigue desde el último cuadro")],
    aplicar(img, v, c) {
      const copias = [];
      for (let j = v.cuantas; j > 0; j--) {
        const k = c.k - j * v.cada, m = k >= 0 ? c.otro(k) : v.vuelta ? c.otro((k % c.n + c.n) % c.n) : null, q = v.opacidad / 100 * (1 - (j - 1) / v.cuantas);
        if (m) copias.push({ ...(v.tenir ? deUnColor(enOrigen(m), deHex(v.color), q) : porPixel(enOrigen(m), (o, x, y, a) => [...o, a * q])), ox: v.dx * j, oy: v.dy * j });
      }
      return copias.length ? juntar(...copias, img) : img;
    } },
  { id: "estallar", nombre: "Estallar", animado: true, descripcion: "Se rompe en pedazos que salen volando.",
    ajustes: [num("pedazo", "Tamaño de los pedazos", 2, 1, 16), num("fuerza", "Fuerza", 16, 1, 96), num("caida", "Caída", 12, 0, 96), num("semilla", "Variante", 1, 1, 99)],
    aplicar(img, v, c) {
      const q = c.avance, b = limites(img), n = v.pedazo;
      if (!q || !b.w) return img;
      const m = v.fuerza + n, s = lienzo(b.w + 2 * m, b.h + 2 * m + v.caida, img.ox + b.x - m, img.oy + b.y - m);
      for (let y = 0; y < b.h; y += n) for (let x = 0; x < b.w; x += n) {
        const r = i => azar(x, y, v.semilla * 8 + i);
        if (r(0) < q * 2 - 1) continue;                       // en la segunda mitad se van apagando
        const ang = Math.atan2(y + n / 2 - b.h / 2, x + n / 2 - b.w / 2) + (r(1) - 0.5) * 1.2, lejos = v.fuerza * (0.4 + 0.6 * r(2)) * q;
        const X = x + m + Math.round(Math.cos(ang) * lejos), Y = y + m + Math.round(Math.sin(ang) * lejos + v.caida * q * q);
        for (let j = 0; j < Math.min(n, b.h - y); j++) for (let i = 0; i < Math.min(n, b.w - x); i++) {
          const o = ((b.y + y + j) * img.width + b.x + x + i) * 4;
          poner(s.data, ((Y + j) * s.width + X + i) * 4, img.data[o], img.data[o + 1], img.data[o + 2], img.data[o + 3]);
        }
      }
      return s;
    } },
];
export const EFECTOS = new Map(LISTA.map(e => [e.id, e]));

// ------------------------------------------------------------------ usarlos
// En el documento un efecto es { tipo, activo, valores, desde, hasta }; `desde` y `hasta` (cuadros, desde 0) pueden ser null.
export const nuevoEfecto = tipo => ({ tipo, activo: true, valores: Object.fromEntries(EFECTOS.get(tipo).ajustes.map(a => [a.clave, a.inicial])), desde: null, hasta: null });
// Un proyecto puede venir de fuera: lo que falte o no sirva toma su valor inicial.
export function valorBueno(a, v) {
  if (a.tipo === "si") return typeof v === "boolean" ? v : a.inicial;
  if (a.tipo === "color") return /^#[0-9a-f]{6}$/i.test(v) ? v : a.inicial;
  if (a.tipo === "opcion") return Object.hasOwn(a.opciones, v) ? v : a.inicial;
  return Number.isFinite(v) ? entre(Math.round(v / a.paso) * a.paso, a.min, a.max) : a.inicial;
}
export const usaOtrosCuadros = e => !!(e.activo && EFECTOS.get(e.tipo)?.usaOtros);
export function aplicarEfectos(img, efectos, i, total, { fuente = () => null, pivote = () => null } = {}) {
  const centro = { x: img.width / 2, y: img.height / 2 }, apoyo = pivote() ?? { x: img.width / 2, y: img.height };
  let r = enOrigen(img);
  for (const e of efectos) {
    const d = EFECTOS.get(e.tipo), ini = e.desde ?? 0, fin = Math.min(e.hasta ?? total - 1, total - 1);
    if (!d || !e.activo || i < ini || i > fin) continue;
    const v = Object.fromEntries(d.ajustes.map(a => [a.clave, valorBueno(a, e.valores?.[a.clave])])), k = i - ini, n = fin - ini + 1;
    r = d.aplicar(r, v, { k, n, ciclo: k / n, avance: n > 1 ? k / (n - 1) : 0.5, centro, apoyo, otro: q => fuente(ini + q) });
  }
  return r;
}
