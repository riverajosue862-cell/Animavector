// Utilidades sin estado: DOM, avisos, pedidos al servidor y archivos.
export const $ = (s, r = document) => r.querySelector(s);
export const $$ = (s, r = document) => [...r.querySelectorAll(s)];
export const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
export const sinExt = n => String(n || "archivo").replace(/\.[^.]+$/, "");
export const imagenesDe = archivos => [...archivos].filter(f => f.type.startsWith("image/"));

export const SIN_SERVIDOR = "No hay conexión con el servidor: abre Animavector.bat";

// En un grupo de botones, marca el elegido (también para lectores de pantalla).
export function marcarGrupo(botones, elegido) {
  for (const b of botones) {
    const si = typeof elegido === "function" ? elegido(b) : b === elegido;
    b.classList.toggle("activo", si);
    b.setAttribute("aria-pressed", si);
  }
}

// ------------------------------------------------------------------ avisos
// Los avisos normales se van solos; los errores se quedan hasta cerrarlos o resolverse (máximo 3, sin repetir).
// `de` = a qué pertenece el error (una imagen, "zip"…), para poder retirarlo con resuelto(de).
export const resuelto = de => $$("#avisos .error").filter(e => e._de === de).forEach(e => e.remove());
export function aviso(t, error = false, de = null) {
  const caja = $("#avisos");
  if (error) $$(".error", caja).filter(e => e.dataset.t === t).forEach(e => e.remove());
  else $$(".aviso:not(.error)", caja).forEach(e => e.remove());
  const a = document.createElement("div");
  a.className = "aviso" + (error ? " error" : "");
  a.dataset.t = t; a._de = de;
  a.append(Object.assign(document.createElement("span"), { textContent: t }));
  if (error) {
    a.setAttribute("role", "alert");
    const x = Object.assign(document.createElement("button"), { textContent: "✕", title: "Cerrar", onclick: () => a.remove() });
    x.setAttribute("aria-label", "Cerrar aviso");
    a.append(x);
  } else setTimeout(() => a.remove(), 3000);
  caja.append(a);
  $$(".error", caja).slice(0, -3).forEach(e => e.remove());
}

// ------------------------------------------------------------------ servidor
export async function api(ruta, cuerpo, { signal, cabeceras } = {}) {
  let r;
  try {
    r = await fetch(ruta, cuerpo === undefined ? { signal } : {
      method: "POST", headers: { "Content-Type": "application/json", ...cabeceras }, body: JSON.stringify(cuerpo), signal });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new Error(SIN_SERVIDOR);
  }
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).error || msg; } catch {}
    throw Object.assign(new Error(msg), { caducado: r.status === 404 && ruta.startsWith("/api/") });
  }
  return r;
}
export function descargar(blob, nombre) {
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob); a.download = nombre; a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
export const enlace = (id, fmt, txt) => `<a href="/api/exportar?id=${encodeURIComponent(id)}&formato=${fmt}">${txt}</a>`;

// Los enlaces de descarga bajan sin salir de la app: si el resultado caducó, uno normal mostraría el error en su lugar.
export function descargarEnlaces(zona, alFallar) {
  zona.addEventListener("click", async e => {
    const a = e.target.closest('a[href^="/api/exportar"]');
    if (!a) return;
    e.preventDefault();
    const url = a.getAttribute("href");
    try {
      const r = await api(url), blob = await r.blob();
      if (a.target === "_blank") return void window.open(url, "_blank", "noopener");
      const nombre = /filename\*=UTF-8''([^;]+)/.exec(r.headers.get("Content-Disposition") || "");
      descargar(blob, nombre ? decodeURIComponent(nombre[1]) : "descarga");
    } catch (err) { alFallar(err); }
  });
}

// ------------------------------------------------------------------ archivos
export function leer(archivo) {
  return new Promise((ok, mal) => {
    const fr = new FileReader();
    fr.onload = () => {
      const im = new Image();
      im.onload = () => ok({ nombre: archivo.name || "pegada.png", url: fr.result,
        b64: fr.result.split(",")[1], w: im.naturalWidth, h: im.naturalHeight });
      im.onerror = () => mal(new Error(`${archivo.name}: no es una imagen que el navegador pueda abrir`));
      im.src = fr.result;
    };
    fr.onerror = () => mal(fr.error);
    fr.readAsDataURL(archivo);
  });
}
