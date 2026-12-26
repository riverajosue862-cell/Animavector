// Editor Píxel: panel con los efectos de la capa elegida. Los controles salen de los `ajustes` de cada efecto (efectos.js).
import { $, aviso, esc } from "./util.js";
import { EFECTOS, nuevoEfecto, valorBueno } from "./efectos.js";

let ed;                                    // el editor: { P, cambiar, capa, fijarEfectos }
const abiertos = new WeakSet();
const cuadros = () => ed.P.doc.cuadros.length;

// ------------------------------------------------------------------ dibujar
function control(a, valor) {
  const v = valorBueno(a, valor), n = esc(a.nombre), de = `data-ajuste="${a.clave}"`;
  if (a.tipo === "si") return `<label class="check"><input type="checkbox" ${de}${v ? " checked" : ""}> ${n}</label>`;
  if (a.tipo === "color") return `<label class="pi-linea"><span>${n}</span><input type="color" ${de} value="${v}"></label>`;
  if (a.tipo === "opcion") return `<label class="pi-linea"><span>${n}</span><select ${de}>${Object.entries(a.opciones).map(([k, t]) =>
    `<option value="${k}"${k === v ? " selected" : ""}>${esc(t)}</option>`).join("")}</select></label>`;
  const rango = `${de} min="${a.min}" max="${a.max}" step="${a.paso}" value="${v}"`;
  return `<label class="pi-rango"><span>${n}</span><input type="range" ${rango}><input type="number" ${rango} aria-label="${n}"></label>`;
}
function tarjeta(e, i, total) {
  const d = EFECTOS.get(e.tipo), n = cuadros();
  const cuadro = (campo, texto, nombre, vacio) => `<span>${texto}</span><input type="number" data-campo="${campo}" min="1" max="${n}" value="${e[campo] == null ? "" : e[campo] + 1}" placeholder="${vacio}" aria-label="${nombre}">`;
  return `<details class="pi-fx" data-i="${i}"${abiertos.has(e) ? " open" : ""}>
    <summary><input type="checkbox" data-campo="activo"${e.activo ? " checked" : ""} title="Activar" aria-label="Activar ${esc(d.nombre)}"><b>${esc(d.nombre)}</b></summary>
    <p class="ayuda">${esc(d.descripcion)}</p>
    ${d.ajustes.map(a => control(a, e.valores[a.clave])).join("")}
    <div class="pi-linea">${cuadro("desde", "Del cuadro", "Primer cuadro del efecto", 1)}${cuadro("hasta", "al", "Último cuadro del efecto", n)}</div>
    <div class="pi-botones"><button type="button" data-a="sube"${i ? "" : " disabled"}>Antes</button><button type="button" data-a="baja"${i < total - 1 ? "" : " disabled"}>Después</button><button type="button" data-a="quita">Quitar</button></div></details>`;
}
export function pintarEfectos() {
  if (!ed) return;
  const capa = ed.capa();
  $("#piFxCapa").textContent = capa.nombre;
  $("#piFx").innerHTML = capa.efectos.map((e, i) => tarjeta(e, i, capa.efectos.length)).join("")
    || '<p class="ayuda">Esta capa no tiene efectos. Se aplican en orden y el dibujo no se toca: puedes quitarlos cuando quieras.</p>';
  $("#piFijar").disabled = !capa.efectos.length;
}

// ------------------------------------------------------------------ cambiar
// Un valor nuevo no rehace el panel, así que el control no pierde el foco; solo hay que emparejar la barra con su número.
function poner(control, i, campo, valor) {
  ed.cambiar(() => { const e = ed.capa().efectos[i]; if (control.dataset.campo) e[campo] = valor; else e.valores[campo] = valor; },
    { clave: `efecto ${ed.capa().id} ${i} ${campo}`, estructura: false });
}
function alEditar(ev) {
  const t = ev.target, tarjeta = t.closest(".pi-fx"), seguido = t.matches("input[type=range], input[type=color]");
  if (!tarjeta || !(t.dataset.ajuste || t.dataset.campo) || (ev.type === "input") !== seguido) return;     // las barras y los colores, mientras se mueven
  const i = +tarjeta.dataset.i, e = ed.capa().efectos[i], campo = t.dataset.campo;
  if (campo === "activo") return poner(t, i, campo, t.checked);
  if (campo) {
    const v = t.value === "" ? null : Math.min(cuadros(), Math.max(1, Math.round(+t.value) || 1)) - 1;
    const [a, b] = campo === "desde" ? [v, e.hasta] : [e.desde, v];
    if (b != null && (a ?? 0) > b) aviso("El primer cuadro va antes que el último.", true, "rango"); else poner(t, i, campo, v);
    t.value = e[campo] == null ? "" : e[campo] + 1;
    return;
  }
  const a = EFECTOS.get(e.tipo).ajustes.find(q => q.clave === t.dataset.ajuste);
  const v = valorBueno(a, a.tipo === "si" ? t.checked : a.tipo === "numero" ? parseFloat(t.value) : t.value);
  poner(t, i, a.clave, v);
  if (a.tipo === "numero") for (const o of tarjeta.querySelectorAll(`[data-ajuste="${a.clave}"]`)) o.value = v;
}
function alPulsar(ev) {
  const boton = ev.target.closest("button[data-a]");
  if (!boton) return;
  const i = +boton.closest(".pi-fx").dataset.i, que = boton.dataset.a, j = que === "sube" ? i - 1 : i + 1;
  ed.cambiar(() => {
    const fx = ed.capa().efectos, [e] = fx.splice(i, 1);
    if (que !== "quita") fx.splice(j, 0, e);
  });
  const mismo = que !== "quita" && $(`#piFx [data-i="${j}"] [data-a=${que}]`);       // el panel se rehízo: el foco sigue al botón
  (mismo && !mismo.disabled ? mismo : que === "quita" ? $("#piFxNuevo") : $(`#piFx [data-i="${j}"] summary`)).focus();
}
function agregar(tipo) {
  const e = nuevoEfecto(tipo);
  abiertos.add(e);
  ed.cambiar(() => ed.capa().efectos.push(e));
  if (EFECTOS.get(tipo).animado && cuadros() === 1) aviso("Este efecto se mueve: agrega más cuadros para verlo completo.");
}
export function iniciarEfectos(editor) {
  ed = editor;
  const zona = $("#piFx"), nuevo = $("#piFxNuevo"), todos = [...EFECTOS.values()];
  const grupo = (t, es) => `<optgroup label="${t}">${es.map(e => `<option value="${e.id}">${esc(e.nombre)}</option>`).join("")}</optgroup>`;
  nuevo.innerHTML = `<option value="">Agregar efecto…</option>${grupo("Fijos", todos.filter(e => !e.animado))}${grupo("Con movimiento", todos.filter(e => e.animado))}`;
  nuevo.onchange = () => { const tipo = nuevo.value; nuevo.value = ""; if (tipo) agregar(tipo); };
  zona.addEventListener("input", alEditar);
  zona.addEventListener("change", alEditar);
  zona.addEventListener("click", alPulsar);
  zona.addEventListener("toggle", ev => {   // las tarjetas que dejó abiertas siguen abiertas al rehacer el panel
    const e = ed.capa().efectos[+ev.target.dataset.i];
    if (e) abiertos[ev.target.open ? "add" : "delete"](e);
  }, true);
  $("#piFijar").onclick = () => { ed.fijarEfectos(); aviso("Los efectos quedaron pintados en la capa."); };
}
