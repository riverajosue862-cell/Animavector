"""Autoajuste: prueba variantes de opciones, mide cada una y elige la mejor.

El criterio es el puntaje del medidor menos un castigo por nodos de más (respecto a la
variante base) y por astillas: así no gana un SVG 3 veces más pesado por medio punto.
"""
from __future__ import annotations

import math
import os
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait

from . import avance, limites, medir, motor


def penalizado(m: dict, nodos_ref: int) -> float:
    exceso = max(0.0, math.log2(max(1, m["nodos"]) / max(1, nodos_ref)))
    return m["puntaje"] - 4 * exceso - min(6, 0.15 * m["astillas"])


def correr(datos: bytes, opciones: dict) -> dict:
    t = time.perf_counter()
    r = motor.vectorizar(datos, opciones)
    svg = r.svg()
    return {"opciones": opciones, "metricas": medir.evaluar(datos, svg), "svg": svg,
            "segundos": round(time.perf_counter() - t, 1), "colores": [c.color for c in r.capas]}


def candidatos(base: dict, ancho: int, alto: int) -> list[tuple[str, dict]]:
    v = [("base", {}),
         ("aplanar", {"aplanar": 8}),
         ("esquinas", {"suavizado": 0.7}),
         ("curvas", {"suavizado": 1.25}),
         ("menos_astillas", {"detalle_min": max(30, int(base.get("detalle_min", 8)) * 4)}),
         ("sin_mediana", {"desenfoque": 0})]
    if max(ancho, alto) < 900:
        v.append(("sobremuestreo4", {"escala": 4}))
    if base.get("modo", "capas") == "capas" and not base.get("paleta"):
        v.append(("colores_auto", {"colores": 0}))
    return [(n, {**base, **cambio}) for n, cambio in v]


def autoajustar(datos: bytes, base: dict, trabajadores: int | None = None, aviso=None) -> dict:
    """Devuelve {"ganador", "resultados": {nombre: correr(...)}, "orden": [...], "ajustado": {...}}.

    `aviso(texto)` se llama al terminar cada variante (para mostrar avance).
    """
    img = motor.cargar(datos)
    cands = candidatos(base, img.width, img.height)
    res: dict[str, dict] = {}
    fallo = None
    pool = ProcessPoolExecutor(max_workers=trabajadores or min(4, os.cpu_count() or 2))
    try:
        futs = {n: pool.submit(correr, datos, o) for n, o in cands}
        faltan = set(futs.values())
        while faltan:                      # espera a ratos cortos: así se puede cancelar a media variante
            avance.marcar("Probando variantes", len(futs) - len(faltan), len(futs) + 1)
            faltan = wait(faltan, timeout=0.5, return_when=FIRST_COMPLETED)[1]
        for n, f in futs.items():
            try:
                res[n] = f.result()
                if aviso:
                    aviso(f"{n}: {res[n]['metricas']['puntaje']}")
            except Exception as e:  # una variante rota no tumba las demás
                if n == "base":
                    fallo = e
                if aviso:
                    aviso(f"{n}: falló ({e})")
    except avance.Cancelado:
        vivos = list((getattr(pool, "_processes", None) or {}).values())
        if vivos:
            motor._matar(*vivos)                    # con sus hijos: si no, su vtracer seguiría trabajando huérfano
        if hasattr(pool, "terminate_workers"):      # Python 3.14: corta también las variantes que ya empezaron
            pool.terminate_workers()
        raise
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    if "base" not in res:
        if isinstance(fallo, (limites.TiempoAgotado, ValueError)):      # conserva el motivo y su tipo
            raise fallo
        raise RuntimeError(f"La variante base falló: {fallo or 'revisa la imagen u opciones'}")
    ref = res["base"]["metricas"]["nodos"]
    puntos = lambda n: penalizado(res[n]["metricas"], ref)
    orden = sorted(res, key=lambda n: -puntos(n))
    # Segunda ronda: combinar los dos mejores cambios si ambos superaron a la base.
    mejores = [n for n in orden if n != "base" and puntos(n) > puntos("base")][:2]
    if len(mejores) == 2:
        avance.marcar("Combinando las dos mejores")
        combo = {**res[mejores[0]]["opciones"],
                 **{k: v for k, v in res[mejores[1]]["opciones"].items() if base.get(k) != v}}
        try:
            res["combo"] = correr(datos, combo)
            orden = sorted(res, key=lambda n: -puntos(n))
        except avance.Cancelado:
            raise
        except Exception as e:
            if aviso:
                aviso(f"combo: falló ({e})")
    return {"ganador": orden[0], "resultados": res, "orden": orden,
            "ajustado": {n: round(puntos(n), 1) for n in orden}}
