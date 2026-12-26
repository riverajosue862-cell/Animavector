"""Herramientas vectoriales para poses, sprites, composiciones y estilo de cartel.

La geometria se mantiene como trazos SVG locales; no se llama a servicios externos.
"""
from __future__ import annotations

import base64
import io
import json
import math
import re
import xml.etree.ElementTree as ET
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from . import animacion, limites, motor, pixelart
from . import geometria as geo

PALETA_WF = ["#083C47", "#0B7279", "#39D5D2", "#7BE2E1", "#FFFFFF"]
CREMA = "#F2EAD3"
# Balón de White Foxies: cuero marrón, franjas blancas y cuerdas. Única excepción
# deliberada a la paleta de marca (regla de la marca): el balón SIEMPRE
# va marrón con franjas blancas y cuerdas, en cualquier pieza y en 8 bits.
CUERO = "#8B5A2B"
CUERO_CLARO = "#C08A52"
CUERO_OSCURO = "#5C3A1E"


def _png(rgba: np.ndarray) -> bytes:
    b = io.BytesIO()
    Image.fromarray(np.asarray(rgba, np.uint8), "RGBA").save(b, "PNG")
    return b.getvalue()


def _svg_dim(svg: str) -> tuple[int, int, tuple[float, float, float, float]]:
    root = ET.fromstring(svg)
    vb = root.attrib.get("viewBox")
    if vb:
        vals = [float(x) for x in re.split(r"[ ,]+", vb.strip())]
        x, y, w, h = vals
    else:
        x = y = 0.0
        w = float(re.sub(r"[^0-9.]", "", root.attrib.get("width", "1")) or 1)
        h = float(re.sub(r"[^0-9.]", "", root.attrib.get("height", "1")) or 1)
    W = int(float(re.sub(r"[^0-9.]", "", root.attrib.get("width", str(w))) or w))
    H = int(float(re.sub(r"[^0-9.]", "", root.attrib.get("height", str(h))) or h))
    return max(1, W), max(1, H), (x, y, w, h)


def _render_svg(svg: str, ancho: int | None = None, alto: int | None = None) -> bytes:
    try:
        import resvg_py
    except Exception as e:
        raise RuntimeError("Falta resvg_py para renderizar SVG a PNG.") from e
    w0, h0, _ = _svg_dim(svg)
    limites.revisar_salida(int(ancho or w0), int(alto or h0))
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, width=int(ancho or w0), height=int(alto or h0)))


def _leer_svg_imagen(valor) -> tuple[str, int, int]:
    """Devuelve SVG y sus dimensiones visibles, aceptando texto o ruta SVG/PNG."""
    if isinstance(valor, dict) and ("rig" in valor or "pose" in valor):
        rig = valor.get("rig")
        if isinstance(rig, (str, Path)):
            s = str(rig)
            rig = json.loads(Path(s).read_text(encoding="utf-8-sig")) if Path(s).exists() else json.loads(s)
        if not isinstance(rig, dict):
            raise ValueError("Una fuente rig necesita rig.json como objeto o ruta.")
        from . import piezas
        modelo = piezas.ModeloRig.desde_dict(rig)
        r = animacion.posar_rig(modelo, valor.get("pose") or {}, int(valor.get("alto") or 1200))
        return r["svg"], r["ancho"], r["alto"]
    if isinstance(valor, dict) and "accesorio" in valor:
        return accesorio_svg(str(valor["accesorio"]), valor.get("color")), 256, 256
    s = str(valor or "")
    if s.lstrip().startswith("<svg"):
        svg = s
    else:
        p = Path(s)
        if not p.exists():
            raise ValueError(f"La fuente no existe: {s}")
        if p.suffix.lower() == ".svg":
            svg = p.read_text(encoding="utf-8-sig")
        elif p.suffix.lower() == ".png":
            rgba = np.array(limites.abrir_imagen(p.read_bytes()).convert("RGBA"))
            a = rgba[..., 3]
            ys, xs = np.nonzero(a > 0)
            if len(xs):
                x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
                rgba = rgba[y0:y1, x0:x1]
            h, w = rgba.shape[:2]
            b64 = base64.b64encode(_png(rgba)).decode("ascii")
            svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
                   f'<image width="{w}" height="{h}" href="data:image/png;base64,{b64}"/></svg>')
        else:
            raise ValueError("La fuente debe ser SVG, PNG o {rig, pose}.")
    W, H, _ = _svg_dim(svg)
    return svg, W, H


def depixelar(datos: bytes, opciones: dict | None = None) -> dict:
    """Reduce el ruido JPEG a una paleta y suaviza la rejilla con curvas Potrace.

    Mantiene las etiquetas de cada celda. Potrace ajusta curvas a las islas y agujeros,
    un sustituto local y determinista de las curvas B-spline del artículo de 2011.
    """
    op = dict(opciones or {})
    op.setdefault("colores", 16)
    op.setdefault("tolerancia", 22)
    op.setdefault("quitar_fondo", True)
    op.setdefault("tolerancia_fondo", 20)
    op.setdefault("escala", 1)
    # A real alpha channel defines the background completely; color flood fill may
    # otherwise erase white fur or any foreground color touching the crop boundary.
    imagen_src = motor.cargar(datos)
    if op.get("recorte") is not None:
        c = [int(v) for v in op["recorte"]]
        if len(c) != 4:
            raise ValueError("'recorte' debe ser [x0,y0,x1,y1].")
        x0, y0, x1, y1 = c
        x0, y0, x1, y1 = max(0, x0), max(0, y0), min(imagen_src.width, x1), min(imagen_src.height, y1)
        if x1 <= x0 or y1 <= y0:
            raise ValueError("El recorte no intersecta la imagen.")
        imagen_src = imagen_src.crop((x0, y0, x1, y1))
        b = io.BytesIO()
        imagen_src.save(b, "PNG")
        datos = b.getvalue()
    rgba_src = np.asarray(imagen_src)
    if np.any(rgba_src[..., 3] < 128):
        op["quitar_fondo"] = False
    r = pixelart.vectorizar_pixel(datos, op)
    alto = max(1, min(12000, int(op.get("alto", 2000))))
    # Feed the exact color labels to the installed spline tracer. Its internal color
    # averaging is removed afterward by snapping every path fill back to the chosen palette.
    factor_traza = max(1, min(8, int(op.get("escala_traza", 4))))
    grid_png = pixelart.png_de_etiquetas(r.etiquetas, r.colores, factor_traza)
    gw, gh = r.ancho * factor_traza, r.alto * factor_traza
    n_col = max(1, len(r.colores))
    detalle = int(op.get("detalle_min", 0))
    suav = float(op.get("suavizado", 1.0))
    if max(gw, gh) <= motor.MAX_LADO:
        svg_raw = motor._vtracer(
            grid_png,
            img_format="png",
            colormode="color",
            hierarchical="stacked",
            mode="spline",
            filter_speckle=max(1, int(np.sqrt(max(1, detalle)))),
            color_precision=max(1, min(8, (n_col or 8) // 2 + 3)),
            layer_difference=max(4, int(64 / (n_col or 8) * 2)),
            corner_threshold=int(60 + 60 * (suav - 1)),
            length_threshold=4.0,
            splice_threshold=45,
            path_precision=3,
        )
        vw, vh = gw, gh
    else:
        resultado = motor.vectorizar(grid_png, {
            "modo": "color", "motor": "vtracer", "quitar_fondo": False,
            "paleta": ",".join(r.colores), "colores": n_col,
            "escala": 1, "desenfoque": 0, "aplanar": 0,
            "detalle_min": detalle, "suavizado": suav,
        })
        svg_raw = resultado.svg()
        vw, vh = resultado.ancho, resultado.alto
    root = ET.fromstring(svg_raw)
    palette_rgb = np.asarray(pixelart.hex_a_rgb(r.colores), np.int16)
    for el in root.iter():
        fill = el.attrib.get("fill")
        if fill and fill.startswith("#") and len(fill) == 7 and len(palette_rgb):
            rgb = np.asarray([int(fill[i:i + 2], 16) for i in (1, 3, 5)], np.int16)
            nearest = int(np.argmin(np.sum((palette_rgb - rgb) ** 2, axis=1)))
            el.attrib["fill"] = r.colores[nearest]
    root.attrib["width"] = str(max(1, int(round(alto * r.ancho / max(1, r.alto)))))
    root.attrib["height"] = str(alto)
    ET.register_namespace("", "http://www.w3.org/2000/svg")
    root.attrib["viewBox"] = f"0 0 {vw} {vh}"
    svg = ET.tostring(root, encoding="unicode")
    ancho = int(root.attrib["width"])
    png = _render_svg(svg, ancho, alto)
    return {"svg": svg, "png": png, "ancho": ancho, "alto": alto, "px": r.px,
            "paleta": r.colores, "rejilla": [r.ancho, r.alto], "metodo": "rejilla + paleta exacta + curvas spline locales"}


# Coordenadas portadas del layout de adaptar_sprites.py (hoja Gemini 1408x768).
_R1 = (40, 226, 228)
_R2 = (262, 456, 458)
_R3 = (494, 690, 693)
_HERO = (25, 482, 40, 456, 458)
_NOMBRES = ["reposo", "respira", "camina-1", "camina-2", "camina-3", "corre-1", "corre-2",
            "lanza", "patea", "quita-bandera", "atrapa", "salta", "defensa", "golpe", "victoria"]


def _layout_sprites() -> list[tuple[int, int, int, int, str]]:
    def cells(row, xs):
        return [(x0, x1, row[0], row[1], name) for (x0, x1), name in zip(xs, row[2] if len(row) > 2 else [])]
    r1 = [(485, 735), (768, 962), (965, 1172), (1175, 1400)]
    r2 = [(485, 735), (737, 960), (962, 1172), (1175, 1402)]
    r3 = [(18, 256), (256, 490), (490, 724), (726, 960), (962, 1176), (1176, 1402)]
    return [_HERO[:4] + (_NOMBRES[0],)] + [
        (x0, x1, y0, y1, _NOMBRES[i])
        for row, xs, start in ((_R1, r1, 1), (_R2, r2, 5), (_R3, r3, 9))
        for j, (x0, x1) in enumerate(xs)
        for y0, y1 in [row[:2]]
        for i in [start + j]
    ]


def hoja_poses(datos: bytes, salida: str | Path, opciones: dict | None = None) -> dict:
    """Port del recorte de adaptar_sprites: hoja 5x3 mixta, títulos fuera de las celdas."""
    op = dict(opciones or {})
    img = limites.abrir_imagen(datos).convert("RGB")
    a = np.asarray(img, np.uint8)
    dest = Path(salida)
    dest.mkdir(parents=True, exist_ok=True)
    cuadros = []
    for i, (x0, x1, y0, y1, etiqueta) in enumerate(_layout_sprites()):
        x0, x1 = max(0, x0), min(img.width, x1)
        y0, y1 = max(0, y0), min(img.height, y1)
        if x1 <= x0 or y1 <= y0:
            continue
        c = a[y0:y1, x0:x1].copy()
        # Fondo claro conectado al borde; la tinta oscura cierra el pelaje claro.
        pale = c.min(axis=2) >= int(op.get("fondo_umbral", 210))
        # 4-connected flood fill keeps pale sprite pixels enclosed by diagonal line art.
        n, labels, stats, _ = cv2.connectedComponentsWithStats(pale.astype(np.uint8), connectivity=4)
        ids = np.unique(np.r_[labels[0], labels[-1], labels[:, 0], labels[:, -1]])
        fondo = np.isin(labels, ids[ids != 0])
        # Etiquetas/texto residual de fuera de la silueta: conservar solo islas grandes.
        fg = ~fondo
        n, lab, stats, _ = cv2.connectedComponentsWithStats(fg.astype(np.uint8), 8)
        keep = np.zeros(fg.shape, bool)
        min_area = max(18, int((stats[1:, cv2.CC_STAT_AREA].max(initial=0) if n > 1 else 0) * .003))
        for j in range(1, n):
            if stats[j, cv2.CC_STAT_AREA] >= min_area:
                keep |= lab == j
        if not keep.any():
            continue
        ys, xs = np.nonzero(keep)
        crop = c[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
        alpha = (keep[ys.min():ys.max() + 1, xs.min():xs.max() + 1] * 255).astype(np.uint8)
        rgba = np.dstack((crop, alpha))
        # JPEG: eliminar las motas claras del fondo y conservar el color original del sprite.
        b = io.BytesIO()
        Image.fromarray(rgba, "RGBA").save(b, "PNG")
        fname = f"{i:02d}_{etiqueta}.png"
        (dest / fname).write_bytes(b.getvalue())
        cuadros.append({"archivo": fname, "accion": etiqueta, "ancho": int(crop.shape[1]), "alto": int(crop.shape[0])})
    (dest / "poses.json").write_text(json.dumps(cuadros, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"poses": cuadros, "cantidad": len(cuadros), "directorio": str(dest)}


def accesorio_svg(tipo: str, color: str | None = None) -> str:
    """Accesorios planos de campaña; cada dibujo usa trazos de la paleta White Foxies."""
    t = tipo.strip().lower().replace("_", "-")
    ink, teal, cyan, aqua, white = PALETA_WF
    if color and color.upper() == CREMA:
        raise ValueError("El crema del papel no se permite en figuras.")
    c = color if color in PALETA_WF else teal
    anclas = {
        "megafono": (96, 180, "empuñadura"), "gorra": (128, 158, "cabeza"),
        "mascara": (128, 128, "rostro"), "podio": (128, 232, "suelo"),
        "balon": (128, 128, "centro"), "cinta": (42, 44, "mano"),
        "sillon": (128, 232, "suelo"), "confeti": (128, 128, "centro"),
    }
    drawings = {
        "megafono": (
            f'<path d="M40 86 L186 34 C198 30 206 39 206 52 V204 C206 217 198 226 186 222 L40 170 Z" fill="{white}" stroke="{ink}" stroke-width="11" stroke-linejoin="round"/>'
            f'<path d="M42 132 L202 140 V204 C202 215 195 221 186 218 L42 167 Z" fill="{aqua}" opacity="0.55"/>'
            f'<path d="M42 96 H22 C11 96 6 104 6 114 V142 C6 152 11 160 22 160 H42 Z" fill="{cyan}" stroke="{ink}" stroke-width="10" stroke-linejoin="round"/>'
            f'<path d="M62 174 L84 224 C89 236 102 241 114 236 L124 231 C132 227 132 217 126 208 L104 166 Z" fill="{teal}" stroke="{ink}" stroke-width="10" stroke-linejoin="round"/>'
            f'<path d="M138 56 V200" stroke="{teal}" stroke-width="11" stroke-linecap="round"/>'
            f'<path d="M180 42 C170 96 170 160 180 214" fill="none" stroke="{ink}" stroke-width="6" opacity="0.35"/>'
            f'<path d="M56 96 L154 62" fill="none" stroke="{white}" stroke-width="8" stroke-linecap="round" opacity="0.9"/>'
            f'<ellipse cx="192" cy="128" rx="14" ry="86" fill="{teal}" stroke="{ink}" stroke-width="9"/>'
            f'<ellipse cx="192" cy="128" rx="6" ry="38" fill="{ink}" opacity="0.65"/>'
        ),
        "gorra": (
            f'<path d="M36 138 C38 66 78 40 124 40 C172 40 198 76 198 134 Z" fill="{c}" stroke="{ink}" stroke-width="11" stroke-linejoin="round"/>'
            f'<path d="M124 42 C164 46 192 78 194 132 L138 132 C138 86 134 58 124 42 Z" fill="{ink}" opacity="0.22"/>'
            f'<path d="M52 126 C64 78 88 56 122 50" fill="none" stroke="{aqua}" stroke-width="8" stroke-linecap="round" opacity="0.75"/>'
            f'<path d="M114 44 C112 72 110 100 108 130" fill="none" stroke="{ink}" stroke-width="5" opacity="0.45"/>'
            f'<circle cx="122" cy="39" r="9" fill="{aqua}" stroke="{ink}" stroke-width="6"/>'
            f'<path d="M34 132 C94 114 156 116 226 146 C236 150 236 164 218 167 C168 176 92 174 44 162 C26 157 22 138 34 132 Z" fill="{cyan}" stroke="{ink}" stroke-width="11" stroke-linejoin="round"/>'
            f'<path d="M46 144 C100 132 162 136 212 154" fill="none" stroke="{white}" stroke-width="5" stroke-linecap="round" opacity="0.75"/>'
        ),
        "mascara": (
            f'<path d="M24 84 C70 42 186 42 232 84 C236 116 226 158 202 178 C172 160 150 158 128 178 C106 158 84 160 54 178 C30 158 20 116 24 84 Z" fill="{white}" stroke="{ink}" stroke-width="11" stroke-linejoin="round"/>'
            f'<path d="M34 128 C38 150 48 164 58 170 C84 154 106 154 128 170 C150 154 172 154 198 170 C208 164 218 150 222 128 Z" fill="{aqua}" opacity="0.45"/>'
            f'<path d="M48 100 C74 74 104 78 116 106 C112 132 76 144 48 126 Z" fill="{cyan}" stroke="{ink}" stroke-width="8" stroke-linejoin="round"/>'
            f'<path d="M208 100 C182 74 152 78 140 106 C144 132 180 144 208 126 Z" fill="{cyan}" stroke="{ink}" stroke-width="8" stroke-linejoin="round"/>'
            f'<path d="M58 104 C74 92 92 92 102 104" fill="none" stroke="{white}" stroke-width="5" stroke-linecap="round" opacity="0.8"/>'
            f'<path d="M198 104 C182 92 164 92 154 104" fill="none" stroke="{white}" stroke-width="5" stroke-linecap="round" opacity="0.8"/>'
            f'<path d="M128 60 L138 96 L128 118 L118 96 Z" fill="{teal}"/>'
            f'<path d="M116 138 L128 124 L140 138 L128 150 Z" fill="{ink}"/>'
        ),
        "podio": (
            f'<path d="M24 106 H232 V234 H24 Z" fill="{teal}" stroke="{ink}" stroke-width="11" stroke-linejoin="round"/>'
            f'<path d="M29 112 H227 V138 H29 Z" fill="{cyan}" stroke="{ink}" stroke-width="8" stroke-linejoin="round"/>'
            f'<path d="M158 138 H227 V229 H158 Z" fill="{ink}" opacity="0.18"/>'
            f'<rect x="76" y="156" width="104" height="54" rx="10" fill="{white}" stroke="{ink}" stroke-width="7"/>'
            f'<path d="M96 183 H160" stroke="{teal}" stroke-width="8" stroke-linecap="round"/>'
            f'<path d="M68 106 V78 C68 62 80 54 96 54 H108 V32 M188 106 V78 C188 62 176 54 160 54 H148 V32" fill="none" stroke="{ink}" stroke-width="10" stroke-linecap="round"/>'
            f'<ellipse cx="108" cy="28" rx="11" ry="14" fill="{cyan}" stroke="{ink}" stroke-width="7"/>'
            f'<ellipse cx="148" cy="28" rx="11" ry="14" fill="{cyan}" stroke="{ink}" stroke-width="7"/>'
        ),
        "balon": (
            f'<path d="M28 128 C28 70 76 42 128 42 C180 42 228 70 228 128 C228 186 180 214 128 214 C76 214 28 186 28 128 Z" fill="{CUERO}" stroke="{ink}" stroke-width="11"/>'
            f'<path d="M40 154 C74 196 182 196 216 154 C206 188 170 208 128 208 C86 208 50 188 40 154 Z" fill="{CUERO_OSCURO}" opacity="0.5"/>'
            f'<path d="M66 64 C96 50 160 50 190 64" fill="none" stroke="{CUERO_CLARO}" stroke-width="10" stroke-linecap="round" opacity="0.8"/>'
            f'<path d="M64 60 C82 98 82 158 64 196" fill="none" stroke="{white}" stroke-width="12" stroke-linecap="round"/>'
            f'<path d="M192 60 C174 98 174 158 192 196" fill="none" stroke="{white}" stroke-width="12" stroke-linecap="round"/>'
            f'<path d="M96 112 H160 M104 98 V126 M120 96 V128 M136 96 V128 M152 98 V126" fill="none" stroke="{CUERO_OSCURO}" stroke-width="11" stroke-linecap="round"/>'
            f'<path d="M96 112 H160 M104 98 V126 M120 96 V128 M136 96 V128 M152 98 V126" fill="none" stroke="{white}" stroke-width="7" stroke-linecap="round"/>'
        ),
        "cinta": (
            f'<path d="M40 50 Q115 80 96 122 Q76 165 145 195 Q187 211 220 175 L201 151 Q171 177 145 161 Q119 144 137 116 Q164 72 48 34 Z" fill="{cyan}" stroke="{ink}" stroke-width="11" stroke-linejoin="round"/>'
            f'<path d="M48 44 Q112 72 98 112" fill="none" stroke="{white}" stroke-width="5" stroke-linecap="round" opacity="0.75"/>'
            f'<path d="M37 39 L22 20 M48 51 L33 31" stroke="{ink}" stroke-width="8" stroke-linecap="round"/>'
        ),
        "sillon": (
            f'<path d="M52 40 Q52 20 77 20 H181 Q205 20 205 42 V121 H226 Q241 121 241 139 V208 H201 V235 H174 V208 H87 V235 H60 V208 H21 V139 Q21 121 37 121 H52 Z" fill="{teal}" stroke="{ink}" stroke-width="11" stroke-linejoin="round"/>'
            f'<path d="M68 46 H188 V116 H68 Z" fill="{cyan}" stroke="{ink}" stroke-width="6" stroke-linejoin="round"/>'
            f'<path d="M56 144 H206 V196 H56 Z" fill="{aqua}" opacity="0.35"/>'
            f'<path d="M69 51 H187 V119 H69 Z M56 144 H206" fill="none" stroke="{aqua}" stroke-width="7" stroke-linecap="round"/>'
        ),
        "confeti": (
            f'<path d="M45 44 L68 26 L84 52 L61 69 Z M160 38 L190 46 L179 75 L149 68 Z M112 94 L135 110 L114 132 L91 116 Z" fill="{cyan}" stroke="{ink}" stroke-width="6" stroke-linejoin="round"/>'
            f'<path d="M34 170 L64 158 L72 190 L42 200 Z M178 159 L205 174 L187 198 L162 183 Z" fill="{teal}" stroke="{ink}" stroke-width="6" stroke-linejoin="round"/>'
            f'<path d="M119 208 L140 193 L153 221 L132 235 Z M208 106 L228 96 L232 122 L212 126 Z" fill="{aqua}" stroke="{ink}" stroke-width="6" stroke-linejoin="round"/>'
        ),
    }
    if t not in drawings:
        raise ValueError("Accesorio desconocido. Opciones: " + ", ".join(drawings))
    ax, ay, nombre = anclas[t]
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" viewBox="0 0 256 256" '
            f'data-ancla-x="{ax}" data-ancla-y="{ay}" data-ancla-nombre="{nombre}">{drawings[t]}</svg>')


def componer(escena: dict, alto: int = 2000) -> dict:
    """Compone PNG/SVG en una escena, ordenada por z y recortada al alfa visible."""
    elementos = escena.get("elementos") if isinstance(escena, dict) else None
    if not isinstance(elementos, list) or not elementos:
        raise ValueError("La escena necesita una lista no vacía 'elementos'.")
    preparados = []
    for idx, el in enumerate(elementos):
        if not isinstance(el, dict) or "fuente" not in el:
            raise ValueError(f"Elemento {idx}: se requiere fuente.")
        svg, w, h = _leer_svg_imagen(el["fuente"])
        recorte = el.get("recorte")
        if recorte is not None:
            if not isinstance(recorte, (list, tuple)) or len(recorte) != 4:
                raise ValueError(f"Elemento {idx}: recorte debe ser [x0,y0,x1,y1] en coordenadas del SVG.")
            x0, y0, x1, y1 = (float(v) for v in recorte)
            if x1 <= x0 or y1 <= y0:
                raise ValueError(f"Elemento {idx}: el recorte debe tener ancho y alto positivos.")
            root = ET.fromstring(svg)
            root.attrib["viewBox"] = f"{x0:.5f} {y0:.5f} {x1 - x0:.5f} {y1 - y0:.5f}"
            root.attrib["width"] = str(max(1, int(round(x1 - x0))))
            root.attrib["height"] = str(max(1, int(round(y1 - y0))))
            ET.register_namespace("", "http://www.w3.org/2000/svg")
            svg = ET.tostring(root, encoding="unicode")
            w, h = max(1, int(round(x1 - x0))), max(1, int(round(y1 - y0)))
        escala = float(el.get("escala", 1))
        if escala <= 0:
            raise ValueError("La escala debe ser positiva.")
        W, H = w * escala, h * escala
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        mirror = bool(el.get("espejo", False))
        rot = float(el.get("rot", 0))
        _, _, vb = _svg_dim(svg)
        body = svg.split(">", 1)[1].rsplit("</svg>", 1)[0]
        cx, cy = x + W / 2, y + H / 2
        ancla = el.get("anclar", el.get("anchor", False))
        ancla_fuente = el.get("ancla_fuente", el.get("anchor_source"))
        if ancla:
            if isinstance(ancla_fuente, (list, tuple)) and len(ancla_fuente) == 2:
                ax, ay = float(ancla_fuente[0]), float(ancla_fuente[1])
            else:
                raiz_svg = ET.fromstring(svg)
                if "data-ancla-x" not in raiz_svg.attrib or "data-ancla-y" not in raiz_svg.attrib:
                    raise ValueError(f"Elemento {idx}: la fuente no define un punto de ancla; usa ancla_fuente [x,y].")
                ax = float(raiz_svg.attrib["data-ancla-x"])
                ay = float(raiz_svg.attrib["data-ancla-y"])
            local_x = (ax - vb[0]) * W / vb[2]
            local_y = (ay - vb[1]) * H / vb[3]
            if mirror:
                local_x = W - local_x
            dx, dy = local_x - W / 2, local_y - H / 2
            rad_ancla = math.radians(rot)
            cx = x - (dx * math.cos(rad_ancla) - dy * math.sin(rad_ancla))
            cy = y - (dx * math.sin(rad_ancla) + dy * math.cos(rad_ancla))
        trans = f"translate({cx:.4f} {cy:.4f}) rotate({rot:.4f}) translate({-W / 2:.4f} {-H / 2:.4f}) "
        if mirror:
            trans += f"translate({W:.4f} 0) scale(-1 1) "
        trans += f"scale({W / vb[2]:.8f} {H / vb[3]:.8f}) translate({-vb[0]:.4f} {-vb[1]:.4f})"
        prepared = f'<g transform="{trans}">{body}</g>'
        rad = math.radians(rot)
        corners = [(xx, yy) for xx, yy in ((-W / 2, -H / 2), (W / 2, -H / 2), (W / 2, H / 2), (-W / 2, H / 2))]
        rot_corners = [(cx + xx * math.cos(rad) - yy * math.sin(rad),
                        cy + xx * math.sin(rad) + yy * math.cos(rad)) for xx, yy in corners]
        ex0, ex1 = min(xx for xx, _ in rot_corners), max(xx for xx, _ in rot_corners)
        ey0, ey1 = min(yy for _, yy in rot_corners), max(yy for _, yy in rot_corners)
        preparados.append((float(el.get("z", 0)), x, y, W, H, prepared, ex0, ey0, ex1, ey1))
    minx = min(p[6] for p in preparados)
    miny = min(p[7] for p in preparados)
    maxx = max(p[8] for p in preparados)
    maxy = max(p[9] for p in preparados)
    W, H = max(1.0, maxx - minx), max(1.0, maxy - miny)
    contenido = "\n".join(p[5] for p in sorted(preparados, key=lambda p: p[0]))
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{W:.3f}" height="{H:.3f}" viewBox="{minx:.3f} {miny:.3f} {W:.3f} {H:.3f}">{contenido}</svg>'
    # Renderiza en alta resolución; recorta alpha y actualiza el viewBox del SVG.
    out_h = max(1, min(12000, int(alto)))
    out_w = max(1, int(round(out_h * W / H)))
    rgba = np.array(Image.open(io.BytesIO(_render_svg(svg, out_w, out_h))).convert("RGBA"))
    yy, xx = np.nonzero(rgba[..., 3] > 0)
    if len(xx):
        x0, x1, y0, y1 = int(xx.min()), int(xx.max() + 1), int(yy.min()), int(yy.max() + 1)
        rgba = rgba[y0:y1, x0:x1]
        vx, vy = minx + x0 * W / out_w, miny + y0 * H / out_h
        vw, vh = (x1 - x0) * W / out_w, (y1 - y0) * H / out_h
        salida_w = max(1, int(round(out_h * vw / vh)))
        limites.revisar_salida(salida_w, out_h)
        rgba = np.array(Image.fromarray(rgba, "RGBA").resize((salida_w, out_h), Image.Resampling.LANCZOS))
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" width="{salida_w}" height="{out_h}" viewBox="{vx:.5f} {vy:.5f} {vw:.5f} {vh:.5f}">{contenido}</svg>'
    return {"svg": svg, "png": _png(rgba), "ancho": int(rgba.shape[1]), "alto": int(rgba.shape[0]), "elementos": len(elementos)}


def estilo_svg(svg: str, estilo: str, opciones: dict | None = None) -> dict:
    """Acabado de cartel por vectorización determinista en SVG."""
    op = dict(opciones or {})
    modo = estilo.strip().lower()
    paleta = op.get("paleta") or PALETA_WF
    if isinstance(paleta, str):
        paleta = [c.strip() for c in paleta.split(",") if c.strip()]
    paleta = [str(c).upper() for c in paleta]
    if any(c == CREMA for c in paleta):
        raise ValueError("La paleta de figuras no admite el crema #F2EAD3.")
    if modo == "paleta":
        root = ET.fromstring(svg)
        origen = op.get("origen") or ["#000000", "#FFFFFF"]
        mapa = {str(a).lower(): str(b) for a, b in zip(origen, paleta)}
        for el in root.iter():
            for atr in ("fill", "stroke"):
                val = el.attrib.get(atr, "").lower()
                if val in mapa:
                    el.attrib[atr] = mapa[val]
        texto = ET.tostring(root, encoding="unicode")
        W, H, _ = _svg_dim(texto)
        return {"svg": texto, "png": _render_svg(texto, W, H), "ancho": W, "alto": H, "estilo": modo}
    if modo not in ("posterizar", "icono", "grabado"):
        raise ValueError("Estilo desconocido: usa posterizar, icono, grabado o paleta.")
    W, H, _ = _svg_dim(svg)
    max_lado = max(W, H)
    rgba = np.array(Image.open(io.BytesIO(_render_svg(svg, max_lado, max_lado * H // W))).convert("RGBA"))
    visible = rgba[..., 3] >= 128
    rgb = rgba[..., :3]
    gris = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    if modo == "icono":
        n = max(1, min(2, int(op.get("colores", 2))))
        mitad = rgba.shape[1] // 2
        alfa_sim = np.maximum(visible[:, :mitad], visible[:, -mitad:][:, ::-1])
        visible[:, :mitad] = alfa_sim
        visible[:, -mitad:] = alfa_sim[:, ::-1]
        gris[:, -mitad:] = gris[:, :mitad][:, ::-1]
        cortes = np.quantile(gris[visible], np.linspace(0, 1, n + 1)[1:-1]) if visible.any() and n > 1 else []
        idx = np.digitize(gris, cortes)
    else:
        n = max(2, min(12, int(op.get("tonos", op.get("colores", 5)))))
        if modo == "grabado":
            # Achurado diagonal discreto, limitado a la silueta; las líneas siguen siendo vectores.
            yy, xx = np.indices(gris.shape)
            hatch = ((xx + yy) % max(4, int(op.get("separacion", 11))) < 2) & (gris < 190)
            gris = np.where(hatch, np.maximum(0, gris.astype(int) - 65), gris).astype(np.uint8)
            n = min(n, 4)
            cortes = np.quantile(gris[visible], np.linspace(0, 1, n + 1)[1:-1]) if visible.any() else []
            idx = np.digitize(gris, cortes)
        else:
            # Posterizar con preservación de tinta/contorno y detalle fino (evita lavar caras claras como 04b).
            g_vis = gris[visible] if visible.any() else gris.ravel()
            p_lo, p_hi = (float(np.percentile(g_vis, 2)), float(np.percentile(g_vis, 98))) if len(g_vis) else (0.0, 255.0)
            if p_hi - p_lo > 8:
                gris_norm = np.clip((gris.astype(np.float32) - p_lo) * (255.0 / (p_hi - p_lo)), 0, 255).astype(np.uint8)
            else:
                gris_norm = gris
            # Detectar trazos oscuros finos (ojos, hocico, contornos) con black-hat morfológico.
            k = max(5, int(round(max(rgba.shape[:2]) / 80)) | 1)
            kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
            bhat = cv2.morphologyEx(gris_norm, cv2.MORPH_BLACKHAT, kernel)
            tinta = visible & ((bhat > int(op.get("umbral_tinta", 42))) & (gris_norm < 160))
            if visible.any():
                # Mezclar cortes lineales y por cuantiles para mantener rango tonal sin perder rasgos claros.
                q = np.quantile(gris_norm[visible], np.linspace(0, 1, n + 1)[1:-1])
                lin = np.linspace(0, 255, n + 1)[1:-1]
                cortes = 0.5 * q + 0.5 * lin
                idx = np.digitize(gris_norm, cortes)
                idx = np.where(tinta, 0, idx)
            else:
                idx = np.zeros_like(gris_norm, dtype=np.int32)
    colores = paleta[:n] if len(paleta) >= n else [paleta[i % len(paleta)] for i in range(n)]
    # Garantizar orden de luminancia (tinta oscura en índice 0).
    def _lum(hx: str) -> float:
        s = hx.lstrip("#")
        if len(s) != 6:
            return 0.0
        r, g_, b_ = int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)
        return 0.299 * r + 0.587 * g_ + 0.114 * b_
    colores = sorted(colores, key=_lum)
    mo = motor.Opciones(modo="silueta", criterio="alfa", detalle_min=0, suavizado=1.1, precision=.3)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{rgba.shape[1]}" height="{rgba.shape[0]}" viewBox="0 0 {rgba.shape[1]} {rgba.shape[0]}">']
    for i, c in enumerate(colores):
        m = visible & (idx == i)
        tr = motor._potrace(m, mo, 1)
        if tr:
            out.append(f'<path fill="{c}" fill-rule="evenodd" d="{geo.a_d(tr)}"/>')
    out.append("</svg>")
    result_svg = "\n".join(out)
    return {"svg": result_svg, "png": _render_svg(result_svg, rgba.shape[1], rgba.shape[0]),
            "ancho": rgba.shape[1], "alto": rgba.shape[0], "estilo": modo, "paleta": colores}
