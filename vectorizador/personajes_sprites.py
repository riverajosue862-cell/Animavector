"""Personajes hechos de sprites ya dibujados (sin rig): se muestran y exportan tal cual, sin redibujar ni suavizar.

Cada carpeta `sprites/<nombre>/` es un personaje: `ficha.json` y una tira PNG horizontal por animación.

    {"id": "kitzu_reels", "nombre": "Kitzu (reels)", "celda": [80, 68], "escala": 4, "portada": "reposo",
     "movimientos": [{"nombre": "correr", "titulo": "correr", "categoria": "carrera", "ms": 140, "bucle": true}]}

La tira de un movimiento es `<nombre>.png`; `ms` es lo que dura cada cuadro. Un movimiento que no cabe en la celda del personaje
(porque avanza o abre los brazos) puede llevar la suya: `"celda": [112, 72]`.
"""
from __future__ import annotations

import io
import json
import shutil
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image

from . import limites, pixelart

DIR_SPRITES = Path(__file__).resolve().parent.parent / "sprites"
CATEGORIAS = ("basico", "carrera", "salto", "pase", "recepcion", "esquive", "defensa", "festejo", "jugada")


@dataclass(frozen=True)
class PersonajeSprites:
    id: str
    nombre: str
    carpeta: Path
    celda: tuple[int, int]
    escala: int
    portada: str
    numero: str
    movimientos: dict[str, dict]

    @property
    def origen(self) -> str:
        return f"sprites/{self.carpeta.name}"


def _entero(v, minimo: int, maximo: int) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and minimo <= v <= maximo


def _revisar_celda(celda: object, de: str = "") -> None:
    if not (isinstance(celda, list) and len(celda) == 2 and all(_entero(v, 1, 1024) for v in celda)):
        raise ValueError(f"{de}'celda' debe ser [ancho, alto] en píxeles, por ejemplo [80, 68]")


def _tira(carpeta: Path, nombre: str) -> Image.Image:
    ruta = carpeta / f"{nombre}.png"
    if not ruta.is_file():
        raise ValueError(f"falta la tira {ruta.name}")
    return limites.abrir_imagen(ruta.read_bytes()).convert("RGBA")


def leer(carpeta: str | Path) -> PersonajeSprites:
    """Lee y revisa una carpeta de sprites; dice qué está mal si no sirve."""
    carpeta = Path(carpeta)
    f = json.loads((carpeta / "ficha.json").read_text(encoding="utf-8"))
    id_ = limites.nombre_seguro(f.get("id"), "id del personaje")
    celda, escala = f.get("celda"), f.get("escala", 4)
    _revisar_celda(celda)
    if not _entero(escala, 1, 16):
        raise ValueError("'escala' debe ser un entero de 1 a 16")
    movs = {}
    for m in f.get("movimientos") or []:
        nombre = limites.nombre_seguro(m.get("nombre"), "nombre del movimiento")
        if nombre in movs:
            raise ValueError(f"movimiento repetido: {nombre}")
        if m.get("categoria") not in CATEGORIAS:
            raise ValueError(f"{nombre}: categoría desconocida; usa {', '.join(CATEGORIAS)}")
        if not _entero(m.get("ms"), 20, 10000):
            raise ValueError(f"{nombre}: 'ms' debe ser un entero de 20 a 10000")
        propia = m.get("celda", celda)
        _revisar_celda(propia, f"{nombre}: ")
        w, h = _tira(carpeta, nombre).size
        if h != propia[1] or w % propia[0]:
            raise ValueError(f"{nombre}.png mide {w}×{h} y sus cuadros deben ser de {propia[0]}×{propia[1]}")
        limites.revisar_salida(w * escala, h * escala)
        movs[nombre] = {"nombre": nombre, "titulo": str(m.get("titulo") or nombre), "categoria": m["categoria"],
                        "ms": m["ms"], "bucle": bool(m.get("bucle")), "cuadros": w // propia[0], "celda": tuple(propia)}
    if not movs:
        raise ValueError("la ficha no tiene movimientos")
    portada = f.get("portada") or next(iter(movs))
    if portada not in movs:
        raise ValueError(f"la portada {portada!r} no es uno de sus movimientos")
    return PersonajeSprites(id_, str(f.get("nombre") or id_), carpeta, tuple(celda), escala, portada,
                            str(f.get("numero") or ""), movs)


def disponibles(ocupados=()) -> tuple[dict[str, PersonajeSprites], dict[str, str]]:
    """({id: personaje}, {carpeta: error}). `ocupados`: ids que ya usan las plantillas. Se lee cada vez."""
    buenos, errores = {}, {}
    for ruta in sorted(DIR_SPRITES.glob("*/ficha.json")):
        try:
            pj = leer(ruta.parent)
            if pj.id in buenos or pj.id in ocupados:
                raise ValueError(f"el id {pj.id!r} ya es de otro personaje: cambia uno")
            buenos[pj.id] = pj
        except (OSError, ValueError, AttributeError, TypeError) as e:
            errores[f"sprites/{ruta.parent.name}"] = str(e)
    return buenos, errores


def buscar(id_: object) -> PersonajeSprites | None:
    from . import coreografia                    # aquí: coreografia no necesita este módulo
    return disponibles(coreografia.PERSONAJES)[0].get(str(id_ or ""))


def movimiento(pj: PersonajeSprites, nombre: str) -> dict:
    if nombre not in pj.movimientos:
        raise ValueError(f"{pj.nombre} no tiene el movimiento {nombre!r}. Tiene: {', '.join(pj.movimientos)}")
    return pj.movimientos[nombre]


def cuadros(pj: PersonajeSprites, nombre: str) -> list[Image.Image]:
    m = movimiento(pj, nombre)
    n, (w, h) = m["cuadros"], m["celda"]
    tira = _tira(pj.carpeta, nombre)
    return [tira.crop((i * w, 0, (i + 1) * w, h)) for i in range(n)]


def ampliar(im: Image.Image, k: int) -> Image.Image:
    return im.resize((im.width * k, im.height * k), Image.NEAREST)


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _gif(imgs: list[Image.Image], ms: int) -> bytes:
    """GIF transparente con los colores exactos: Pillow, al reducir por su cuenta, junta los tonos parecidos."""
    pila = np.stack([np.asarray(im) for im in imgs])
    solido = pila[..., 3] >= 128
    colores, indice = np.unique(pila[solido][:, :3], axis=0, return_inverse=True)
    if len(colores) > 255:                       # no cabe en un GIF: ahí sí toca reducir
        return pixelart.png_gif(imgs, [ms] * len(imgs))
    mapa = np.zeros(solido.shape, np.uint8)      # 0 = transparente
    mapa[solido] = indice.reshape(-1) + 1
    paleta = [0, 0, 0, *colores.reshape(-1).tolist()]
    fr = []
    for m in mapa:
        im = Image.fromarray(m)
        im.putpalette(paleta)
        fr.append(im)
    buf = io.BytesIO()
    fr[0].save(buf, "GIF", save_all=True, append_images=fr[1:], duration=ms, loop=0, disposal=2, transparency=0,
               optimize=False)
    return buf.getvalue()


def _apng(imgs: list[Image.Image], ms: int) -> bytes:
    """Con `disposal=0`, como `pixelart.png_apng`: con 2, Pillow se come un cuadro igual al de dos antes (caminar: A B C B)."""
    buf = io.BytesIO()
    imgs[0].save(buf, "PNG", save_all=True, append_images=imgs[1:], duration=ms, loop=0, disposal=0, blend=0)
    return buf.getvalue()


def dibujo(pj: PersonajeSprites) -> bytes:
    """PNG del personaje en reposo (primer cuadro de la portada)."""
    return _png(ampliar(cuadros(pj, pj.portada)[0], pj.escala))


def exportar(pj: PersonajeSprites, nombre: str, destino: Path) -> dict:
    """<destino>/<nombre>/: tira original, hoja ampliada, cuadros, GIF, APNG y anim.json. No cambia ningún píxel."""
    t0 = time.perf_counter()
    m, k = movimiento(pj, nombre), pj.escala
    originales = cuadros(pj, nombre)
    grandes = [ampliar(c, k) for c in originales]
    n, ms, (w, h) = len(grandes), m["ms"], m["celda"]
    c = Path(destino) / nombre
    (c / "cuadros").mkdir(parents=True, exist_ok=True)
    for viejo in (c / "cuadros").glob("cuadro_*.png"):       # de una versión anterior con más cuadros
        viejo.unlink()
    for i, im in enumerate(grandes, 1):
        (c / "cuadros" / f"cuadro_{i:04d}.png").write_bytes(_png(im))
    shutil.copyfile(pj.carpeta / f"{nombre}.png", c / "hoja_nativa.png")
    (c / "hoja.png").write_bytes(_png(ampliar(_tira(pj.carpeta, nombre), k)))
    (c / "animacion.gif").write_bytes(_gif(grandes, ms))
    (c / "animacion.apng").write_bytes(_apng(grandes, ms))
    datos = {"version": 1, "tipo": "sprites", "nombre": nombre, "titulo": m["titulo"], "personaje": pj.id,
             "celda": {"ancho": w, "alto": h}, "escala": k, "cuadros": n, "ms_por_cuadro": ms, "bucle": m["bucle"],
             "hoja_nativa": [{"i": i, "x": i * w, "y": 0, "w": w, "h": h} for i in range(n)]}
    (c / "anim.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"nombre": nombre, "titulo": m["titulo"], "cuadros": n, "fps": round(1000 / ms, 2), "ms": ms,
            "duracion": round(n * ms / 1000, 2), "bucle": m["bucle"], "segundos": round(time.perf_counter() - t0, 2)}


def generar(pj: PersonajeSprites, acciones: list[str], salida: str | Path | None = None) -> dict:
    """Lo que hace la CLI `movimiento` con un personaje de sprites."""
    for a in acciones:                           # antes de escribir nada
        movimiento(pj, a)
    destino = Path(salida) if salida else Path("salida/movimientos") / pj.id
    return {"ok": True, "comando": "movimiento", "personaje": pj.id, "salida": str(destino),
            "movimientos": [exportar(pj, a, destino) for a in acciones]}


def ficha_publica(pj: PersonajeSprites) -> dict:
    """Como lo ve la ventana: con sus propios movimientos, porque no usa la biblioteca."""
    return {"id": pj.id, "nombre": pj.nombre, "plantilla": pj.origen, "numero": pj.numero, "tipo": "sprites",
            "tiene_espalda": False, "faltas": [], "avisos": [], "celda": list(pj.celda), "escala": pj.escala,
            "movimientos": [{**{c: m[c] for c in ("nombre", "titulo", "categoria", "cuadros", "bucle")},
                             "celda": list(m["celda"]), "duracion": round(m["cuadros"] * m["ms"] / 1000, 2), "gira": False}
                            for m in pj.movimientos.values()]}
