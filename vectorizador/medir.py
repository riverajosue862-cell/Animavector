"""Medidor de calidad: compara un SVG con su imagen original.

Rasteriza el SVG con resvg al tamaño del original, sobre el color de fondo del original
(si el vector quitó el fondo, eso no cuenta como error), y reporta:
  de_medio      ΔE76 medio dentro de la figura (≤3 excelente, ≤6 bien, >10 se nota)
  pct_malos     % de píxeles de la figura con ΔE > 12, fuera de la franja de borde
  borde_f       F-score de bordes con tolerancia ~2 px (1 = contornos idénticos)
  iou_silueta   intersección/unión de la silueta (forma exterior)
  nodos, formas, astillas (subtrazos diminutos), kb
  puntaje       0-100 (45 % color, 35 % bordes, 20 % silueta)
"""
from __future__ import annotations

import io
import math
import re

import cv2
import numpy as np
import resvg_py
from PIL import Image, ImageDraw, ImageFont, ImageOps
from skimage.color import rgb2lab

from . import geometria as g
from .motor import _mascara_fondo

MAX_EVAL = 1000  # lado máximo para medir (más no cambia el veredicto y tarda)


def _cargar_original(fuente) -> np.ndarray:
    """Ruta, bytes o arreglo RGBA."""
    if isinstance(fuente, (bytes, bytearray)):
        fuente = io.BytesIO(fuente)
    img = ImageOps.exif_transpose(Image.open(fuente)).convert("RGBA")
    return np.array(img)


def _fondo_hex(a: np.ndarray) -> str:
    rgb = a[:, :, :3].copy()
    rgb[a[:, :, 3] < 128] = 255
    borde = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    return "#%02x%02x%02x" % tuple(int(v) for v in np.median(borde, axis=0))


def _aplanar_sobre(a: np.ndarray, hexcol: str) -> np.ndarray:
    bg = np.array([int(hexcol[i:i + 2], 16) for i in (1, 3, 5)], np.float32)
    al = a[:, :, 3:4].astype(np.float32) / 255
    return (a[:, :, :3] * al + bg * (1 - al)).astype(np.uint8)


def rasterizar(svg: str, w: int, h: int, fondo: str) -> np.ndarray:
    png = resvg_py.svg_to_bytes(svg_string=svg, width=w, height=h, background=fondo)
    return np.array(Image.open(io.BytesIO(png)).convert("RGB"))


def complejidad(svg: str) -> dict:
    vb = re.search(r'viewBox="([-\d.\s]+)"', svg)
    area_img = 1.0
    if vb:
        _, _, vw, vh = (float(x) for x in vb.group(1).split())
        area_img = vw * vh
    nodos = formas = astillas = 0
    fills = set()
    for m in re.finditer(r'<path\b[^>]*>', svg):
        tag = m.group(0)
        d = re.search(r'\sd="([^"]+)"', tag)
        if not d:
            continue
        f = re.search(r'fill="([^"]+)"', tag)
        if f:
            fills.add(f.group(1).lower())
        tr = re.search(r'translate\(\s*([-\d.eE]+)[ ,]+([-\d.eE]+)\s*\)', tag)
        dx, dy = (float(tr.group(1)), float(tr.group(2))) if tr else (0.0, 0.0)
        for p0, cubs in g.parsear_d(d.group(1), dx, dy):
            formas += 1
            nodos += len(cubs)
            pts = g.aplanar(p0, cubs, 1.0)
            if len(pts) >= 3:
                x, y = np.array(pts).T
                area = 0.5 * abs(np.dot(x, np.roll(y, 1)) - np.dot(y, np.roll(x, 1)))
                if area < 2e-4 * area_img:
                    astillas += 1
    return {"nodos": nodos, "formas": formas, "astillas": astillas, "colores_svg": len(fills),
            "kb": round(len(svg.encode("utf-8")) / 1024, 1)}


def _bordes(rgb: np.ndarray) -> np.ndarray:
    gris = cv2.GaussianBlur(cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY), (3, 3), 0)
    return cv2.Canny(gris, 40, 110) > 0


def _f_bordes(eo: np.ndarray, ev: np.ndarray, tol: float) -> float:
    if not eo.any() and not ev.any():
        return 1.0
    if not eo.any() or not ev.any():
        return 0.0
    do = cv2.distanceTransform((~eo).astype(np.uint8), cv2.DIST_L2, 3)
    dv = cv2.distanceTransform((~ev).astype(np.uint8), cv2.DIST_L2, 3)
    prec = float((do[ev] <= tol).mean())
    rec = float((dv[eo] <= tol).mean())
    return 0.0 if prec + rec == 0 else 2 * prec * rec / (prec + rec)


def evaluar(original, svg_texto: str, hoja=None) -> dict:
    """`hoja`: ruta o BytesIO donde guardar el PNG de comparación."""
    a = _cargar_original(original) if not isinstance(original, np.ndarray) else original
    H, W = a.shape[:2]
    f = min(1.0, MAX_EVAL / max(W, H))
    w, h = max(1, round(W * f)), max(1, round(H * f))
    if f < 1:
        a = np.array(Image.fromarray(a).resize((w, h), Image.LANCZOS))
    fondo = _fondo_hex(a)
    orig = _aplanar_sobre(a, fondo)
    vec = rasterizar(svg_texto, w, h, fondo)

    fg_o = ~_mascara_fondo(a, 30)
    bgc = np.array([int(fondo[i:i + 2], 16) for i in (1, 3, 5)], np.int16)
    fg_v = np.abs(vec.astype(np.int16) - bgc).max(axis=2) > 30
    zona = cv2.dilate((fg_o | fg_v).astype(np.uint8), np.ones((5, 5), np.uint8)).astype(bool)
    if zona.mean() < 0.002:
        zona[:] = True

    # El original casi siempre trae orillas suaves (antialias, JPG, reescalado) y el vector no:
    # se comparan ambos con un desenfoque leve y la franja de borde no cuenta como "mala".
    tol = max(1.5, math.hypot(w, h) / 700)
    sig = max(0.8, tol / 2)
    blur = lambda m: cv2.GaussianBlur(m, (0, 0), sig)
    de = np.sqrt(((rgb2lab(blur(orig)) - rgb2lab(blur(vec))) ** 2).sum(axis=2))
    eo = _bordes(orig)
    franja = cv2.dilate(eo.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=max(1, round(tol))).astype(bool)
    de_medio = float(de[zona].mean())
    pct_malos = float((de[zona & ~franja] > 12).mean() * 100) if (zona & ~franja).any() else 0.0
    borde_f = _f_bordes(eo, _bordes(vec), tol)
    union = (fg_o | fg_v).sum()
    iou = float((fg_o & fg_v).sum() / union) if union else 1.0

    puntaje = 100 * (0.45 * max(0.0, 1 - de_medio / 15) + 0.35 * borde_f + 0.20 * iou)
    res = {"de_medio": round(de_medio, 2), "pct_malos": round(pct_malos, 2), "borde_f": round(borde_f, 3),
           "iou_silueta": round(iou, 3), **complejidad(svg_texto), "puntaje": round(puntaje, 1)}
    res["veredicto"] = ("excelente" if puntaje >= 90 else "bien" if puntaje >= 80
                        else "aceptable" if puntaje >= 70 else "malo")
    res["zona_peor"] = _zona_peor(de, zona)
    if hoja:
        _hoja(orig, vec, de, res, hoja)
    return res


def _zona_peor(de: np.ndarray, zona: np.ndarray) -> list[int]:
    h, w = de.shape
    lado = max(24, min(h, w) // 5)
    err = np.where(zona, de, 0).astype(np.float32)
    media = cv2.boxFilter(err, -1, (lado, lado), normalize=True, borderType=cv2.BORDER_CONSTANT)
    y, x = np.unravel_index(int(np.argmax(media)), media.shape)
    x0, y0 = int(np.clip(x - lado // 2, 0, w - lado)), int(np.clip(y - lado // 2, 0, h - lado))
    return [x0, y0, lado, lado]


def _hoja(orig, vec, de, res, ruta):
    h, w = orig.shape[:2]
    calor = cv2.applyColorMap(np.clip(de * 255 / 25, 0, 255).astype(np.uint8), cv2.COLORMAP_INFERNO)
    calor = cv2.cvtColor(calor, cv2.COLOR_BGR2RGB)
    x0, y0, lw, lh = res["zona_peor"]
    arriba = np.hstack([orig, vec, calor])
    s = 600 / max(lw, lh)
    zo = cv2.resize(orig[y0:y0 + lh, x0:x0 + lw], None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST)
    zv = cv2.resize(vec[y0:y0 + lh, x0:x0 + lw], None, fx=s, fy=s, interpolation=cv2.INTER_NEAREST)
    abajo = np.hstack([zo, np.full((zo.shape[0], 8, 3), 255, np.uint8), zv])
    ancho = max(arriba.shape[1], abajo.shape[1])
    pad = lambda m: np.pad(m, ((0, 0), (0, ancho - m.shape[1]), (0, 0)), constant_values=255)
    lienzo = Image.fromarray(np.vstack([pad(arriba), np.full((50, ancho, 3), 255, np.uint8), pad(abajo)]))
    d = ImageDraw.Draw(lienzo)
    for xx, yy in ((x0, y0), (x0 + w, y0)):
        d.rectangle([xx, yy, xx + lw, yy + lh], outline=(0, 200, 255), width=3)
    try:
        fuente = ImageFont.truetype("arial.ttf", 18)
    except OSError:
        fuente = ImageFont.load_default()
    txt = (f"Original | Vector | Error (ΔE)    puntaje {res['puntaje']} ({res['veredicto']})  ΔE {res['de_medio']}  "
           f"malos {res['pct_malos']}%  bordes {res['borde_f']}  silueta {res['iou_silueta']}  "
           f"nodos {res['nodos']}  astillas {res['astillas']}")
    d.text((10, h + 4), txt, fill=(0, 0, 0), font=fuente)
    d.text((10, h + 27), "Abajo: zoom de la zona peor (original | vector)", fill=(90, 90, 90), font=fuente)
    if lienzo.width > 1800:
        lienzo = lienzo.resize((1800, round(lienzo.height * 1800 / lienzo.width)), Image.LANCZOS)
    lienzo.save(ruta, format="PNG")
