// Arranque: secciones, soltar/pegar y teclado.
import { $, $$, api, aviso } from "./util.js";
import { E } from "./estado.js";
import { iniciarAjustes } from "./ajustes.js";
import { ajustar, ajustarPendiente, ponerHerramienta, ponerVista, tamanoReal, zoomCentro } from "./lienzo.js";
import * as vec from "./vectorizar.js";
import * as est from "./estudio.js";
import * as per from "./personajes.js";
import * as pix from "./pixel.js";

// ------------------------------------------------------------------ secciones
const SECCIONES = {
  vectorizar: { ...vec, recibir: vec.agregar, principal: () => vec.vectorizar(), entrar: ajustarPendiente },
  estudio: { ...est, entrar: () => {} },
  personajes: { ...per, recibir: () => aviso("Aquí no se sueltan imágenes: ve a Vectorizar o al Estudio.", true) },
  pixel: { ...pix },
};
let seccion = "vectorizar";
function ponerSeccion(s) {
  if (!SECCIONES[s]) s = "vectorizar";
  if (s !== seccion) SECCIONES[seccion].salir?.();
  seccion = s;
  $$("main > section").forEach(e => { e.hidden = e.id !== s; });
  $$("#secciones a").forEach(a => {
    if (a.hash === "#" + s) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  document.title = `${$(`#secciones a[href="#${s}"]`).textContent} · Animavector`;
  if (E.info) SECCIONES[s].entrar();
}
addEventListener("hashchange", () => ponerSeccion(location.hash.slice(1)));
// Un punto en la pestaña avisa de que esa sección sigue trabajando aunque no se vea.
setInterval(() => $$("#secciones a").forEach(a => {
  const s = a.hash.slice(1), si = SECCIONES[s].trabajando() && s !== seccion;
  a.classList.toggle("trabajando", si); a.title = si ? "Sigue trabajando" : a.dataset.titulo;
}), 500);

// ------------------------------------------------------------------ soltar y pegar
const encima = si => $("#" + seccion).classList.toggle("encima", si);
const conArchivos = e => [...(e.dataTransfer?.types || [])].includes("Files");
for (const ev of ["dragenter", "dragover"]) document.addEventListener(ev, e => { if (conArchivos(e)) { e.preventDefault(); encima(true); } });
document.addEventListener("dragleave", e => { if (!e.relatedTarget) encima(false); });
document.addEventListener("drop", e => {
  if (!conArchivos(e)) return;
  e.preventDefault(); encima(false);
  SECCIONES[seccion].recibir(e.dataTransfer.files);
});
document.addEventListener("paste", e => {
  const fs = [...(e.clipboardData?.items || [])].filter(i => i.type.startsWith("image/")).map(i => i.getAsFile());
  if (fs.length) SECCIONES[seccion].recibir(fs);
  else if (seccion === "pixel" && !escribiendo(e)) pix.pegar();
});

// ------------------------------------------------------------------ teclado
const ATAJOS = [
  ["En todas partes", [
    [["Alt+1", "Alt+2", "Alt+3", "Alt+4"], "Ir a Vectorizar, Estudio, Personajes o Píxel"],
    [["Ctrl+Enter"], "Botón principal de la sección"],
    [["Esc"], "Cancelar el trabajo en curso"],
    [["?"], "Abrir esta ayuda"],
  ]],
  ["Vectorizar", [
    [["L", "C", "E"], "Lado a lado, cortina o mapa de error", { l: () => ponerVista("lado"), c: () => ponerVista("cortina"), e: () => ponerVista("error") }],
    [["M", "B", "R"], "Mover, borrar zona o recortar", { m: () => ponerHerramienta("mover"), b: () => ponerHerramienta("borrar"), r: () => ponerHerramienta("recortar") }],
    [["+", "−"], "Acercar y alejar", { "+": () => zoomCentro(1.25), "=": () => zoomCentro(1.25), "-": () => zoomCentro(0.8) }],
    [["F", "1"], "Ajustar a la ventana o ver al 100 %", { f: ajustar, 1: tamanoReal }],
    [["↑", "↓", "Supr"], "En la lista: cambiar de imagen o quitarla"],
    [["← ↑ ↓ →"], "En el lienzo: moverlo. En la cortina: correrla"],
  ]],
  ["Píxel", [
    [["B", "E", "G"], "Lápiz, borrador o cubeta"],
    [["L", "R", "O"], "Línea, rectángulo o elipse (con Mayús, recta o cuadrado)"],
    [["D", "A", "I"], "Degradado con trama, aclarar o tomar color"],
    [["M", "V"], "Seleccionar o mover"],
    [["X", "[", "]"], "Intercambiar los colores, más delgado, más grueso"],
    [["Espacio", ",", "."], "Reproducir, cuadro anterior, cuadro siguiente"],
    [["F", "+", "−"], "Ajustar a la ventana, acercar y alejar (o la rueda)"],
    [["Ctrl+Z", "Ctrl+Y"], "Deshacer y rehacer"],
    [["Ctrl+C", "Ctrl+X", "Ctrl+V"], "Copiar, cortar y pegar lo seleccionado"],
    [["← ↑ ↓ →", "Supr"], "Mover o borrar lo seleccionado"],
    [["Ctrl+S"], "Guardar el proyecto"],
  ]],
];
const TECLAS = Object.assign({}, ...ATAJOS.flatMap(([, filas]) => filas.map(f => f[2] || {})));
const letras = $("#atajosLetras");
try { letras.checked = localStorage.getItem("atajos") !== "no"; } catch {}
letras.onchange = () => { try { localStorage.setItem("atajos", letras.checked ? "si" : "no"); } catch {} };
$("#atajosLista").innerHTML = ATAJOS.map(([t, filas]) => `<h3>${t}</h3><dl>${filas.map(([ks, que]) =>
  `<div><dt>${ks.map(k => `<kbd>${k}</kbd>`).join(" ")}</dt><dd>${que}</dd></div>`).join("")}</dl>`).join("");
const ayuda = $("#ayuda");
$("#abrirAyuda").onclick = () => ayuda.showModal();
$("#cerrarAyuda").onclick = () => ayuda.close();
ayuda.onclick = e => { if (e.target === ayuda) ayuda.close(); };

const escribiendo = e => e.target.matches?.("textarea, select, input:not([type=checkbox]):not([type=range]):not([type=file])");
document.addEventListener("keydown", e => {
  if (e.defaultPrevented || ayuda.open || !E.info) return;
  if (seccion === "pixel" && !escribiendo(e) && pix.tecla(e, letras.checked)) { e.preventDefault(); return; }
  if (e.repeat && e.key !== "+" && e.key !== "-") return;
  const n = e.altKey && !e.ctrlKey && !e.metaKey && /^Digit([1234])$/.exec(e.code);
  if (n) { e.preventDefault(); location.hash = Object.keys(SECCIONES)[n[1] - 1]; return; }
  if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && !e.altKey) {
    e.preventDefault();
    if (escribiendo(e)) e.target.blur();        // que el campo que se está escribiendo cuente
    SECCIONES[seccion].principal(); return;
  }
  if (e.key === "Escape") {
    if (SECCIONES[seccion].cancelar()) { if (seccion !== "vectorizar") aviso("Cancelado"); }
    else if (seccion === "vectorizar" && E.herramienta !== "mover") ponerHerramienta("mover");
    return;
  }
  if (e.ctrlKey || e.altKey || e.metaKey || escribiendo(e) || !letras.checked) return;
  if (e.key === "?") { e.preventDefault(); ayuda.showModal(); return; }
  const accion = seccion === "vectorizar" && TECLAS[e.key.toLowerCase()];
  if (accion) { e.preventDefault(); accion(); }
});

// ------------------------------------------------------------------ inicio
vec.iniciarVectorizar(); est.iniciarEstudio(); per.iniciarPersonajes(); pix.iniciarPixel();
ponerSeccion(location.hash.slice(1));
try {
  E.info = await (await api("/api/info")).json();
  $("#version").textContent = `v${E.info.version}`;
  iniciarAjustes(); pix.ponerPaletas();
  SECCIONES[seccion].entrar();
} catch (e) { aviso(e.message, true); }
