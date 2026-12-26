// Ajustes de Vectorizar: qué controles hay, cuándo se ven y cómo se dibujan.
import { $, $$, marcarGrupo } from "./util.js";
import { E, it } from "./estado.js";
import { cambio } from "./vectorizar.js";

const MODOS = {
  silueta: "Una sola forma. Llaveros, láser, vinil, sellos.",
  capas: "Un trazo limpio por color. Logos, serigrafía, vinil por colores.",
  color: "A todo color con vtracer. Ilustraciones y fotos (degradados en escalones).",
};
const PRESET_AYUDA = {
  logo_color: "Logo plano a color, colores automáticos.",
  silueta_llavero: "Silueta maciza de 40 mm para llavero o corte.",
  laser_bn: "Blanco y negro para láser o sello.",
  dibujo_linea: "Dibujo a línea o boceto escaneado.",
  foto_poster: "Foto o ilustración en efecto póster.",
};
// Ajustes visibles. `modos` limita en qué modo aparece; `si` depende de otro ajuste.
const SECCIONES = [
  ["Color", [
    { k: "colores", t: "rango", min: 0, max: 16, paso: 1, et: "Colores", fmt: v => v == 0 ? "auto" : v,
      ayuda: "0 = automático (cuenta solo los colores reales, sin el antialias).", modos: ["capas", "color"] },
    { k: "paleta", t: "paleta", et: "Paleta fija (colores de marca)", modos: ["capas", "color"],
      ayuda: "Si la pones, el vector sale con esos hex exactos e ignora «Colores»." },
    { k: "criterio", t: "sel", et: "Qué es la figura", modos: ["silueta"],
      ops: [["auto", "Automático"], ["oscuro", "Lo oscuro"], ["fondo", "Todo lo que no es fondo"], ["alfa", "Lo no transparente"]] },
    { k: "umbral", t: "rango", min: -1, max: 255, paso: 1, et: "Umbral", fmt: v => v < 0 ? "auto" : v,
      modos: ["silueta"], si: o => o.criterio === "oscuro" || o.criterio === "auto" },
    { k: "invertir", t: "bool", et: "Invertir", modos: ["silueta"] },
    { k: "apilado", t: "bool", et: "Capas apiladas (sin rendijas entre colores)", modos: ["capas"] },
  ]],
  ["Limpieza", [
    { k: "quitar_fondo", t: "bool", et: "Quitar fondo" },
    { k: "tolerancia_fondo", t: "rango", min: 0, max: 120, paso: 1, et: "Tolerancia del fondo", si: o => o.quitar_fondo },
    { k: "aplanar", t: "rango", min: 0, max: 20, paso: 1, et: "Aplanar textura", fmt: v => v == 0 ? "no" : v,
      ayuda: "Para imágenes de IA o JPG: empareja ruido y textura (6-10)." },
    { k: "desenfoque", t: "rango", min: 0, max: 4, paso: 1, et: "Filtro de mediana" },
    { k: "detalle_min", t: "rango", min: 0, max: 300, paso: 1, et: "Detalle mínimo (px²)",
      ayuda: "Manchas más chicas se borran. Súbelo si salen astillas." },
    { k: "rellenar_huecos", t: "bool", et: "Rellenar huecos (silueta maciza)", modos: ["silueta"] },
  ]],
  ["Curvas", [
    { k: "suavizado", t: "rango", min: 0, max: 1.33, paso: 0.01, et: "Suavizado",
      ayuda: "Bajo = esquinas vivas · alto = curvas redondas." },
    { k: "precision", t: "rango", min: 0, max: 1, paso: 0.05, et: "Simplificación",
      ayuda: "Más alto = menos nodos.", modos: ["silueta", "capas"] },
    { k: "escala", t: "sel", et: "Sobremuestreo", ops: [["1", "×1"], ["2", "×2"], ["4", "×4 (imágenes chicas)"]] },
    { k: "motor", t: "sel", et: "Motor", modos: ["silueta"], ops: [["potrace", "potrace (suave)"], ["vtracer", "vtracer (rápido)"]] },
  ]],
  ["Salida", [
    { k: "ancho_mm", t: "num", min: 0, max: 5000, paso: 0.5, et: "Ancho físico (mm)",
      ayuda: "0 = en píxeles. Para cortar o imprimir pon el tamaño real." },
    { k: "contorno", t: "bool", et: "Solo contorno (sin relleno)" },
    { k: "grosor_contorno", t: "rango", min: 0.2, max: 10, paso: 0.1, et: "Grosor del contorno", si: o => o.contorno },
  ]],
];

const opciones = () => it()?.opciones || E.info.defecto;

function pintarModo() {
  const o = opciones(), s = $("#modo");
  if (!s.children.length) for (const m of Object.keys(MODOS)) {
    const b = document.createElement("button");
    b.type = "button"; b.dataset.m = m; b.textContent = m[0].toUpperCase() + m.slice(1);
    b.onclick = () => { if (!it()) return; it().opciones.modo = m; marcarPropio(); pintarCampos(); cambio(); };
    s.appendChild(b);
  }
  marcarGrupo($$("button", s), b => b.dataset.m === o.modo);
  $("#modoAyuda").textContent = MODOS[o.modo] || "";
}
export function pintarCampos() {
  pintarModo();
  const o = opciones(), cont = $("#campos");
  $("#presetAyuda").textContent = PRESET_AYUDA[$("#preset").value] || "Ajustes propios.";
  const abiertos = new Set($$("details[data-s]", cont).filter(d => d.open).map(d => d.dataset.s));
  const enFoco = cont.contains(document.activeElement) ? document.activeElement.id : "";   // se redibuja: el foco no se pierde
  const primera = !cont.children.length;
  cont.innerHTML = "";
  for (const [titulo, campos] of SECCIONES) {
    const visibles = campos.filter(c => (!c.modos || c.modos.includes(o.modo)) && (!c.si || c.si(o)));
    if (!visibles.length) continue;
    const det = document.createElement("details");
    det.dataset.s = titulo;
    det.open = primera ? titulo !== "Salida" : abiertos.has(titulo);
    det.innerHTML = `<summary>${titulo}</summary>`;
    for (const c of visibles) det.appendChild(control(c, o));
    cont.appendChild(det);
  }
  if (enFoco) document.getElementById(enFoco)?.focus({ preventScroll: true });
}
function control(c, o) {
  const d = document.createElement("div");
  d.className = "campo";
  const v = o[c.k], id = `aj-${c.k}`;
  const etiqueta = (extra = "") => `<label class="t" for="${id}"><span>${c.et}</span>${extra}</label>`;
  if (c.t === "bool") {
    d.innerHTML = `<label class="check"><input type="checkbox" id="${id}"> <span>${c.et}</span></label>`;
    const inp = $("input", d); inp.checked = !!v;
    inp.onchange = () => { o[c.k] = inp.checked; marcarPropio(); pintarCampos(); cambio(); };
  } else if (c.t === "rango") {
    d.innerHTML = `${etiqueta("<output></output>")}<input type="range" id="${id}">`;
    const inp = $("input", d), out = $("output", d), fmt = c.fmt || (x => x);
    Object.assign(inp, { min: c.min, max: c.max, step: c.paso, value: v });
    const decir = () => { out.textContent = fmt(+inp.value); inp.setAttribute("aria-valuetext", fmt(+inp.value)); };
    out.textContent = fmt(+v); inp.setAttribute("aria-valuetext", fmt(+v));
    inp.oninput = decir;
    inp.onchange = () => { o[c.k] = +inp.value; marcarPropio(); cambio(); };
  } else if (c.t === "num") {
    d.innerHTML = `${etiqueta()}<input type="number" id="${id}">`;
    const inp = $("input", d);
    Object.assign(inp, { min: c.min, max: c.max, step: c.paso, value: v });
    inp.onchange = () => { o[c.k] = Math.max(c.min, +inp.value || 0); marcarPropio(); cambio(); };
  } else if (c.t === "sel") {
    d.innerHTML = `${etiqueta()}<select id="${id}"></select>`;
    const s = $("select", d);
    for (const [val, txt] of c.ops) s.add(new Option(txt, val));
    s.value = String(v);
    s.onchange = () => { o[c.k] = typeof v === "number" ? +s.value : s.value; marcarPropio(); pintarCampos(); cambio(); };
  } else if (c.t === "paleta") {
    d.innerHTML = `${etiqueta()}
      <input type="text" id="${id}" placeholder="#39d5d2, #ffffff, #0a0e11">
      <div class="paleta"><input type="color" id="${id}-nuevo" title="Agregar color" aria-label="Agregar color" value="#39d5d2">
        <span class="ayuda">clic en un color para quitarlo</span></div>`;
    const txt = $("input[type=text]", d), pick = $("input[type=color]", d), pal = $(".paleta", d);
    const lista = () => (o.paleta || "").split(/[,;\s]+/).filter(x => /^#?[0-9a-f]{3}([0-9a-f]{3})?$/i.test(x))
      .map(x => x.startsWith("#") ? x.toLowerCase() : "#" + x.toLowerCase());
    const guardar = arr => { o.paleta = arr.join(","); marcarPropio(); pintarCampos(); cambio(); };
    txt.value = lista().join(", ");
    for (const col of lista()) {
      const m = document.createElement("button");
      m.type = "button"; m.className = "muestra quitar"; m.style.background = col; m.title = `Quitar ${col}`;
      m.setAttribute("aria-label", m.title);
      m.onclick = () => { guardar(lista().filter(x => x !== col)); $(`#${id}`)?.focus({ preventScroll: true }); };
      pal.insertBefore(m, pick);
    }
    txt.onchange = () => { o.paleta = txt.value; guardar(lista()); };
    pick.onchange = () => guardar([...new Set([...lista(), pick.value.toLowerCase()])]);
  }
  if (c.ayuda) {
    const a = document.createElement("div"); a.className = "ayuda"; a.id = `${id}-ayuda`; a.textContent = c.ayuda; d.appendChild(a);
    $(`#${id}`, d).setAttribute("aria-describedby", a.id);
  }
  return d;
}
export function marcarPropio() {
  if (!it()) return;
  it().preset = ""; $("#preset").value = ""; $("#presetAyuda").textContent = "Ajustes propios.";
}
export function iniciarAjustes() {
  const s = $("#preset");
  s.add(new Option("— ajustes propios —", ""));
  for (const p of Object.keys(E.info.presets)) s.add(new Option(p.replace(/_/g, " "), p));
  s.value = "logo_color";
  s.onchange = () => {
    if (!it()) return pintarCampos();
    if (!s.value) return;
    it().opciones = { ...E.info.defecto, ...E.info.presets[s.value] }; it().preset = s.value;
    pintarCampos(); cambio();
  };
  pintarCampos();
}
