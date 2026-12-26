// Sección Personajes: elegir personaje, verlo moverse y descargar el clip.
import { $, $$, api, aviso, descargarEnlaces, enlace, esc, marcarGrupo } from "./util.js";
import { abrirHoja } from "./pixel.js";
import { Cancelado, crearVelo, trabajo } from "./trabajos.js";

const CATEGORIAS = { basico: "Básicos", carrera: "Carrera", salto: "Salto", pase: "Pase", recepcion: "Recepción",
  esquive: "Esquives", defensa: "Defensa", festejo: "Festejo", jugada: "Jugadas completas" };
const P = { datos: null, pj: null, mov: null, vista: "gif", clips: new Map(), curso: null, version: 0 };
let velo = () => {}, cargando = null;

const personaje = () => P.datos?.personajes.find(p => p.id === P.pj);
// Un personaje de sprites trae sus propios movimientos, ya dibujados; los demás usan la biblioteca.
const deSprites = () => personaje()?.tipo === "sprites";
const movimientos = () => personaje()?.movimientos ?? P.datos?.movimientos ?? [];
const movimiento = () => movimientos().find(m => m.nombre === P.mov);
const opciones = () => deSprites() ? {} : ({ escala: Number($("#pjEscala").value), alto_px: Number($("#pjAlto").value), interpolacion: $("#pjInterp").value });
const clave = () => JSON.stringify([P.pj, P.mov, opciones()]);
const puede = m => !!m && !!personaje() && (!m.gira || personaje().tiene_espalda);

// ------------------------------------------------------------------ lista
export function entrar() { if (!P.datos && !cargando) cargar(); }
async function cargar() {
  if (cargando) return;
  $("#pjReleer").setAttribute("aria-disabled", "true");      // no `disabled`: perdería el foco del teclado
  cargando = api("/api/personajes").then(r => r.json());
  try {
    const d = await cargando;
    const seguia = !!P.curso;
    cancelar();
    P.datos = d; P.clips.clear(); P.version = Date.now();      // la plantilla pudo cambiar: nada de lo anterior vale
    if (!personaje()) P.pj = d.personajes[0]?.id ?? null;
    if (!puede(movimiento())) P.mov = null;
    const sel = $("#pjInterp"), antes = sel.value;
    sel.innerHTML = "";
    for (const i of d.interpolaciones) sel.add(new Option(i === "pchip" ? "pchip (recomendada)" : i, i));
    if (d.interpolaciones.includes(antes)) sel.value = antes;
    pintarTodo();
    if (seguia && P.mov) generar();                          // lo que estaba en curso se rehace con lo recién leído
  } catch (e) { aviso(e.message, true); }
  cargando = null; $("#pjReleer").removeAttribute("aria-disabled");
}
const dibujo = p => `/api/personaje/dibujo?id=${encodeURIComponent(p.id)}&t=${P.version}`;
function pintarLista() {
  const l = $("#pjLista"); l.innerHTML = "";
  for (const p of P.datos.personajes) {
    const b = document.createElement("button");
    b.type = "button"; b.className = "pj"; b.dataset.id = p.id;
    b.innerHTML = `<img src="${dibujo(p)}" alt=""><span><b>${esc(p.nombre)}</b><small>${esc(p.plantilla)}</small></span>`;
    b.onclick = () => elegirPersonaje(p.id);
    l.append(b);
  }
  for (const [nombre, error] of Object.entries(P.datos.con_error)) {
    const d = document.createElement("div");
    d.className = "pj roto"; d.innerHTML = `<span><b>${esc(nombre)}</b><small>No se puede usar: ${esc(error)}</small></span>`;
    l.append(d);
  }
  marcarGrupo($$("button.pj", l), b => b.dataset.id === P.pj);
}
function pintarRevision() {
  const p = personaje(), r = $("#pjRevision");
  if (!p) { r.innerHTML = ""; return; }
  const lista = [...p.faltas.map(t => `<li class="mal">${esc(t)}</li>`), ...p.avisos.map(t => `<li>${esc(t)}</li>`)].join("");
  r.innerHTML = `<h3>Revisión de ${esc(p.nombre)}</h3>` + (lista ? `<ul>${lista}</ul>` : `<p class="ayuda">Completo: no le falta nada.</p>`);
}
function pintarMovimientos() {
  const c = $("#pjMovs"), foco = c.contains(document.activeElement) ? document.activeElement.dataset.m : null;
  c.innerHTML = "";
  for (const [cat, titulo] of Object.entries(CATEGORIAS)) {
    const ms = movimientos().filter(m => m.categoria === cat);
    if (!ms.length) continue;
    const g = document.createElement("div"); g.innerHTML = `<h3>${titulo}</h3>`;
    for (const m of ms) {
      const b = document.createElement("button"), si = puede(m);
      b.type = "button"; b.className = "mov"; b.dataset.m = m.nombre; b.disabled = !si;
      b.innerHTML = `<span>${esc(m.titulo[0].toUpperCase() + m.titulo.slice(1))}</span>
        <small>${si || !personaje() ? `${m.cuadros === 1 && deSprites() ? "1 cuadro" : m.duracion.toFixed(1) + " s" + (m.bucle ? " · ciclo" : "")}` : "necesita vista de espalda"}</small>`;
      b.onclick = () => elegirMovimiento(m.nombre);
      g.append(b);
    }
    c.append(g);
  }
  marcarGrupo($$(".mov", c), b => b.dataset.m === P.mov);
  if (foco) $(`.mov[data-m="${foco}"]`, c)?.focus({ preventScroll: true });
}

// ------------------------------------------------------------------ escenario
function pintarEscenario() {
  const p = personaje(), m = movimiento(), r = m && P.clips.get(clave());
  const sp = deSprites(), vista = sp && P.vista === "gif8" ? "gif" : P.vista;
  $("#pjVistas [data-v=gif8]").hidden = sp;
  $("#pjOpciones").hidden = sp; $("#pjOriginal").hidden = !sp;
  if (sp) $("#pjOriginal").textContent = `Sprites originales de ${(m ?? p).celda.join(" × ")} px, ampliados ×${p.escala} sin suavizar.`;
  marcarGrupo($$("#pjVistas button"), b => b.dataset.v === vista);
  $$("#pjVistas button").forEach(b => { b.disabled = !r; });
  const gen = $("#pjGenerar"), foco = document.activeElement === gen;
  gen.hidden = !p || !m || !!r || !!P.curso;            // solo hace falta tras cambiar una opción o cancelar
  if (foco && gen.hidden) $("#pjMovs .mov.activo")?.focus({ preventScroll: true });
  velo(P.curso ? { texto: "Generando…", ...P.curso.avance } : null);
  $("#pjTitulo").textContent = p ? p.nombre + (m ? ` · ${m.titulo}` : "") : "";
  const src = r ? { gif: r.vista, gif8: r.vista_8bit, sheet: r.vista_hoja }[vista] : p ? dibujo(p) : "";
  const esc_ = $("#pjEscenario");
  let im = $("img", esc_);
  if (!src) im?.remove();
  else {
    if (!im) esc_.prepend(im = new Image());
    if (im.getAttribute("src") !== src) im.src = src;
    im.className = [sp || vista === "gif8" && r ? "pix" : "", vista === "sheet" && r ? "ancha" : ""].join(" ").trim();
    im.alt = r ? `${p.nombre}: ${m.titulo}` : `${p.nombre} en reposo`;
    im.onerror = !r ? null : () => {            // el servidor guarda los últimos 60 resultados
      P.clips.delete(clave()); pintarEscenario();
      aviso("El servidor ya no guarda ese clip: vuelve a elegir el movimiento.", true, "clip");
    };
  }
  $("#pjPista").textContent = r || P.curso ? "" : m ? "Pulsa «Generar» para verlo con estas opciones." : p ? "Elige un movimiento." : "No hay personajes.";
  const res = $("#pjRes");
  if (!r) { res.innerHTML = ""; return; }
  const fuera = r.validacion?.cuadros_recortados_por_el_lienzo.length ?? 0;
  res.innerHTML = `
    <div class="est-fila">${enlace(r.id, "zip", "ZIP completo")}${enlace(r.id, "gif", "GIF")}${enlace(r.id, "apng", "APNG")}${enlace(r.id, "sheet", "Hoja PNG")}${sp ? enlace(r.id, "nativa8", "Hoja original") : enlace(r.id, "gif8", "GIF 8 bits") + enlace(r.id, "sheet8", "Hoja 8 bits")}${enlace(r.id, "json", "anim.json")}<button type="button" id="pjPixel">Editar en Píxel</button></div>
    <p class="ayuda">${r.cuadros} cuadro${r.cuadros === 1 ? "" : "s"} · ${sp ? `${r.ms} ms por cuadro` : `${r.fps} fps`} · ${r.duracion} s · generado en ${r.segundos} s.
      El ZIP trae también cada cuadro en PNG${sp ? "" : " y SVG"}.</p>
    ${fuera ? `<p class="ayuda alerta">El dibujo toca la orilla del lienzo en ${fuera} de ${r.cuadros} cuadros: puede salir recortado.</p>` : ""}`;
  $("#pjPixel").onclick = async () => {
    try { await abrirHoja(r.hoja_8bit.url, r.cuadros, r.hoja_8bit.columnas, r.ms ?? Math.round(1000 / r.fps), r.nombre, r.hoja_8bit.ancho); location.hash = "pixel"; }
    catch { aviso("El servidor ya no guarda ese clip: vuelve a elegir el movimiento.", true); }
  };
}
function pintarTodo() { pintarLista(); pintarRevision(); pintarMovimientos(); pintarEscenario(); }

// ------------------------------------------------------------------ acciones
function elegirPersonaje(id) {
  if (id === P.pj) return;
  cancelar();
  P.pj = id;
  if (!puede(movimiento())) P.mov = null;
  marcarGrupo($$("#pjLista button.pj"), b => b.dataset.id === id);
  pintarRevision(); pintarMovimientos();
  if (P.mov) generar(); else pintarEscenario();
}
function elegirMovimiento(m) {
  P.mov = m;
  marcarGrupo($$("#pjMovs .mov"), b => b.dataset.m === m);
  generar();
  if (matchMedia("(max-width: 860px)").matches) $("#pjEscenario").scrollIntoView({ block: "nearest" });    // ahí queda arriba
}
async function generar() {
  cancelar();                          // manda el último clic
  if (!P.mov || P.clips.has(clave())) return pintarEscenario();
  const k = clave();
  const este = P.curso = trabajo("/api/personaje/animar", { personaje: P.pj, movimiento: P.mov, ...opciones() }, {
    alAvanzar: a => { if (este !== P.curso) return;
      este.avance = { hecho: a.hecho, total: a.total, segundos: a.segundos, ...(a.texto ? { texto: a.texto } : {}) }; pintarEscenario(); } });
  pintarEscenario();
  try { const r = await este.promesa; if (este === P.curso) P.clips.set(k, r); }
  catch (e) { if (este === P.curso && !(e instanceof Cancelado)) aviso(e.message, true); }
  if (este === P.curso) { P.curso = null; pintarEscenario(); }
}
export function cancelar() {
  const c = P.curso;
  if (!c) return false;
  P.curso = null; c.cancelar(); pintarEscenario();
  return true;
}
export const trabajando = () => !!P.curso;
export const principal = () => { if (P.mov) generar(); else aviso("Elige un movimiento."); };

export function iniciarPersonajes() {
  velo = crearVelo($("#pjOcupado"), () => { if (cancelar()) aviso("Cancelado"); },
    () => $("#pjGenerar").hidden ? $("#pjMovs .mov.activo") : $("#pjGenerar"));
  $("#pjReleer").onclick = cargar;
  $("#pjGenerar").onclick = generar;
  $$("#pjVistas button").forEach(b => b.onclick = () => { P.vista = b.dataset.v; pintarEscenario(); });
  for (const s of ["#pjEscala", "#pjAlto", "#pjInterp"]) $(s).onchange = () => { cancelar(); if (P.datos) pintarEscenario(); };
  descargarEnlaces($("#personajes"), e =>
    aviso(e.caducado ? "El servidor ya no guarda ese clip: vuelve a elegir el movimiento." : e.message, true));
}
