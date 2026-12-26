"""Piezas cut-out para rig y animación por partes.

Flujo:
  1. `vectorizar_piezas(datos, opciones, definidas)` separa el sujeto en piezas:
       - automático: componentes conexas del sujeto (`modo="auto"`), o regiones de color
         (`modo="colores"`).
       - manual / IA: lista `definidas` con nombre, padre, pivote, z, región (caja, polígono,
         elipse, puntos, máscara PNG base64 o todo) y filtro de color opcional. Las piezas de
         mayor z reclaman sus píxeles primero; lo que sobra puede ser la pieza `resto`.
  2. Cada pieza se vectoriza con el motor normal (capas de color, potrace) en coordenadas
     globales de la imagen.
  3. Se exporta:
       - `<nombre>_rig.svg`  : SVG con un <g id="pieza-..." data-padre data-pivote data-bbox> por pieza.
       - `rig.json`          : autosuficiente (incluye los `d` de cada capa), jerarquía y pivotes.
       - `capas/<id>.svg`    : una capa por pieza, alineadas al mismo lienzo.
       - `preview_rig.png`   : vista con contornos, pivotes y nombres.

Coordenadas: px de la imagen original, origen arriba-izquierda. Rotaciones en grados, sentido
horario en pantalla (como SVG).
"""
from __future__ import annotations

import base64
import io
import json
import math
import re
import time
import zipfile
from dataclasses import asdict, dataclass, field

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import geometria as g
from . import avance, limites
from . import motor


# ====================================================================== opciones
@dataclass
class OpcionesPiezas:
    modo: str = "auto"            # auto | componentes | colores (sin definidas); con definidas manda la lista
    min_area: float = 0.004       # fracción del área del sujeto para aceptar una pieza automática
    min_px: int = 24              # área mínima absoluta en px²
    max_piezas: int = 32          # tope de piezas automáticas
    colores: int = 0              # modo colores: N regiones de color (0 = auto)
    paleta: str = ""              # paleta fija para separar colores (hex separados por coma)
    umbral_fondo: int = 28        # diferencia para considerar fondo opaco
    quitar_fondo: bool = True     # quita alfa o fondo opaco conectado a los bordes
    cerrar_px: int = 0            # cierre morfológico previo (une piezas rotas por unos px)
    pivote: str = "centro"        # centro | centroide | inferior
    resto: bool = True            # con piezas definidas: lo no reclamado forma la pieza "resto"
    repartir: bool = True         # las piezas de mayor z reclaman sus píxeles primero
    relleno_bajo: int = 0         # extiende cada pieza bajo las de mayor z e inpainta el solape
    nombre_prefijo: str = "pieza"
    # motor por pieza
    colores_pieza: int = 0        # colores por pieza (0 = automático)
    escalar_color: bool = True    # renombra id/nombre repetidos
    suavizado: float = 1.0
    detalle_min: int = 8
    aplanar: int = 0
    escala: int = 1

    @classmethod
    def desde_dict(cls, d: dict | None) -> "OpcionesPiezas":
        o = cls()
        for k, v in (d or {}).items():
            if hasattr(o, k) and v is not None and v != "":
                tipo = type(getattr(o, k))
                if tipo is bool:
                    v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "si", "sí", "on")
                setattr(o, k, tipo(v))
        o.min_area = max(0.0, min(1.0, o.min_area))
        o.max_piezas = max(1, min(200, o.max_piezas))
        o.colores = max(0, min(64, o.colores))
        o.colores_pieza = max(0, min(32, o.colores_pieza))
        o.relleno_bajo = max(0, min(128, o.relleno_bajo))
        o.escala = max(1, min(4, o.escala))
        o.suavizado = max(0.0, min(1.334, o.suavizado))
        return o


# ====================================================================== utilidades
def _slug(texto: str) -> str:
    s = str(texto or "").strip().lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n"), ("ü", "u")):
        s = s.replace(a, b)
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s or "pieza"


def _capas_desde_json(capas_json) -> list[motor.Capa]:
    """Reconstruye capas vectoriales de una variante serializada en rig.json."""
    if isinstance(capas_json, dict):
        capas_json = capas_json.get("capas") or []
    if not isinstance(capas_json, (list, tuple)):
        return []
    capas = []
    for c in capas_json:
        if not isinstance(c, dict) or not c.get("d"):
            continue
        subs = g.parsear_d(str(c["d"]))
        if subs:
            capas.append(motor.Capa(str(c.get("color") or "#000000"), subs))
    return capas


def _color_articulacion(color, respaldo="#000000") -> str:
    s = str(color or "").strip()
    if re.fullmatch(r"#[0-9a-fA-F]{6}", s):
        return s.upper()
    return respaldo


def _articulacion_desde_json(art) -> dict:
    if not isinstance(art, dict):
        return {}
    try:
        radio = max(0.0, min(512.0, float(art.get("radio", 0))))
    except (TypeError, ValueError):
        return {}
    if radio <= 0:
        return {}
    res = {"radio": radio, "color": _color_articulacion(art.get("color"))}
    if art.get("borde"):
        res["borde"] = _color_articulacion(art.get("borde"))
    if art.get("grosor") is not None:
        try:
            grosor = max(0.0, min(64.0, float(art.get("grosor", 0))))
            if grosor > 0:
                res["grosor"] = grosor
        except (TypeError, ValueError):
            pass
    return res


def _png_de_rgba(rgba: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(rgba, "RGBA").save(buf, "PNG")
    return buf.getvalue()


def _caja_de_lista(c: list) -> tuple[float, float, float, float]:
    return float(c[0]), float(c[1]), float(c[2]), float(c[3])


def _bbox_de_mask(mask: np.ndarray) -> tuple[int, int, int, int]:
    ys, xs = np.nonzero(mask)
    x, y = int(xs.min()), int(ys.min())
    return x, y, int(xs.max()) - x + 1, int(ys.max()) - y + 1


def _limpiar_pieza(mask: np.ndarray, min_px: int) -> np.ndarray:
    """Quita islas diminutas y tapa huecos diminutos de una máscara de pieza."""
    if not mask.any():
        return mask
    area = max(1, int(min_px))
    for valor in (True, False):
        obj = (mask == valor).astype(np.uint8)
        n, et, st, _ = cv2.connectedComponentsWithStats(obj, connectivity=8)
        chicos = np.where(st[:, cv2.CC_STAT_AREA] < area)[0]
        chicos = chicos[chicos != 0]
        if len(chicos):
            mask = mask.copy()
            mask[np.isin(et, chicos)] = not valor
    return mask


def _mascara_sujeto(rgba: np.ndarray, op: OpcionesPiezas) -> np.ndarray:
    if not op.quitar_fondo:
        return np.ones(rgba.shape[:2], bool)
    if motor._tiene_alfa(rgba):
        return rgba[..., 3] >= 128
    return ~motor._mascara_fondo(rgba, op.umbral_fondo)


# ====================================================================== regiones
def _mascara_region(reg, shape: tuple[int, int]) -> np.ndarray:
    """reg -> máscara booleana. Formatos aceptados: ver docstring del módulo."""
    h, w = shape
    if reg is None:
        return np.ones((h, w), bool)
    if isinstance(reg, (list, tuple)):
        if len(reg) == 4 and all(isinstance(v, (int, float)) for v in reg):
            reg = {"tipo": "caja", "caja": list(reg)}
        else:
            reg = {"tipo": "poligono", "puntos": list(reg)}
    if not isinstance(reg, dict):
        raise ValueError(f"Región inválida: {reg!r}")
    tipo = str(reg.get("tipo") or "").strip().lower()
    if not tipo:
        if "caja" in reg or ("x" in reg and "y" in reg and ("ancho" in reg or "w" in reg)):
            tipo = "caja"
        elif "puntos" in reg or "points" in reg:
            tipo = "poligono"
        elif "rx" in reg or "ry" in reg or ("cx" in reg and "cy" in reg):
            tipo = "elipse"
        elif "png" in reg or "datos" in reg or "b64" in reg:
            tipo = "mascara"
        elif "indice" in reg or "componente" in reg:
            tipo = "componente"
        else:
            raise ValueError("Región sin tipo reconocible (usa caja, poligono, elipse, puntos, mascara, todo o componente).")
    m = np.zeros((h, w), np.uint8)
    if tipo in ("caja", "rect", "rectangulo", "rectángulo", "bbox"):
        if "caja" in reg:
            x0, y0, x1, y1 = _caja_de_lista(reg["caja"])
        else:
            x0, y0 = float(reg.get("x", 0)), float(reg.get("y", 0))
            x1 = x0 + float(reg.get("ancho", reg.get("w", 0)))
            y1 = y0 + float(reg.get("alto", reg.get("h", 0)))
        cv2.rectangle(m, (int(round(x0)), int(round(y0))), (int(round(x1)), int(round(y1))), 1, -1)
    elif tipo in ("poligono", "polígono", "polygon"):
        pts = reg.get("puntos") or reg.get("points") or []
        pts = np.asarray(pts, np.float32)
        if pts.ndim != 2 or len(pts) < 3:
            raise ValueError("El polígono necesita al menos 3 puntos [[x, y], ...].")
        cv2.fillPoly(m, [np.round(pts).astype(np.int32)], 1)
    elif tipo in ("elipse", "ellipse", "circulo", "círculo"):
        cx, cy = float(reg.get("cx", 0)), float(reg.get("cy", 0))
        rx = float(reg.get("rx", reg.get("r", 0)))
        ry = float(reg.get("ry", rx))
        cv2.ellipse(m, (int(round(cx)), int(round(cy))), (max(1, int(round(rx))), max(1, int(round(ry)))),
                    0, 0, 360, 1, -1)
    elif tipo in ("punto", "puntos", "point", "points"):
        pts = reg.get("puntos") or reg.get("points") or [[reg.get("x", 0), reg.get("y", 0)]]
        radio = int(round(float(reg.get("radio", reg.get("r", 8)))))
        for x, y in pts:
            cv2.circle(m, (int(round(x)), int(round(y))), max(1, radio), 1, -1)
    elif tipo in ("mascara", "máscara", "mask"):
        b64 = reg.get("png") or reg.get("datos") or reg.get("b64") or ""
        b64 = str(b64).split(",")[-1]
        img = Image.open(io.BytesIO(base64.b64decode(b64))).convert("L").resize((w, h), Image.NEAREST)
        m = (np.array(img) > 127).astype(np.uint8)
    elif tipo in ("todo", "completo", "sujeto", "all"):
        m[:] = 1
    elif tipo == "componente":
        raise ValueError("La región 'componente' solo se usa junto con la detección automática.")
    else:
        raise ValueError(f"Tipo de región desconocido: {tipo!r}")
    return m.astype(bool)


def _filtro_colores(mask: np.ndarray, rgba: np.ndarray, defn: dict) -> np.ndarray:
    cols = []
    if defn.get("color"):
        cols.append(defn["color"])
    if isinstance(defn.get("colores"), (list, tuple)):
        cols.extend(defn["colores"])
    if not cols:
        return mask
    tol = int(defn.get("tolerancia", 40))
    rgb = rgba[..., :3].astype(np.int16)
    acepta = np.zeros(mask.shape, bool)
    for c in cols:
        c = str(c).strip()
        if not c.startswith("#") and len(c) == 6:
            c = "#" + c
        try:
            ref = motor.leer_paleta(c)[0].astype(np.int16)
        except Exception:
            continue
        acepta |= (np.abs(rgb - ref).max(axis=2) <= tol)
    return mask & acepta


# ====================================================================== piezas
@dataclass
class Pieza:
    id: str
    nombre: str
    padre: str | None
    z: int
    pivote: list[float]                 # [x, y] globales
    bbox: list[int]                     # [x, y, ancho, alto] globales
    centroide: list[float]
    area: int
    colores: list[str]
    capas: list[motor.Capa] = field(default_factory=list)
    png: bytes = b""                    # recorte RGBA (bbox) de los píxeles de la pieza
    articulacion: dict = field(default_factory=dict)
    variantes: dict[str, list[motor.Capa]] = field(default_factory=dict)
    svg_raw: str = ""                                  # SVG ilustrativo rico (strokes, gradientes, etc.)
    svg_contorno: str = ""                             # pase inferior de silueta (elimina costuras en codos/rodillas)
    grupo_contorno: str = ""                           # nombre de cadena cuyos contornos se agrupan antes del relleno
    variantes_svg: dict[str, str] = field(default_factory=dict)  # variantes SVG ricas por nombre
    anclas: dict[str, list[float]] = field(default_factory=dict) # puntos semánticos {nombre: [x, y]}
    visible: bool = True

    def a_dict(self, con_geometria: bool = True) -> dict:
        d = {
            "id": self.id, "nombre": self.nombre, "padre": self.padre, "z": self.z,
            "pivote": [round(float(v), 2) for v in self.pivote],
            "bbox": [int(v) for v in self.bbox],
            "centroide": [round(float(v), 2) for v in self.centroide],
            "area": int(self.area),
            "colores": list(self.colores),
        }
        if con_geometria:
            d["capas"] = [{"color": c.color, "d": g.a_d(c.subtrazos)} for c in self.capas if c.subtrazos]
            if self.variantes:
                d["variantes"] = {
                    nombre: [{"color": c.color, "d": g.a_d(c.subtrazos)} for c in capas if c.subtrazos]
                    for nombre, capas in self.variantes.items()
                }
            if self.svg_raw:
                d["svg_raw"] = self.svg_raw
            if self.svg_contorno:
                d["svg_contorno"] = self.svg_contorno
            if self.grupo_contorno:
                d["grupo_contorno"] = self.grupo_contorno
            if self.variantes_svg:
                d["variantes_svg"] = dict(self.variantes_svg)
        if self.articulacion:
            d["articulacion"] = dict(self.articulacion)
        if self.anclas:
            d["anclas"] = {k: [round(float(v[0]), 2), round(float(v[1]), 2)] for k, v in self.anclas.items()}
        if not self.visible:
            d["visible"] = False
        return d


@dataclass
class ModeloRig:
    ancho: int
    alto: int
    piezas: list[Pieza]
    opciones: OpcionesPiezas = field(default_factory=OpcionesPiezas)
    avisos: list[str] = field(default_factory=list)
    segundos: float = 0.0
    defs_svg: str = ""
    paleta: dict[str, str] = field(default_factory=dict)
    plantilla: str = ""

    # ------------------------------------------------------------ consultas
    def por_id(self, pid: str) -> Pieza:
        for p in self.piezas:
            if p.id == pid:
                return p
        raise KeyError(f"No existe la pieza {pid!r}")

    def hijos(self, pid: str) -> list[str]:
        return [p.id for p in self.piezas if p.padre == pid]

    def raices(self) -> list[str]:
        return [p.id for p in self.piezas if not p.padre]

    def orden_dibujo(self) -> list[Pieza]:
        return sorted(self.piezas, key=lambda p: (p.z, p.id))

    def _meta(self) -> dict:
        meta = {
            "version": 1, "tipo": "cut-out", "lienzo": {"ancho": self.ancho, "alto": self.alto},
            "raices": self.raices(),
            "piezas": [{"id": p.id, "nombre": p.nombre, "padre": p.padre, "hijos": self.hijos(p.id),
                        "z": p.z, "pivote": p.a_dict(False)["pivote"], "bbox": p.bbox,
                        "area": p.area, "colores": p.colores,
                        "articulacion": dict(p.articulacion),
                        "variantes": sorted(set(p.variantes) | set(p.variantes_svg)),
                        **({"anclas": {k: [round(float(v[0]), 2), round(float(v[1]), 2)]
                                       for k, v in p.anclas.items()}} if p.anclas else {})}
                       for p in self.orden_dibujo()],
        }
        if self.paleta:
            meta["paleta"] = dict(self.paleta)
        if self.plantilla:
            meta["plantilla"] = self.plantilla
        return meta

    # ------------------------------------------------------------ rig.json
    def rig(self) -> dict:
        r = {
            "version": 1, "tipo": "cut-out",
            "lienzo": {"ancho": self.ancho, "alto": self.alto},
            "coordenadas": "px de la imagen original, origen arriba-izquierda; rot en grados, sentido horario en pantalla",
            "raices": self.raices(),
            "piezas": [p.a_dict(True) for p in self.orden_dibujo()],
        }
        if self.defs_svg:
            r["defs_svg"] = self.defs_svg
        if self.paleta:
            r["paleta"] = dict(self.paleta)
        if self.plantilla:
            r["plantilla"] = self.plantilla
        return r

    def rig_json(self) -> str:
        return json.dumps(self.rig(), ensure_ascii=False, separators=(",", ":"))

    # ------------------------------------------------------------ SVG
    def svg(self, con_metadata: bool = True) -> str:
        W, H = self.ancho, self.alto
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
               f'data-rig="cut-out">']
        if self.defs_svg:
            out.append(f"<defs>{self.defs_svg}</defs>")
        if con_metadata:
            meta = json.dumps(self._meta(), ensure_ascii=False, separators=(",", ":"))
            meta = meta.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            out.append(f'<metadata id="rig">{meta}</metadata>')
        for p in self.orden_dibujo():
            if not p.visible or (not p.capas and not p.svg_raw):
                continue
            px, py = p.pivote
            hijos = " ".join(self.hijos(p.id))
            out.append(f'<g id="pieza-{p.id}" data-pieza="{p.id}" data-nombre="{_xml(p.nombre)}" '
                       f'data-padre="{p.padre or ""}" data-hijos="{hijos}" data-z="{p.z}" '
                       f'data-pivote="{g._f(px)},{g._f(py)}" data-bbox="{p.bbox[0]},{p.bbox[1]},{p.bbox[2]},{p.bbox[3]}">')
            if p.svg_raw:
                out.append(p.svg_raw)
            else:
                for i, c in enumerate(p.capas):
                    if not c.subtrazos:
                        continue
                    out.append(f'<path data-color="{c.color}" fill="{c.color}" fill-rule="evenodd" '
                               f'd="{g.a_d(c.subtrazos)}"/>')
            out.append("</g>")
        out.append("</svg>")
        return "\n".join(out)

    def svg_pieza(self, pid: str) -> str:
        p = self.por_id(pid)
        W, H = self.ancho, self.alto
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
        if self.defs_svg:
            out.append(f"<defs>{self.defs_svg}</defs>")
        out.append(f'<g id="pieza-{p.id}" data-pieza="{p.id}" data-pivote="{g._f(p.pivote[0])},{g._f(p.pivote[1])}">')
        if p.svg_raw:
            out.append(p.svg_raw)
        else:
            for c in p.capas:
                if c.subtrazos:
                    out.append(f'<path fill="{c.color}" fill-rule="evenodd" d="{g.a_d(c.subtrazos)}"/>')
        out.append("</g></svg>")
        return "\n".join(out)

    def capas_svg(self) -> dict[str, str]:
        return {f"capas/{p.id}.svg": self.svg_pieza(p.id) for p in self.orden_dibujo()}

    # ------------------------------------------------------------ vista previa
    def preview_png(self, seleccion: list[str] | None = None) -> bytes:
        W, H = self.ancho, self.alto
        limites.revisar_salida(W, H)
        fondo = Image.new("RGBA", (W, H), (245, 246, 248, 255))
        # cuadrícula suave
        d = ImageDraw.Draw(fondo)
        paso = max(16, int(max(W, H) / 24))
        for x in range(0, W, paso):
            d.line([(x, 0), (x, H)], fill=(230, 233, 237, 255))
        for y in range(0, H, paso):
            d.line([(0, y), (W, y)], fill=(230, 233, 237, 255))
        try:
            fuente = ImageFont.truetype("arial.ttf", max(11, int(max(W, H) / 45)))
        except Exception:
            fuente = ImageFont.load_default()
        paleta = [(230, 25, 75), (60, 180, 75), (0, 130, 200), (245, 130, 48), (145, 30, 180),
                  (70, 240, 240), (240, 50, 230), (128, 128, 0), (0, 128, 128), (170, 110, 40)]
        for i, p in enumerate(self.orden_dibujo()):
            if seleccion and p.id not in seleccion:
                continue
            if p.png:
                try:
                    im = Image.open(io.BytesIO(p.png)).convert("RGBA")
                    alfa = np.array(im)[..., 3]
                    cont, _ = cv2.findContours((alfa > 127).astype(np.uint8), cv2.RETR_EXTERNAL,
                                               cv2.CHAIN_APPROX_SIMPLE)
                    x, y = p.bbox[0], p.bbox[1]
                    fondo.alpha_composite(im, (x, y))
                    c = paleta[i % len(paleta)]
                    for ct in cont:
                        pts = [(int(px) + x, int(py) + y) for px, py in ct.reshape(-1, 2)]
                        if len(pts) > 2:
                            ImageDraw.Draw(fondo).line(pts + [pts[0]], fill=c + (255,), width=2)
                except Exception:
                    pass
        d = ImageDraw.Draw(fondo)
        for i, p in enumerate(self.orden_dibujo()):
            if seleccion and p.id not in seleccion:
                continue
            c = paleta[i % len(paleta)]
            px, py = p.pivote
            r = max(4, int(max(W, H) / 110))
            d.line([(px - r * 2, py), (px + r * 2, py)], fill=c + (255,), width=2)
            d.line([(px, py - r * 2), (px, py + r * 2)], fill=c + (255,), width=2)
            d.ellipse([px - r, py - r, px + r, py + r], fill=(255, 255, 255, 255), outline=c + (255,), width=2)
            etiqueta = p.id
            tx = max(2, min(W - 8 - 7 * len(etiqueta), p.bbox[0]))
            ty = max(2, p.bbox[1] - 16)
            try:
                bb = d.textbbox((tx, ty), etiqueta, font=fuente)
                d.rectangle([bb[0] - 2, bb[1] - 1, bb[2] + 2, bb[3] + 1], fill=(255, 255, 255, 235), outline=c + (255,))
            except Exception:
                pass
            d.text((tx, ty), etiqueta, fill=(25, 30, 36, 255), font=fuente)
        buf = io.BytesIO()
        fondo.convert("RGB").save(buf, "PNG")
        return buf.getvalue()

    # ------------------------------------------------------------ paquete
    def archivos(self, prefijo: str = "rig") -> dict[str, bytes]:
        svg = self.svg().encode("utf-8")
        rig = self.rig_json().encode("utf-8")
        archivos: dict[str, bytes] = {
            f"{prefijo}_rig.svg": svg,
            "rig.json": rig,
            "preview_rig.png": self.preview_png(),
        }
        for nombre, texto in self.capas_svg().items():
            archivos[nombre] = texto.encode("utf-8")
        return archivos

    def zip(self, prefijo: str = "rig") -> bytes:
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for nombre, datos in self.archivos(prefijo).items():
                z.writestr(nombre, datos)
        return buf.getvalue()

    def stats(self) -> dict:
        return {
            "piezas": len(self.piezas),
            "raices": len(self.raices()),
            "capas": sum(len(p.capas) + (1 if p.svg_raw else 0) for p in self.piezas),
            "formas": sum(len(c.subtrazos) for p in self.piezas for c in p.capas),
            "nodos": sum(g.contar_nodos(c.subtrazos) for p in self.piezas for c in p.capas),
            "ancho_px": self.ancho, "alto_px": self.alto,
            "segundos": round(self.segundos, 2),
            "avisos": list(self.avisos),
        }

    # ------------------------------------------------------------ reconstrucción
    @classmethod
    def desde_dict(cls, rig: dict) -> "ModeloRig":
        """rig.json -> ModeloRig (geometría desde los `d` de cada capa o `svg_raw`)."""
        if not isinstance(rig, dict) or "piezas" not in rig:
            raise ValueError("rig.json inválido: falta 'piezas'.")
        lienzo = rig.get("lienzo") or {}
        piezas: list[Pieza] = []
        for d in rig.get("piezas") or []:
            capas: list[motor.Capa] = []
            for c in d.get("capas") or []:
                dd = c.get("d") or ""
                subs = g.parsear_d(dd) if dd else []
                if subs:
                    capas.append(motor.Capa(str(c.get("color") or "#000000"), subs))
            colores = [c.color for c in capas] or list(d.get("colores") or [])
            anclas_raw = d.get("anclas") or {}
            anclas = {str(k): [float(v[0]), float(v[1])] for k, v in anclas_raw.items()
                      if isinstance(v, (list, tuple)) and len(v) == 2}
            piezas.append(Pieza(
                id=_slug(d.get("id") or d.get("nombre") or "pieza"), nombre=str(d.get("nombre") or d.get("id") or "pieza"),
                padre=(_slug(d["padre"]) if d.get("padre") else None), z=int(d.get("z", 0)),
                pivote=[float(v) for v in (d.get("pivote") or [0, 0])],
                bbox=[int(v) for v in (d.get("bbox") or [0, 0, 0, 0])],
                centroide=[float(v) for v in (d.get("centroide") or [0, 0])],
                area=int(d.get("area") or 0), colores=colores, capas=capas,
                articulacion=_articulacion_desde_json(d.get("articulacion")),
                variantes={str(nombre): _capas_desde_json(cj)
                           for nombre, cj in (d.get("variantes") or {}).items()
                           if _capas_desde_json(cj)},
                svg_raw=str(d.get("svg_raw") or ""),
                svg_contorno=str(d.get("svg_contorno") or ""),
                grupo_contorno=str(d.get("grupo_contorno") or ""),
                variantes_svg={str(k): str(v) for k, v in (d.get("variantes_svg") or {}).items() if v},
                anclas=anclas,
                visible=bool(d.get("visible", True))))
        return cls(int(lienzo.get("ancho") or 0), int(lienzo.get("alto") or 0), piezas,
                   defs_svg=str(rig.get("defs_svg") or ""),
                   paleta=dict(rig.get("paleta") or {}),
                   plantilla=str(rig.get("plantilla") or ""))

    @classmethod
    def desde_json(cls, texto: str) -> "ModeloRig":
        return cls.desde_dict(json.loads(texto))


def _xml(s: str) -> str:
    return (str(s).replace("&", "&amp;").replace('"', "&quot;").replace("<", "&lt;").replace(">", "&gt;"))


# ====================================================================== vectorizar
def _pivote_auto(mask: np.ndarray, bbox: tuple[int, int, int, int], modo: str) -> list[float]:
    x, y, w, h = bbox
    if modo == "inferior":
        return [x + w / 2.0, float(y + h)]
    if modo == "centroide":
        ys, xs = np.nonzero(mask)
        return [float(xs.mean()), float(ys.mean())]
    return [x + w / 2.0, y + h / 2.0]


def _vectorizar_pieza(rgba: np.ndarray, mask: np.ndarray, op: OpcionesPiezas,
                      colores_pieza: int | None = None) -> tuple[list[motor.Capa], bytes, list[int], list[float]]:
    """Máscara global -> (capas en coords globales, png recortado, bbox, colores)."""
    H, W = mask.shape
    x, y, w, h = _bbox_de_mask(mask)
    pad = 2
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(W, x + w + pad), min(H, y + h + pad)
    crop = np.zeros((y1 - y0, x1 - x0, 4), np.uint8)
    sub = rgba[y0:y1, x0:x1]
    m = mask[y0:y1, x0:x1]
    crop[m, :3] = sub[m, :3]
    crop[m, 3] = 255
    png = _png_de_rgba(crop)
    cols = op.colores_pieza if colores_pieza is None else colores_pieza
    opm = {"modo": "capas", "quitar_fondo": False, "colores": cols, "escala": op.escala,
           "desenfoque": 0, "aplanar": op.aplanar, "detalle_min": op.detalle_min,
           "suavizado": op.suavizado, "apilado": True, "contorno": False}
    if op.paleta:
        opm["paleta"] = op.paleta
    try:
        with avance.silencio():
            r = motor.vectorizar(png, opm)
    except Exception as e:  # una pieza problemática no debe tumbar todo el rig
        return [], b"", [x, y, w, h], [f"no se pudo vectorizar ({e})"]
    capas: list[motor.Capa] = []
    for c in r.capas:
        if not c.subtrazos:
            continue
        subs = [((p0[0] + x0, p0[1] + y0),
                 [tuple((q[0] + x0, q[1] + y0) for q in cub) for cub in cubs])
                for p0, cubs in c.subtrazos]
        capas.append(motor.Capa(c.color, subs))
    # png de la pieza sin padding (tamaño bbox exacto)
    png_pieza = _png_de_rgba(np.ascontiguousarray(crop[y - y0:y - y0 + h, x - x0:x - x0 + w]))
    return capas, png_pieza, [x, y, w, h], [c.color for c in capas]


def _inpaint_bajo(rgba: np.ndarray, mask: np.ndarray, bajo: np.ndarray, radio: int) -> np.ndarray:
    """Estima color de la propia pieza en el solape que queda bajo otra pieza."""
    if not bajo.any() or not mask.any():
        return rgba
    x, y, w, h = _bbox_de_mask(mask | bajo)
    pad = max(2, int(radio) + 2)
    H, W = mask.shape
    x0, y0 = max(0, x - pad), max(0, y - pad)
    x1, y1 = min(W, x + w + pad), min(H, y + h + pad)
    local_mask = mask[y0:y1, x0:x1]
    local_bajo = bajo[y0:y1, x0:x1]
    rgb = np.ascontiguousarray(rgba[y0:y1, x0:x1, :3])
    agujeros = np.where(local_mask, 0, 255).astype(np.uint8)
    estimado = cv2.inpaint(rgb, agujeros, float(max(1, int(radio))), cv2.INPAINT_TELEA)
    out = rgba.copy()
    roi = out[y0:y1, x0:x1]
    roi[local_bajo, :3] = estimado[local_bajo]
    roi[local_bajo, 3] = 255
    return out


def _auto_componentes(rgba: np.ndarray, sujeto: np.ndarray, op: OpcionesPiezas):
    n, et, st, cent = cv2.connectedComponentsWithStats(sujeto.astype(np.uint8), connectivity=8)
    total = max(1, int(sujeto.sum()))
    idx = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= max(op.min_px, op.min_area * total)]
    idx.sort(key=lambda i: -int(st[i, cv2.CC_STAT_AREA]))
    idx = idx[:op.max_piezas]
    return [(et == i, [float(cent[i][0]), float(cent[i][1])]) for i in idx]


def _auto_colores(rgba: np.ndarray, sujeto: np.ndarray, op: OpcionesPiezas, avisos: list[str]):
    opm = motor.Opciones(modo="capas", colores=op.colores, paleta=op.paleta, quitar_fondo=False,
                         escala=1, desenfoque=0, aplanar=0)
    try:
        et, rgb = motor.cuantizar(rgba, sujeto, opm)
    except Exception as e:
        avisos.append(f"no se pudo separar por colores ({e}); se usan componentes conexas")
        return _auto_componentes(rgba, sujeto, op)
    total = max(1, int(sujeto.sum()))
    min_area = max(op.min_px, op.min_area * total)
    piezas = []
    for i in range(len(rgb)):
        reg = (et == i) & sujeto
        if not reg.any():
            continue
        n, lab, st, cent = cv2.connectedComponentsWithStats(reg.astype(np.uint8), connectivity=8)
        for j in range(1, n):
            if st[j, cv2.CC_STAT_AREA] < min_area:
                continue
            piezas.append((lab == j, int(st[j, cv2.CC_STAT_AREA])))
    piezas.sort(key=lambda t: -t[1])
    piezas = piezas[:op.max_piezas]
    return [(m, None) for m, _ in piezas]


def vectorizar_piezas(datos: bytes, opciones: OpcionesPiezas | dict | None = None,
                      definidas: list[dict] | None = None) -> ModeloRig:
    """Imagen -> ModeloRig con piezas vectorizadas listas para rig cut-out."""
    t0 = time.perf_counter()
    op = opciones if isinstance(opciones, OpcionesPiezas) else OpcionesPiezas.desde_dict(opciones)
    img = motor.cargar(datos)
    rgba = np.array(img)
    H, W = rgba.shape[:2]
    avisos: list[str] = []
    sujeto = _mascara_sujeto(rgba, op)
    if op.cerrar_px and op.cerrar_px > 0:
        k = int(op.cerrar_px) * 2 + 1
        sujeto = cv2.morphologyEx(sujeto.astype(np.uint8), cv2.MORPH_CLOSE,
                                  cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))).astype(bool)
    if not sujeto.any():
        raise ValueError("No encontré sujeto en la imagen (¿todo es fondo/transparente?).")

    piezas: list[Pieza] = []
    usados: dict[str, int] = {}

    def _id_unico(base: str) -> str:
        s = _slug(base)
        if s not in usados:
            usados[s] = 1
            return s
        usados[s] += 1
        while f"{s}-{usados[s]}" in usados:
            usados[s] += 1
        nuevo = f"{s}-{usados[s]}"
        usados[nuevo] = 1
        return nuevo

    auto = None
    if not definidas:
        modo = (op.modo or "auto").lower()
        if modo == "colores":
            piezas_raw = _auto_colores(rgba, sujeto, op, avisos)
        else:
            piezas_raw = _auto_componentes(rgba, sujeto, op)
        if not piezas_raw:
            raise ValueError("No encontré piezas: baja min_area/min_px o usa piezas definidas.")
        auto = []
        for k, (m, _) in enumerate(piezas_raw):
            auto.append((m, {"id": _id_unico(f"{op.nombre_prefijo}-{k + 1}"), "nombre": f"Pieza {k + 1}",
                             "padre": None, "z": len(piezas_raw) - k}))
        orden = auto
    else:
        # piezas definidas a mano / por IA
        defs = []
        for i, d in enumerate(definidas):
            if not isinstance(d, dict):
                raise ValueError("Cada pieza definida debe ser un objeto JSON.")
            pid = d.get("id") or d.get("nombre") or f"{op.nombre_prefijo}-{i + 1}"
            nombre = str(d.get("nombre") or pid)
            pid = _id_unico(pid)
            z = d.get("z")
            z = (i + 1) if z is None else int(z)
            defs.append((pid, nombre, z, d, i))
        # mayor z reclama primero
        defs_orden = sorted(defs, key=lambda t: (-t[2], -t[4]))
        regiones: dict[str, np.ndarray] = {}
        # permitir "region": {"tipo": "componente", "indice": n} o sin región pero con "auto_indice"
        comp_auto = None
        for pid, nombre, z, d, i in defs_orden:
            reg = d.get("region", d.get("región"))
            if reg is None and ("caja" in d or "caja_xyxy" in d):
                caja = d.get("caja", d.get("caja_xyxy"))
                reg = {"tipo": "caja", "caja": caja}
            if reg is None and ("poligono" in d or "polígono" in d):
                reg = {"tipo": "poligono", "puntos": d.get("poligono", d.get("polígono"))}
            if isinstance(reg, dict) and str(reg.get("tipo", "")).lower() == "componente":
                if comp_auto is None:
                    comp_auto = _auto_componentes(rgba, sujeto, OpcionesPiezas(
                        min_area=0.0, min_px=1, max_piezas=500, quitar_fondo=op.quitar_fondo))
                ind = int(reg.get("indice", d.get("indice", 0)))
                if not (0 <= ind < len(comp_auto)):
                    avisos.append(f"pieza {pid}: componente {ind} fuera de rango (hay {len(comp_auto)})")
                    regiones[pid] = np.zeros((H, W), bool)
                else:
                    regiones[pid] = comp_auto[ind][0].copy()
                continue
            regiones[pid] = _mascara_region(reg, (H, W))
        reclamado = np.zeros((H, W), bool)
        min_px = max(1, int(op.min_px))
        for pid, nombre, z, d, i in avance.recorrer(defs_orden, "Vectorizando las piezas"):
            m_region = sujeto & regiones.get(pid, np.ones((H, W), bool))
            m_region = _filtro_colores(m_region, rgba, d)
            m = m_region
            if op.repartir and d.get("repartir", True):
                m = m & ~reclamado
            m = _limpiar_pieza(m, min_px)
            if not m.any():
                avisos.append(f"pieza {pid}: la región no tiene píxeles del sujeto (revisa coordenadas/color/z)")
                continue
            mascara_trazo = m
            rgba_trazo = rgba
            raw_bajo = d.get("relleno_bajo", op.relleno_bajo)
            relleno_completo = (str(raw_bajo).strip().lower() in ("completo", "todo", "full")
                                or bool(d.get("rellenar_todo", False)))
            if relleno_completo:
                radio_bajo = 24
            else:
                try:
                    radio_bajo = max(0, min(128, int(raw_bajo)))
                except (TypeError, ValueError):
                    radio_bajo = op.relleno_bajo
            if (relleno_completo or radio_bajo) and op.repartir and reclamado.any():
                if relleno_completo:
                    bajo = m_region & reclamado
                else:
                    k = radio_bajo * 2 + 1
                    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (k, k))
                    extendida = cv2.dilate(m.astype(np.uint8), kernel, iterations=1).astype(bool)
                    bajo = reclamado & extendida & m_region
                if bajo.any():
                    mascara_trazo = m | bajo
                    rgba_trazo = _inpaint_bajo(rgba, m, bajo, max(radio_bajo, 12) if relleno_completo else radio_bajo)
            n_col = d.get("n_colores", d.get("colores_pieza"))
            capas, png_p, bbox, colores = _vectorizar_pieza(
                rgba_trazo, mascara_trazo, op,
                int(n_col) if isinstance(n_col, (int, float)) else None)
            variantes = {}
            for nombre_var, def_var in (d.get("variantes") or {}).items():
                capas_var = []
                if isinstance(def_var, dict) and def_var.get("region") is not None:
                    mv = sujeto & _mascara_region(def_var.get("region"), (H, W))
                    mv = _filtro_colores(mv, rgba, def_var)
                    if mv.any():
                        nv = def_var.get("n_colores", n_col)
                        capas_var, _, _, _ = _vectorizar_pieza(
                            rgba, mv, op, int(nv) if isinstance(nv, (int, float)) else None)
                else:
                    capas_var = _capas_desde_json(def_var)
                if capas_var:
                    variantes[str(nombre_var)] = capas_var
            articulacion = _articulacion_desde_json(d.get("articulacion"))
            if articulacion and not (isinstance(d.get("articulacion"), dict)
                                     and d["articulacion"].get("color")):
                articulacion["color"] = colores[0] if colores else "#000000"
            piv = d.get("pivote", d.get("pivot"))
            if piv is not None and isinstance(piv, (list, tuple)) and len(piv) == 2:
                pivote = [float(piv[0]), float(piv[1])]
            else:
                pivote = _pivote_auto(m, tuple(bbox), op.pivote)
            centro = [float(v) for v in _centroide(m)]
            piezas.append(Pieza(pid, nombre, None, z, pivote, bbox, centro, int(m.sum()), colores,
                                capas, png_p, articulacion, variantes))
            reclamado |= m
        # resto
        sobra = sujeto & ~reclamado
        sobra = _limpiar_pieza(sobra, min_px)
        if op.resto and sobra.sum() >= max(min_px, op.min_area * sujeto.sum()):
            rid = _id_unico("resto")
            capas, png_p, bbox, colores = _vectorizar_pieza(rgba, sobra, op)
            piezas.append(Pieza(rid, "Resto", None, 0, _pivote_auto(sobra, tuple(bbox), op.pivote),
                                bbox, [float(v) for v in _centroide(sobra)], int(sobra.sum()), colores, capas, png_p))
            defs.append((rid, "Resto", 0, {}, len(defs)))
        # resolver padres
        por_id = {p.id: p for p in piezas}
        crudo = {}
        for pid, nombre, z, d, i in defs:
            crudo[pid] = d.get("padre", d.get("parent"))
        for p in piezas:
            padre_raw = crudo.get(p.id)
            if padre_raw:
                pidp = _slug(padre_raw)
                if pidp == p.id:
                    avisos.append(f"pieza {p.id}: no puede ser su propio padre")
                elif pidp not in por_id:
                    avisos.append(f"pieza {p.id}: el padre {padre_raw!r} no existe; queda como raíz")
                else:
                    p.padre = pidp
        # ciclos
        for p in piezas:
            vistos = set()
            q = p
            while q.padre:
                if q.id in vistos:
                    avisos.append(f"pieza {p.id}: ciclo de padres; se corta en {q.id}")
                    q.padre = None
                    break
                vistos.add(q.id)
                q = por_id[q.padre]
        orden = None

    if auto is not None:
        for m, d in avance.recorrer(auto, "Vectorizando las piezas"):
            capas, png_p, bbox, colores = _vectorizar_pieza(rgba, m, op)
            piez = Pieza(d["id"], d["nombre"], None, d["z"], _pivote_auto(m, tuple(bbox), op.pivote),
                         bbox, [float(v) for v in _centroide(m)], int(m.sum()), colores, capas, png_p)
            piezas.append(piez)

    modelo = ModeloRig(W, H, piezas, op, avisos, time.perf_counter() - t0)
    return modelo


def actualizar_piezas(datos: bytes, modelo: ModeloRig, definidas: list[dict],
                      opciones: OpcionesPiezas | dict | None = None) -> ModeloRig:
    """Revectoriza solo las piezas indicadas y conserva las demás capas del rig.

    Cada definición debe incluir una región (`region`, `caja` o `poligono`) sobre la
    imagen fuente. El lienzo y la geometría de las piezas no seleccionadas permanecen
    iguales, de modo que se puede redibujar una mano o un antebrazo sin rehacer el rig.
    """
    import copy

    if not isinstance(modelo, ModeloRig) or not modelo.piezas:
        raise ValueError("Indica un rig existente con al menos una pieza.")
    if not isinstance(definidas, list) or not definidas:
        raise ValueError("Indica una lista no vacía de piezas que quieras revectorizar.")

    lienzo = motor.cargar(datos)
    if lienzo.size != (modelo.ancho, modelo.alto):
        raise ValueError(
            f"La imagen fuente mide {lienzo.width}x{lienzo.height}; el rig requiere {modelo.ancho}x{modelo.alto}."
        )

    seleccion = {}
    defs_trazo = []
    por_id = {p.id: p for p in modelo.piezas}
    for i, d in enumerate(definidas):
        if not isinstance(d, dict):
            raise ValueError("Cada pieza a revectorizar debe ser un objeto JSON.")
        pid = _slug(d.get("id") or d.get("nombre") or "")
        if not pid or pid not in por_id:
            raise ValueError(f"No existe en el rig la pieza {pid!r}.")
        if pid in seleccion:
            raise ValueError(f"La pieza {pid!r} aparece más de una vez.")
        if not any(d.get(k) is not None for k in ("region", "región", "caja", "caja_xyxy", "poligono", "polígono")):
            raise ValueError(f"La pieza {pid!r} necesita una región nueva en la imagen fuente.")

        anterior = por_id[pid]
        actual = dict(d)
        actual["id"] = pid
        actual.setdefault("nombre", anterior.nombre)
        actual.setdefault("z", anterior.z)
        if "pivote" not in actual and "pivot" not in actual:
            actual["pivote"] = anterior.pivote
        # La jerarquía ya existe en el rig completo y se restaura después del trazado.
        actual["padre"] = None
        seleccion[pid] = d
        defs_trazo.append(actual)

    if isinstance(opciones, OpcionesPiezas):
        op = asdict(opciones)
    elif isinstance(opciones, dict):
        op = dict(opciones)
    else:
        op = {}
    op["resto"] = False
    trazado = vectorizar_piezas(datos, op, defs_trazo)
    trazadas = {p.id: p for p in trazado.piezas}
    faltantes = sorted(set(seleccion) - set(trazadas))
    if faltantes:
        raise ValueError("No se pudo vectorizar la región de: " + ", ".join(faltantes))
    resultado = copy.deepcopy(modelo)
    avisos = []
    for pid, definicion in seleccion.items():
        viejo = resultado.por_id(pid)
        nuevo = trazadas[pid]
        viejo.capas = nuevo.capas
        viejo.bbox = nuevo.bbox
        viejo.centroide = nuevo.centroide
        viejo.area = nuevo.area
        viejo.colores = nuevo.colores
        viejo.png = nuevo.png
        # El SVG ilustrado de las plantillas gana sobre `capas`: sin vaciarlo se seguiría viendo el dibujo anterior.
        viejo.svg_raw = viejo.svg_contorno = viejo.grupo_contorno = ""
        if viejo.variantes_svg:
            avisos.append(f"pieza {pid}: conserva sus variantes ilustradas anteriores "
                          f"({', '.join(viejo.variantes_svg)}); una pose que las pida mostrará ese dibujo")
        if "nombre" in definicion:
            viejo.nombre = str(definicion["nombre"])
        if "z" in definicion:
            viejo.z = int(definicion["z"])
        if "pivote" in definicion or "pivot" in definicion:
            viejo.pivote = list(nuevo.pivote)
        if "padre" in definicion or "parent" in definicion:
            raw = definicion.get("padre", definicion.get("parent"))
            viejo.padre = _slug(raw) if raw else None
        if "articulacion" in definicion:
            viejo.articulacion = dict(nuevo.articulacion)
        if "variantes" in definicion:
            viejo.variantes = dict(nuevo.variantes)

    for p in resultado.piezas:
        if p.padre and p.padre not in por_id:
            raise ValueError(f"La pieza {p.id!r} apunta a un padre inexistente: {p.padre!r}.")
        vistos = {p.id}
        q = p
        while q.padre:
            if q.padre in vistos:
                raise ValueError(f"La jerarquía actualizada contiene un ciclo desde {p.id!r}.")
            vistos.add(q.padre)
            q = resultado.por_id(q.padre)
    resultado.avisos = list(modelo.avisos) + list(trazado.avisos) + avisos
    resultado.segundos = trazado.segundos
    return resultado


def _centroide(m: np.ndarray) -> tuple[float, float]:
    ys, xs = np.nonzero(m)
    return float(xs.mean()), float(ys.mean())


# ====================================================================== rig -> SVG por frame
def _mat_mul(a: tuple, b: tuple) -> tuple:
    """Matriz afín (a,b,c,d,e,f) estilo SVG: a·b = aplicar b y luego a."""
    a0, a1, a2, a3, a4, a5 = a
    b0, b1, b2, b3, b4, b5 = b
    return (a0 * b0 + a2 * b1, a1 * b0 + a3 * b1,
            a0 * b2 + a2 * b3, a1 * b2 + a3 * b3,
            a0 * b4 + a2 * b5 + a4, a1 * b4 + a3 * b5 + a5)


def _mat_pivote(pivote, t: dict) -> tuple:
    """Matriz local de una pieza alrededor de su pivote: T(p+dx,dy)·R(rot)·S(sx,sy)·T(-p)."""
    px, py = float(pivote[0]) + float(t.get("dx", 0.0)), float(pivote[1]) + float(t.get("dy", 0.0))
    rot = math.radians(float(t.get("rot", 0.0)))
    esc = float(t.get("escala", 1.0))
    sx = float(t.get("sx", 1.0)) * esc
    sy = float(t.get("sy", 1.0)) * esc
    c, s = math.cos(rot), math.sin(rot)
    a, b = c * sx, s * sx
    cc, d = -s * sy, c * sy
    e = px - a * pivote[0] - cc * pivote[1]
    f = py - b * pivote[0] - d * pivote[1]
    return (a, b, cc, d, e, f)


PIECES_DEFAULT_TRANSFORM = {"rot": 0.0, "dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "escala": 1.0}


def _matrices_mundo(modelo: ModeloRig, pose: dict) -> dict[str, tuple]:
    """pose: {id: {rot,dx,dy,sx,sy,escala}} -> {id: matriz mundo}."""
    por_id = {p.id: p for p in modelo.piezas}
    memo: dict[str, tuple] = {}

    def calc(pid: str) -> tuple:
        if pid in memo:
            return memo[pid]
        p = por_id[pid]
        local = _mat_pivote(p.pivote, pose.get(pid) or {})
        if p.padre and p.padre in por_id:
            m = _mat_mul(calc(p.padre), local)
        else:
            m = local
        memo[pid] = m
        return m

    for p in modelo.piezas:
        calc(p.id)
    return memo


def _f(v: float) -> str:
    return g._f(v)


def anclas_mundo(modelo: ModeloRig, pose: dict) -> dict[str, list[float]]:
    """Transforma los puntos de ancla semánticos de cada pieza a coordenadas del mundo."""
    mats = _matrices_mundo(modelo, pose)
    salida: dict[str, list[float]] = {}
    for p in modelo.piezas:
        if not p.anclas:
            continue
        a, b, c, d, e, f = mats[p.id]
        for nombre, pt in p.anclas.items():
            x, y = float(pt[0]), float(pt[1])
            salida[nombre] = [round(a * x + c * y + e, 2), round(b * x + d * y + f, 2)]
    return salida


def svg_frame(modelo: ModeloRig, pose: dict, fondo: str = "") -> str:
    """Un cuadro del rig como SVG (geometría vectorial con matrices por pieza)."""
    W, H = modelo.ancho, modelo.alto
    mats = _matrices_mundo(modelo, pose)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">']
    if modelo.defs_svg:
        out.append(f"<defs>{modelo.defs_svg}</defs>")
    if fondo:
        out.append(f'<rect width="{W}" height="{H}" fill="{fondo}"/>')

    def _z_efectivo(pieza: Pieza) -> tuple[float, str]:
        est = pose.get(pieza.id) or {}
        zv = est.get("z", pieza.z)
        try:
            zf = float(zv)
        except (TypeError, ValueError):
            zf = float(pieza.z)
        return (zf, pieza.id)

    ordenados = sorted(modelo.piezas, key=_z_efectivo)
    grupos_emitidos: set[str] = set()
    por_grupo: dict[str, list[Pieza]] = {}
    for pz_item in ordenados:
        if pz_item.grupo_contorno and pz_item.svg_contorno:
            por_grupo.setdefault(pz_item.grupo_contorno, []).append(pz_item)

    def _transf_attr(mat) -> str:
        if all(abs(a - b) < 1e-9 for a, b in zip(mat, (1, 0, 0, 1, 0, 0))):
            return ""
        return ' transform="matrix(' + " ".join(_f(v) for v in mat) + ')"'

    for p in ordenados:
        estado = pose.get(p.id) or {}
        if estado.get("visible") is False or (not p.visible and estado.get("visible") is not True):
            continue
        # Emitir pase de contorno combinado antes de los rellenos del grupo (sin costuras en articulaciones).
        if p.grupo_contorno and p.grupo_contorno not in grupos_emitidos and p.grupo_contorno in por_grupo:
            grupos_emitidos.add(p.grupo_contorno)
            out.append(f'<g id="contorno-{p.grupo_contorno}">')
            for gp in por_grupo[p.grupo_contorno]:
                gp_est = pose.get(gp.id) or {}
                if gp_est.get("visible") is False or (not gp.visible and gp_est.get("visible") is not True):
                    continue
                out.append(f'<g{_transf_attr(mats[gp.id])}>{gp.svg_contorno}</g>')
            out.append("</g>")
        elif p.svg_contorno and not p.grupo_contorno:
            out.append(f'<g id="contorno-{p.id}"{_transf_attr(mats[p.id])}>{p.svg_contorno}</g>')
        nombre_variante = estado.get("variante")
        raw_svg = ""
        capas = p.capas
        if nombre_variante is not None and str(nombre_variante) != "":
            nv = str(nombre_variante)
            if nv in p.variantes_svg:
                raw_svg = p.variantes_svg[nv]
            elif nv in p.variantes:
                capas = p.variantes[nv]
            elif p.svg_raw:
                raw_svg = p.svg_raw
        elif p.svg_raw:
            raw_svg = p.svg_raw
        if not raw_svg and not capas:
            continue
        m = mats[p.id]
        attrs = [f'id="pieza-{p.id}"']
        tr_s = _transf_attr(m).strip()
        if tr_s:
            attrs.append(tr_s)
        opac = estado.get("opacidad")
        if opac is not None:
            try:
                of = max(0.0, min(1.0, float(opac)))
                if of < 0.999:
                    attrs.append(f'opacity="{of:.3f}"')
            except (TypeError, ValueError):
                pass
        out.append(f'<g {" ".join(attrs)}>')
        # Draw the joint cap before the piece paths so the limb's own artwork
        # covers its center while the cap still closes the seam underneath.
        art = p.articulacion or {}
        if art.get("radio", 0) > 0:
            stroke = ""
            if art.get("borde") and art.get("grosor", 0) > 0:
                stroke = f' stroke="{_color_articulacion(art.get("borde"))}" stroke-width="{_f(art["grosor"])}"'
            out.append(f'<circle cx="{_f(p.pivote[0])}" cy="{_f(p.pivote[1])}" '
                       f'r="{_f(art["radio"])}" fill="{_color_articulacion(art.get("color"))}"{stroke}/>')
        if raw_svg:
            out.append(raw_svg)
        else:
            for c in capas:
                if c.subtrazos:
                    out.append(f'<path fill="{c.color}" fill-rule="evenodd" d="{g.a_d(c.subtrazos)}"/>')
        out.append("</g>")
    out.append("</svg>")
    return "\n".join(out)
