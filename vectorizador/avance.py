"""Avance y cancelación de los trabajos largos.

El motor llama a `marcar` en sus bucles lentos. Si nadie escucha (CLI, MCP, pruebas) no hace nada; el servidor escucha
con `escuchar(funcion)` para enseñar el avance y puede cortar el trabajo lanzando `Cancelado` desde esa función.

El oyente es por hilo: dos trabajos a la vez no se mezclan. Los procesos hijos no informan.
"""
from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Callable, Iterable, Iterator

_hilo = threading.local()


class Cancelado(Exception):
    """Quien pidió el trabajo ya no lo quiere. No hereda de RuntimeError ni de OSError: el motor atrapa esos para
    reintentar de otra forma, y un trabajo cancelado no debe reintentarse."""


@contextmanager
def escuchar(funcion: Callable[[str | None, int, int], None]) -> Iterator[None]:
    """Mientras dure el bloque, `funcion(texto, hecho, total)` recibe el avance de este hilo."""
    previo = getattr(_hilo, "oyente", None)
    _hilo.oyente = funcion
    try:
        yield
    finally:
        _hilo.oyente = previo


def marcar(texto: str | None = None, hecho: int = 0, total: int = 0) -> None:
    """Informa en qué va el trabajo. `texto=None` conserva el anterior; `total=0` = no se sabe cuánto falta."""
    oyente = getattr(_hilo, "oyente", None)
    if oyente is not None:
        oyente(texto, hecho, total)


def silencio():
    """Para un paso interno que tiene sus propias marcas: no pisa el avance del trabajo que lo contiene."""
    return escuchar(lambda *_: None)


def recorrer(cosas: Iterable, texto: str | None = None) -> Iterator:
    """Itera `cosas` marcando cuántas van."""
    cosas = list(cosas)
    for i, x in enumerate(cosas):
        marcar(texto, i, len(cosas))
        yield x
    marcar(texto, len(cosas), len(cosas))
