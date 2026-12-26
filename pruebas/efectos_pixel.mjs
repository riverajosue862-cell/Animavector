// Los efectos del editor Píxel, sin navegador (lo llama probar_pixel.py):  node pruebas/efectos_pixel.mjs
import assert from "node:assert/strict";
import { EFECTOS, aplicarEfectos, bayer4, deHex, limites, mezclar, nuevoEfecto, oklabToRgb, rgbToOklab, usaOtrosCuadros, valorBueno } from "../web/js/efectos.js";

const R = [255, 0, 0, 255], A = [0, 0, 255, 255];
// "#" rojo, "a" azul, "." vacío
const img = t => { const f = t.trim().split(/\s+/), w = f[0].length, data = new Uint8ClampedArray(w * f.length * 4);
  f.join("").split("").forEach((c, i) => { if (c !== ".") data.set(c === "a" ? A : R, i * 4); }); return { width: w, height: f.length, data }; };
const px = (m, x, y) => [...m.data.slice(((y - m.oy) * m.width + x - m.ox) * 4, ((y - m.oy) * m.width + x - m.ox) * 4 + 4)];
const mapa = m => Array.from({ length: m.height }, (_, y) => Array.from({ length: m.width }, (_, x) => m.data[(y * m.width + x) * 4 + 3] ? "#" : ".").join("")).join(" ");
const donde = m => { const c = limites(m); return [c.x + m.ox, c.y + m.oy, c.w, c.h]; };
const con = (tipo, valores = {}, mas = {}) => { const e = nuevoEfecto(tipo); Object.assign(e.valores, valores); return Object.assign(e, mas); };
const ver = (m, e, i = 0, total = 1, op) => aplicarEfectos(m, [e].flat(), i, total, op);
const cuadro = img(".... .##. .##. ....");

// color: ida y vuelta exacta y valores conocidos
for (let i = 0; i < 4096; i++) { const c = [i * 37 % 256, i * 91 % 256, i * 53 % 256], o = rgbToOklab(...c), q = oklabToRgb(o.l, o.a, o.b); assert.deepEqual([q.r, q.g, q.b], c); }
assert.ok(Math.abs(rgbToOklab(255, 255, 255).l - 1) < 1e-6); assert.ok(Math.abs(rgbToOklab(255, 0, 0).l - 0.62796) < 1e-4);
assert.deepEqual(deHex("#0a10ff"), [10, 16, 255]);
assert.equal(new Set(Array.from({ length: 16 }, (_, i) => bayer4(i % 4, i >> 2))).size, 16); assert.equal(bayer4(-1, -1), bayer4(3, 3));

// mezclar: exacto sobre vacío, a medias sobre opaco y sin salirse
const uno = (...c) => ({ width: 1, height: 1, data: Uint8ClampedArray.from(c) });
assert.deepEqual([...mezclar(uno(9, 9, 9, 0), uno(201, 33, 7, 3)).data], [201, 33, 7, 3]);
assert.deepEqual([...mezclar(uno(0, 0, 0, 255), uno(255, 255, 255, 255), 0, 0, 0.5).data], [128, 128, 128, 255]);
assert.deepEqual([...mezclar(uno(...R), uno(...A), 5, -5).data], R);
assert.deepEqual(limites(cuadro), { x: 1, y: 1, w: 2, h: 2 }); assert.equal(limites(img("..")).w, 0);

// todos: no tocan el original, soportan vacíos, un solo cuadro, valores al tope y proyectos con datos malos
const chico = img("..a. .##. a##. .#.."), antes = chico.data.slice();
for (const [id, d] of EFECTOS) {
  assert.ok(d.nombre && d.descripcion && d.ajustes.length, id); assert.equal(usaOtrosCuadros(con(id)), id === "estela");
  const op = { fuente: i => i >= 0 && i < 6 ? chico : null, pivote: () => ({ x: 2, y: 4 }) };
  const topes = f => Object.fromEntries(d.ajustes.map(a => [a.clave, a.tipo === "numero" ? a[f] : a.tipo === "si" ? f === "max" : a.tipo === "opcion" ? Object.keys(a.opciones).at(f === "max" ? -1 : 0) : a.inicial]));
  for (const v of [{}, topes("min"), topes("max")]) for (const [m, n] of [[chico, 6], [chico, 1], [img("... ..."), 3]]) for (let i = 0; i < n; i++) {
    const r = ver(m, con(id, v), i, n, op);
    assert.ok(Number.isInteger(r.ox) && Number.isInteger(r.oy), `${id}: esquina`); assert.equal(r.data.length, r.width * r.height * 4, id);
    assert.ok(r.data instanceof Uint8ClampedArray, id);
  }
  const bueno = ver(chico, con(id), 1, 3, op), malo = ver(chico, { tipo: id, activo: true, valores: Object.fromEntries(d.ajustes.map(a => [a.clave, "<b>"])) }, 1, 3, op);
  assert.deepEqual(malo, bueno, id);
  assert.deepEqual(ver(chico, { tipo: id, activo: true }, 1, 3, op), bueno, id);
}
assert.deepEqual(chico.data, antes);
assert.equal(valorBueno({ tipo: "numero", inicial: 1, min: 0, max: 8, paso: 1 }, 99), 8);
assert.equal(valorBueno({ tipo: "opcion", inicial: "x", opciones: { x: "" } }, "constructor"), "x");

// los que se mueven y se repiten empiezan donde terminan: el cuadro que seguiría es igual al primero
for (const id of ["flotar", "latir", "girar", "onda", "destello", "arcoiris"]) {
  const e = con(id), i0 = ver(chico, e, 0, 8), v = { ...e.valores, veces: 2 };
  if (!["destello", "onda"].includes(id)) assert.deepEqual(donde(i0), donde({ ...chico, ox: 0, oy: 0 }), id);
  assert.deepEqual(ver(chico, con(id, v), 4, 8), ver(chico, con(id, v), 0, 8), id);
}

// apagado, desconocido o fuera de su tramo: no hace nada
for (const e of [con("sombra", {}, { activo: false }), { tipo: "nada", activo: true }, con("sombra", {}, { desde: 1 }), con("flotar", {}, { hasta: 1, desde: 1 })])
  assert.equal(ver(cuadro, e, 0, 3).data, cuadro.data);

// fijos
let r = ver(cuadro, con("contorno", { color: "#00ff00" }));
assert.equal(mapa(r), "...... ..##.. .####. .####. ..##.. ......"); assert.deepEqual(px(r, 1, 0), [0, 255, 0, 255]); assert.deepEqual(px(r, 1, 1), R);
assert.equal(mapa(ver(cuadro, con("contorno", { esquinas: true }))), "...... .####. .####. .####. .####. ......");
r = ver(img("### ### ###"), con("contorno", { lado: "dentro", color: "#0000ff" })); assert.deepEqual([r.width, px(r, 0, 1), px(r, 1, 1)], [3, A, R]);
r = ver(cuadro, con("resplandor", { radio: 2, opacidad: 100, color: "#ffffff" })); assert.ok(px(r, 0, 1)[3] > px(r, -1, 1)[3] && px(r, -1, 1)[3] > 0); assert.deepEqual(px(r, 1, 1), R);
assert.ok([...ver(cuadro, con("resplandor", { trama: true })).data].every((v, i) => i % 4 < 3 || v === 0 || v === 255));
r = ver(cuadro, con("sombra", { dx: 3, dy: 1, opacidad: 50, color: "#0000ff" })); assert.deepEqual(donde(r), [1, 1, 5, 3]); assert.deepEqual(px(r, 5, 3), [0, 0, 255, 128]); assert.deepEqual(px(r, 2, 2), R);
r = ver(cuadro, con("piso", { ancho: 200, alto: 2, opacidad: 100 }), 0, 1, { pivote: () => ({ x: 2, y: 4 }) }); assert.deepEqual(donde(r), [0, 1, 4, 4]);
r = ver(cuadro, con("luz", { angulo: 90, opacidad: 100 })); assert.deepEqual([px(r, 1, 1), px(r, 1, 2)], [[255, 255, 255, 255], R]);          // 90° es arriba
r = ver(cuadro, con("luz", { angulo: 0, opacidad: 100 })); assert.deepEqual([px(r, 1, 1), px(r, 2, 1)], [R, [255, 255, 255, 255]]);
r = ver(img("####"), con("degradado", { color1: "#000000", color2: "#ffffff", angulo: 0 })); assert.deepEqual([0, 1, 2, 3].map(x => px(r, x, 0)[0]), [32, 96, 159, 223]);
assert.deepEqual(ver(cuadro, con("color")).data, cuadro.data);
r = ver(cuadro, con("color", { viveza: -100 })); assert.ok(Math.max(...px(r, 1, 1).slice(0, 3)) - Math.min(...px(r, 1, 1).slice(0, 3)) <= 1);
assert.deepEqual(px(ver(cuadro, con("tenir", { color: "#0000ff", cuanto: 100, luces: false })), 1, 1), A);
r = ver(img("#a"), con("cambiar", { de: "#ff0000", a: "#00ff00" })); assert.deepEqual([px(r, 0, 0), px(r, 1, 0)], [[0, 255, 0, 255], A]);
r = ver({ width: 1, height: 1, data: Uint8ClampedArray.from([100, 200, 10, 90]) }, con("tonos", { niveles: 2 })); assert.deepEqual([...r.data], [0, 255, 0, 90]);
r = ver(img(".a. .#. ..."), con("reflejo", { alto: 100, opacidad: 100 })); assert.deepEqual([px(r, 1, 2), px(r, 1, 3)], [R, [0, 0, 255, 128]]);

// con movimiento
assert.deepEqual([0, 1, 2, 3].map(i => ver(cuadro, con("flotar", { alto: 6 }), i, 4).oy), [0, -3, -6, -3]);
r = img("#a .. .."); const gira = i => ver({ ...img("#a. ... ...") }, con("girar"), i, 4);
assert.deepEqual([px(gira(1), 2, 0), px(gira(1), 2, 1)], [R, A]); assert.deepEqual([px(gira(2), 2, 2), px(gira(2), 1, 2)], [R, A]);      // 90° y 180° exactos
assert.deepEqual(px(ver(img("#a. ... ..."), con("girar", { modo: "izquierda" }), 1, 4), 0, 2), R);
r = ver(cuadro, con("latir", { cuanto: 50 }), 1, 4, { pivote: () => ({ x: 2, y: 3 }) }); assert.deepEqual(donde(r), [1, 0, 2, 3]);         // crece desde los pies
const saltos = [0, 1, 2, 3, 4, 5].map(i => { const m = ver(cuadro, con("temblar", { fuerza: 3 }), i, 6); return [m.ox, m.oy]; });
assert.ok(saltos.flat().every(v => Math.abs(v) <= 3) && new Set(saltos.map(String)).size > 2); r = ver(cuadro, con("temblar", { calma: true }), 5, 6); assert.deepEqual([r.ox + 0, r.oy + 0], [0, 0]);
assert.equal(mapa(ver(img("# # # #"), con("onda", { fuerza: 1, largo: 4 }))), ".#. ..# .#. #..");
assert.deepEqual([0, 1, 2, 3, 4].map(i => limites(ver(cuadro, con("parpadear", { visible: 2 }), i, 5)).w), [2, 2, 0, 2, 2]);
assert.deepEqual([0, 1, 2, 3].map(i => px(ver(cuadro, con("destello"), i, 4), 1, 1)[1]), [255, 128, 0, 0]);
r = [0, 1, 2, 3, 4].map(i => { const m = ver(img("########"), con("barrido", { ancho: 2, angulo: 0, opacidad: 100 }), i, 5); return [0, 1, 2, 3, 4, 5, 6, 7].map(x => px(m, x, 0)[1] ? "o" : ".").join(""); });
assert.deepEqual([r[0], r[2], r[4]], ["........", "...oo...", "........"]);
assert.deepEqual([0, 1, 2].map(i => limites(ver(cuadro, con("aparecer"), i, 3)).w > 0), [false, true, true]); assert.deepEqual(ver(cuadro, con("aparecer"), 2, 3).data, cuadro.data);
assert.deepEqual(donde(ver(img("# # # #"), con("aparecer", { modo: "abajo" }), 1, 3)), [0, 2, 1, 2]); assert.equal(limites(ver(cuadro, con("aparecer", { sentido: "sale" }), 2, 3)).w, 0);
const pasos = [img("#..."), img(".#.."), img("..#.")], estela = (i, v) => ver(pasos[i], con("estela", { cuantas: 2, opacidad: 100, ...v }), i, 3, { fuente: n => pasos[n] ?? null });
assert.deepEqual([0, 1, 2, 3].map(x => px(estela(2), x, 0)[3]), [128, 255, 255, 0]); assert.equal(mapa(estela(0)), "#..."); assert.equal(mapa(estela(0, { vuelta: true })), "###.");
const roto = i => ver(img("#### #### #### ####"), con("estallar", { pedazo: 1 }), i, 5), cuantos = m => [...m.data].filter((v, i) => i % 4 === 3 && v).length;
assert.equal(cuantos(roto(0)), 16); assert.ok(donde(roto(2))[2] > 6); assert.equal(cuantos(roto(4)), 0);

// en orden: cada uno trabaja sobre lo que dejó el anterior
r = ver(cuadro, [con("contorno", { color: "#0000ff" }), con("sombra", { dx: 0, dy: 4, opacidad: 100 })]); assert.deepEqual(donde(r), [0, 0, 4, 8]);
console.log(`OK (${EFECTOS.size} efectos)`);
