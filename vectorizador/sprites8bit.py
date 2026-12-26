"""Generador de sprites y personajes 8 bits desde plantillas vectoriales, rigs o SVG.

Convierte cualquier ilustración/pose/animación del Animavector en pixel art nítido:
  - Rejillas típicas: 16x16, 24x24, 32x32, 48x48, 64x64 (o ancho x alto libre).
  - Paletas exactas: `plantilla`, `wf`, `gameboy`, `pico8`, `nes`, `cga` o custom.
  - Dithering Bayer 4x4 opcional.
  - Contorno pixel-art automático de 1 px (4 vecinos) en el color de tinta.
  - Salidas: PNG escalado (NEAREST), PNG nativo 1:1, SVG rectilíneo (`crispEdges`),
    hoja de sprites PNG + JSON, GIF y APNG animados.
"""
from __future__ import annotations

import io
import json
import re
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from . import animacion, avance, creativo, limites, pixelart, plantillas, raster

PALETAS_8BIT: dict[str, list[str]] = {
    "wf": ["#083C47", "#0B7279", "#142429", "#39D5D2", "#7BE2E1", "#CBEBF0", "#FFFFFF"],
    "gameboy": ["#0F380F", "#306230", "#8BAC0F", "#9BBC0F"],
    "cga": ["#000000", "#55FFFF", "#FF55FF", "#FFFFFF"],
    "pico8": [
        "#000000", "#1D2B53", "#7E2553", "#008751",
        "#AB5236", "#5F574F", "#C2C3C7", "#FFF1E8",
        "#FF004D", "#FFA300", "#FFEC27", "#00E436",
        "#29ADFF", "#83769C", "#FF77A8", "#FFCCAA",
    ],
    "nes": [
        "#000000", "#1D1D1D", "#7C7C7C", "#FCFCFC",
        "#0058F8", "#3CBCFC", "#008888", "#00E8D8",
        "#00A800", "#58D854", "#F83800", "#F87858",
        "#F8B800", "#F8D878", "#940084", "#FCE0A8",
    ],
}

_RE_VB = re.compile(r'viewBox="[^"]*"')
_RE_W = re.compile(r'width="[^"]*"')
_RE_H = re.compile(r'height="[^"]*"')

_BAYER_4 = (np.array([
    [0,  8,  2, 10],
    [12, 4, 14,  6],
    [3, 11,  1,  9],
    [15, 7, 13,  5],
], dtype=np.float32) / 16.0) - 0.5


def _hex_a_rgb(hx: str) -> tuple[int, int, int]:
    s = hx.strip().lstrip("#")
    if len(s) == 3:
        s = "".join(c * 2 for c in s)
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def _lum(rgb: tuple[int, int, int] | np.ndarray) -> float:
    return 0.299 * float(rgb[0]) + 0.587 * float(rgb[1]) + 0.114 * float(rgb[2])


def resolver_paleta_8bit(paleta: str | list[str] | dict | None,
                         paleta_modelo: dict | None = None,
                         max_colores: int = 16) -> list[str]:
    """Devuelve una lista de colores #RRGGBB únicos ordenados de oscuro a claro."""
    if isinstance(paleta, dict):
        cols = list(dict.fromkeys(str(v).upper() for v in paleta.values() if str(v).startswith("#")))
    elif isinstance(paleta, (list, tuple)):
        cols = [str(c).strip().upper() for c in paleta if str(c).strip()]
    elif isinstance(paleta, str) and paleta.strip():
        s = paleta.strip()
        if s.lower() in PALETAS_8BIT:
            cols = list(PALETAS_8BIT[s.lower()])
        elif s.lower() == "plantilla" and paleta_modelo:
            cols = list(dict.fromkeys(str(v).upper() for v in paleta_modelo.values() if str(v).startswith("#")))
        elif "," in s or s.startswith("#"):
            cols = [c.strip().upper() for c in s.split(",") if c.strip()]
        else:
            raise ValueError(
                f"Paleta 8-bit desconocida: {s!r}. Usa: plantilla, {', '.join(sorted(PALETAS_8BIT))} o hex separados por coma."
            )
    elif paleta_modelo:
        cols = list(dict.fromkeys(str(v).upper() for v in paleta_modelo.values() if str(v).startswith("#")))
    else:
        cols = list(PALETAS_8BIT["pico8"])

    # Normalizar #RGB -> #RRGGBB y quitar duplicados.
    norm = []
    vistos = set()
    for c in cols:
        s = c.lstrip("#")
        if len(s) == 3:
            s = "".join(ch * 2 for ch in s)
        if len(s) != 6:
            continue
        hx = f"#{s.upper()}"
        if hx not in vistos:
            vistos.add(hx)
            norm.append(hx)
    if not norm:
        norm = list(PALETAS_8BIT["wf"])
    norm.sort(key=lambda hx: _lum(_hex_a_rgb(hx)))
    if max_colores and len(norm) > max_colores:
        # Submuestrear conservando el más oscuro y el más claro.
        idxs = np.linspace(0, len(norm) - 1, max_colores).round().astype(int)
        norm = [norm[i] for i in dict.fromkeys(idxs)]
    return norm


def _agregar_contorno(etiquetas: np.ndarray, mascara: np.ndarray, idx_tinta: int) -> tuple[np.ndarray, np.ndarray]:
    """Agrega un contorno pixel-art limpio de 1 px (4 vecinos) alrededor del sprite."""
    h, w = mascara.shape
    vecinos = np.zeros_like(mascara, dtype=bool)
    vecinos[1:, :] |= mascara[:-1, :]
    vecinos[:-1, :] |= mascara[1:, :]
    vecinos[:, 1:] |= mascara[:, :-1]
    vecinos[:, :-1] |= mascara[:, 1:]
    borde = vecinos & ~mascara
    et_out = etiquetas.copy()
    et_out[borde] = idx_tinta
    return et_out, mascara | borde


def _svg_rectilineo(etiquetas: np.ndarray, mascara: np.ndarray, paleta: list[str], escala: int) -> str:
    """Genera un SVG rectilíneo nítido (`shape-rendering="crispEdges"`) agrupado por color."""
    h, w = etiquetas.shape
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w * escala}" height="{h * escala}" '
        f'viewBox="0 0 {w} {h}" shape-rendering="crispEdges">'
    ]
    for ci, hx in enumerate(paleta):
        m = mascara & (etiquetas == ci)
        if not m.any():
            continue
        # Run-length encoding horizontal por fila vectorizado con NumPy.
        segs = []
        filas_activas = np.flatnonzero(m.any(axis=1))
        for y in filas_activas.tolist():
            fila = m[y]
            cambios = np.flatnonzero(np.concatenate(([fila[0]], fila[1:] != fila[:-1], [fila[-1]])))
            for k in range(0, len(cambios), 2):
                x0 = int(cambios[k])
                x1 = int(cambios[k + 1])
                segs.append(f"M{x0} {y}h{x1 - x0}v1h{-(x1 - x0)}Z")
        if segs:
            out.append(f'<path fill="{hx}" d="{"".join(segs)}"/>')
    out.append("</svg>")
    return "\n".join(out)


# Fuente bitmap 3x5 (estilo sprite-batalla-gba) para que el número del jersey (ej. "23") sea 100 % legible.
_FONT_3X5: dict[str, tuple[str, ...]] = {
    "0": ("111", "101", "101", "101", "111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "010", "010", "010"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
}


def _pintar_numero_px(etiquetas: np.ndarray, mascara: np.ndarray, cols: list[str],
                      texto: str, cx: int, cy: int,
                      color_texto: str = "#0B7279", color_fondo: str = "#FFFFFF") -> tuple[np.ndarray, np.ndarray]:
    """Redibuja dígitos en fuente bitmap 3x5 (regla de `sprite-batalla-gba`: evita que '23' salga borroso)."""
    digitos = [ch for ch in str(texto or "") if ch in _FONT_3X5]
    if not digitos:
        return etiquetas, mascara
    h, w = etiquetas.shape
    tw = len(digitos) * 4 - 1
    th = 5
    x0 = int(round(cx - tw / 2.0))
    y0 = int(round(cy - th / 2.0))

    def _idx_color(hx: str) -> int:
        hx_u = hx.upper()
        if hx_u in cols:
            return cols.index(hx_u)
        pal_rgb = np.asarray([_hex_a_rgb(c) for c in cols], dtype=np.float32)
        t_rgb = np.asarray(_hex_a_rgb(hx_u), dtype=np.float32)
        return int(np.argmin(np.sum((pal_rgb - t_rgb) ** 2, axis=1)))

    i_txt = _idx_color(color_texto)
    i_bg = _idx_color(color_fondo)
    et_out = etiquetas.copy()
    m_out = mascara.copy()
    # Pequeño parche limpio detrás de los dígitos (solo dentro del torso).
    for yy in range(max(0, y0 - 1), min(h, y0 + th + 1)):
        for xx in range(max(0, x0 - 1), min(w, x0 + tw + 1)):
            if m_out[yy, xx]:
                et_out[yy, xx] = i_bg
    for di, ch in enumerate(digitos):
        glyph = _FONT_3X5[ch]
        gx = x0 + di * 4
        for ry, row in enumerate(glyph):
            for rx, bit in enumerate(row):
                if bit == "1":
                    px, py = gx + rx, y0 + ry
                    if 0 <= px < w and 0 <= py < h:
                        et_out[py, px] = i_txt
                        m_out[py, px] = True
    return et_out, m_out


def svg_a_8bit(svg: str, alto_px: int = 48, ancho_px: int | None = None,
               paleta: str | list[str] | dict | None = None,
               paleta_modelo: dict | None = None,
               escala: int = 8, contorno: bool = True, color_contorno: str = "",
               dither: float = 0.0, umbral_alfa: int = 96, margen: int = 1,
               max_colores: int = 16, fondo: str = "",
               metodo: str = "box",
               filtro_calidos: bool = True,
               caja_fija: tuple[float, float, float, float] | None = None,
               numero_jersey: str = "",
               numero_ancla_svg: tuple[float, float] | None = None,
               color_numero: str = "") -> dict:
    """Convierte un SVG cualquiera en un sprite 8 bits nítido (PNG + SVG rectilíneo).

    Mejoras integradas de las skills `sprite-batalla-gba`, `animar-sprites` y `rig-pixel-wf`:
      - `caja_fija`: (vx, vy, vw, vh) fija escala común y pie entre poses (cero saltos de tamaño).
      - `filtro_calidos`: evita halos rosas/cafés en bordes antialias (`r > b + 25`).
      - `metodo`: `"box"` (rápido) o `"pixeloe"` (usa PixelOE sobre pre-escala 6× si está instalado).
      - `numero_jersey`: redibuja dígitos en fuente bitmap 3×5 legible sobre el pecho.
    """
    return svgs_a_8bit([svg], alto_px=alto_px, ancho_px=ancho_px, paleta=paleta, paleta_modelo=paleta_modelo,
                       escala=escala, contorno=contorno, color_contorno=color_contorno, dither=dither,
                       umbral_alfa=umbral_alfa, margen=margen, max_colores=max_colores, fondo=fondo, metodo=metodo,
                       filtro_calidos=filtro_calidos, caja_fija=caja_fija, numeros_jersey=[numero_jersey],
                       numeros_ancla_svg=[numero_ancla_svg], color_numero=color_numero)[0]


def svgs_a_8bit(svgs: list[str], alto_px: int = 48, ancho_px: int | None = None,
                paleta: str | list[str] | dict | None = None,
                paleta_modelo: dict | None = None,
                escala: int = 8, contorno: bool = True, color_contorno: str = "",
                dither: float = 0.0, umbral_alfa: int = 96, margen: int = 1,
                max_colores: int = 16, fondo: str = "",
                metodo: str = "box",
                filtro_calidos: bool = True,
                caja_fija: tuple[float, float, float, float] | None = None,
                numeros_jersey: list[str] | None = None,
                numeros_ancla_svg: list[tuple[float, float] | None] | None = None,
                color_numero: str = "",
                solo_imagen: bool = False) -> list[dict]:
    """`svg_a_8bit` para un lote de cuadros: los renders de alta resolución se reparten entre procesos
    (`raster.py`) y el resultado es idéntico al de llamar `svg_a_8bit` cuadro por cuadro.
    `solo_imagen=True` omite los PNG en bytes y el SVG rectilíneo (devuelve `imagen`/`imagen_nativa`)."""
    alto_px = max(8, min(256, int(alto_px)))
    escala = max(1, min(32, int(escala)))
    margen = max(0, min(8, int(margen)))
    cols = resolver_paleta_8bit(paleta, paleta_modelo=paleta_modelo, max_colores=max_colores)
    pal_rgb = np.asarray([_hex_a_rgb(hx) for hx in cols], dtype=np.float32)
    numeros = list(numeros_jersey or [""] * len(svgs))
    anclas = list(numeros_ancla_svg or [None] * len(svgs))
    planes = [_plan_8bit(s, alto_px, ancho_px, margen, metodo, caja_fija, a) for s, a in zip(svgs, anclas)]
    if planes:
        limites.revisar_salida(max(p["target_w"] for p in planes) * escala, alto_px * escala, len(planes))
        limites.revisar_salida(max(p["rw"] for p in planes), max(p["rh"] for p in planes))
    avance.marcar("Dibujando la versión de 8 bits", 0, len(planes))
    pngs = raster.rasterizar([(p["svg"], p["rw"], p["rh"], "") for p in planes])
    salida = []
    for plan, png, num in avance.recorrer(zip(planes, pngs, numeros), "Pasando a 8 bits"):
        canvas, metodo_usado, num_px_pos = _bajar_8bit(plan, png, alto_px, margen, metodo)
        salida.append(_cuantizar_canvas_8bit(
            canvas, cols=cols, pal_rgb=pal_rgb, escala=escala, contorno=contorno,
            color_contorno=color_contorno, dither=dither, umbral_alfa=umbral_alfa,
            fondo=fondo, filtro_calidos=filtro_calidos, numero_jersey=num,
            num_px_pos=num_px_pos, color_numero=color_numero, metodo=metodo_usado, solo_imagen=solo_imagen,
        ))
    return salida


def _plan_8bit(svg: str, alto_px: int, ancho_px: int | None, margen: int, metodo: str,
               caja_fija: tuple[float, float, float, float] | None,
               numero_ancla_svg: tuple[float, float] | None) -> dict:
    """Qué SVG renderizar en alta resolución y cómo encajarlo después en la rejilla (sin renderizar aún)."""
    w0, h0, vb = creativo._svg_dim(svg)
    inner_h = max(4, alto_px - margen * 2)
    if ancho_px is not None:
        inner_w = max(4, int(ancho_px) - margen * 2)
        target_w = int(ancho_px)
    else:
        src_w, src_h = (caja_fija[2], caja_fija[3]) if caja_fija else (w0, h0)
        ratio = src_w / max(1.0, src_h)
        inner_w = max(4, int(round(inner_h * ratio)))
        target_w = inner_w + margen * 2
    plan = {"target_w": target_w, "inner_w": inner_w, "inner_h": inner_h, "vb": vb, "caja": caja_fija,
            "ancla": numero_ancla_svg}
    if caja_fija is not None:
        cx0, cy0, cw, ch = caja_fija
        f_fit = min(inner_w / max(1.0, cw), inner_h / max(1.0, ch))
        nw = max(1, int(round(cw * f_fit)))
        nh = max(1, int(round(ch * f_fit)))
        # Re-encuadrar viewBox a caja_fija para conservar escala y pie idénticos entre poses.
        svg_fit = _RE_VB.sub(f'viewBox="{cx0:.3f} {cy0:.3f} {cw:.3f} {ch:.3f}"', svg, count=1)
        svg_fit = _RE_W.sub(f'width="{nw}"', svg_fit, count=1)
        svg_fit = _RE_H.sub(f'height="{nh}"', svg_fit, count=1)
        pre_factor = 6 if metodo == "pixeloe" else 4
        plan.update(svg=svg_fit, rw=nw * pre_factor, rh=nh * pre_factor, nw=nw, nh=nh)
    else:
        os_factor = 6 if metodo == "pixeloe" else 4
        plan.update(svg=svg, rw=inner_w * os_factor, rh=inner_h * os_factor, os_factor=os_factor)
    return plan


def _bajar_8bit(plan: dict, hi_png: bytes, alto_px: int, margen: int,
                metodo: str) -> tuple[Image.Image, str, tuple[int, int] | None]:
    """Render de alta resolución -> lienzo RGBA a tamaño de rejilla (+ posición del número en px)."""
    target_w, inner_w, inner_h, vb = plan["target_w"], plan["inner_w"], plan["inner_h"], plan["vb"]
    numero_ancla_svg = plan["ancla"]
    num_px_pos: tuple[int, int] | None = None
    if plan["caja"] is not None:
        cx0, cy0, cw, ch = plan["caja"]
        nw, nh = plan["nw"], plan["nh"]
        px_off = (target_w - nw) // 2
        py_off = alto_px - margen - nh
        im_rec = Image.open(io.BytesIO(hi_png)).convert("RGBA")
        if numero_ancla_svg is not None:
            nx_s, ny_s = numero_ancla_svg
            num_px_pos = (
                int(round(px_off + (nx_s - cx0) * nw / max(1.0, cw))),
                int(round(py_off + (ny_s - cy0) * nh / max(1.0, ch))),
            )
    else:
        os_factor = plan["os_factor"]
        hi_im = Image.open(io.BytesIO(hi_png)).convert("RGBA")
        hi_arr = np.asarray(hi_im, dtype=np.uint8)
        ys, xs = np.nonzero(hi_arr[..., 3] >= 64)
        if len(xs):
            x0, x1 = int(xs.min()), int(xs.max()) + 1
            y0, y1 = int(ys.min()), int(ys.max()) + 1
            recorte = hi_arr[y0:y1, x0:x1]
            im_rec = Image.fromarray(recorte, "RGBA")
            rw, rh = im_rec.size
            f_fit = min(inner_w / max(1, rw), inner_h / max(1, rh))
            nw = max(1, int(round(rw * f_fit)))
            nh = max(1, int(round(rh * f_fit)))
            px_off = (target_w - nw) // 2
            py_off = max(margen, alto_px - margen - nh)
            if numero_ancla_svg is not None:
                nx_s, ny_s = numero_ancla_svg
                fx_hi = (inner_w * os_factor) / max(1.0, vb[2])
                fy_hi = (inner_h * os_factor) / max(1.0, vb[3])
                hx = (nx_s - vb[0]) * fx_hi - x0
                hy = (ny_s - vb[1]) * fy_hi - y0
                num_px_pos = (
                    int(round(px_off + hx * nw / max(1.0, rw))),
                    int(round(py_off + hy * nh / max(1.0, rh))),
                )
        else:
            im_rec = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
            nw, nh, px_off, py_off = 1, 1, target_w // 2, alto_px // 2

    # Downsample: PixelOE opcional (pre-escalado 6×, regla `sprite-batalla-gba`) o BOX rápido.
    metodo_usado = "box"
    im_small = None
    if metodo == "pixeloe":
        try:
            import torch  # noqa: F401
            from pixeloe.torch.pixelize import pixelize
            # Compuesto sobre magenta para detectar silueta sin halos.
            bg_mag = Image.new("RGBA", im_rec.size, (255, 0, 255, 255))
            bg_mag.alpha_composite(im_rec)
            t_img = bg_mag.convert("RGB")
            res_oe = pixelize(t_img, target_size=max(nw, nh), mode="contrast", no_post_upscale=True)
            if isinstance(res_oe, Image.Image):
                oe_rgb = np.asarray(res_oe.resize((nw, nh), Image.Resampling.NEAREST), dtype=np.uint8)
                alpha_box = np.asarray(im_rec.resize((nw, nh), Image.Resampling.BOX))[..., 3]
                out_oe = np.dstack([oe_rgb, alpha_box])
                im_small = Image.fromarray(out_oe, "RGBA")
                metodo_usado = "pixeloe"
        except Exception:
            im_small = None
    if im_small is None:
        im_small = im_rec.resize((nw, nh), Image.Resampling.BOX)

    canvas = Image.new("RGBA", (target_w, alto_px), (0, 0, 0, 0))
    canvas.alpha_composite(im_small, (px_off, py_off))
    return canvas, metodo_usado, num_px_pos


def _cuantizar_canvas_8bit(
    canvas: Image.Image,
    cols: list[str],
    pal_rgb: np.ndarray,
    escala: int = 8,
    contorno: bool = True,
    color_contorno: str = "",
    dither: float = 0.0,
    umbral_alfa: int = 96,
    fondo: str = "",
    filtro_calidos: bool = True,
    numero_jersey: str = "",
    num_px_pos: tuple[int, int] | None = None,
    color_numero: str = "",
    metodo: str = "box",
    solo_imagen: bool = False,
) -> dict:
    """Cuantiza un lienzo RGBA de tamaño nativo a sprite 8 bits + SVG rectilíneo."""
    target_w, alto_px = canvas.size
    arr = np.asarray(canvas, dtype=np.uint8)
    mask = arr[..., 3] >= int(umbral_alfa)

    rgb = arr[..., :3].astype(np.float32)
    if dither and dither > 0:
        yy, xx = np.indices((alto_px, target_w))
        bayer = _BAYER_4[yy % 4, xx % 4][..., None] * (float(dither) * 48.0)
        rgb = np.clip(rgb + bayer, 0.0, 255.0)

    etiquetas = np.zeros((alto_px, target_w), dtype=np.int32)
    if mask.any():
        es_calido_pal = (pal_rgb[:, 0] - pal_rgb[:, 2]) > 30.0
        lum_pal = 0.299 * pal_rgb[:, 0] + 0.587 * pal_rgb[:, 1] + 0.114 * pal_rgb[:, 2]
        tiene_frio_claro = bool(np.any(~es_calido_pal & (lum_pal > 160.0)))
        pesos_sqrt = np.sqrt(np.asarray([0.299, 0.587, 0.114], dtype=np.float32))
        rgb_m = rgb[mask]
        diff = (rgb_m[:, None, :] - pal_rgb[None, :, :]) * pesos_sqrt[None, None, :]
        dist2 = np.sum(diff * diff, axis=2)
        if filtro_calidos and tiene_frio_claro and np.any(es_calido_pal) and not np.all(es_calido_pal):
            px_frio = (rgb_m[:, 0] - rgb_m[:, 2]) <= 25.0
            dist2 = np.where(px_frio[:, None] & es_calido_pal[None, :], 1e12, dist2)
        etiquetas[mask] = np.argmin(dist2, axis=1).astype(np.int32)

    if contorno and mask.any():
        if color_contorno and color_contorno.startswith("#"):
            hx_c = color_contorno.upper()
            if hx_c not in cols:
                cols = [hx_c] + cols
                etiquetas = etiquetas + 1
                idx_tinta = 0
            else:
                idx_tinta = cols.index(hx_c)
        else:
            idx_tinta = 0
        etiquetas, mask = _agregar_contorno(etiquetas, mask, idx_tinta)

    if numero_jersey and num_px_pos is not None:
        c_num = color_numero or (cols[1] if len(cols) > 1 else cols[0])
        c_bg = cols[-1]
        etiquetas, mask = _pintar_numero_px(
            etiquetas, mask, cols, str(numero_jersey),
            num_px_pos[0], num_px_pos[1], color_texto=c_num, color_fondo=c_bg,
        )

    pal_u8 = np.asarray([_hex_a_rgb(hx) for hx in cols], dtype=np.uint8)
    out_rgba = np.zeros((alto_px, target_w, 4), dtype=np.uint8)
    out_rgba[mask, :3] = pal_u8[etiquetas[mask]]
    out_rgba[mask, 3] = 255
    if fondo:
        fr, fg, fb = _hex_a_rgb(fondo)
        bg = np.full_like(out_rgba, (fr, fg, fb, 255))
        bg[mask] = out_rgba[mask]
        out_rgba = bg

    im_nat = Image.fromarray(out_rgba, "RGBA")
    im_esc = im_nat.resize((target_w * escala, alto_px * escala), Image.Resampling.NEAREST)
    b_nat, b_esc = io.BytesIO(), io.BytesIO()
    if not solo_imagen:
        im_nat.save(b_nat, "PNG")
        im_esc.save(b_esc, "PNG")

    usados = sorted({cols[int(i)] for i in np.unique(etiquetas[mask])}) if mask.any() else []
    return {
        "png": b_esc.getvalue(),
        "png_nativo": b_nat.getvalue(),
        "imagen": im_esc,
        "imagen_nativa": im_nat,
        "svg": "" if solo_imagen else _svg_rectilineo(etiquetas, mask, cols, escala),
        "ancho_px": target_w,
        "alto_px": alto_px,
        "ancho": target_w * escala,
        "alto": alto_px * escala,
        "escala": escala,
        "paleta": usados,
        "colores_total": len(usados),
        "metodo": metodo,
    }


def imagen_a_8bit(img: Image.Image | np.ndarray | bytes,
                  alto_px: int = 64, ancho_px: int | None = None,
                  paleta: str | list[str] | dict | None = "wf",
                  escala: int = 6, contorno: bool = True, color_contorno: str = "",
                  dither: float = 0.0, umbral_alfa: int = 96, margen: int = 1,
                  max_colores: int = 16, fondo: str = "", metodo: str = "box",
                  filtro_calidos: bool = True,
                  caja_fija: tuple[int, int, int, int] | None = None) -> dict:
    """Convierte cualquier imagen RGBA (sprite Gemini, render, etc.) en 8 bits nítido."""
    if isinstance(img, (bytes, bytearray)):
        im = Image.open(io.BytesIO(img)).convert("RGBA")
    elif isinstance(img, np.ndarray):
        im = Image.fromarray(img).convert("RGBA")
    else:
        im = img.convert("RGBA")

    alto_px = max(8, min(256, int(alto_px)))
    escala = max(1, min(32, int(escala)))
    margen = max(0, min(8, int(margen)))
    cols = resolver_paleta_8bit(paleta, max_colores=max_colores)
    pal_rgb = np.asarray([_hex_a_rgb(hx) for hx in cols], dtype=np.float32)

    inner_h = max(4, alto_px - margen * 2)
    if caja_fija is not None:
        im_rec = im.crop(caja_fija)
    else:
        bbox = im.getchannel("A").getbbox()
        im_rec = im.crop(bbox) if bbox else im

    rw, rh = im_rec.size
    if ancho_px is not None:
        target_w = int(ancho_px)
        inner_w = max(4, target_w - margen * 2)
    else:
        inner_w = max(4, int(round(inner_h * rw / max(1, rh))))
        target_w = inner_w + margen * 2

    f_fit = min(inner_w / max(1, rw), inner_h / max(1, rh))
    nw = max(1, int(round(rw * f_fit)))
    nh = max(1, int(round(rh * f_fit)))
    px_off = (target_w - nw) // 2
    py_off = max(margen, alto_px - margen - nh)

    metodo_usado = "box"
    im_small = None
    if metodo == "pixeloe":
        try:
            import torch  # noqa: F401
            from pixeloe.torch.pixelize import pixelize
            pre = im_rec.resize((nw * 6, nh * 6), Image.Resampling.LANCZOS)
            bg_mag = Image.new("RGBA", pre.size, (255, 0, 255, 255))
            bg_mag.alpha_composite(pre)
            res_oe = pixelize(bg_mag.convert("RGB"), target_size=max(nw, nh), mode="contrast", no_post_upscale=True)
            if isinstance(res_oe, Image.Image):
                oe_rgb = np.asarray(res_oe.resize((nw, nh), Image.Resampling.NEAREST), dtype=np.uint8)
                alpha_box = np.asarray(pre.resize((nw, nh), Image.Resampling.BOX))[..., 3]
                im_small = Image.fromarray(np.dstack([oe_rgb, alpha_box]), "RGBA")
                metodo_usado = "pixeloe"
        except Exception:
            im_small = None
    if im_small is None:
        im_small = im_rec.resize((nw, nh), Image.Resampling.BOX)

    canvas = Image.new("RGBA", (target_w, alto_px), (0, 0, 0, 0))
    canvas.alpha_composite(im_small, (px_off, py_off))
    return _cuantizar_canvas_8bit(
        canvas, cols=cols, pal_rgb=pal_rgb, escala=escala, contorno=contorno,
        color_contorno=color_contorno, dither=dither, umbral_alfa=umbral_alfa,
        fondo=fondo, filtro_calidos=filtro_calidos, metodo=metodo_usado,
    )


def _numero_en_coordenadas_svg(r: dict, svg_str: str) -> tuple[float, float] | None:
    anclas = r.get("anclas") or {}
    if "pecho" not in anclas:
        return None
    ax, ay = anclas["pecho"]
    return (float(ax), float(ay))


def paleta_de_plantilla(nombre_o_ruta) -> str:
    """Paleta 8 bits por defecto: la de la ficha del personaje; "wf" si la plantilla no tiene ficha."""
    ficha = plantillas.ficha_de_modelo(*plantillas.construir_modelo(nombre_o_ruta))
    return (ficha.get("paleta_8bit") or "plantilla") if ficha else "wf"


def plantilla_a_8bit(nombre_o_ruta: str | Path, pose: str | dict | None = None,
                     expresion: str | dict | None = None,
                     paleta_plantilla: str | dict | None = None,
                     accesorios: list[dict] | None = None,
                     alto_px: int = 48, ancho_px: int | None = None,
                     paleta_8bit: str | list[str] | None = "plantilla",
                     escala: int = 8, contorno: bool = True,
                     dither: float = 0.0, fondo: str = "",
                     metodo: str = "box",
                     numero_jersey: str = "") -> dict:
    """Renderiza una pose de plantilla directamente como sprite 8 bits nítido."""
    r = plantillas.render_plantilla(
        nombre_o_ruta, paleta=paleta_plantilla, pose=pose,
        expresion=expresion, accesorios=accesorios, alto=720,
    )
    ficha = plantillas.ficha_de_modelo(r["modelo"], r["meta"])
    num_txt = numero_jersey or str(ficha.get("numero") or "")
    num_pos = _numero_en_coordenadas_svg(r, r["svg"]) if num_txt and not accesorios else None
    sp = svg_a_8bit(
        r["svg"], alto_px=alto_px, ancho_px=ancho_px,
        paleta=paleta_8bit, paleta_modelo=r["modelo"].paleta,
        escala=escala, contorno=contorno, dither=dither, fondo=fondo,
        metodo=metodo, numero_jersey=num_txt, numero_ancla_svg=num_pos,
        filtro_calidos=bool(ficha.get("filtro_calidos", not ficha)),
    )
    sp["plantilla"] = r["modelo"].plantilla
    return sp


def generar_hoja_8bit(nombre_o_ruta: str | Path, poses: list[str] | None = None,
                      preset_anim: str | None = None,
                      paleta_plantilla: str | dict | None = None,
                      paleta_8bit: str | list[str] | None = "plantilla",
                      alto_px: int = 48, ancho_px: int | None = None,
                      escala: int = 6, contorno: bool = True,
                      dither: float = 0.0, fps: int = 8,
                      columnas: int = 0, metodo: str = "box",
                      numero_jersey: str = "") -> dict:
    """Genera una hoja de sprites 8 bits completa con escala común y atlas TexturePacker."""
    from . import piezas as pz
    modelo, meta = plantillas.construir_modelo(nombre_o_ruta, paleta=paleta_plantilla)
    cuadros: list[tuple[str, str, dict]] = []

    if preset_anim:
        anim_res = animacion.animar_rig(modelo, {"preset": preset_anim}, {"fps": fps, "escala": 1.0, "rasterizar": False})
        for i, (svg_f, pose_info) in enumerate(zip(anim_res["svg_frames"], anim_res["poses"])):
            cuadros.append((f"{preset_anim}_{i:02d}", svg_f, pose_info.get("piezas") or {}))
    else:
        lista_poses = poses or list((meta.get("poses") or {}).keys()) or ["reposo"]
        for nom in lista_poses:
            r = plantillas.render_plantilla(nombre_o_ruta, paleta=paleta_plantilla, pose=nom, alto=720)
            cuadros.append((str(nom), r["svg"], r["pose"]))

    # Escala común + anclaje por pies (reglas `rig-pixel-wf` + `animar-sprites`): cero saltos de tamaño.
    pad_w = max(48.0, modelo.ancho * 0.14)
    pad_top = max(48.0, modelo.alto * 0.08)
    pad_bot = max(24.0, modelo.alto * 0.04)
    caja_fija = (-pad_w, -pad_top, modelo.ancho + 2 * pad_w, modelo.alto + pad_top + pad_bot)

    if ancho_px is None:
        celda_w = max(alto_px, int(round(alto_px * caja_fija[2] / max(1.0, caja_fija[3]))))
    else:
        celda_w = int(ancho_px)

    ficha = plantillas.ficha_de_modelo(modelo, meta)
    num_txt = numero_jersey or str(ficha.get("numero") or "")
    ims_esc: list[Image.Image] = []
    ims_nat: list[Image.Image] = []
    etiquetas_frames: list[str] = []
    paleta_global: set[str] = set()
    frames_atlas: dict[str, dict] = {}
    anclas = []
    for _nombre_f, _svg_f, pose_f in cuadros:
        anclas_f = pz.anclas_mundo(modelo, pose_f)
        anclas.append(tuple(anclas_f["pecho"]) if (num_txt and "pecho" in anclas_f) else None)
    sprites = svgs_a_8bit(
        [svg_f for _, svg_f, _ in cuadros], alto_px=alto_px, ancho_px=celda_w,
        paleta=paleta_8bit, paleta_modelo=modelo.paleta,
        escala=escala, contorno=contorno, dither=dither,
        metodo=metodo, caja_fija=caja_fija, filtro_calidos=bool(ficha.get("filtro_calidos", not ficha)),
        numeros_jersey=[num_txt] * len(cuadros), numeros_ancla_svg=anclas, solo_imagen=True,
    )
    for (nombre_f, _svg_f, _pose_f), sp in zip(cuadros, sprites):
        ims_esc.append(sp["imagen"])
        ims_nat.append(sp["imagen_nativa"])
        etiquetas_frames.append(nombre_f)
        paleta_global.update(sp["paleta"])

    cols_n = int(columnas) if columnas and columnas > 0 else min(len(ims_esc), max(1, int(np.ceil(np.sqrt(len(ims_esc))))))
    hoja_esc, hoja_meta = pixelart.sprite_sheet(ims_esc, cols_n)
    hoja_nat, _ = pixelart.sprite_sheet(ims_nat, cols_n)
    durs = [int(round(1000.0 / max(1, int(fps))))] * len(ims_esc)
    # Formato atlas compatible con TexturePacker/Phaser (de `animar-sprites`).
    fw, fh = ims_esc[0].size if ims_esc else (celda_w * escala, alto_px * escala)
    for idx_f, nombre_f in enumerate(etiquetas_frames):
        col = idx_f % cols_n
        fil = idx_f // cols_n
        frames_atlas[nombre_f] = {
            "frame": {"x": col * fw, "y": fil * fh, "w": fw, "h": fh},
            "pivot": {"x": 0.5, "y": 1.0},
        }
    hoja_meta.update({
        "plantilla": modelo.plantilla,
        "escala_comun": True,
        "alineado": "pies",
        "frames": etiquetas_frames,
        "atlas": frames_atlas,
        "animations": {
            preset_anim or "poses": {"frames": etiquetas_frames, "ms": durs, "bucle": True}
        },
        "celda_px": [celda_w, alto_px],
        "escala": escala,
        "fps": int(fps),
        "duraciones_ms": durs,
        "paleta": sorted(paleta_global),
    })

    b_hoja, b_nat = io.BytesIO(), io.BytesIO()
    hoja_esc.save(b_hoja, "PNG")
    hoja_nat.save(b_nat, "PNG")
    return {
        "hoja_png": b_hoja.getvalue(),
        "hoja_nativa_png": b_nat.getvalue(),
        "hoja_json": json.dumps(hoja_meta, ensure_ascii=False, indent=2),
        "gif": pixelart.png_gif(ims_esc, durs),
        "apng": pixelart.png_apng(ims_esc, durs),
        "frames_png": [
            (f"{i:02d}_{nom}.png", _bytes_png(im))
            for i, (nom, im) in enumerate(zip(etiquetas_frames, ims_esc))
        ],
        "meta": hoja_meta,
    }


def _bytes_png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()
