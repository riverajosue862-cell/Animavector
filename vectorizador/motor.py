"""Motor de vectorizado: imagen (PNG/JPG/WebP/BMP...) -> capas de trazos.

Modos:
  silueta  -> una sola forma (B/N). Ideal para llaveros, láser, vinil, sellos.
  capas    -> N colores separados (k-means + potrace). Cada color es una capa
              limpia; sirve para vinil por colores, serigrafía, impresión 3D multicolor.
  color    -> vtracer a todo color (rápido, mantiene degradados en escalones).
"""
from __future__ import annotations

import atexit
import io
import json
import os
import shutil
import struct
import subprocess
import sys
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import cv2
import numpy as np
import potrace
from PIL import Image, ImageOps

from . import geometria as g
from . import avance, limites

MODOS = ("silueta", "capas", "color")
MAX_LADO = 1600  # píxeles de trabajo; más grande no mejora y vuelve lento potrace
_PUENTE = Path(__file__).with_name("vtracer_puente.py")
_VT_LOCK = threading.Lock()
_VT_PROC: subprocess.Popen | None = None
_VT_CMD: tuple[str, ...] | None = None


def _cmd_vtracer() -> list[str]:
    exe = os.environ.get("VECTORIZADOR_VTRACER_PY")
    cmd = [exe] if exe else ([shutil.which("py"), "-3.11"] if shutil.which("py") else None)
    if not cmd or not cmd[0]:
        raise RuntimeError("vtracer necesita Python 3.11 (py -3.11) o VECTORIZADOR_VTRACER_PY")
    return cmd


def _matar(*procs) -> None:
    """Termina los procesos y sus hijos: `py -3.11` es un lanzador y el Python real cuelga de él.

    Varios van en una sola orden: al morir uno de un grupo, Python mata a los demás sin sus hijos y los dejaría sueltos.
    """
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/F", "/T", *(x for p in procs for x in ("/PID", str(p.pid)))], capture_output=True, timeout=15)
        except (OSError, subprocess.SubprocessError):
            pass
    for p in procs:
        try:
            p.kill()
        except OSError:
            pass


def _vtracer_vencido() -> limites.TiempoAgotado:
    return limites.TiempoAgotado(f"vtracer tardó más de {limites.VTRACER_SEG} s y se detuvo: prueba con menos colores, "
                                 "una imagen más chica o el modo capas (o cambia ANIMAVECTOR_VTRACER_SEG).")


def _cerrar_vtracer():
    global _VT_PROC
    proc = _VT_PROC
    _VT_PROC = None
    if proc is not None:
        try:
            if proc.stdin:
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.terminate()
            proc.wait(timeout=2)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass
        for tubo in (proc.stdout, proc.stderr):
            try:
                tubo.close()
            except Exception:
                pass


atexit.register(_cerrar_vtracer)


def _leer_exacto(buf, n: int) -> bytes:
    out = bytearray()
    while len(out) < n:
        chunk = buf.read(n - len(out))
        if not chunk:
            return bytes(out)
        out.extend(chunk)
    return bytes(out)


def _vtracer(png: bytes, **kw) -> str:
    """vtracer en proceso aparte: bajo Python 3.14 la extensión revienta (segfault).

    Intérprete: variable VECTORIZADOR_VTRACER_PY, si no `py -3.11`. En Python < 3.14
    se usa en el mismo proceso. En 3.14+ reutiliza un worker persistente por tubería
    para evitar el arranque de Python (~0.4 s) en cada conversión.
    """
    global _VT_PROC, _VT_CMD
    if sys.version_info < (3, 14) and not os.environ.get("VECTORIZADOR_VTRACER_PY"):
        import vtracer
        return vtracer.convert_raw_image_to_svg(png, **kw)

    cmd = _cmd_vtracer()
    kw_bytes = json.dumps(kw).encode("utf-8")
    payload = struct.pack("<I", len(kw_bytes)) + kw_bytes + struct.pack("<I", len(png)) + png

    with _VT_LOCK:
        for intento in range(2):
            if _VT_PROC is None or _VT_PROC.poll() is not None or _VT_CMD != tuple(cmd):
                _cerrar_vtracer()
                _VT_CMD = tuple(cmd)
                _VT_PROC = subprocess.Popen(
                    cmd + [str(_PUENTE), "--worker"],
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                )
            proc, vencido = _VT_PROC, threading.Event()

            def cortar(proc=proc, vencido=vencido):
                vencido.set()
                _matar(proc)         # cierra las tuberías: la escritura o lectura bloqueada termina con error
            reloj = threading.Timer(limites.VTRACER_SEG, cortar)
            reloj.daemon = True
            reloj.start()
            try:
                assert _VT_PROC.stdin is not None and _VT_PROC.stdout is not None
                _VT_PROC.stdin.write(payload)
                _VT_PROC.stdin.flush()
                hdr = _leer_exacto(_VT_PROC.stdout, 5)
                if len(hdr) < 5:
                    raise EOFError("worker vtracer cerró inesperadamente")
                ok_flag = hdr[0]
                n_out = struct.unpack("<I", hdr[1:5])[0]
                out = _leer_exacto(_VT_PROC.stdout, n_out)
                if len(out) < n_out:
                    raise EOFError("respuesta truncada de worker vtracer")
                if ok_flag == 1:
                    return out.decode("utf-8")
                raise RuntimeError(f"vtracer falló: {out.decode('utf-8', 'replace')[-400:]}"
                                   " — instala con: py -3.11 -m pip install vtracer")
            except RuntimeError:
                raise
            except Exception:
                if vencido.is_set():     # reintentar solo duplicaría la espera
                    _cerrar_vtracer()
                    raise _vtracer_vencido() from None
                err_tail = ""
                if _VT_PROC and _VT_PROC.stderr:
                    try:
                        _VT_PROC.poll()
                        if _VT_PROC.returncode is not None:
                            err_tail = _VT_PROC.stderr.read().decode("utf-8", "replace")[-400:]
                    except Exception:
                        pass
                _cerrar_vtracer()
                if intento == 1:
                    r = subprocess.Popen(cmd + [str(_PUENTE), json.dumps(kw)], stdin=subprocess.PIPE,
                                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
                    try:
                        salida, errores = r.communicate(png, timeout=limites.VTRACER_SEG)
                    except subprocess.TimeoutExpired:
                        _matar(r)
                        r.communicate()
                        raise _vtracer_vencido() from None
                    if r.returncode != 0:
                        raise RuntimeError(
                            f"vtracer falló (código {r.returncode}): "
                            f"{(err_tail or errores.decode('utf-8', 'replace'))[-400:]}"
                            " — instala con: py -3.11 -m pip install vtracer"
                        )
                    return salida.decode("utf-8")
            finally:
                reloj.cancel()
    raise RuntimeError("No se pudo ejecutar vtracer")


@dataclass
class Opciones:
    modo: str = "silueta"            # silueta | capas | color
    motor: str = "potrace"           # silueta: potrace (suave) | vtracer (rápido)
    criterio: str = "auto"           # silueta: auto | oscuro | fondo | alfa
    umbral: int = -1                 # -1 = automático (Otsu)
    invertir: bool = False
    rellenar_huecos: bool = False    # silueta maciza (sin hoyos interiores)
    colores: int = 4                 # capas: número de colores (0 = automático)
    paleta: str = ""                 # "#fff,#0bc5c8,#111": colores fijos (marca); ignora `colores`
    aplanar: int = 0                 # mean-shift (radio px): aplana texturas/ruido de imágenes IA o JPG
    apilado: bool = True             # capas: cada capa cubre a las de encima (sin rendijas)
    quitar_fondo: bool = True        # quita el color que toca los bordes
    tolerancia_fondo: int = 30
    escala: int = 2                  # sobremuestreo previo (1, 2, 4)
    desenfoque: int = 1              # 0 = nada; >0 = filtro de mediana
    detalle_min: int = 8             # px²: manchas más chicas se borran
    suavizado: float = 1.0           # 0 (esquinas) .. 1.33 (muy redondo)
    precision: float = 0.2           # tolerancia de optimización de curvas
    contorno: bool = False           # dibujar solo el contorno (trazo, sin relleno)
    grosor_contorno: float = 1.0     # en px de la imagen original
    ancho_mm: float = 0.0            # 0 = tamaño en px; >0 = ancho físico de salida

    @classmethod
    def desde_dict(cls, d: dict | None) -> "Opciones":
        o = cls()
        for k, v in (d or {}).items():
            if hasattr(o, k) and v is not None and v != "":
                tipo = type(getattr(o, k))
                if tipo is bool:
                    v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "si", "sí", "on")
                setattr(o, k, tipo(v))
        o.escala = max(1, min(4, o.escala))
        o.colores = 0 if o.colores <= 0 else max(2, min(16, o.colores))
        o.aplanar = max(0, min(40, o.aplanar))
        o.suavizado = max(0.0, min(1.334, o.suavizado))
        return o


@dataclass
class Capa:
    color: str                                   # "#rrggbb"
    subtrazos: list = field(default_factory=list)


@dataclass
class Resultado:
    ancho: float                                 # unidades de la imagen original (px)
    alto: float
    capas: list[Capa]
    opciones: Opciones
    segundos: float = 0.0

    # ------------------------------------------------------------ métricas
    def stats(self) -> dict:
        return {
            "capas": len(self.capas),
            "formas": sum(len(c.subtrazos) for c in self.capas),
            "nodos": sum(g.contar_nodos(c.subtrazos) for c in self.capas),
            "ancho_px": round(self.ancho), "alto_px": round(self.alto),
            "ancho_mm": round(self.mm_por_px() * self.ancho, 2) if self.opciones.ancho_mm else None,
            "alto_mm": round(self.mm_por_px() * self.alto, 2) if self.opciones.ancho_mm else None,
            "segundos": round(self.segundos, 2),
            "colores": [c.color for c in self.capas],
        }

    def mm_por_px(self) -> float:
        # Sin tamaño físico se asume 96 dpi (lo que usan navegadores e Inkscape).
        return self.opciones.ancho_mm / self.ancho if self.opciones.ancho_mm else 25.4 / 96

    # ------------------------------------------------------------ SVG
    def svg(self) -> str:
        W, H = self.ancho, self.alto
        if self.opciones.ancho_mm:
            tam = f'width="{g._f(W * self.mm_por_px())}mm" height="{g._f(H * self.mm_por_px())}mm"'
        else:
            tam = f'width="{g._f(W)}" height="{g._f(H)}"'
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" {tam} viewBox="0 0 {g._f(W)} {g._f(H)}">']
        for i, c in enumerate(self.capas):
            if not c.subtrazos:
                continue
            if self.opciones.contorno:
                estilo = f'fill="none" stroke="{c.color}" stroke-width="{g._f(self.opciones.grosor_contorno)}"'
            else:
                estilo = f'fill="{c.color}" fill-rule="evenodd"'
            out.append(f'<path id="capa{i + 1}_{c.color[1:]}" {estilo} d="{g.a_d(c.subtrazos)}"/>')
        out.append("</svg>")
        return "\n".join(out)

    # ------------------------------------------------------------ DXF
    def dxf(self) -> bytes:
        import ezdxf
        from ezdxf import colors as dxfcolors

        doc = ezdxf.new("R2010", setup=False)
        doc.units = ezdxf.units.MM
        msp = doc.modelspace()
        s = self.mm_por_px()
        tol = 0.05 / s  # 0.05 mm de error de aproximación
        for i, c in enumerate(self.capas):
            nombre = f"CAPA{i + 1}_{c.color[1:].upper()}"
            capa = doc.layers.add(nombre)
            r, gg, b = (int(c.color[k:k + 2], 16) for k in (1, 3, 5))
            capa.true_color = dxfcolors.rgb2int((r, gg, b))
            for p0, cubs in c.subtrazos:
                pts = g.aplanar(p0, cubs, tol)
                if len(pts) < 3:
                    continue
                msp.add_lwpolyline([(x * s, (self.alto - y) * s) for x, y in pts], close=True,
                                   dxfattribs={"layer": nombre})
        buf = io.StringIO()
        doc.write(buf)
        return buf.getvalue().encode("utf-8")

    # ------------------------------------------------------------ PDF
    def pdf(self) -> bytes:
        s = self.mm_por_px() * 72 / 25.4         # px -> puntos PDF
        Wp, Hp = self.ancho * s, self.alto * s
        ops = [f"{s:.6f} 0 0 {-s:.6f} 0 {Hp:.4f} cm"]
        for c in self.capas:
            if not c.subtrazos:
                continue
            r, gg, b = (int(c.color[k:k + 2], 16) / 255 for k in (1, 3, 5))
            for p0, cubs in c.subtrazos:
                ops.append(f"{p0[0]:.2f} {p0[1]:.2f} m")
                for c1, c2, q in cubs:
                    ops.append(f"{c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {q[0]:.2f} {q[1]:.2f} c")
                ops.append("h")
            if self.opciones.contorno:
                ops.append(f"{r:.3f} {gg:.3f} {b:.3f} RG {self.opciones.grosor_contorno:.3f} w S")
            else:
                ops.append(f"{r:.3f} {gg:.3f} {b:.3f} rg f*")
        contenido = "\n".join(ops).encode("latin-1")
        objs = [
            b"<< /Type /Catalog /Pages 2 0 R >>",
            b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {Wp:.3f} {Hp:.3f}] /Contents 4 0 R >>".encode(),
            b"<< /Length " + str(len(contenido)).encode() + b" >>\nstream\n" + contenido + b"\nendstream",
        ]
        out = io.BytesIO()
        out.write(b"%PDF-1.4\n")
        offs = []
        for n, o in enumerate(objs, 1):
            offs.append(out.tell())
            out.write(f"{n} 0 obj\n".encode() + o + b"\nendobj\n")
        xref = out.tell()
        out.write(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode())
        for o in offs:
            out.write(f"{o:010d} 00000 n \n".encode())
        out.write(f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode())
        return out.getvalue()

    # ------------------------------------------------------------ EPS
    def eps(self) -> bytes:
        s = self.mm_por_px() * 72 / 25.4
        Wp, Hp = self.ancho * s, self.alto * s
        L = ["%!PS-Adobe-3.0 EPSF-3.0", f"%%BoundingBox: 0 0 {int(np.ceil(Wp))} {int(np.ceil(Hp))}",
             f"%%HiResBoundingBox: 0 0 {Wp:.3f} {Hp:.3f}", "%%EndComments",
             f"0 {Hp:.4f} translate {s:.6f} {-s:.6f} scale"]
        for c in self.capas:
            r, gg, b = (int(c.color[k:k + 2], 16) / 255 for k in (1, 3, 5))
            L.append("newpath")
            for p0, cubs in c.subtrazos:
                L.append(f"{p0[0]:.2f} {p0[1]:.2f} moveto")
                for c1, c2, q in cubs:
                    L.append(f"{c1[0]:.2f} {c1[1]:.2f} {c2[0]:.2f} {c2[1]:.2f} {q[0]:.2f} {q[1]:.2f} curveto")
                L.append("closepath")
            L.append(f"{r:.3f} {gg:.3f} {b:.3f} setrgbcolor " + (
                f"{self.opciones.grosor_contorno:.3f} setlinewidth stroke" if self.opciones.contorno else "eofill"))
        L.append("%%EOF")
        return "\n".join(L).encode("latin-1")

    def exportar(self, formato: str) -> tuple[bytes, str]:
        formato = formato.lower()
        if formato == "svg":
            return self.svg().encode("utf-8"), "image/svg+xml"
        if formato == "dxf":
            return self.dxf(), "application/dxf"
        if formato == "pdf":
            return self.pdf(), "application/pdf"
        if formato == "eps":
            return self.eps(), "application/postscript"
        raise ValueError(f"Formato no soportado: {formato}")


# ====================================================================== carga
def cargar(datos: bytes) -> Image.Image:
    img = limites.abrir_imagen(datos)
    img = ImageOps.exif_transpose(img)
    return img.convert("RGBA")


def preparar_imagen(datos: bytes, borrar=(), recortar=None) -> bytes:
    """Borra cajas (marca de agua ✦ de Gemini, firmas) con el color de fondo y recorta.

    Cajas en píxeles de la imagen original: (x0, y0, x1, y1). Devuelve PNG.
    """
    if not borrar and not recortar:
        return datos
    from PIL import ImageDraw
    img = cargar(datos)
    a = np.array(img)
    borde = np.concatenate([a[0], a[-1], a[:, 0], a[:, -1]])
    if np.median(borde[:, 3]) < 128:
        relleno = (0, 0, 0, 0)
    else:
        relleno = tuple(int(v) for v in np.median(borde[:, :3], axis=0)) + (255,)
    d = ImageDraw.Draw(img)
    for c in borrar or ():
        x0, y0, x1, y1 = (int(round(float(v))) for v in c)
        d.rectangle([min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1)], fill=relleno)
    if recortar:
        x0, y0, x1, y1 = (int(round(float(v))) for v in recortar)
        img = img.crop((max(0, min(x0, x1)), max(0, min(y0, y1)),
                        min(img.width, max(x0, x1)), min(img.height, max(y0, y1))))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _preparar(img: Image.Image, op: Opciones) -> tuple[np.ndarray, float]:
    """Devuelve RGBA de trabajo (uint8) y el factor trabajo->original."""
    w, h = img.size
    f = float(op.escala)
    if max(w, h) * f > MAX_LADO:
        f = MAX_LADO / max(w, h)
    if abs(f - 1) > 1e-3:
        img = img.resize((max(1, round(w * f)), max(1, round(h * f))),
                         Image.LANCZOS if f > 1 else Image.BOX)
    a = np.array(img)
    if op.aplanar > 0:
        # Mean-shift conserva bordes y empareja zonas casi planas (textura, ruido JPG, degradado leve).
        rgb = cv2.pyrMeanShiftFiltering(np.ascontiguousarray(a[:, :, :3]), op.aplanar, 18)
        a = np.dstack([rgb, a[:, :, 3]])
    if op.desenfoque > 0:
        k = op.desenfoque * 2 + 1
        rgb = cv2.medianBlur(np.ascontiguousarray(a[:, :, :3]), k)
        a = np.dstack([rgb, a[:, :, 3]])
    return a, 1.0 / f


def _tiene_alfa(a: np.ndarray) -> bool:
    al = a[:, :, 3]
    return bool(np.any(al < 128))


def _mascara_fondo(a: np.ndarray, tol: int) -> np.ndarray:
    """True donde hay fondo; con alfa real, solo los píxeles transparentes."""
    h, w = a.shape[:2]
    trans = a[:, :, 3] < 128
    if trans.any():
        return trans
    rgb = a[:, :, :3].copy()
    borde = np.concatenate([rgb[0], rgb[-1], rgb[:, 0], rgb[:, -1]])
    ref = np.median(borde, axis=0)
    dist = np.abs(rgb.astype(np.int16) - ref.astype(np.int16)).max(axis=2)
    cerca = (dist <= tol).astype(np.uint8)
    n, etiquetas = cv2.connectedComponents(cerca, connectivity=4)
    en_borde = set(np.unique(np.concatenate([etiquetas[0], etiquetas[-1], etiquetas[:, 0], etiquetas[:, -1]])))
    en_borde.discard(0)
    return np.isin(etiquetas, list(en_borde)) & (cerca > 0)


def _limpiar(m: np.ndarray, area_min: int) -> np.ndarray:
    """Quita manchas y tapa agujeros menores que area_min (px de trabajo)."""
    if area_min <= 0:
        return m
    for valor in (True, False):
        obj = (m == valor).astype(np.uint8)
        n, et, st, _ = cv2.connectedComponentsWithStats(obj, connectivity=8)
        chicos = np.where(st[:, cv2.CC_STAT_AREA] < area_min)[0]
        chicos = chicos[chicos != 0]
        if len(chicos):
            m = m.copy()
            m[np.isin(et, chicos)] = not valor
    return m


def _rellenar(m: np.ndarray) -> np.ndarray:
    fuera = ~m
    n, et = cv2.connectedComponents(fuera.astype(np.uint8), connectivity=4)
    borde = set(np.unique(np.concatenate([et[0], et[-1], et[:, 0], et[:, -1]])))
    borde.discard(0)
    return ~np.isin(et, list(borde)) | m


def _potrace(m: np.ndarray, op: Opciones, k: float) -> list:
    if not m.any():
        return []
    # potracer rellena los píxeles False: se le pasa la máscara invertida.
    turd = max(0, int(op.detalle_min / (k * k)) // 2)  # potrace descarta manchas de hasta este área
    camino = potrace.Bitmap(~m).trace(turdsize=turd, turnpolicy=potrace.POTRACE_TURNPOLICY_MINORITY,
                                      alphamax=op.suavizado, opticurve=op.precision > 0,
                                      opttolerance=max(op.precision, 0.01))
    out = []
    h, w = m.shape
    for curva in camino:
        p0 = (curva.start_point.x * k, curva.start_point.y * k)
        cubs = []
        prev = p0
        for s in curva.segments:
            fin = (s.end_point.x * k, s.end_point.y * k)
            if s.is_corner:
                c = (s.c.x * k, s.c.y * k)
                cubs.append(g.recta(prev, c))
                cubs.append(g.recta(c, fin))
            else:
                cubs.append(((s.c1.x * k, s.c1.y * k), (s.c2.x * k, s.c2.y * k), fin))
            prev = fin
        # Descarta el marco de toda la imagen que potracer genera si el borde queda "relleno".
        xs = [p0[0]] + [c[2][0] for c in cubs]
        ys = [p0[1]] + [c[2][1] for c in cubs]
        if min(xs) <= 0 and min(ys) <= 0 and max(xs) >= w * k - 1e-6 and max(ys) >= h * k - 1e-6 and not m[0, 0]:
            continue
        out.append((p0, cubs))
    return out


def _hex(rgb) -> str:
    return "#%02x%02x%02x" % tuple(int(round(v)) for v in rgb[:3])


# ====================================================================== modos
def _silueta(a: np.ndarray, k: float, op: Opciones) -> list[Capa]:
    criterio = op.criterio
    if criterio == "auto":
        criterio = "alfa" if _tiene_alfa(a) else "oscuro"
    if criterio == "alfa":
        m = a[:, :, 3] >= 128
    elif criterio == "fondo":
        m = ~_mascara_fondo(a, op.tolerancia_fondo)
    else:
        gris = cv2.cvtColor(np.ascontiguousarray(a[:, :, :3]), cv2.COLOR_RGB2GRAY)
        gris[a[:, :, 3] < 128] = 255
        if op.umbral < 0:
            _, b = cv2.threshold(gris, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        else:
            _, b = cv2.threshold(gris, op.umbral, 255, cv2.THRESH_BINARY)
        m = b == 0
        borde = np.concatenate([m[0], m[-1], m[:, 0], m[:, -1]])
        if op.quitar_fondo and borde.mean() > 0.6:
            m = ~m  # fondo oscuro con dibujo claro: se toma el dibujo
    if op.invertir:
        m = ~m
    area = max(0, int(op.detalle_min / (k * k)))
    m = _limpiar(m, area)
    if op.rellenar_huecos:
        m = _rellenar(m)
    if op.motor == "vtracer":
        png = cv2.imencode(".png", np.where(m, 0, 255).astype(np.uint8))[1].tobytes()
        svg = _vtracer(png, img_format="png", colormode="binary", mode="spline",
                                               filter_speckle=max(1, int(np.sqrt(area))),
                                               corner_threshold=int(60 + 60 * (op.suavizado - 1)),
                                               path_precision=3)
        capas = _leer_svg_vtracer(svg, k)
        sub = [s for c in capas for s in c.subtrazos]
        return [Capa("#000000", sub)]
    return [Capa("#000000", _potrace(m, op, k))]


def _lab(rgb: np.ndarray) -> np.ndarray:
    """RGB uint8 -> Lab float32 (escala de OpenCV para 8 bits: L 0..255)."""
    return cv2.cvtColor(np.ascontiguousarray(rgb), cv2.COLOR_RGB2LAB).astype(np.float32)


def leer_paleta(texto: str) -> np.ndarray:
    cols = []
    for t in texto.replace(";", ",").split(","):
        t = t.strip().lstrip("#")
        if len(t) == 3:
            t = "".join(ch * 2 for ch in t)
        if len(t) == 6:
            cols.append([int(t[i:i + 2], 16) for i in (0, 2, 4)])
    if not cols:
        raise ValueError(f"Paleta sin colores válidos: {texto!r}")
    return np.array(cols, np.uint8)


def _asignar(lab: np.ndarray, centros: np.ndarray) -> np.ndarray:
    if len(lab) == 0 or len(centros) <= 1:
        return np.zeros(len(lab), np.int32)
    # Vectorizado en memoria cuando el producto (píxeles × centros) es moderado.
    if len(lab) * len(centros) <= 2_500_000:
        diff = lab[:, None, :] - centros[None, :, :]
        return np.argmin(np.einsum("ijk,ijk->ij", diff, diff), axis=1).astype(np.int32)
    mejor = np.full(len(lab), np.inf, np.float32)
    etiqueta = np.zeros(len(lab), np.int32)
    for i, c in enumerate(centros):  # por centro, para no crear una matriz (píxeles x k x 3)
        d = ((lab - c) ** 2).sum(axis=1)
        menor = d < mejor
        mejor[menor] = d[menor]
        etiqueta[menor] = i
    return etiqueta


def _fusionar(centros: np.ndarray, muestra: np.ndarray, dist_min: float = 14.0) -> np.ndarray:
    """Une colores casi iguales (dist Lab-8bit < dist_min ≈ ΔE 5-6).

    Pedir 4 colores a un logo de 2 da tres negros distintos; cada uno se vuelve una capa
    llena de astillas. Se fusionan por peso (número de píxeles de la muestra).
    """
    c = [x.astype(np.float32) for x in centros]
    et = _asignar(muestra, np.array(c))
    peso = [max(1, int((et == i).sum())) for i in range(len(c))]
    while len(c) > 1:
        mejor, par = np.inf, None
        for i in range(len(c)):
            for j in range(i + 1, len(c)):
                d = float(np.sqrt(((c[i] - c[j]) ** 2).sum()))
                if d < mejor:
                    mejor, par = d, (i, j)
        if mejor >= dist_min:
            break
        i, j = par
        c[i] = (c[i] * peso[i] + c[j] * peso[j]) / (peso[i] + peso[j])
        peso[i] += peso[j]
        del c[j], peso[j]
    return np.array(c, np.float32)


def cuantizar(a: np.ndarray, validos: np.ndarray, op: Opciones) -> tuple[np.ndarray, np.ndarray]:
    """Etiqueta por píxel y colores RGB de cada etiqueta.

    Los colores se estiman solo con el *interior* de las zonas: los píxeles de borde
    (antialias, halos de JPG) son mezclas y en k-means crean colores falsos que luego
    salen como tiras finas alrededor de cada forma.
    """
    h, w = a.shape[:2]
    lab_img = _lab(a[:, :, :3])
    lab = lab_img.reshape(-1, 3)
    if op.paleta:
        rgb = leer_paleta(op.paleta)
        centros = _lab(rgb.reshape(1, -1, 3)).reshape(-1, 3)
        return _asignar(lab, centros).reshape(h, w), rgb

    grad = cv2.morphologyEx(lab_img, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8)).max(axis=2)
    interior = validos & (grad < 12)
    if interior.sum() < 0.2 * validos.sum():  # imagen muy texturizada: se usa todo
        interior = validos
    muestra = lab[interior.reshape(-1)]
    rng = np.random.default_rng(0)
    if len(muestra) > 60000:
        muestra = muestra[rng.choice(len(muestra), 60000, replace=False)]
    distintos = len(np.unique(muestra.astype(np.int32), axis=0))
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.5)

    def kmeans(k):
        cv2.setRNGSeed(0)
        _, et, c = cv2.kmeans(muestra, k, None, crit, 4, cv2.KMEANS_PP_CENTERS)
        err = np.sqrt(((muestra - c[et.ravel()]) ** 2).sum(axis=1)).mean()
        return c, err

    if op.colores:
        centros, _ = kmeans(min(op.colores, distintos))
    else:
        # Automático: el menor k cuyo error medio en el interior baja de ~5 (≈ ΔE 2 en Lab real)
        # o deja de mejorar más de 20 % al sumar un color.
        centros, err = kmeans(min(2, distintos))
        for k in range(3, min(12, distintos) + 1):
            if err < 5:
                break
            c2, e2 = kmeans(k)
            if e2 > err * 0.8:
                break
            centros, err = c2, e2
    centros = _fusionar(centros, muestra)
    rgb = cv2.cvtColor(centros.reshape(1, -1, 3).astype(np.uint8), cv2.COLOR_LAB2RGB).reshape(-1, 3)
    return _asignar(lab, centros).reshape(h, w), rgb


def _capas(a: np.ndarray, k: float, op: Opciones) -> list[Capa]:
    h, w = a.shape[:2]
    fondo = _mascara_fondo(a, op.tolerancia_fondo) if op.quitar_fondo else np.zeros((h, w), bool)
    fondo |= a[:, :, 3] < 128
    validos = ~fondo
    if not validos.any():
        return []
    etiqueta, rgb_centros = cuantizar(a, validos, op)
    kk = len(rgb_centros)
    etiqueta[fondo] = -1

    area = max(0, int(op.detalle_min / (k * k)))
    mascaras = []
    for i in range(kk):
        m = _limpiar(etiqueta == i, area)
        if m.sum() > 0:
            mascaras.append((int(m.sum()), i, m))
    mascaras.sort(key=lambda t: -t[0])  # la más grande queda abajo
    capas = []
    for idx, (_, i, m) in enumerate(avance.recorrer(mascaras, "Trazando colores")):
        if op.apilado and idx < len(mascaras) - 1:
            arriba = np.zeros_like(m)
            for _, _, m2 in mascaras[idx + 1:]:
                arriba |= m2
            # la capa cubre también lo que tapan las de encima si está rodeado por ella
            m = m | (arriba & cv2.dilate(m.astype(np.uint8), np.ones((3, 3), np.uint8), iterations=2).astype(bool))
            m = _limpiar(m, max(area, 4))  # la unión deja huequitos de 1-3 px que salían como cientos de astillas
        capas.append(Capa(_hex(rgb_centros[i]), _potrace(m, op, k)))
    return capas


_RE_PATH = None


def _leer_svg_vtracer(svg: str, k: float) -> list[Capa]:
    import re
    global _RE_PATH
    if _RE_PATH is None:
        _RE_PATH = re.compile(r'<path\b[^>]*?d="([^"]+)"[^>]*?/?>', re.S)
    capas: dict[str, Capa] = {}
    orden = []
    for mt in _RE_PATH.finditer(svg):
        tag = mt.group(0)
        fill = re.search(r'fill="([^"]+)"', tag)
        color = fill.group(1).lower() if fill else "#000000"
        if not color.startswith("#") or len(color) != 7:
            color = "#000000"
        tr = re.search(r'translate\(\s*([-\d.eE]+)[ ,]+([-\d.eE]+)\s*\)', tag)
        dx, dy = (float(tr.group(1)), float(tr.group(2))) if tr else (0.0, 0.0)
        subs = g.parsear_d(mt.group(1), dx, dy)
        subs = [((p0[0] * k, p0[1] * k), [tuple((x * k, y * k) for x, y in c) for c in cubs]) for p0, cubs in subs]
        # vtracer apila trazos en orden; se agrupan colores consecutivos iguales para no alterar el apilado
        if orden and orden[-1][0] == color:
            orden[-1][1].subtrazos.extend(subs)
        else:
            capa = Capa(color, subs)
            orden.append((color, capa))
    return [c for _, c in orden]


def _color(a: np.ndarray, k: float, op: Opciones) -> list[Capa]:
    a = a.copy()
    if op.quitar_fondo:
        fondo = _mascara_fondo(a, op.tolerancia_fondo)
        a[fondo, 3] = 0
    if op.paleta:  # se aplana a la paleta antes de trazar: vtracer ya no inventa tonos intermedios
        vis = a[:, :, 3] >= 128
        if vis.any():
            pal_rgb = leer_paleta(op.paleta)
            pal_keys = {(int(c[0]) << 16) | (int(c[1]) << 8) | int(c[2]) for c in pal_rgb}
            pxv = a[vis][:, :3].astype(np.uint32)
            uniq = np.unique((pxv[:, 0] << 16) | (pxv[:, 1] << 8) | pxv[:, 2])
            if not set(uniq.tolist()).issubset(pal_keys):
                et, rgb = cuantizar(a, vis, op)
                a[:, :, :3] = rgb[et]
    png = cv2.imencode(".png", cv2.cvtColor(a, cv2.COLOR_RGBA2BGRA))[1].tobytes()
    area = max(1, int(op.detalle_min / (k * k)))
    svg = _vtracer(
        png, img_format="png", colormode="color", hierarchical="stacked", mode="spline",
        filter_speckle=max(1, int(np.sqrt(area))),
        color_precision=max(1, min(8, (op.colores or 8) // 2 + 3)),
        layer_difference=max(4, int(64 / (op.colores or 8) * 2)),
        corner_threshold=int(60 + 60 * (op.suavizado - 1)),
        length_threshold=4.0, splice_threshold=45, path_precision=3)
    return _leer_svg_vtracer(svg, k)


def vectorizar(datos: bytes, opciones: Opciones | dict | None = None) -> Resultado:
    op = opciones if isinstance(opciones, Opciones) else Opciones.desde_dict(opciones)
    if op.modo not in MODOS:
        raise ValueError(f"Modo desconocido: {op.modo!r}. Usa {', '.join(MODOS)}.")
    t0 = time.perf_counter()
    avance.marcar("Preparando la imagen")
    img = cargar(datos)
    a, k = _preparar(img, op)
    avance.marcar("Separando colores" if op.modo == "capas" else "Trazando")
    if op.modo == "capas":
        capas = _capas(a, k, op)
    elif op.modo == "color":
        capas = _color(a, k, op)
    else:
        capas = _silueta(a, k, op)
    capas = [c for c in capas if c.subtrazos]
    return Resultado(img.width, img.height, capas, op, time.perf_counter() - t0)


PRESETS = {
    "logo_color": {"modo": "capas", "colores": 0, "escala": 2, "desenfoque": 1, "detalle_min": 12,
                   "suavizado": 1.0, "quitar_fondo": True, "apilado": True},
    "silueta_llavero": {"modo": "silueta", "criterio": "fondo", "rellenar_huecos": True, "escala": 2,
                        "desenfoque": 1, "detalle_min": 40, "suavizado": 1.1, "quitar_fondo": True,
                        "ancho_mm": 40},
    "laser_bn": {"modo": "silueta", "criterio": "oscuro", "escala": 2, "desenfoque": 1, "detalle_min": 10,
                 "suavizado": 1.0},
    "dibujo_linea": {"modo": "silueta", "criterio": "oscuro", "escala": 2, "desenfoque": 0, "detalle_min": 4,
                     "suavizado": 0.8, "precision": 0.1},
    "foto_poster": {"modo": "color", "colores": 8, "escala": 1, "desenfoque": 2, "detalle_min": 20,
                    "quitar_fondo": False, "suavizado": 1.0},
}


def opciones_dict(op: Opciones) -> dict:
    return asdict(op)
