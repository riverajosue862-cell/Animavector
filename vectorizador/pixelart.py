"""Motor pixel art: vectoriza respetando la cuadrícula y arma animaciones de sprites.

Reglas del modo pixel:
  - Sin curvas ni antialias: contornos rectilíneos sobre la rejilla nativa (solo M/H/V/Z).
  - Paleta exacta: colores únicos de la imagen o la paleta dada.
  - Escalar un sprite = viewBox en píxeles art y width/height × escala (cuadrados nítidos).
  - Animación: frames sueltos, GIF o hoja de sprites -> sprite sheet PNG, GIF, APNG y SVG animado.
"""
from __future__ import annotations

import io
import math
from dataclasses import asdict, dataclass
from typing import Iterable

import cv2
import numpy as np
from PIL import Image, ImageSequence

from . import geometria as g
from . import avance, limites, motor


@dataclass
class OpcionesPixel:
    px: int = 0                  # 0 = detectar; si no, tamaño del píxel art en px de la imagen
    paleta: str = ""             # "#fff,#111": paleta exacta; ignora `colores`
    colores: int = 0             # 0 = todos los únicos; >0 = cuantizar a N
    tolerancia: int = 0          # fusiona colores con distancia RGB máx <= tolerancia
    escala: int = 1              # px de salida por píxel art (viewBox queda en píxeles art)
    quitar_fondo: bool = False   # transparenta el color plano conectado a los bordes
    tolerancia_fondo: int = 8
    alfa_umbral: int = 128       # alfa mínimo para considerar opaco un bloque

    @classmethod
    def desde_dict(cls, d: dict | None) -> "OpcionesPixel":
        o = cls()
        for k, v in (d or {}).items():
            if hasattr(o, k) and v is not None and v != "":
                tipo = type(getattr(o, k))
                if tipo is bool:
                    v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "si", "sí", "on")
                setattr(o, k, tipo(v))
        o.px = max(0, min(512, o.px))
        o.colores = max(0, min(256, o.colores))
        o.tolerancia = max(0, min(255, o.tolerancia))
        o.escala = max(1, min(64, o.escala))
        o.tolerancia_fondo = max(0, min(255, o.tolerancia_fondo))
        o.alfa_umbral = max(0, min(255, o.alfa_umbral))
        return o


# ------------------------------------------------------------------ rejilla
def _bordes_cambio(rgba: np.ndarray, umbral: int = 24):
    """Máscaras de cambio horizontal (h, w-1) y vertical (h-1, w) entre píxeles visibles."""
    rgb = rgba[..., :3].astype(np.int16)
    vis = rgba[..., 3] >= 128
    dh = (np.abs(np.diff(rgb, axis=1)).max(axis=2) > umbral) & vis[:, 1:] & vis[:, :-1]
    dv = (np.abs(np.diff(rgb, axis=0)).max(axis=2) > umbral) & vis[1:, :] & vis[:-1, :]
    return dh, dv


def _bloques_uniformes(rgba: np.ndarray, k: int, tol: int = 28) -> float:
    """Fracción de bloques k×k uniformes: o transparentes del todo, o todos opacos y de un solo color (dif <= tol)."""
    h, w = rgba.shape[:2]
    h2, w2 = (h // k) * k, (w // k) * k
    if h2 == 0 or w2 == 0:
        return 0.0
    r = rgba[:h2, :w2]
    b = r.reshape(h2 // k, k, w2 // k, k, 4)
    vis = b[..., 3] >= 128                              # (H, k, W, k)
    hay = vis.any(axis=(1, 3))                          # (H, W)
    rgb = b[..., :3].astype(np.int16)
    mx = np.where(vis[..., None], rgb, -1).max(axis=(1, 3))     # (H, W, 3)
    mn = np.where(vis[..., None], rgb, 256).min(axis=(1, 3))
    dif = np.where(hay, (mx - mn).max(axis=2), 0)               # solo píxeles visibles
    return float((dif <= tol).mean())


def detectar_px(rgba: np.ndarray) -> int:
    """Tamaño del píxel art en px de la imagen (1 si no hay rejilla/escalado)."""
    h, w = rgba.shape[:2]
    if min(h, w) < 4:
        return 1
    dh, dv = _bordes_cambio(rgba)
    if dh.sum() + dv.sum() < max(4, (h * w) * 0.00004):
        return 1
    xs = (np.where(dh)[1] + 1)  # borde entre x y x+1 -> posición x+1
    ys = (np.where(dv)[0] + 1)
    max_k = max(2, min(h, w) // 4)
    # primero los candidatos más probables: divisores de dimensiones y potencias de 2
    candidatos = list(range(2, max_k + 1))[::-1]
    for k in candidatos:
        if len(xs) and (xs % k != 0).mean() > 0.02:
            continue
        if len(ys) and (ys % k != 0).mean() > 0.02:
            continue
        if _bloques_uniformes(rgba, k) >= 0.985:
            return k
    return 1


def a_rejilla(rgba: np.ndarray, px: int, alfa_umbral: int = 128) -> np.ndarray:
    """RGBA (h, w, 4) -> rejilla RGBA (h//px, w//px, 4) con la mediana de cada bloque."""
    if px <= 1:
        r = rgba.copy()
        r[r[..., 3] < alfa_umbral, 3] = 0
        r[r[..., 3] > 0, 3] = 255
        return r
    h, w = rgba.shape[:2]
    hp, wp = h // px, w // px
    # Reordenar bloques (hp, wp, px*px, 4) en uint8 y usar partition O(N) en vez de float32 median.
    b = rgba[:hp * px, :wp * px].reshape(hp, px, wp, px, 4).transpose(0, 2, 1, 3, 4).reshape(hp, wp, px * px, 4)
    n = px * px
    k = n // 2
    if n % 2 == 1:
        med = np.partition(b, k, axis=2)[:, :, k, :]
        rgb = med[..., :3]
        alfa = med[..., 3] >= alfa_umbral
    else:
        part = np.partition(b, (k - 1, k), axis=2)
        lo = part[:, :, k - 1, :].astype(np.uint16)
        hi = part[:, :, k, :].astype(np.uint16)
        s = lo + hi
        # Redondeo al par (np.rint) equivalente a np.median sobre enteros.
        half = (s >> 1) + ((s & 1) & ((s >> 1) & 1))
        rgb = half[..., :3].astype(np.uint8)
        alfa = s[..., 3] >= (alfa_umbral * 2)
    out = np.empty((hp, wp, 4), np.uint8)
    out[..., :3] = rgb
    out[..., 3] = np.where(alfa, 255, 0).astype(np.uint8)
    out[~alfa, :3] = 0
    return out


def _rgb_a_lab(rgb: np.ndarray) -> np.ndarray:
    return cv2.cvtColor(np.ascontiguousarray(rgb.reshape(-1, 1, 3)), cv2.COLOR_RGB2LAB).reshape(-1, 3).astype(np.float32)


def _etiquetar(rejilla: np.ndarray, op: OpcionesPixel, colores_fijos: np.ndarray | None = None):
    """Rejilla RGBA -> (etiquetas int16 (h,w) con -1 transparente, colores (K,3) uint8)."""
    h, w = rejilla.shape[:2]
    vis = rejilla[..., 3] > 0
    et = np.full((h, w), -1, np.int16)
    if not vis.any():
        return et, np.zeros((0, 3), np.uint8)

    if colores_fijos is not None:
        colores = np.asarray(colores_fijos, np.uint8).reshape(-1, 3)
        lab = _rgb_a_lab(rejilla[vis][:, :3])
        et[vis] = motor._asignar(lab, _rgb_a_lab(colores)).astype(np.int16).reshape(-1)
        return et, colores

    if op.paleta:
        colores = motor.leer_paleta(op.paleta)
        lab = _rgb_a_lab(rejilla[vis][:, :3])
        et[vis] = motor._asignar(lab, _rgb_a_lab(colores)).astype(np.int16).reshape(-1)
        return et, colores

    px = rejilla[vis][:, :3].astype(np.uint32)
    llaves = (px[:, 0] << 16) | (px[:, 1] << 8) | px[:, 2]
    uniq, inv, counts = np.unique(llaves, return_inverse=True, return_counts=True)
    colores = np.stack([(uniq >> 16) & 255, (uniq >> 8) & 255, uniq & 255], axis=1).astype(np.uint8)
    orden = np.argsort(-counts)
    colores, counts = colores[orden], counts[orden]

    # fusión de colores casi iguales (tolerancia RGB) por frecuencia
    if op.tolerancia > 0 and len(colores) > 1:
        keep, keep_counts = [], []
        for c, n in zip(colores, counts):
            if all(np.abs(c.astype(int) - k.astype(int)).max() > op.tolerancia for k in keep):
                keep.append(c)
                keep_counts.append(n)
        colores, counts = np.array(keep, np.uint8), np.array(keep_counts)

    lab_pix = _rgb_a_lab(rejilla[vis][:, :3])
    if (op.colores and len(colores) > op.colores) or len(colores) > 64:
        k = min(op.colores or 64, len(colores))
        lab = _rgb_a_lab(colores)
        # ponderar por frecuencia: muestra repetida (con tope) para que los colores dominantes manden
        pes = np.minimum(counts, 2000)
        muestra = np.repeat(lab, np.maximum(1, (pes / max(pes.max(), 1) * 8).astype(int)), axis=0)
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.5)
        cv2.setRNGSeed(0)
        _, _, centros = cv2.kmeans(muestra.astype(np.float32), k, None, crit, 4, cv2.KMEANS_PP_CENTERS)
        colores = cv2.cvtColor(centros.reshape(1, -1, 3).astype(np.uint8), cv2.COLOR_LAB2RGB).reshape(-1, 3)
        et[vis] = motor._asignar(lab_pix, centros.astype(np.float32)).astype(np.int16).reshape(-1)
        return et, colores

    # asignación al color más cercano (exacta cuando no hay fusión ni cuantización)
    et[vis] = motor._asignar(lab_pix, _rgb_a_lab(colores)).astype(np.int16).reshape(-1)
    return et, colores


def _quitar_fondo_rejilla(et: np.ndarray, colores: np.ndarray, tol: int) -> tuple[np.ndarray, np.ndarray]:
    """Marca -2 la región (etiquetas) conectada a los bordes con color parecido al del borde; luego la vuelve -1."""
    h, w = et.shape
    if h == 0 or w == 0:
        return et, colores
    borde = np.concatenate([et[0], et[-1], et[:, 0], et[:, -1]])
    borde = borde[borde >= 0]
    if not len(borde):
        return et, colores
    ref = np.bincount(borde.astype(int)).argmax()
    c = colores.astype(np.int16)
    parecidos = [i for i in range(len(colores)) if np.abs(c[i] - c[ref]).max() <= tol]
    m = np.isin(et, parecidos).astype(np.uint8)
    n, lab = cv2.connectedComponents(m, connectivity=4)
    en_borde = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])))
    en_borde.discard(0)
    fuera = np.isin(lab, list(en_borde)) & (m > 0)
    et = et.copy()
    et[fuera] = -1
    return et, colores


# ------------------------------------------------------------------ contornos rectilíneos
def _aristas(mask: np.ndarray):
    """Aristas dirigidas del contorno de la máscara (interior consistente), con giro a la derecha."""
    ys_all, xs_all = np.nonzero(mask)
    if len(ys_all) == 0:
        return {}
    y0, y1 = int(ys_all.min()), int(ys_all.max()) + 1
    x0, x1 = int(xs_all.min()), int(xs_all.max()) + 1
    sub = mask[y0:y1, x0:x1]
    h, w = sub.shape
    m = np.zeros((h + 2, w + 2), bool)
    m[1:-1, 1:-1] = sub
    core = m[1:-1, 1:-1]
    out: dict[tuple[int, int], list[tuple[int, int]]] = {}
    ys, xs = np.nonzero(core & ~m[:-2, 1:-1])
    for y, x in zip(ys.tolist(), xs.tolist()):
        px, py = x + x0, y + y0
        out.setdefault((px, py), []).append((px + 1, py))
    ys, xs = np.nonzero(core & ~m[1:-1, 2:])
    for y, x in zip(ys.tolist(), xs.tolist()):
        px, py = x + x0, y + y0
        out.setdefault((px + 1, py), []).append((px + 1, py + 1))
    ys, xs = np.nonzero(core & ~m[2:, 1:-1])
    for y, x in zip(ys.tolist(), xs.tolist()):
        px, py = x + x0, y + y0
        out.setdefault((px + 1, py + 1), []).append((px, py + 1))
    ys, xs = np.nonzero(core & ~m[1:-1, :-2])
    for y, x in zip(ys.tolist(), xs.tolist()):
        px, py = x + x0, y + y0
        out.setdefault((px, py + 1), []).append((px, py))
    return out


def contornos_rejilla(mask: np.ndarray) -> list[list[tuple[int, int]]]:
    """Contornos rectilíneos (listas de vértices enteros, sin colineales) de una máscara booleana."""
    out = _aristas(mask)
    usadas: dict[tuple[int, int], list[bool]] = {p: [False] * len(v) for p, v in out.items()}
    ciclos: list[list[tuple[int, int]]] = []
    for ini, destinos in out.items():
        for k0 in range(len(destinos)):
            if usadas[ini][k0]:
                continue
            usadas[ini][k0] = True
            pts = [ini]
            p = ini
            q = destinos[k0]
            d = (q[0] - p[0], q[1] - p[1])
            while q != ini:
                pts.append(q)
                p, q = q, None
                cands = out.get(p, [])
                u = usadas.get(p)
                # preferencia: girar a la derecha (separa componentes que se tocan en diagonal)
                for dx, dy in ((-d[1], d[0]), d, (d[1], -d[0])):
                    for j, r in enumerate(cands):
                        if u[j] or (r[0] - p[0], r[1] - p[1]) != (dx, dy):
                            continue
                        u[j] = True
                        q = r
                        d = (dx, dy)
                        break
                    if q is not None:
                        break
                if q is None:
                    break
            if len(pts) >= 3:
                # quitar colineales
                limpio = []
                n = len(pts)
                for i in range(n):
                    a, b, c = pts[i - 1], pts[i], pts[(i + 1) % n]
                    if (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0]) != 0:
                        limpio.append(b)
                if len(limpio) >= 3:
                    ciclos.append(limpio)
    return ciclos


def _d_rectilineo(ciclos: list[list[tuple[int, int]]]) -> str:
    partes = []
    for pts in ciclos:
        x0, y0 = pts[0]
        partes.append(f"M{x0} {y0}")
        x, y = x0, y0
        for nx, ny in pts[1:]:
            if ny == y and nx != x:
                partes.append(f"H{nx}")
            elif nx == x and ny != y:
                partes.append(f"V{ny}")
                pass
            elif (nx, ny) != (x, y):
                partes.append(f"L{nx} {ny}")
            x, y = nx, ny
        partes.append("Z")
    return "".join(partes)


def _svg_pixel_y_formas(et: np.ndarray, colores: np.ndarray, escala: int = 1,
                        nombres: list[str] | None = None, ids: bool = True) -> tuple[str, int]:
    """SVG nítido de una rejilla etiquetada y total de ciclos rectilíneos."""
    if et.size == 0:
        h = w = 0
    else:
        h, w = et.shape
    esc = max(1, int(escala))
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * esc}" height="{h * esc}" '
           f'viewBox="0 0 {w} {h}" shape-rendering="crispEdges">']
    formas = 0
    for i, c in enumerate(colores):
        mask = et == i
        if not mask.any():
            continue
        hexc = "#%02x%02x%02x" % tuple(int(v) for v in c[:3])
        ciclos = contornos_rejilla(mask)
        formas += len(ciclos)
        d = _d_rectilineo(ciclos)
        if not d:
            continue
        nombre = (nombres[i] if nombres and i < len(nombres) else f"color-{hexc[1:]}")
        ident = f' id="{nombre}"' if ids else ""
        out.append(f'<g{ident} data-color="{hexc}"><path fill="{hexc}" fill-rule="evenodd" '
                   f'shape-rendering="crispEdges" d="{d}"/></g>')
    out.append("</svg>")
    return "\n".join(out), formas


def svg_pixel(et: np.ndarray, colores: np.ndarray, escala: int = 1, nombres: list[str] | None = None,
              ids: bool = True) -> str:
    """SVG nítido de una rejilla etiquetada: un <g> por color, paths solo con M/H/V/L/Z enteros."""
    svg_txt, _ = _svg_pixel_y_formas(et, colores, escala, nombres, ids)
    return svg_txt


# ------------------------------------------------------------------ resultado
@dataclass
class ResultadoPixel:
    ancho: int            # píxeles art (rejilla)
    alto: int
    px: int               # tamaño detectado/usado del píxel art en la imagen original
    escala: int
    colores: list[str]
    etiquetas: np.ndarray  # (alto, ancho) int16
    opciones: OpcionesPixel
    svg_txt: str = ""
    _formas: int | None = None

    def svg(self) -> str:
        if not self.svg_txt:
            self.svg_txt, self._formas = _svg_pixel_y_formas(self.etiquetas, hex_a_rgb(self.colores), self.escala)
        return self.svg_txt

    def stats(self) -> dict:
        if self._formas is None:
            self._formas = sum(len(contornos_rejilla(self.etiquetas == i)) for i in range(len(self.colores)))
        return {"ancho": self.ancho, "alto": self.alto, "px": self.px, "escala": self.escala,
                "colores": len(self.colores), "paleta": self.colores,
                "formas": self._formas}

    def png_rejilla(self, escala: int | None = None) -> bytes:
        return png_de_etiquetas(self.etiquetas, self.colores, escala or self.escala)


def hex_a_rgb(colores) -> np.ndarray:
    """Lista de hex ('#rrggbb') o arreglo Nx3 -> arreglo (N,3) uint8."""
    if isinstance(colores, np.ndarray):
        return colores[:, :3].astype(np.uint8)
    if colores is None or len(colores) == 0:
        return np.zeros((0, 3), np.uint8)
    if isinstance(colores[0], str):
        return np.array([[int(c[k:k + 2], 16) for k in (1, 3, 5)] for c in colores], np.uint8)
    return np.asarray(colores, np.uint8).reshape(-1, 3)


def png_de_etiquetas(et: np.ndarray, colores, escala: int = 1) -> bytes:
    h, w = et.shape
    limites.revisar_salida(w * max(1, escala), h * max(1, escala))
    out = np.zeros((h, w, 4), np.uint8)
    cols = hex_a_rgb(colores)
    if len(cols):
        v = et >= 0
        out[v, :3] = cols[et[v]]
        out[v, 3] = 255
    im = Image.fromarray(out, "RGBA")
    if escala > 1:
        im = im.resize((w * escala, h * escala), Image.NEAREST)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def vectorizar_pixel(datos: bytes, opciones: OpcionesPixel | dict | None = None) -> ResultadoPixel:
    op = opciones if isinstance(opciones, OpcionesPixel) else OpcionesPixel.desde_dict(opciones)
    img = motor.cargar(datos)
    rgba = np.array(img)
    px = op.px or detectar_px(rgba)
    rej = a_rejilla(rgba, px, op.alfa_umbral)
    et, colores = _etiquetar(rej, op)
    if op.quitar_fondo:
        et, colores = _quitar_fondo_rejilla(et, colores, op.tolerancia_fondo)
    # compactar colores sin uso
    usados = [i for i in range(len(colores)) if (et == i).any()]
    if len(usados) != len(colores):
        mapa = {viejo: nuevo for nuevo, viejo in enumerate(usados)}
        nueva = np.full_like(et, -1)
        for viejo, nuevo in mapa.items():
            nueva[et == viejo] = nuevo
        et = nueva
        colores = colores[usados] if len(usados) else np.zeros((0, 3), np.uint8)
    hexs = ["#%02x%02x%02x" % tuple(int(v) for v in c[:3]) for c in colores]
    r = ResultadoPixel(rej.shape[1], rej.shape[0], px, op.escala, hexs, et, op)
    if not len(colores):
        r.svg_txt = (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{r.ancho * op.escala}" height="{r.alto * op.escala}" '
            f'viewBox="0 0 {r.ancho} {r.alto}" shape-rendering="crispEdges"></svg>'
        )
        r._formas = 0
    return r


# ------------------------------------------------------------------ frames y hojas
def leer_frames(datos: bytes) -> tuple[list[Image.Image], list[int]]:
    """Imagen/GIF -> frames RGBA y duraciones en ms (0 si no aplica)."""
    im = limites.abrir_imagen(datos)
    frames, durs = [], []
    n = getattr(im, "n_frames", 1)
    limites.revisar_salida(im.width, im.height, n)
    for i in range(n):
        im.seek(i)
        frames.append(im.convert("RGBA"))
        durs.append(int(im.info.get("duration") or 0))
    return frames, durs


def _contenido(im: Image.Image) -> np.ndarray:
    """Máscara de píxeles que no son fondo (alfa o color de la esquina)."""
    a = np.array(im.convert("RGBA"))
    if (a[..., 3] < 128).mean() > 0.01:
        return a[..., 3] >= 128
    esquina = a[0, 0, :3].astype(np.int16)
    return np.abs(a[..., :3].astype(np.int16) - esquina).max(axis=2) > 12


def _tramos(v: np.ndarray) -> list[tuple[int, int]]:
    """Tramos contiguos True de un vector 1D -> [(inicio, fin_exclusivo)]."""
    out, ini = [], None
    for i, x in enumerate(v.tolist() + [False]):
        if x and ini is None:
            ini = i
        elif not x and ini is not None:
            out.append((ini, i))
            ini = None
    return out


MAX_CELDAS = 120 * limites.MAX_CUADROS     # celdas por recorrer en una hoja, incluidas las vacías


def cortar_hoja(datos: bytes, filas: int = 0, cols: int = 0, celda: tuple[int, int] | None = None,
                margen: int = 0) -> list[Image.Image]:
    """Hoja de sprites -> lista de frames. Con filas/cols o celda se corta en rejilla fija; si no,
    auto: separa por bandas vacías de contenido (sprites que no se tocan)."""
    im = motor.cargar(datos)
    W, H = im.size
    if min(filas, cols, margen, *(celda or (1,))) < 0 or (celda and min(celda) < 1):
        raise ValueError("Filas, columnas, celda y margen deben ser positivos.")
    if (filas and cols and (filas > H or cols > W)) or (celda and (celda[0] > W or celda[1] > H)):
        raise ValueError(f"La rejilla no cabe en la hoja de {W}×{H} px.")
    total = filas * cols if filas and cols else (H // celda[1]) * (W // celda[0]) if celda else 0
    if total > MAX_CELDAS:
        raise limites.LimiteExcedido(f"La rejilla tendría {total} celdas y el máximo es {MAX_CELDAS}: "
                                     "revisa la celda (o cambia ANIMAVECTOR_MAX_CUADROS).")
    if filas and cols:
        cw, ch = W // cols, H // filas
        celdas = [(c * cw, f * ch, cw, ch) for f in range(filas) for c in range(cols)]
    elif celda:
        cw, ch = celda
        celdas = [(c * cw, f * ch, cw, ch) for f in range(H // ch) for c in range(W // cw)]
    else:
        m = _contenido(im)
        fr = _tramos(m.any(axis=1))
        fc = _tramos(m.any(axis=0))
        if len(fr) * len(fc) <= 1:
            raise ValueError("No pude separar la hoja en frames (los sprites se tocan). "
                             "Indica filas y columnas, o celda=[ancho, alto].")
        if len(fr) * len(fc) > MAX_CELDAS:
            raise limites.LimiteExcedido(f"El corte automático encontró {len(fr) * len(fc)} celdas: indica filas y columnas.")
        celdas = [(x0, y0, x1 - x0, y1 - y0) for (y0, y1) in fr for (x0, x1) in fc]
    out = []
    for (x, y, w, h) in celdas:
        c = im.crop((x, y, x + w, y + h))
        if margen > 0:
            c = c.crop((margen, margen, c.width - margen, c.height - margen))
        if np.array(c)[..., 3].max() < 128 and np.array(c)[..., :3].std() == 0 and _contenido(c).sum() == 0:
            continue  # celda vacía
        out.append(c)
        limites.revisar_cuadros(len(out))       # las celdas vacías no cuentan
    if not out:
        raise ValueError("La hoja no tiene frames con contenido.")
    return out


def _revisar_frames(frames: list[Image.Image]) -> None:
    limites.revisar_cuadros(len(frames))
    limites.revisar_salida(sum(f.width * f.height for f in frames), 1)


def frames_desde_entrada(entradas, hoja: dict | bool | None = None) -> tuple[list[Image.Image], list[int], dict]:
    """Imágenes sueltas / GIF / hoja de sprites -> (frames RGBA, duraciones ms, info).

    entradas: bytes o lista de bytes (PNG, JPG, WebP, BMP o GIF; cada GIF aporta sus frames).
    hoja: True (corte automático) o dict {'filas','cols','celda':[w,h],'margen','fps','duracion_ms'}
          para cortar cada imagen como hoja de sprites en rejilla fija.
    """
    if isinstance(entradas, (bytes, bytearray)):
        entradas = [bytes(entradas)]
    entradas = [bytes(b) for b in (entradas or []) if b]
    if not entradas:
        raise ValueError("No llegaron imágenes.")
    frames: list[Image.Image] = []
    durs: list[int] = []
    info: dict = {"hoja": False, "origenes": len(entradas)}
    if hoja:
        cfg = hoja if isinstance(hoja, dict) else {}
        filas, cols = int(cfg.get("filas") or 0), int(cfg.get("cols") or 0)
        celda = cfg.get("celda")
        if isinstance(celda, (list, tuple)) and len(celda) == 2:
            celda = (int(celda[0]), int(celda[1]))
        elif cfg.get("ancho_celda") and cfg.get("alto_celda"):
            celda = (int(cfg["ancho_celda"]), int(cfg["alto_celda"]))
        else:
            celda = None
        margen = int(cfg.get("margen") or 0)
        for b in entradas:
            frames.extend(cortar_hoja(b, filas=filas, cols=cols, celda=celda, margen=margen))
            _revisar_frames(frames)
        ms = int(cfg.get("duracion_ms") or 0)
        if not ms and cfg.get("fps"):
            ms = int(round(1000.0 / max(0.5, float(cfg["fps"]))))
        durs = [ms] * len(frames)
        info.update({"hoja": True, "frames_hoja": len(frames), "filas": filas, "cols": cols,
                     "celda": list(celda) if celda else None, "margen": margen})
    else:
        for b in entradas:
            try:
                fr, ds = leer_frames(b)
            except limites.LimiteExcedido:
                raise
            except Exception as e:
                raise ValueError(f"No pude abrir una de las imágenes: {e}") from None
            frames.extend(fr)
            durs.extend(ds)
            _revisar_frames(frames)
    if not frames:
        raise ValueError("No encontré frames con contenido.")
    info["frames"] = len(frames)
    return frames, durs, info


def _paleta_global(rejillas: list[np.ndarray], op: OpcionesPixel) -> np.ndarray:
    """Paleta común a todos los frames (exacta si no hay cuantización)."""
    if op.paleta:
        return motor.leer_paleta(op.paleta)
    pix = []
    for rej in rejillas:
        v = rej[rej[..., 3] > 0][:, :3]
        if len(v):
            pix.append(v)
    if not pix:
        return np.zeros((0, 3), np.uint8)
    todos = np.concatenate(pix)
    llaves = (todos[:, 0].astype(np.uint32) << 16) | (todos[:, 1].astype(np.uint32) << 8) | todos[:, 2]
    uniq, counts = np.unique(llaves, return_counts=True)
    colores = np.stack([(uniq >> 16) & 255, (uniq >> 8) & 255, uniq & 255], axis=1).astype(np.uint8)
    orden = np.argsort(-counts)
    colores, counts = colores[orden], counts[orden]
    if op.tolerancia > 0 and len(colores) > 1:
        keep, keep_counts = [], []
        for c, n in zip(colores, counts):
            if all(np.abs(c.astype(int) - k.astype(int)).max() > op.tolerancia for k in keep):
                keep.append(c)
                keep_counts.append(n)
        colores, counts = np.array(keep, np.uint8), np.array(keep_counts)
    if (op.colores and len(colores) > op.colores) or len(colores) > 64:
        k = min(op.colores or 64, len(colores))
        lab = _rgb_a_lab(colores)
        pes = np.minimum(counts, 2000)
        muestra = np.repeat(lab, np.maximum(1, (pes / max(pes.max(), 1) * 8).astype(int)), axis=0)
        crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.5)
        cv2.setRNGSeed(0)
        _, _, centros = cv2.kmeans(muestra.astype(np.float32), k, None, crit, 4, cv2.KMEANS_PP_CENTERS)
        colores = cv2.cvtColor(centros.reshape(1, -1, 3).astype(np.uint8), cv2.COLOR_LAB2RGB).reshape(-1, 3)
    return colores.astype(np.uint8)


def sprite_sheet(frames: list[Image.Image], cols: int | None = None) -> tuple[Image.Image, dict]:
    n = len(frames)
    c = max(0, cols or 0) or max(1, int(math.ceil(math.sqrt(n))))
    f = int(math.ceil(n / c))
    fw, fh = frames[0].size
    limites.revisar_salida(c * fw, f * fh)
    hoja = Image.new("RGBA", (c * fw, f * fh), (0, 0, 0, 0))
    celdas = []
    for i, fr in enumerate(frames):
        x, y = (i % c) * fw, (i // c) * fh
        hoja.alpha_composite(fr, (x, y))
        celdas.append({"i": i, "x": x, "y": y, "w": fw, "h": fh})
    return hoja, {"columnas": c, "filas": f, "ancho_celda": fw, "alto_celda": fh, "celdas": celdas}


def png_apng(frames: list[Image.Image], duraciones: list[int]) -> bytes:
    """`disposal=0`: con 2, Pillow recorta cada cuadro contra uno que el lector ya borró y quedan huecos (negros si es opaco)."""
    buf = io.BytesIO()
    frames[0].save(buf, format="PNG", save_all=True, append_images=frames[1:], duration=duraciones,
                   loop=0, disposal=0, blend=0)
    return buf.getvalue()


def png_gif(frames: list[Image.Image], duraciones: list[int]) -> bytes:
    buf = io.BytesIO()
    frames[0].save(buf, format="GIF", save_all=True, append_images=frames[1:], duration=duraciones,
                   loop=0, disposal=2, optimize=False)
    return buf.getvalue()


def _svg_animado(svgs_frames: list[str], duraciones: list[int], escala: int, w: int, h: int) -> str:
    """SVG animado (SMIL): un <g> por frame, visible en su intervalo."""
    n = len(svgs_frames)
    total = sum(duraciones) / 1000.0
    kt = [0.0]
    for d in duraciones[:-1]:
        kt.append(kt[-1] + d / 1000.0 / total)
    kt_txt = ";".join(f"{t:.5f}" for t in kt)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * escala}" height="{h * escala}" '
           f'viewBox="0 0 {w} {h}" shape-rendering="crispEdges">']
    for i, s in enumerate(svgs_frames):
        cuerpo = s.split(">", 1)[1].rsplit("</svg>", 1)[0].strip()
        vals = ";".join("inline" if j == i else "none" for j in range(n))
        out.append(f'<g id="frame{i}" style="display:{"inline" if i == 0 else "none"}">'
                   f'<animate attributeName="display" values="{vals}" keyTimes="{kt_txt}" '
                   f'dur="{total:.4f}s" begin="0s" repeatCount="indefinite" calcMode="discrete"/>'
                   f'{cuerpo}</g>')
    out.append("</svg>")
    return "\n".join(out)


def animar_sprites(frames: list[Image.Image], opciones: OpcionesPixel | dict | None = None, fps: float = 8.0,
                   duraciones: list[int] | None = None, alinear: str = "centro",
                   columnas_hoja: int | None = None) -> dict:
    """Frames RGBA -> animación pixel art (SVG por frame, SVG animado, GIF, APNG, hoja de sprites y JSON)."""
    op = opciones if isinstance(opciones, OpcionesPixel) else OpcionesPixel.desde_dict(opciones)
    if not frames:
        raise ValueError("No hay frames.")
    fps = max(0.5, min(60.0, float(fps)))
    durs = [int(round(1000.0 / fps))] * len(frames)
    if duraciones and any(duraciones):
        durs = [int(d) if d and d > 0 else int(round(1000.0 / fps)) for d in duraciones]

    # rejillas individuales al mismo px
    rejillas, pxs = [], []
    for fr in avance.recorrer(frames, "Buscando la cuadrícula"):
        a = np.array(fr.convert("RGBA"))
        pxs.append(op.px or detectar_px(a))
    px = max(pxs) if op.px == 0 else op.px
    for fr in frames:
        rejillas.append(a_rejilla(np.array(fr.convert("RGBA")), px, op.alfa_umbral))
    H = max(r.shape[0] for r in rejillas)
    W = max(r.shape[1] for r in rejillas)
    limites.revisar_salida(W * op.escala, H * op.escala, len(frames))

    def encajar(r: np.ndarray) -> np.ndarray:
        h, w = r.shape[:2]
        out = np.zeros((H, W, 4), np.uint8)
        x = (W - w) // 2
        y = (H - h) if alinear == "pies" else (H - h) // 2
        out[y:y + h, x:x + w] = r
        return out

    rejillas = [encajar(r) for r in rejillas]
    colores = _paleta_global(rejillas, op)
    if op.quitar_fondo and len(colores):
        # fondo = color del borde de la rejilla (se aplica por frame antes de etiquetar)
        pass
    etiquetas, svgs, pngs = [], [], []
    for rej in avance.recorrer(rejillas, "Vectorizando los cuadros"):
        et, _ = _etiquetar(rej, op, colores_fijos=colores)
        if op.quitar_fondo:
            et, _ = _quitar_fondo_rejilla(et, colores, op.tolerancia_fondo)
        etiquetas.append(et)
        svgs.append(svg_pixel(et, colores, op.escala))
        pngs.append(Image.open(io.BytesIO(png_de_etiquetas(et, colores, op.escala))).convert("RGBA"))

    avance.marcar("Armando GIF, APNG y hoja")
    hoja, meta_hoja = sprite_sheet(pngs, columnas_hoja)
    meta_hoja.update({"fps": fps, "duraciones_ms": durs})
    buf = io.BytesIO()
    hoja.save(buf, "PNG")
    sheet_png = buf.getvalue()

    frames_png = []
    for im in pngs:
        b = io.BytesIO()
        im.save(b, "PNG")
        frames_png.append(b.getvalue())
    hexs = ["#%02x%02x%02x" % tuple(int(v) for v in c[:3]) for c in colores]
    return {
        "ancho": W, "alto": H, "px": px, "escala": op.escala, "fps": fps,
        "duraciones_ms": durs, "paleta": hexs, "frames": len(frames),
        "frames_svg": svgs, "frames_png": frames_png,
        "svg_animado": _svg_animado(svgs, durs, op.escala, W, H),
        "gif": png_gif(pngs, durs),
        "apng": png_apng(pngs, durs),
        "sheet_png": sheet_png,
        "sheet_meta": meta_hoja,
        "etiquetas": etiquetas,
    }


# ------------------------------------------------------------------ extra: escala de pixel art
def escalar_pixel_svg(datos: bytes, escala: int = 8, opciones: OpcionesPixel | dict | None = None) -> str:
    """Pixel art pequeño -> SVG grande y nítido (rejilla detectada, sin curvas)."""
    op = opciones if isinstance(opciones, OpcionesPixel) else OpcionesPixel.desde_dict(opciones)
    op.escala = max(1, int(escala))
    return vectorizar_pixel(datos, op).svg()
