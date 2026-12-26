// Sección Estudio: piezas y rig, pixel art y animación de sprites.
import { $, $$, aviso, descargarEnlaces, enlace, esc, imagenesDe, leer, marcarGrupo, sinExt } from "./util.js";
import { Cancelado, crearVelo, trabajo } from "./trabajos.js";
import { E } from "./estado.js";

const S = { piezas: null, pixel: null, animar: [], rig: null };
let velo = () => {}, enCurso = null;      // un trabajo a la vez en todo el Estudio

const num = id => Number($(id).value) || 0;
const colores = cs => `<div class="est-fila">${(cs || []).map(c => `<span class="muestra" style="background:${c}" title="${c}"></span>`).join("")}</div>`;
const pestana = () => $("#estTabs .activo").dataset.e;

function ponerPestana(e) {
  marcarGrupo($$("#estTabs button"), b => b.dataset.e === e);
  $$("#estudio .est-panel").forEach(el => { el.hidden = el.dataset.e !== e; });
}
function avisoEst(e) {
  if (e instanceof Cancelado) return aviso("Cancelado");
  aviso(e.caducado ? "El servidor ya no guarda ese resultado: vuelve a generarlo en el Estudio." : e.message, true);
}
// Pide un trabajo con velo y cancelar; `pintar` recibe la respuesta.
async function hacer(ruta, cuerpo, texto, pintar) {
  if (enCurso) return;
  const este = enCurso = trabajo(ruta, cuerpo, { alAvanzar: a => { if (este === enCurso) velo({ ...a, texto: a.texto || texto }); } });
  velo({ texto });
  try { pintar(await este.promesa); } catch (e) { avisoEst(e); }
  enCurso = null; velo(null);
}
export function cancelar() {
  if (!enCurso) return false;
  enCurso.cancelar();
  return true;
}
export const trabajando = () => !!enCurso;
const botonPrincipal = () => $({ piezas: "#pzBtn", pixel: "#pxBtn", animar: "#anBtn" }[pestana()]);
export const principal = () => botonPrincipal().click();

// Imágenes elegidas, soltadas o pegadas en el Estudio: van a la pestaña que se está viendo.
export function recibir(archivos) {
  const imgs = imagenesDe(archivos);
  if (!imgs.length) return aviso("Eso no parece una imagen.", true);
  if (enCurso) return aviso("Espera a que termine el trabajo actual o cancélalo.", true);
  if (pestana() === "animar") return cargarAnimar(imgs);
  if (imgs.length > 1) aviso(`Aquí va una sola imagen: uso ${imgs[0].name}.`);
  return pestana() === "pixel" ? cargarPixel(imgs[0]) : cargarPiezas(imgs[0]);
}
function elegir(boton, entrada, cargar) {
  $(boton).onclick = () => $(entrada).click();
  $(entrada).onchange = e => { const fs = [...e.target.files]; e.target.value = ""; if (fs.length) cargar(fs); };
}

// ------------------------------------------------------------------ piezas y rig
async function cargarPiezas(f) {
  try {
    const d = await leer(f);
    S.piezas = d; S.rig = null;
    $("#pzNombre").textContent = `${d.nombre} · ${d.w}×${d.h} px`;
    $("#pzVista").innerHTML = `<img src="${d.url}" alt="${esc(d.nombre)}">`;
    $("#pzExtra").innerHTML = ""; $("#pzRes").innerHTML = "";
  } catch (err) { aviso(err.message, true); }
}
function generarPiezas() {
  const im = S.piezas;
  if (!im) return aviso("Elige una imagen primero.", true);
  let defs;
  const txt = $("#pzDefs").value.trim();
  if (txt) {
    try { defs = JSON.parse(txt); } catch (e) { return aviso("Las piezas definidas no son JSON válido: " + e.message, true); }
    if (defs && !Array.isArray(defs)) defs = defs.piezas || defs.definidas || defs;
  }
  const op = { modo: $("#pzModo").value, pivote: $("#pzPivote").value, min_area: num("#pzMinArea"),
    colores: num("#pzColores"), resto: $("#pzResto").checked };
  return hacer("/api/piezas", { imagen: im.b64, nombre: sinExt(im.nombre), opciones: op, piezas: defs }, "Separando piezas…",
    r => { S.rig = r; pintarRig(r); });
}
function pintarRig(r) {
  $("#pzVista").innerHTML = `<img src="${r.vista}" alt="Rig con sus piezas y pivotes">`;
  const s = r.stats;
  const avisos = (r.avisos || []).length ? `<p class="ayuda">Avisos: ${esc(r.avisos.join(" · "))}</p>` : "";
  $("#pzRes").innerHTML = `
    <p class="ayuda">${s.piezas} piezas · ${s.raices} raíz(es) · ${s.formas} formas · ${s.nodos} nodos · ${s.segundos.toFixed(2)} s</p>
    ${avisos}
    <div class="est-fila">
      ${enlace(r.id, "json", "rig.json")}${enlace(r.id, "svg", "rig.svg")}${enlace(r.id, "png", "Vista PNG")}${enlace(r.id, "zip", "ZIP (capas + rig)")}
    </div>`;
  const filas = r.piezas.map(p => `<tr>
      <td><b>${esc(p.id)}</b><br><span class="ayuda">${esc(p.nombre)}</span></td>
      <td>${p.padre ? esc(p.padre) : "—"}</td>
      <td>${p.z}</td>
      <td>${(p.pivote || []).map(n => Math.round(n)).join(", ")}</td>
      <td><span class="est-swatches">${(p.colores || []).slice(0, 6).map(c => `<i style="background:${esc(c)}" title="${esc(c)}"></i>`).join("")}</span></td>
      <td><a href="/api/exportar?id=${encodeURIComponent(r.id)}&formato=svg&capa=${encodeURIComponent(p.id)}&ver=1" target="_blank" rel="noopener">ver SVG</a></td>
    </tr>`).join("");
  $("#pzExtra").innerHTML = `
    <div class="est-bloque">
      <h3>Piezas (${r.piezas.length})</h3>
      <p class="ayuda">Cada pieza tiene su pivote y su padre; el SVG de cada capa se puede abrir por separado.</p>
      <div class="est-tabla"><table>
        <thead><tr><th>Pieza</th><th>Padre</th><th>z</th><th>Pivote</th><th>Colores</th><th>Capa</th></tr></thead>
        <tbody>${filas}</tbody></table></div>
    </div>
    <div class="est-bloque">
      <h3>Animar el rig (cut-out)</h3>
      <p class="ayuda">Movimientos automáticos que funcionan con cualquier rig. Para movimientos de personaje, usa la sección Personajes.</p>
      <div class="est-dos">
        <div class="campo"><label class="t" for="rigPreset">Preset</label><select id="rigPreset">${E.info.animacion.presets.map(p => `<option value="${p}">${p}</option>`).join("")}</select></div>
        <div class="campo"><label class="t" for="rigFps">FPS</label><input type="number" id="rigFps" value="8" min="1" max="30"></div>
        <div class="campo"><label class="t" for="rigDur">Duración (s)</label><input type="number" id="rigDur" value="1.2" min="0.2" max="10" step="0.1"></div>
        <div class="campo"><label class="t" for="rigEsc">Escala</label><input type="number" id="rigEsc" value="1" min="0.25" max="4" step="0.25"></div>
        <div class="campo"><label class="t" for="rigInterp">Interpolación</label><select id="rigInterp"><option value="suave">Suave</option><option value="lineal">Lineal</option></select></div>
      </div>
      <label class="check"><input type="checkbox" id="rigNitido"> Render nítido (pixel art)</label>
      <button type="button" class="primario" id="rigAnimBtn">Animar rig</button>
      <div id="pzAnimRes" class="est-extra"></div>
    </div>
    <div class="est-bloque">
      <h3>Modelo 3D liviano</h3>
      <p class="ayuda">Extrusión de cada pieza: GLB con una malla por color, pivotes y jerarquía padre→hijo (o OBJ/STL).</p>
      <div class="est-dos">
        <div class="campo"><label class="t" for="tresFormato">Formato</label><select id="tresFormato"><option value="glb">GLB (web / AR / motor)</option><option value="obj">OBJ</option><option value="stl">STL (impresión 3D)</option></select></div>
        <div class="campo"><label class="t" for="tresProf">Profundidad (0-1)</label><input type="number" id="tresProf" value="0.12" min="0.01" max="1" step="0.01"></div>
      </div>
      <label class="check"><input type="checkbox" id="tresPiv" checked> Origen en el pivote de cada pieza (GLB)</label>
      <label class="check"><input type="checkbox" id="tresCol" checked> Materiales con el color de cada capa</label>
      <button type="button" class="primario" id="tresBtn">Generar modelo 3D</button>
      <div id="pz3dRes" class="est-extra"></div>
    </div>`;
  $("#rigAnimBtn").onclick = animarRig;
  $("#tresBtn").onclick = generar3D;
}
function animarRig() {
  const r = S.rig, preset = $("#rigPreset").value;
  const op = { fps: num("#rigFps") || 8, duracion: num("#rigDur") || 1.2, escala: num("#rigEsc") || 1,
    interpolacion: $("#rigInterp").value, nitido: $("#rigNitido").checked };
  return hacer("/api/rig/animar", { rig_id: r.id, nombre: sinExt(r.nombre) + "_" + preset, animacion: { preset }, opciones: op },
    "Animando el rig…", res => {
      $("#pzAnimRes").innerHTML = `
        <div class="est-fila"><img src="${res.vista}" alt="Animación del rig" class="est-anim"></div>
        <p class="ayuda">${res.cuadros} cuadros · ${res.fps} fps · ${res.ancho}×${res.alto} px · preset ${esc(res.preset)} · ${Number(res.segundos || 0).toFixed(2)} s</p>
        <div class="est-fila">${enlace(res.id, "gif", "GIF")}${enlace(res.id, "apng", "APNG")}${enlace(res.id, "sheet", "Hoja PNG")}
          ${res.tiene_svg_animado ? enlace(res.id, "svg", "SVG animado") : ""}${enlace(res.id, "zip", "ZIP (cuadros)")}${enlace(res.id, "json", "animacion.json")}</div>
        <div class="est-fila"><img src="${res.vista_hoja}" alt="Hoja de poses" class="est-hoja"></div>`;
    });
}
function generar3D() {
  const r = S.rig;
  const op = { formato: $("#tresFormato").value, profundidad: num("#tresProf") || 0.12,
    pivotes: $("#tresPiv").checked, colores: $("#tresCol").checked };
  return hacer("/api/modelo3d", { rig_id: r.id, nombre: sinExt(r.nombre) + "_3d", opciones: op }, "Extruyendo piezas…", res => {
    const s = res.stats;
    $("#pz3dRes").innerHTML = `
      <p class="ayuda">${s.piezas} piezas · ${s.mallas} mallas · ${s.vertices} vértices · ${s.caras} caras ·
        ${s.ancho.toFixed(0)}×${s.alto.toFixed(0)}×${s.profundidad.toFixed(1)} u · ${(s.bytes / 1024).toFixed(1)} KB
        ${s.jerarquia ? "· con jerarquía y pivotes" : "· malla ensamblada"}${s.colores ? " · colores PBR" : ""}</p>
      <div class="est-fila">${enlace(res.id, res.formato, `Descargar .${res.formato}`)}</div>`;
  });
}

// ------------------------------------------------------------------ pixel art
const DESCARGAS_ANIM = id => `<div class="est-fila">${enlace(id, "gif", "GIF")}${enlace(id, "apng", "APNG")}${enlace(id, "sheet", "Hoja PNG")}${enlace(id, "svg", "SVG animado")}${enlace(id, "zip", "ZIP")}${enlace(id, "json", "JSON")}</div>`;
async function cargarPixel(f) {
  try {
    const d = await leer(f);
    S.pixel = d;
    $("#pxNombre").textContent = `${d.nombre} · ${d.w}×${d.h} px`;
    $("#pxVista").innerHTML = `<img src="${d.url}" alt="${esc(d.nombre)}" class="pix">`;
    $("#pxExtra").innerHTML = ""; $("#pxRes").innerHTML = "";
  } catch (err) { aviso(err.message, true); }
}
function generarPixel() {
  const im = S.pixel;
  if (!im) return aviso("Elige un sprite primero.", true);
  const op = { px: num("#pxPx"), escala: num("#pxEscala") || 4, colores: num("#pxColores"), tolerancia: num("#pxTol"),
    quitar_fondo: $("#pxFondo").checked };
  const pal = $("#pxPaleta").value.trim();
  if (pal) op.paleta = pal;
  return hacer("/api/pixel", { imagen: im.b64, nombre: sinExt(im.nombre), opciones: op }, "Vectorizando pixel art…", r => {
    const s = r.stats;
    $("#pxVista").innerHTML = `<img src="${r.vista}" alt="${r.modo === "animado" ? "Sprite animado" : "Pixel art"}" class="pix">`;
    $("#pxExtra").innerHTML = `<div class="est-bloque"><h3>Paleta exacta (${s.colores})</h3>${colores(s.paleta)}</div>`;
    $("#pxRes").innerHTML = r.modo === "animado" ? `
      <p class="ayuda">Animación: ${r.frames} cuadros · ${r.ancho}×${r.alto} px art · píxel ${r.px} · ${r.fps} fps</p>${DESCARGAS_ANIM(r.id)}` : `
      <p class="ayuda">${s.ancho}×${s.alto} píxeles art · píxel de ${s.px} px · ${s.formas} formas rectilíneas · escala ×${s.escala}</p>
      <div class="est-fila">${enlace(r.id, "svg", "SVG")}${enlace(r.id, "png", "PNG")}${enlace(r.id, "json", "JSON")}</div>`;
  });
}

// ------------------------------------------------------------------ animación de sprites
async function cargarAnimar(fs) {
  const imgs = [];
  for (const f of fs) { try { imgs.push(await leer(f)); } catch (err) { aviso(err.message, true); } }
  if (!imgs.length) return;
  S.animar = imgs;
  $("#anNombre").textContent = imgs.length === 1 ? imgs[0].nombre : `${imgs.length} archivos`;
  $("#anVista").innerHTML = `<div class="est-fila">${imgs.slice(0, 10).map(x => `<img src="${x.url}" class="pix" alt="${esc(x.nombre)}">`).join("")}${imgs.length > 10 ? `<span class="ayuda">+${imgs.length - 10} más</span>` : ""}</div>`;
  $("#anExtra").innerHTML = ""; $("#anRes").innerHTML = "";
}
function generarAnimacion() {
  const imgs = S.animar;
  if (!imgs.length) return aviso("Elige las imágenes primero.", true);
  const pedido = { imagenes: imgs.map(x => x.b64), nombre: sinExt(imgs[0].nombre),
    opciones: { px: num("#anPx"), escala: num("#anEscala") || 4 }, fps: num("#anFps") || 8, alinear: $("#anAlinear").value };
  if (num("#anColumnas")) pedido.columnas_hoja = num("#anColumnas");
  if ($("#anHoja").checked) pedido.hoja = { filas: num("#anFilas"), cols: num("#anCols") };
  return hacer("/api/animar", pedido, "Animando sprites…", r => {
    $("#anVista").innerHTML = `<img src="${r.vista}" alt="Animación" class="pix">`;
    $("#anRes").innerHTML = `
      <p class="ayuda">${r.frames} cuadros · ${r.ancho}×${r.alto} px art · píxel ${r.px} · escala ×${r.escala} · ${r.fps} fps</p>${DESCARGAS_ANIM(r.id)}`;
    $("#anExtra").innerHTML = `
      <div class="est-bloque"><h3>Hoja de sprites</h3><div class="est-fila"><img src="${r.vista_hoja}" alt="Hoja de sprites" class="pix est-hoja"></div></div>
      <div class="est-bloque"><h3>Paleta exacta (${(r.paleta || []).length})</h3>${colores(r.paleta)}</div>`;
  });
}

// ------------------------------------------------------------------ arranque
export function iniciarEstudio() {
  velo = crearVelo($("#estOcupado"), cancelar, botonPrincipal);
  $$("#estTabs button").forEach(b => b.onclick = () => ponerPestana(b.dataset.e));
  descargarEnlaces($("#estudio"), avisoEst);
  elegir("#pzElegir", "#pzArchivo", fs => cargarPiezas(fs[0]));
  elegir("#pxElegir", "#pxArchivo", fs => cargarPixel(fs[0]));
  elegir("#anElegir", "#anArchivos", cargarAnimar);
  $("#pzBtn").onclick = generarPiezas;
  $("#pxBtn").onclick = generarPixel;
  $("#anBtn").onclick = generarAnimacion;
}
