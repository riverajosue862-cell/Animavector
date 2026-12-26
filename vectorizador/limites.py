"""Topes de tamaño y tiempo, y nombres de carpeta seguros.

Evitan que una imagen o animación desmedida agote la memoria y que un trabajo colgado bloquee a los demás.
Cada tope se puede cambiar con su variable de entorno (número entero mayor que 0).
"""
from __future__ import annotations

import io
import os
import re

from PIL import Image, UnidentifiedImageError


class LimiteExcedido(ValueError):
    """El pedido supera un tope de tamaño."""


class TiempoAgotado(RuntimeError):
    """Un proceso externo tardó más de lo permitido."""


def _tope(variable: str, defecto: int) -> int:
    v = os.environ.get(variable, "").strip()
    return int(v) if v.isdigit() and int(v) > 0 else defecto


MAX_CUADROS = _tope("ANIMAVECTOR_MAX_CUADROS", 600)            # por animación
MAX_MPX_ENTRADA = _tope("ANIMAVECTOR_MAX_MPX_ENTRADA", 120)    # megapíxeles de una imagen de entrada
MAX_MPX_SALIDA = _tope("ANIMAVECTOR_MAX_MPX_SALIDA", 300)      # megapíxeles sumando todos los cuadros (~1.2 GB)
VTRACER_SEG = _tope("ANIMAVECTOR_VTRACER_SEG", 120)            # segundos por conversión de vtracer


def revisar_cuadros(n: int) -> None:
    if n > MAX_CUADROS:
        raise LimiteExcedido(f"Son {n} cuadros y el máximo es {MAX_CUADROS}: baja la duración o los FPS "
                             "(o cambia ANIMAVECTOR_MAX_CUADROS).")


def revisar_salida(ancho: float, alto: float, cuadros: int = 1) -> None:
    """Tope de cuadros y de píxeles totales que se tendrán en memoria a la vez."""
    revisar_cuadros(cuadros)
    if ancho * alto * cuadros > MAX_MPX_SALIDA * 1_000_000:
        que = f"{cuadros} cuadros de " if cuadros > 1 else ""
        raise LimiteExcedido(f"La salida sería de {que}{ancho:.0f}×{alto:.0f} px y el máximo es {MAX_MPX_SALIDA} "
                             "megapíxeles en total: baja la escala, el tamaño o la duración "
                             "(o cambia ANIMAVECTOR_MAX_MPX_SALIDA).")


def abrir_imagen(datos: bytes) -> Image.Image:
    """Image.open que revisa el tamaño antes de descomprimir (abrir solo lee la cabecera)."""
    try:
        img = Image.open(io.BytesIO(datos))
        mpx = img.width * img.height / 1_000_000
    except Image.DecompressionBombError:
        mpx = float("inf")
    except UnidentifiedImageError:
        raise ValueError("No pude abrir esa imagen (usa PNG, JPG, WebP, BMP o GIF).") from None
    if mpx > MAX_MPX_ENTRADA:
        raise LimiteExcedido(f"La imagen es demasiado grande: el máximo es {MAX_MPX_ENTRADA} megapíxeles. Redúcela "
                             "antes (o cambia ANIMAVECTOR_MAX_MPX_ENTRADA).")
    return img


_RESERVADOS = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(10)), *(f"lpt{i}" for i in range(10))}


def nombre_seguro(nombre: object, que: str = "nombre") -> str:
    """Valida un nombre que se usará como UNA carpeta: sin rutas, unidades ni nombres reservados de Windows."""
    s = str(nombre if nombre is not None else "").strip()
    if (not s or len(s) > 200 or re.search(r'[<>:"/\\|?*\x00-\x1f]', s) or s.endswith(".")
            or s.split(".")[0].strip().lower() in _RESERVADOS):
        raise ValueError(f"{que.capitalize()} inválido para una carpeta: {s[:80]!r}. Usa letras, números, espacios, "
                         "guiones o puntos, sin rutas.")
    return s
