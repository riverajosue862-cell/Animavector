// Estado compartido de la sección Vectorizar y datos del servidor (/api/info).
export const E = { info: null, items: [], actual: -1, vista: "lado", herramienta: "mover" };
export const it = () => E.items[E.actual];
