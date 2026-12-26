// El documento del editor Píxel, sin navegador: node pruebas/editor_pixel.mjs
import assert from "node:assert/strict";
import { nuevoEfecto } from "../web/js/efectos.js";
import * as D from "../web/js/pixel-doc.js";

const pintar = (d, w, h, c) => (x, y) => { if (x >= 0 && y >= 0 && x < w && y < h) d.set(c, (y * w + x) * 4); };
const R = [255, 0, 0, 255], A = [0, 0, 255, 255];
const dibujo = (w, h, fn, c = R) => { const d = D.vacia(w, h); fn(pintar(d, w, h, c)); return d; };
const mapa = (d, w) => { let s = ""; for (let i = 0; i < d.length; i += 4) s += (d[i + 3] ? "#" : ".") + ((i / 4 + 1) % w ? "" : "\n"); return s.trim(); };

// formas
assert.equal(mapa(dibujo(5, 3, f => D.linea(0, 0, 4, 2, f)), 5), "#....\n.##..\n...##");
assert.equal(mapa(dibujo(4, 4, f => D.rectangulo(3, 3, 0, 0, false, f)), 4), "####\n#..#\n#..#\n####");
assert.equal(mapa(dibujo(4, 4, f => D.elipse(0, 0, 3, 3, true, f)), 4), ".##.\n####\n####\n.##.");
assert.equal(mapa(dibujo(5, 5, f => D.elipse(4, 4, 0, 0, false, f)), 5), ".###.\n#...#\n#...#\n#...#\n.###.");
assert.deepEqual(D.trazoLimpio([[0, 0], [1, 0], [1, 1], [2, 1], [2, 2]]), [[0, 0], [1, 1], [2, 2]]);
assert.equal(mapa(dibujo(3, 3, f => D.brocha(3, 1, 1, f)), 3), ".#.\n###\n.#.");
assert.equal(mapa(dibujo(4, 4, f => D.brocha(2, 1, 1, f)), 4), "##..\n##..\n....\n....");

// relleno: solo lo que se toca, o todo lo de ese color
const marco = dibujo(5, 5, f => D.rectangulo(1, 1, 3, 3, false, f));
let n = 0; D.mancha(marco, 5, 5, 0, 0, true, 0, () => n++); assert.equal(n, 16);
n = 0; D.mancha(marco, 5, 5, 0, 0, false, 0, () => n++); assert.equal(n, 17);

// giros y cortes
const f = dibujo(3, 2, p => p(0, 0));
assert.equal(mapa(D.voltear(f, 3, 2, true), 3), "..#\n...");
assert.equal(mapa(D.voltear(f, 3, 2, false), 3), "...\n#..");
assert.equal(mapa(D.girar(f, 3, 2), 2), ".#\n..\n..");
assert.deepEqual(D.girar(D.girar(D.girar(D.girar(f, 3, 2), 2, 3), 3, 2), 2, 3), f);
assert.equal(mapa(D.encajar(f, 3, 2, 4, 3, 1, 1), 4), "....\n.#..\n....");
assert.equal(mapa(D.agrandar(f, 3, 2, 2), 6), "##....\n##....\n......\n......");
assert.equal(D.cortarHoja(dibujo(6, 2, p => { p(0, 0); p(5, 1); }), 6, 2, 3, 1).cuadros.length, 2);

// documento: capas, efectos que se salen y tamaño común
const doc = D.nuevoDoc(4, 4, "x", [dibujo(4, 4, p => p(1, 1)), dibujo(4, 4, p => p(0, 0))]);
const arriba = D.nuevaCapa("2"); doc.capas.push(arriba);
for (const c of doc.cuadros) c.celdas[arriba.id] = dibujo(4, 4, p => p(1, 1), A);
assert.deepEqual([...D.componer(doc, 0).data.slice(20, 24)], A);
arriba.visible = false;
assert.deepEqual([...D.componer(doc, 0).data.slice(20, 24)], R);
doc.capas[0].efectos.push(nuevoEfecto("contorno"));
const c0 = D.componer(doc, 0), c1 = D.componer(doc, 1);
assert.deepEqual([c0.ox, c0.oy, c0.width], [0, 0, 4]);          // el contorno cabe en el lienzo
assert.deepEqual([c1.ox, c1.oy, c1.width], [-1, -1, 5]);         // y aquí no
const t = D.todos(doc, true);
assert.deepEqual([t.w, t.h, t.dx, t.dy], [5, 5, 1, 1]);
assert.deepEqual([...t.cuadros[0].slice((2 * 5 + 2) * 4, (2 * 5 + 2) * 4 + 4)], R);
assert.equal(D.todos(doc, false).w, 4);

// deshacer no se contamina con lo que pasa después
const H = new D.Historia(), antes = D.foto(doc);
H.guardar(antes);
doc.capas[0].efectos[0].activo = false; doc.cuadros[0].celdas[arriba.id] = D.vacia(4, 4); doc.cuadros.pop();
const vuelto = H.deshacer(D.foto(doc));
assert.equal(vuelto.cuadros.length, 2); assert.equal(vuelto.capas[0].efectos[0].activo, true);
assert.equal(H.rehacer(vuelto).cuadros.length, 1); assert.equal(H.rehacer(vuelto), null);
H.guardar(antes, "barra"); const k = H.atras.length; H.guardar(antes, "barra"); assert.equal(H.atras.length, k);

// colores
assert.deepEqual(D.coloresDe(vuelto).sort(), ["#0000ff", "#ff0000"]);
D.aPaleta(vuelto, ["#101010", "#ee2211"]);
assert.ok(D.coloresDe(vuelto).every(c => ["#101010", "#ee2211"].includes(c)));
assert.ok(D.aclarar(R, 0.1)[1] > 0);

// guardar y abrir
const j = await D.guardar(vuelto), otra = await D.abrir(j);
assert.deepEqual(otra.cuadros.map(c => Object.values(c.celdas)), vuelto.cuadros.map(c => Object.values(c.celdas)));
assert.equal(otra.capas[0].efectos[0].tipo, "contorno"); assert.equal(otra.capas[1].visible, false);
for (const malo of ["hola", "{}", j.replace('"w":4', '"w":5'), j.replace('"w":4', '"w":99999')]) await assert.rejects(D.abrir(malo), /proyecto/);
console.log("OK (editor)");
