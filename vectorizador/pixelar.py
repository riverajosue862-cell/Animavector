"""Convierte cualquier imagen en pixel art y ofrece varias versiones para elegir.

`candidatos(datos, colores=16)` devuelve la rejilla que ya traía la imagen (si parece pixel art agrandado, aunque sus celdas no
midan un número entero, como el que dibujan las IA) y versiones nuevas a varios tamaños. Cada celda toma el color que más la
ocupa, no el promedio: así los bordes quedan limpios y no aparecen tonos intermedios.
"""
from __future__ import annotations

import io

import cv2
import numpy as np
from PIL import Image

from . import avance, limites

LADOS = (32, 48, 64, 96, 128)
LADO_TRABAJO = 1024            # más grande no mejora un sprite de 128 px
MAX_REJILLA = 512              # lado mayor de lo que acepta el editor


def _oklab(rgb: np.ndarray) -> np.ndarray:
    c = rgb.astype(np.float32) / 255
    c = np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)
    lms = np.cbrt(c @ np.array([[0.4122214708, 0.2119034982, 0.0883024619], [0.5363325363, 0.6806995451, 0.2817188376],
                                [0.0514459929, 0.1073969566, 0.6299787005]], np.float32))
    return (lms @ np.array([[0.2104542553, 1.9779984951, 0.0259040371], [0.7936177850, -2.4285922050, 0.7827717662],
                            [-0.0040720468, 0.4505937099, -0.8086757660]], np.float32)).astype(np.float32)


def _cercanos(lab: np.ndarray, paleta_lab: np.ndarray) -> np.ndarray:
    """Índice del color de la paleta más parecido para cada fila."""
    mejor, dist = np.zeros(len(lab), np.int32), np.full(len(lab), np.inf, np.float32)
    for i, p in enumerate(paleta_lab):
        d = ((lab - p) ** 2).sum(1)
        m = d < dist
        mejor[m], dist[m] = i, d[m]
    return mejor


def _distintos(rgb: np.ndarray) -> np.ndarray:
    """Los colores que hay, sin repetir."""
    r, g, b = (rgb[:, i].astype(np.uint32) for i in range(3))
    k = np.unique(r << 16 | g << 8 | b)
    return np.column_stack([k >> 16, k >> 8 & 255, k & 255]).astype(np.uint8)


def _paleta(rgb: np.ndarray, n: int) -> np.ndarray:
    """Hasta n colores de la imagen (k-means en OKLab, siempre el mismo resultado). Cada uno es un color que existe en ella."""
    unicos = _distintos(rgb)
    if len(unicos) <= n:
        return unicos
    azar = np.random.default_rng(0)
    muestra = rgb if len(rgb) <= 20000 else rgb[azar.choice(len(rgb), 20000, replace=False)]
    lab = _oklab(muestra)
    cv2.setRNGSeed(1)
    _, et, centros = cv2.kmeans(lab, n, None, (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1e-4), 2,
                                cv2.KMEANS_PP_CENTERS)
    et, out = et.ravel(), []
    for i in range(n):
        m = np.flatnonzero(et == i)
        if len(m):
            out.append(muestra[m[((lab[m] - centros[i]) ** 2).sum(1).argmin()]])
    return _distintos(np.array(out, np.uint8))


def _fondo_liso(rgba: np.ndarray, tol: int = 24) -> np.ndarray:
    """Vuelve transparente el fondo liso unido a la orilla. Sin fondo liso, no toca nada."""
    if (rgba[..., 3] < 128).mean() > 0.02:
        return rgba
    orilla = np.concatenate([rgba[0], rgba[-1], rgba[:, 0], rgba[:, -1]])[:, :3].astype(np.int16)
    color = np.median(orilla, axis=0)
    if (np.abs(orilla - color).max(1) <= tol).mean() < 0.7:
        return rgba
    igual = (np.abs(rgba[..., :3].astype(np.int16) - color).max(2) <= tol).astype(np.uint8)
    _, et = cv2.connectedComponents(igual, connectivity=4)
    de_orilla = np.unique(np.concatenate([et[0], et[-1], et[:, 0], et[:, -1]]))
    r = rgba.copy()
    r[np.isin(et, de_orilla[de_orilla > 0])] = 0
    return r


# ------------------------------------------------------------------ rejilla que ya trae la imagen
def _perfiles(rgba: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Cuánto cambia el dibujo al pasar de cada columna (y de cada fila) a la siguiente. Lo suave (degradados, ruido) no cuenta."""
    a = rgba.astype(np.int16)
    a[..., :3] = a[..., :3] * a[..., 3:].astype(np.int32) // 255
    dx, dy = (np.abs(np.diff(a, axis=e)).sum(2, dtype=np.int32) for e in (1, 0))
    return _picos(np.where(dx > 40, dx, 0).mean(0)), _picos(np.where(dy > 40, dy, 0).mean(1))


def _picos(p: np.ndarray) -> np.ndarray:
    """Solo lo más alto de cada borde: uno borroso ocupa varios píxeles, pero su línea es una."""
    q = np.concatenate([[0], p, [0]])
    return np.where((p >= q[:-2]) & (p > q[2:]), p, 0)


def _centro(p: np.ndarray, largo: float) -> np.ndarray:
    """Tramo de ese largo donde está el dibujo."""
    if largo >= len(p):
        return p
    medio = int(np.searchsorted(np.cumsum(p), p.sum() / 2))
    i = max(0, min(len(p) - int(largo), medio - int(largo) // 2))
    return p[i:i + int(largo)]


def _peine(p: np.ndarray, paso: float) -> tuple[float, float]:
    """(qué parte de los cambios cae sobre líneas separadas `paso`, desfase de esas líneas)."""
    n = max(4, round(paso * 4))                                  # cuartos de píxel: todos los desfases de una vez
    casilla = (np.arange(1, len(p) + 1) % paso * (n / paso)).astype(int) % n
    h = np.bincount(casilla, p, n)
    k = min(6, n - 2)                                            # una línea abarca 1 px, más el redondeo
    suma = np.cumsum(np.concatenate([[0], h, h[:k]]))
    v = suma[k:k + n] - suma[:n]
    i = int(v.argmax())
    return float(v[i]) / max(float(p.sum()), 1e-9), (i + k / 2) * paso / n % paso


def detectar_rejilla(rgba: np.ndarray) -> tuple[float, float, float] | None:
    """(tamaño de celda, desfase x, desfase y) si la imagen es pixel art agrandado; None si no."""
    px, py = _perfiles(rgba)
    largo = max(len(px), len(py))
    tope = min(64, min(len(px), len(py)) / 8)
    if tope < 2 or px.sum() + py.sum() < 1e-3:
        return None

    def nota(s: float, ventana: float = 1e9) -> float:
        # lo que caería ahí por casualidad se descuenta: 0 = al azar, 1 = todos los cambios sobre la rejilla
        n = max(4, round(s * 4))
        azar = min(6, n - 2) / n
        return (min(_peine(_centro(p, ventana), s)[0] for p in (px, py)) - azar) / (1 - azar)
    # primero con 20 celdas del centro: de un paso al siguiente la última línea se mueve medio píxel, así no se salta ninguno
    pasos = np.arange(2, tope, 0.025)
    notas = np.array([nota(s, 20 * s) for s in pasos])
    if not len(notas) or notas.max() < 0.4:
        return None
    # una rejilla de 8 también encaja en parte con pasos de 4: gana la celda más grande que explica casi todo
    s = pasos[np.flatnonzero(notas >= notas.max() * 0.9)[-1]]
    # y luego con la imagen entera
    cerca = s * (1 + np.arange(-0.01, 0.01, 0.4 / largo))
    cerca = cerca[cerca >= 2] if s > 2 else np.array([2.0])
    finas = np.array([nota(v) for v in cerca])
    if finas.max() < 0.45:
        return None
    s = float(cerca[finas >= finas.max() - 1e-6].mean())
    return s, _peine(px, s)[1], _peine(py, s)[1]


def _cortes(largo: int, paso: float, fase: float) -> np.ndarray:
    c = np.rint(np.arange(fase, largo + paso, paso)).astype(int)
    c = c[(c > 0) & (c < largo)]
    c = np.concatenate([[0], c, [largo]])
    # una orilla mucho más angosta que una celda es un recorte de la imagen, no una celda
    if len(c) > 3 and c[1] - c[0] < paso * 0.4:
        c = c[1:]
    if len(c) > 3 and c[-1] - c[-2] < paso * 0.4:
        c = c[:-1]
    return c


# ------------------------------------------------------------------ a celdas
def _por_mayoria(et: np.ndarray, n: int, ys: np.ndarray, xs: np.ndarray) -> np.ndarray:
    """Etiqueta que más ocupa cada celda [ys[i], ys[i+1]) × [xs[j], xs[j+1])."""
    votos = np.empty((n, len(ys) - 1, len(xs) - 1), np.int64)
    for k in range(n):
        suma = cv2.integral((et == k).astype(np.uint8))
        a = suma[np.ix_(ys, xs)]
        votos[k] = a[1:, 1:] - a[:-1, 1:] - a[1:, :-1] + a[:-1, :-1]
    return votos.argmax(0)


def _etiquetar(rgba: np.ndarray, paleta: np.ndarray) -> np.ndarray:
    """0 = transparente; 1 + i = color i de la paleta."""
    visible = rgba[..., 3] >= 128
    et = np.zeros(visible.shape, np.int32)
    if visible.any():
        et[visible] = 1 + _cercanos(_oklab(rgba[visible][:, :3]), _oklab(paleta))
    return et


def _reducir(et: np.ndarray, paleta: np.ndarray, ys: np.ndarray, xs: np.ndarray) -> np.ndarray:
    colores = np.zeros((len(paleta) + 1, 4), np.uint8)
    colores[1:, :3], colores[1:, 3] = paleta, 255
    return colores[_por_mayoria(et, len(colores), ys, xs)]


def _png(a: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(a, "RGBA").save(buf, "PNG")
    return buf.getvalue()


def candidatos(datos: bytes, colores: int = 16, paleta: list[str] | None = None, quitar_fondo: bool = False,
               lados: tuple[int, ...] = LADOS) -> list[dict]:
    """[{titulo, ancho, alto, colores, png}]. `colores` 2-64; `paleta` (lista de #rrggbb) obliga a usar esos colores."""
    colores = max(2, min(64, int(colores or 16)))
    img = limites.abrir_imagen(datos).convert("RGBA")
    if max(img.size) > LADO_TRABAJO * 2:
        img.thumbnail((LADO_TRABAJO * 2,) * 2, Image.LANCZOS)
    entera = np.array(img)
    if quitar_fondo:
        entera = _fondo_liso(entera)
    if not (entera[..., 3] >= 128).any():
        raise ValueError("La imagen está vacía: no hay nada visible que convertir.")
    fija = None
    if paleta:
        try:
            fija = np.array([[int(c.strip().lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)] for c in paleta], np.uint8)
        except (ValueError, AttributeError):
            raise ValueError("La paleta debe ser una lista de colores #rrggbb.") from None

    def pal(a: np.ndarray) -> np.ndarray:
        return fija if fija is not None else _paleta(a[a[..., 3] >= 128][:, :3], colores)
    salida = []

    def agregar(titulo: str, a: np.ndarray):
        v = a[a[..., 3] > 0]
        if len(v):
            salida.append({"titulo": titulo, "ancho": a.shape[1], "alto": a.shape[0], "colores": len(_distintos(v[:, :3])), "png": _png(a)})

    avance.marcar("Buscando la rejilla")
    r = detectar_rejilla(entera)
    if r:
        s, fx, fy = r
        ys, xs = _cortes(entera.shape[0], s, fy), _cortes(entera.shape[1], s, fx)
        if max(len(ys), len(xs)) - 1 <= MAX_REJILLA:
            suya = pal(entera)
            agregar(f"Rejilla original (celdas de {s:.3g} px)", _reducir(_etiquetar(entera, suya), suya, ys, xs))
    chica = entera
    if max(chica.shape[:2]) > LADO_TRABAJO:
        k = LADO_TRABAJO / max(chica.shape[:2])
        chica = cv2.resize(chica, None, fx=k, fy=k, interpolation=cv2.INTER_AREA)
    p = pal(chica)
    et = _etiquetar(chica, p)
    alto, ancho = chica.shape[:2]
    for lado in avance.recorrer([n for n in lados if n < max(alto, ancho)], "Convirtiendo a pixel art"):
        k = lado / max(alto, ancho)
        w, h = max(1, round(ancho * k)), max(1, round(alto * k))
        agregar(f"{lado} px", _reducir(et, p, np.rint(np.linspace(0, alto, h + 1)).astype(int),
                                       np.rint(np.linspace(0, ancho, w + 1)).astype(int)))
    if not salida:                                               # ya es más chica que cualquier tamaño: solo se ajusta la paleta
        agregar("Mismo tamaño", _reducir(et, p, np.arange(alto + 1), np.arange(ancho + 1)))
    return salida
