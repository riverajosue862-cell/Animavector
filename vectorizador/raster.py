"""Rasterizado SVG -> PNG con resvg en un grupo de procesos reutilizable.

`resvg_py` no suelta el GIL: con hilos (lo que hacía `animar_rig` hasta v1.5) los cuadros se rasterizan de uno
en uno (medido: 24 cuadros de Kitzu a 400x540, 1.63 s secuencial vs 1.69 s con 4 hilos vs ~0.6 s con procesos ya
abiertos). El grupo se crea la primera vez que se pide un lote grande y se reutiliza hasta que el programa
termina. Si los procesos no pueden arrancar (p. ej. `py -c` o un `__main__` sin guardia) se cae a secuencial.

Variable de entorno `ANIMAVECTOR_PROCESOS`: `1` lo desactiva; `N` fija el número de procesos.
El resultado es idéntico byte a byte al render secuencial.
"""
from __future__ import annotations

import atexit
import os
import pickle
import threading
from concurrent.futures import ProcessPoolExecutor
from concurrent.futures.process import BrokenProcessPool

from . import avance

MIN_LOTE = 6               # con menos cuadros no compensa repartir
_GRUPO: ProcessPoolExecutor | None = None
_ROTO = False
_CANDADO = threading.Lock()   # el servidor puede pedir dos lotes a la vez


def _render(trabajo: tuple[str, int, int, str]) -> bytes:
    svg, ancho, alto, fondo = trabajo
    import resvg_py
    kw = {"svg_string": svg, "width": int(ancho), "height": int(alto)}
    if fondo:
        kw["background"] = fondo
    return bytes(resvg_py.svg_to_bytes(**kw))


def procesos() -> int:
    v = os.environ.get("ANIMAVECTOR_PROCESOS", "").strip()
    if v.isdigit():
        return max(1, int(v))
    return max(1, min(6, (os.cpu_count() or 2) - 2))


def _cerrar() -> None:
    global _GRUPO
    if _GRUPO is not None:
        _GRUPO.shutdown(wait=False, cancel_futures=True)
        _GRUPO = None


def _grupo() -> ProcessPoolExecutor:
    global _GRUPO
    with _CANDADO:
        if _GRUPO is None:
            _GRUPO = ProcessPoolExecutor(max_workers=procesos())
            atexit.register(_cerrar)
        return _GRUPO


def rasterizar(trabajos: list[tuple[str, int, int, str]]) -> list[bytes]:
    """[(svg, ancho, alto, fondo)] -> PNG en el mismo orden (en paralelo si el lote es grande)."""
    global _ROTO
    trabajos = list(trabajos)
    if len(trabajos) < MIN_LOTE or _ROTO or procesos() <= 1:
        return [_render(t) for t in avance.recorrer(trabajos)]
    try:
        hechos, salida = _grupo().map(_render, trabajos, chunksize=max(1, len(trabajos) // (3 * procesos()))), []
        try:
            avance.marcar(None, 0, len(trabajos))
            for png in hechos:
                salida.append(png)
                avance.marcar(None, len(salida), len(trabajos))
        finally:
            hechos.close()             # si se cancela, los cuadros que aún no empiezan ya no se dibujan
        return salida
    except (BrokenProcessPool, OSError, RuntimeError, pickle.PicklingError):
        _ROTO = True
        _cerrar()
        return [_render(t) for t in avance.recorrer(trabajos)]
