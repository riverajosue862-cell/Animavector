"""CLI de referencias de video: descargar, tomas, referencia y biblioteca (v1.4)."""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from vectorizador import video as vd

RAIZ = Path(__file__).resolve().parent


def _opciones(a) -> dict:
    op = {}
    for k in ("fps", "alto", "umbral_escena", "min_duracion", "personas", "margen", "lado",
              "confianza", "colores", "aplanar", "detalle_min", "vectorizar", "clave", "max_cuadros"):
        v = getattr(a, k, None)
        if v is not None and v != "":
            op[k] = v
    if getattr(a, "sin_recorte", False):
        op["recortar"] = False
    return op


def ejecutar(a) -> dict:
    accion = a.accion
    if accion == "info":
        if not a.video:
            raise ValueError("Indica --video")
        return {"ok": True, "comando": "video info", **vd.info(a.video)}
    if accion == "descargar":
        if not a.url:
            raise ValueError("Indica --url")
        return {"ok": True, "comando": "video descargar", **vd.descargar(a.url, a.salida, a.alto or 720)}
    if accion == "tomas":
        if not a.video:
            raise ValueError("Indica --video")
        op = _opciones(a)
        r = vd.detectar_tomas(a.video, float(op.get("umbral_escena", 0.30)),
                              float(op.get("min_duracion", 0.6)))
        return {"ok": True, "comando": "video tomas", **r}
    if accion == "referencia":
        if not a.video:
            raise ValueError("Indica --video")
        if not a.salida:
            raise ValueError("Indica --salida (carpeta de la referencia)")
        op = _opciones(a)
        base = asdict(vd.OpcionesVideo())
        base.update(op)
        tags = [t.strip() for t in (a.tags or "").split(",") if t.strip()]
        r = vd.referencia(a.video, a.salida, inicio=a.inicio or 0.0, fin=a.fin,
                          opciones=base, notas=a.notas or "", tags=tags, forzar=bool(a.forzar))
        return {"ok": True, "comando": "video referencia", **r}
    if accion == "biblioteca":
        man = a.manifiesto or str(RAIZ / "referencias" / "manifiesto.json")
        r = vd.biblioteca(man, a.salida, solo=a.solo, forzar=bool(a.forzar))
        return {"ok": r["ok"], "comando": "video biblioteca", **r}
    raise ValueError(f"Acción desconocida: {accion}")
