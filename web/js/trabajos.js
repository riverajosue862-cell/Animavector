// Trabajos largos: avance real (se pregunta al servidor) y cancelar (cerrar el pedido corta el trabajo allá).
import { $, api } from "./util.js";

export class Cancelado extends Error {
  constructor() { super("Cancelado"); }
}
// Chrome abre 6 conexiones por sitio. Con 3 trabajos a la vez queda lugar para el avance y las descargas (el servidor corre 2).
const MAX_A_LA_VEZ = 3, fila = [];
let abiertos = 0;
function turno(senal) {
  if (abiertos < MAX_A_LA_VEZ) { abiertos++; return Promise.resolve(); }
  return new Promise((ok, mal) => {
    fila.push(ok);
    senal.addEventListener("abort", () => {
      const i = fila.indexOf(ok);
      if (i >= 0) { fila.splice(i, 1); mal(new Cancelado()); }
    });
  });
}
function soltarTurno() { const sigue = fila.shift(); if (sigue) sigue(); else abiertos--; }
const pausa = ms => new Promise(ok => setTimeout(ok, ms));

// Devuelve { promesa, cancelar }. `leer` convierte la respuesta; `alAvanzar` recibe {estado, texto, hecho, total, segundos}.
export function trabajo(ruta, cuerpo, { alAvanzar, leer = r => r.json() } = {}) {
  const control = new AbortController();
  const id = crypto.randomUUID?.() ?? `t-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  let vivo = true;
  const preguntar = async () => {
    await pausa(300);                    // los trabajos cortos ni preguntan
    while (vivo) {
      try {
        const a = await (await fetch(`/api/avance?id=${id}`, { signal: control.signal })).json();
        if (vivo && a.estado !== "desconocido") alAvanzar?.(a);
      } catch {}
      await pausa(500);
    }
  };
  const promesa = (async () => {
    let conTurno = false;
    try {
      const espera = turno(control.signal);
      if (fila.length) setTimeout(() => { if (vivo && !conTurno) alAvanzar?.({ estado: "espera", texto: "En la fila: hay otros trabajos en curso" }); });
      await espera; conTurno = true;
      preguntar();
      return await leer(await api(ruta, cuerpo, { signal: control.signal, cabeceras: { "X-Trabajo": id } }));
    } catch (e) {
      throw control.signal.aborted ? new Cancelado() : e;
    } finally { vivo = false; if (conTurno) soltarTurno(); }
  })();
  return { promesa, cancelar: () => control.abort() };
}

// Velo sobre una zona. `alQuitar` dice a dónde va el foco si estaba en su botón. Devuelve pintar(estado): null lo quita; {texto, hecho, total, segundos} lo enseña.
export function crearVelo(el, alCancelar, alQuitar) {
  el.classList.add("ocupado");
  el.innerHTML = `<div><span class="giro"></span><span class="velo-txt" role="status"></span>
    <span class="velo-num"></span><button type="button" title="Cancelar (Esc)">Cancelar</button><progress hidden></progress></div>`;
  const txt = $(".velo-txt", el), num = $(".velo-num", el), barra = $("progress", el), boton = $("button", el);
  boton.onclick = alCancelar;
  return t => {
    const foco = !t && document.activeElement === boton;
    el.classList.toggle("si", !!t);
    if (foco) alQuitar?.()?.focus({ preventScroll: true });
    if (!t) { txt.textContent = num.textContent = ""; barra.hidden = true; return; }
    if (txt.textContent !== t.texto) txt.textContent = t.texto;
    const cuenta = t.total > 1;
    num.textContent = [cuenta ? `${Math.min(t.hecho, t.total)} de ${t.total}` : "", t.segundos >= 3 ? `${Math.round(t.segundos)} s` : ""]
      .filter(Boolean).join(" · ");
    barra.hidden = !cuenta;
    if (cuenta) { barra.max = t.total; barra.value = t.hecho; barra.setAttribute("aria-label", t.texto); }
  };
}
