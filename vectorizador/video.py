"""Referencias de video para sprites y animación (v1.4).

Toma un video de flag football / tocho (o cualquier deporte) y lo convierte en una
biblioteca de referencias visuales lista para dibujar sprites y animaciones:

1. ``descargar``       baja el video con yt-dlp (local, sin API).
2. ``detectar_tomas``  encuentra los cortes de escena con ffmpeg (select=scene).
3. ``extraer_cuadros`` saca cuadros PNG a ``fps`` y ``alto`` fijos.
4. ``recortar_sujetos``encuadra a los atletas con YOLO (persona) a un lienzo común.
5. ``vectorizar_cuadros`` pasa cada cuadro por el motor (modo ``capas`` = posterizado
   plano de pocos colores) → SVG limpio para calcar poses.
6. ``hoja_contacto``, ``gif_animado`` y ``atlas`` empaquetan la secuencia.

``referencia`` hace todo el flujo para un clip y ``biblioteca`` para un manifiesto
JSON con varios clips nombrados (movimientos, jugadas, etc.).
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import limites, motor

RAIZ = Path(__file__).resolve().parent.parent
_CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


# ------------------------------------------------------------------ opciones
@dataclass
class OpcionesVideo:
    fps: float = 5.0                 # cuadros por segundo de la referencia
    alto: int = 480                  # altura de trabajo de los cuadros (px)
    umbral_escena: float = 0.30      # 0..1 sensibilidad de corte de escena
    min_duracion: float = 0.6        # s; tomas más cortas se descartan
    recortar: bool = True            # encuadrar atletas con YOLO
    personas: int = 1                # cuántas personas entran en el encuadre
    margen: float = 0.12             # margen alrededor de la caja (fracción)
    lado: int = 384                  # lado del lienzo cuadrado de salida (px)
    confianza: float = 0.25          # confianza mínima de detección
    colores: int = 6                 # colores del posterizado (modo capas)
    aplanar: int = 6                 # radio mean-shift antes de trazar
    detalle_min: int = 24            # px²; manchas menores se descartan
    vectorizar: str = "todos"        # todos | clave | ninguno
    clave: int = 4                   # número de cuadros clave si vectorizar="clave"
    max_cuadros: int = limites.MAX_CUADROS   # tope de seguridad por clip


# ------------------------------------------------------------------ utilidades
def _ejecutable(nombre: str) -> str:
    ruta = shutil.which(nombre)
    if not ruta:
        raise RuntimeError(f"No se encontró {nombre!r} en el PATH.")
    return ruta


def _run(cmd: list[str], timeout: float | None = None, texto: bool = True):
    return subprocess.run(cmd, capture_output=True, text=texto, encoding="utf-8" if texto else None,
                          errors="replace" if texto else None, timeout=timeout,
                          creationflags=_CREATE_NO_WINDOW)


def _ffmpeg() -> str:
    return _ejecutable("ffmpeg")


def _ffprobe() -> str:
    return _ejecutable("ffprobe")


def info(video: str | Path) -> dict:
    """Duración, resolución y fps del video (vía ffprobe)."""
    ruta = Path(video)
    if not ruta.exists():
        raise ValueError(f"No existe el video: {ruta}")
    cmd = [_ffprobe(), "-v", "error", "-select_streams", "v:0",
           "-show_entries", "stream=width,height,r_frame_rate,duration",
           "-show_entries", "format=duration", "-of", "json", str(ruta)]
    r = _run(cmd)
    if r.returncode != 0:
        raise RuntimeError(f"ffprobe falló: {r.stderr.strip()[-300:]}")
    d = json.loads(r.stdout)
    s = (d.get("streams") or [{}])[0]
    num, den = (s.get("r_frame_rate") or "0/1").split("/")
    fps = float(num) / float(den) if float(den or 1) else 0.0
    dur = float(s.get("duration") or d.get("format", {}).get("duration") or 0.0)
    return {"video": str(ruta), "ancho": int(s.get("width") or 0), "alto": int(s.get("height") or 0),
            "fps": round(fps, 3), "duracion": round(dur, 2)}


def descargar(url: str, salida: str | Path | None = None, altura: int = 720) -> dict:
    """Descarga un video de YouTube (o cualquier sitio compatible con yt-dlp) a ``salida``."""
    destino = Path(salida) if salida else RAIZ / "referencias" / "_videos"
    destino.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, "-m", "yt_dlp",
           "-f", f"bv*[height<={altura}]+ba/b[height<={altura}]/b",
           "--merge-output-format", "mp4",
           "--no-simulate", "--print", "after_move:filepath",
           "-o", str(destino / "%(id)s.%(ext)s"), url]
    r = _run(cmd, timeout=900)
    if r.returncode != 0:
        raise RuntimeError(f"yt-dlp falló: {(r.stderr or '').strip()[-400:]}")
    lineas = [l.strip() for l in (r.stdout or "").splitlines() if l.strip()]
    archivo = Path(lineas[-1]) if lineas else None
    if not archivo or not archivo.exists():
        raise RuntimeError("yt-dlp no reportó un archivo descargado.")
    return {"ok": True, "url": url, "archivo": str(archivo), **info(archivo)}


def detectar_tomas(video: str | Path, umbral: float = 0.30, min_duracion: float = 0.6) -> dict:
    """Cortes de escena detectados por ffmpeg; devuelve tomas [inicio, fin] en segundos."""
    ruta = Path(video)
    if not ruta.exists():
        raise ValueError(f"No existe el video: {ruta}")
    datos = info(ruta)
    cmd = [_ffmpeg(), "-hide_banner", "-i", str(ruta), "-vf",
           f"scale=320:-2,select='gt(scene,{umbral})',showinfo", "-an", "-f", "null", "-"]
    r = _run(cmd, timeout=1800)
    if r.returncode != 0 and not re.search(r"pts_time:", r.stderr or ""):
        raise RuntimeError(f"ffmpeg falló: {(r.stderr or '').strip()[-300:]}")
    pts = [round(float(m), 3) for m in re.findall(r"pts_time:([0-9.]+)", r.stderr or "")]
    dur = datos["duracion"]
    cortes = [0.0] + [t for t in pts if 0.05 < t < dur - 0.05] + [round(dur, 3)]
    tomas = []
    for i in range(len(cortes) - 1):
        a, b = cortes[i], cortes[i + 1]
        if b - a >= min_duracion:
            tomas.append({"inicio": round(a, 2), "fin": round(b, 2), "duracion": round(b - a, 2)})
    return {"ok": True, "video": str(ruta), "duracion": dur, "umbral": umbral,
            "cortes": cortes, "tomas": tomas, "cuantas": len(tomas)}


def extraer_cuadros(video: str | Path, salida: str | Path, inicio: float = 0.0,
                    fin: float | None = None, fps: float = 5.0, alto: int = 480,
                    max_cuadros: int = limites.MAX_CUADROS, prefijo: str = "cuadro") -> list[Path]:
    """Extrae cuadros PNG de [inicio, fin) a ``fps`` y ``alto`` px."""
    ruta = Path(video)
    if not ruta.exists():
        raise ValueError(f"No existe el video: {ruta}")
    max_cuadros = int(max_cuadros)
    if max_cuadros < 1:                 # para ffmpeg, un negativo es «sin límite»
        raise ValueError("max_cuadros debe ser 1 o más.")
    limites.revisar_cuadros(max_cuadros)
    dest = Path(salida)
    dest.mkdir(parents=True, exist_ok=True)
    for viejo in dest.glob(f"{prefijo}_*.png"):
        viejo.unlink()
    dur = None
    if fin is not None:
        if fin <= inicio:
            raise ValueError("fin debe ser mayor que inicio.")
        dur = fin - inicio
    args = [_ffmpeg(), "-y", "-hide_banner", "-loglevel", "error",
            "-ss", f"{max(0.0, inicio):.3f}", "-i", str(ruta)]
    if dur is not None:
        args += ["-t", f"{dur:.3f}"]
    args += ["-an", "-vf", f"fps={fps},scale=-2:{int(alto)}",
             "-frames:v", str(max_cuadros), "-q:v", "2", str(dest / f"{prefijo}_%04d.png")]
    r = _run(args, timeout=1200)
    if r.returncode != 0:
        raise RuntimeError(f"ffmpeg falló: {(r.stderr or '').strip()[-300:]}")
    cuadros = sorted(dest.glob(f"{prefijo}_*.png"))
    if not cuadros:
        raise RuntimeError("ffmpeg no generó cuadros (¿inicio/fin fuera del video?).")
    return cuadros


# ------------------------------------------------------------------ YOLO (personas)
_MODELO_YOLO = None


def _modelo_yolo(pesos: str | Path | None = None):
    """Carga perezosa de YOLO11n (ultralytics). Descarga los pesos a modelos/ si faltan."""
    global _MODELO_YOLO
    if _MODELO_YOLO is None:
        try:
            from ultralytics import YOLO  # import perezoso: solo si se recorta
        except Exception as e:  # pragma: no cover - depende del entorno
            raise RuntimeError(f"ultralytics no está disponible: {e}") from e
        ruta = Path(pesos) if pesos else RAIZ / "modelos" / "yolo11n.pt"
        ruta.parent.mkdir(parents=True, exist_ok=True)
        _MODELO_YOLO = YOLO(str(ruta))
    return _MODELO_YOLO


def detectar_cajas(rutas: list[Path], conf: float = 0.25, personas: int = 1,
                   lote: int = 16, pesos: str | Path | None = None) -> list[list[list[float]]]:
    """Cajas [x0, y0, x1, y1, conf] de las ``personas`` más grandes por cuadro (clase 0)."""
    modelo = _modelo_yolo(pesos)
    rutas_s = [str(r) for r in rutas]
    salida: list[list[list[float]]] = []
    for i in range(0, len(rutas_s), lote):
        preds = modelo.predict(rutas_s[i:i + lote], classes=[0], conf=conf, verbose=False)
        for res in preds:
            cajas = []
            for b in res.boxes:
                xyxy = [float(v) for v in b.xyxy[0]]
                cajas.append(xyxy + [float(b.conf[0])])
            cajas.sort(key=lambda b: (b[2] - b[0]) * (b[3] - b[1]), reverse=True)
            salida.append(cajas[:max(1, personas)])
    return salida


def recortar_sujetos(cuadros: list[Path], salida: str | Path, personas: int = 1,
                     margen: float = 0.12, lado: int = 384, conf: float = 0.25,
                     pesos: str | Path | None = None) -> dict:
    """Encuadra a los atletas en un lienzo cuadrado común (lado × lado).

    Toma la unión de las ``personas`` detecciones más grandes, centra un cuadrado con
    ``margen`` y lo reescala a ``lado``. Sin detección usa la franja central del cuadro.
    El fondo que queda fuera del cuadro original se rellena con el color mediano.
    """
    dest = Path(salida)
    dest.mkdir(parents=True, exist_ok=True)
    for viejo in dest.glob("sujeto_*.png"):
        viejo.unlink()
    cajas = detectar_cajas(cuadros, conf=conf, personas=personas, pesos=pesos)
    salidas, sin_det = [], 0
    for ruta, cajas_i in zip(cuadros, cajas):
        im = Image.open(ruta).convert("RGB")
        w, h = im.size
        if cajas_i:
            x0 = min(c[0] for c in cajas_i)
            y0 = min(c[1] for c in cajas_i)
            x1 = max(c[2] for c in cajas_i)
            y1 = max(c[3] for c in cajas_i)
        else:
            sin_det += 1
            x0, x1 = w * 0.20, w * 0.80
            y0, y1 = h * 0.08, h * 0.98
        bw, bh = max(1.0, x1 - x0), max(1.0, y1 - y0)
        cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
        lado_src = int(round(max(bw, bh) * (1.0 + 2.0 * margen)))
        lado_src = max(8, min(lado_src, int(max(w, h) * 1.5)))
        # color de fondo: mediana de una muestra del cuadro
        arr = np.asarray(im)[::9, ::9].reshape(-1, 3)
        fondo = tuple(int(v) for v in np.median(arr, axis=0))
        lienzo = Image.new("RGB", (lado_src, lado_src), fondo)
        ox = int(round(cx - lado_src / 2.0))
        oy = int(round(cy - lado_src / 2.0))
        ix0, iy0 = max(0, ox), max(0, oy)
        ix1, iy1 = min(w, ox + lado_src), min(h, oy + lado_src)
        if ix1 > ix0 and iy1 > iy0:
            lienzo.paste(im.crop((ix0, iy0, ix1, iy1)), (ix0 - ox, iy0 - oy))
        lienzo = lienzo.resize((lado, lado), Image.LANCZOS)
        nombre = "sujeto_" + ruta.stem.split("_")[-1] + ".png"
        destino = dest / nombre
        lienzo.save(destino, optimize=True)
        salidas.append(destino)
    return {"ok": True, "cuadros": [str(p) for p in salidas], "personas": personas,
            "sin_deteccion": sin_det, "lado": lado, "margen": margen}


# ------------------------------------------------------------------ vectorización
def vectorizar_cuadros(cuadros: list[Path], salida: str | Path, colores: int = 6,
                       aplanar: int = 6, detalle_min: int = 24, prefijo: str = "cuadro") -> dict:
    """Vectoriza cada cuadro con el motor (modo capas posterizado) → SVG con el mismo nombre."""
    dest = Path(salida)
    dest.mkdir(parents=True, exist_ok=True)
    for viejo in dest.glob("*.svg"):
        viejo.unlink()
    op = {"modo": "capas", "colores": int(colores), "aplanar": int(aplanar),
          "detalle_min": int(detalle_min), "quitar_fondo": False, "escala": 1,
          "desenfoque": 1, "apilado": True, "suavizado": 1.0}
    t0 = time.perf_counter()
    resumen = []
    for ruta in cuadros:
        r = motor.vectorizar(Path(ruta).read_bytes(), op)
        s = r.stats()
        # nombre secuencial limpio: respeta el número final del cuadro
        numero = re.search(r"(\d+)$", Path(ruta).stem)
        nombre = f"{prefijo}_{numero.group(1) if numero else ruta.stem}.svg"
        (dest / nombre).write_text(r.svg(), encoding="utf-8")
        resumen.append({"cuadro": ruta.name, "svg": nombre, "formas": s["formas"],
                        "nodos": s["nodos"], "colores": len(s["colores"]), "segundos": s["segundos"]})
    total_seg = time.perf_counter() - t0
    agregado = {
        "cuantos": len(resumen),
        "formas": sum(x["formas"] for x in resumen),
        "nodos": sum(x["nodos"] for x in resumen),
        "nodos_promedio": round(sum(x["nodos"] for x in resumen) / max(1, len(resumen)), 1),
        "segundos": round(total_seg, 2),
        "opciones": op,
    }
    return {"ok": True, "directorio": str(dest), "svg": [str(dest / x["svg"]) for x in resumen],
            "detalle": resumen, "resumen": agregado}


# ------------------------------------------------------------------ empaquetado
def _fuente(tam: int = 13):
    for nombre in ("arial.ttf", "segoeui.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(nombre, tam)
        except Exception:
            continue
    return ImageFont.load_default()


def hoja_contacto(cuadros: list[Path], salida: str | Path, cols: int | None = None,
                  ancho: int = 180, etiquetas: bool = True, fps: float | None = None,
                  inicio: float = 0.0) -> dict:
    """Hoja de contacto en rejilla con número de cuadro y tiempo."""
    if not cuadros:
        raise ValueError("No hay cuadros para la hoja.")
    ims = [Image.open(c).convert("RGB") for c in cuadros]
    w0, h0 = ims[0].size
    alto = max(1, int(round(ancho * h0 / w0)))
    n = len(ims)
    cols = cols or max(1, min(8, int(math.ceil(math.sqrt(n)))))
    filas = int(math.ceil(n / cols))
    hoja = Image.new("RGB", (cols * ancho, filas * alto), (18, 18, 18))
    d = ImageDraw.Draw(hoja)
    f = _fuente(13)
    for i, im in enumerate(ims):
        x, y = (i % cols) * ancho, (i // cols) * alto
        hoja.paste(im.resize((ancho, alto), Image.LANCZOS), (x, y))
        if etiquetas:
            t = inicio + (i / fps if fps else 0.0)
            txt = f"{i + 1:02d} · {t:.2f}s" if fps else f"{i + 1:02d}"
            tw = d.textlength(txt, font=f)
            d.rectangle([x + 2, y + 2, x + 8 + tw, y + 18], fill=(0, 0, 0))
            d.text((x + 5, y + 3), txt, fill=(255, 230, 60), font=f)
    out = Path(salida)
    out.parent.mkdir(parents=True, exist_ok=True)
    hoja.save(out, optimize=True)
    return {"archivo": str(out), "ancho": hoja.width, "alto": hoja.height,
            "cols": cols, "filas": filas, "cuadros": n}


def gif_animado(cuadros: list[Path], salida: str | Path, fps: float = 5.0,
                alto: int | None = None, ancho: int | None = None) -> dict:
    """GIF a partir de los cuadros (reescala a ``alto``/``ancho`` si se indica)."""
    if not cuadros:
        raise ValueError("No hay cuadros para el GIF.")
    ims = []
    for c in cuadros:
        im = Image.open(c).convert("RGB")
        if alto or ancho:
            w, h = im.size
            if alto and not ancho:
                ancho = max(1, int(round(w * alto / h)))
            elif ancho and not alto:
                alto = max(1, int(round(h * ancho / w)))
            im = im.resize((int(ancho), int(alto)), Image.LANCZOS)
        ims.append(im)
    out = Path(salida)
    out.parent.mkdir(parents=True, exist_ok=True)
    dur = max(20, int(round(1000.0 / max(0.1, fps))))
    ims[0].save(out, save_all=True, append_images=ims[1:], duration=dur, loop=0,
                optimize=False, disposal=2)
    return {"archivo": str(out), "cuadros": len(ims), "fps": fps, "duracion_ms": dur,
            "ancho": ims[0].width, "alto": ims[0].height}


def atlas(cuadros: list[Path], salida: str | Path, fps: float, inicio: float = 0.0,
          svg_dir: str | Path | None = None, extra: dict | None = None) -> dict:
    """Índice JSON de los cuadros (archivo, tiempo, tamaño, svg) para consumir por IA."""
    svg_dir = Path(svg_dir) if svg_dir else None
    frames = []
    for i, c in enumerate(cuadros):
        c = Path(c)
        with Image.open(c) as im:
            w, h = im.size
        reg = {"indice": i, "t": round(inicio + i / fps, 3), "duracion_ms": int(round(1000 / fps)),
               "png": c.name, "ancho": w, "alto": h}
        if svg_dir:
            num = re.search(r"(\d+)$", c.stem)
            cand = None
            if num:
                hallados = sorted(svg_dir.glob(f"*_{num.group(1)}.svg"))
                cand = hallados[0] if hallados else None
            if cand is None:
                cand = svg_dir / f"{c.stem}.svg"
            if cand.exists():
                reg["svg"] = cand.name
        frames.append(reg)
    datos = {"fps": fps, "cuadros": len(frames), "frames": frames, **(extra or {})}
    out = Path(salida)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"archivo": str(out), **datos}


# ------------------------------------------------------------------ flujo completo
def _indices_clave(n: int, cuantos: int) -> list[int]:
    if cuantos <= 0:
        return []
    if cuantos >= n:
        return list(range(n))
    if cuantos == 1:
        return [n // 2]
    return sorted({int(round(i * (n - 1) / (cuantos - 1))) for i in range(cuantos)})


def referencia(video: str | Path, salida: str | Path, inicio: float = 0.0,
               fin: float | None = None, opciones: OpcionesVideo | dict | None = None,
               notas: str = "", tags: list[str] | None = None,
               forzar: bool = False) -> dict:
    """Convierte un clip de video en una carpeta de referencia de sprites."""
    op = opciones if isinstance(opciones, OpcionesVideo) else OpcionesVideo(**(opciones or {}))
    ruta = Path(video)
    if not ruta.is_absolute() and not ruta.exists():
        cand = RAIZ / "referencias" / "_videos" / ruta.name
        if cand.exists():
            ruta = cand
    if not ruta.exists():
        raise ValueError(f"No existe el video: {video}")
    dest = Path(salida)
    meta_path = dest / "referencia.json"
    if meta_path.exists() and not forzar:
        m = json.loads(meta_path.read_text(encoding="utf-8"))
        svg_d = dest / "svg"
        return {"ok": True, "directorio": str(dest),
                **{k: m.get(k) for k in ("nombre", "categoria", "inicio", "fin", "duracion", "fps",
                                         "cuadros", "recortado", "sin_deteccion", "notas", "tags",
                                         "aviso", "vectorizacion", "segundos_proceso")},
                "hoja": str(dest / "hoja.png"), "gif": str(dest / "animacion.gif"),
                "atlas": str(dest / "atlas.json"),
                "svg": [str(p) for p in sorted(svg_d.glob("*.svg"))] if svg_d.exists() else []}
    dest.mkdir(parents=True, exist_ok=True)
    inf = info(ruta)
    dur = inf["duracion"]
    inicio = max(0.0, float(inicio))
    if fin is not None:
        fin = min(float(fin), dur)
    else:
        fin = dur
    if fin <= inicio:
        raise ValueError(f"Clip inválido: inicio={inicio} fin={fin}")

    t0 = time.perf_counter()
    crudos_dir = dest / "crudos"
    crudos = extraer_cuadros(ruta, crudos_dir, inicio=inicio, fin=fin, fps=op.fps,
                             alto=op.alto, max_cuadros=op.max_cuadros)

    aviso = ""
    if op.recortar:
        try:
            r = recortar_sujetos(crudos, dest / "cuadros", personas=op.personas, margen=op.margen,
                                 lado=op.lado, conf=op.confianza)
            cuadros = [Path(p) for p in r["cuadros"]]
            sin_det = r["sin_deteccion"]
            # los cuadros crudos solo sirven para inspección: se borran al recortar
            shutil.rmtree(crudos_dir, ignore_errors=True)
        except Exception as e:  # sin ultralytics/pesos: se sigue sin recorte
            aviso = f"recorte no disponible ({type(e).__name__}: {e}); se usaron cuadros completos"
            aviso = aviso[:300]
            cuadros = crudos
            sin_det = None
            if (dest / "cuadros").exists():
                for f in (dest / "cuadros").glob("sujeto_*.png"):
                    f.unlink()
    else:
        cuadros = crudos
        sin_det = None
        if (dest / "cuadros").exists():
            for f in (dest / "cuadros").glob("sujeto_*.png"):
                f.unlink()

    # vectorización
    vec = None
    if op.vectorizar != "ninguno":
        if op.vectorizar == "clave":
            idx = _indices_clave(len(cuadros), op.clave)
            elegidos = [cuadros[i] for i in idx]
        else:
            elegidos = cuadros
        vec = vectorizar_cuadros(elegidos, dest / "svg", colores=op.colores,
                                 aplanar=op.aplanar, detalle_min=op.detalle_min)
    else:
        vec = {"directorio": None, "svg": [], "resumen": None, "detalle": []}

    hoja = hoja_contacto(cuadros, dest / "hoja.png", fps=op.fps, inicio=inicio)
    gif = gif_animado(cuadros, dest / "animacion.gif", fps=op.fps, alto=min(op.lado, 384))
    metadatos = {
        "nombre": dest.name,
        "categoria": dest.parent.name,
        "video": str(ruta),
        "video_archivo": ruta.name,
        "titulo": ruta.stem,
        "inicio": round(inicio, 2), "fin": round(fin, 2), "duracion": round(fin - inicio, 2),
        "fps": op.fps, "cuadros": len(cuadros), "recortado": bool(op.recortar and sin_det is not None),
        "sin_deteccion": sin_det, "lado": op.lado, "alto": op.alto,
        "notas": notas, "tags": list(tags or []),
        "aviso": aviso or None,
        "vectorizacion": vec.get("resumen"),
        "cuadros_png": [c.name for c in cuadros],
        "hoja": "hoja.png", "gif": "animacion.gif",
        "segundos_proceso": round(time.perf_counter() - t0, 1),
        "opciones": asdict(op),
    }
    (dest / "referencia.json").write_text(json.dumps(metadatos, ensure_ascii=False, indent=2), encoding="utf-8")
    atlas(cuadros, dest / "atlas.json", fps=op.fps, inicio=inicio, svg_dir=dest / "svg",
          extra={"nombre": dest.name, "video": ruta.name, "inicio": inicio, "fin": fin,
                 "notas": notas, "tags": list(tags or [])})
    # mini README de la carpeta
    lineas = [f"# {dest.name}", "", notas or "", "",
              f"- Video: `{ruta.name}` — {inicio:.2f}s a {fin:.2f}s ({fin - inicio:.2f}s)",
              f"- Cuadros: {len(cuadros)} a {op.fps} fps" + (f", recortados a {op.lado}×{op.lado}" if metadatos["recortado"] else ""),
              f"- Vectorización: {op.vectorizar}" + (f" ({vec['resumen']['cuantos']} SVG, {vec['resumen']['nodos_promedio']} nodos prom.)" if vec.get("resumen") else ""),
              f"- Archivos: `cuadros/`, `svg/`, `hoja.png`, `animacion.gif`, `atlas.json`, `referencia.json`",
              "", "Tags: " + ", ".join(tags or [])]
    (dest / "LEEME.md").write_text("\n".join(lineas) + "\n", encoding="utf-8")
    res = {"ok": True, "directorio": str(dest), **{k: metadatos[k] for k in (
        "nombre", "categoria", "inicio", "fin", "duracion", "fps", "cuadros", "recortado",
        "sin_deteccion", "notas", "tags", "aviso", "vectorizacion", "segundos_proceso")},
        "hoja": str(dest / "hoja.png"), "gif": str(dest / "animacion.gif"),
        "atlas": str(dest / "atlas.json"), "svg": vec.get("svg") or []}
    return res


def biblioteca(manifiesto: str | Path, raiz: str | Path | None = None,
               solo: str | None = None, forzar: bool = False) -> dict:
    """Procesa un manifiesto JSON con varias referencias nombradas.

    Estructura del manifiesto::

        {
          "videos": {"qB2221xHjeg": {"url": "...", "titulo": "..."}},
          "referencias": [
            {"nombre": "mov_dip", "categoria": "movimientos", "video": "qB2221xHjeg",
             "inicio": 0.0, "fin": 2.27, "tags": ["esquive"], "notas": "...",
             "opciones": {"fps": 5, "recortar": true, "vectorizar": "todos"}}
          ]
        }

    ``video`` puede ser un id del diccionario ``videos`` (se busca en ``_videos/<id>.mp4``)
    o una ruta. Devuelve el índice de referencias generadas y escribe ``indice.json``.
    """
    ruta_m = Path(manifiesto)
    datos = json.loads(ruta_m.read_text(encoding="utf-8"))
    raiz_d = Path(raiz) if raiz else ruta_m.parent
    cats_def = datos.get("categorias") or {}
    refs = datos.get("referencias") or []
    resultados = []
    for ref in refs:
        nombre = ref.get("nombre") or Path(ref["video"]).stem
        if solo and nombre != solo:
            continue
        categoria = ref.get("categoria") or "referencias"
        vid = ref["video"]
        p_vid = Path(vid)
        if not p_vid.exists():
            cand = raiz_d / "_videos" / f"{vid}.mp4"
            if cand.exists():
                p_vid = cand
        base = OpcionesVideo()
        ops = {**asdict(base), **(cats_def.get(categoria) or {}), **(ref.get("opciones") or {})}
        try:
            salida = (raiz_d / limites.nombre_seguro(categoria, "nombre de la categoría")
                      / limites.nombre_seguro(nombre, "nombre de la referencia"))
            r = referencia(p_vid, salida, inicio=float(ref.get("inicio") or 0.0),
                           fin=float(ref["fin"]) if ref.get("fin") is not None else None,
                           opciones=ops, notas=ref.get("notas", ""), tags=ref.get("tags") or [],
                           forzar=forzar)
            resultados.append({"nombre": nombre, "categoria": categoria, "ok": True,
                               "directorio": r["directorio"], "cuadros": r["cuadros"],
                               "inicio": r["inicio"], "fin": r["fin"], "duracion": r["duracion"],
                               "tags": r["tags"], "notas": r["notas"],
                               "vectorizacion": r.get("vectorizacion"),
                               "segundos": r.get("segundos_proceso")})
        except Exception as e:
            resultados.append({"nombre": nombre, "categoria": categoria, "ok": False,
                               "error": f"{type(e).__name__}: {e}"})
    indice_path = raiz_d / "indice.json"
    nuevos = {(r["categoria"], r["nombre"]): r for r in resultados}
    previos: dict[tuple, dict] = {}
    if indice_path.exists():
        try:
            for x in (json.loads(indice_path.read_text(encoding="utf-8")).get("referencias") or []):
                previos[(x.get("categoria"), x.get("nombre"))] = x
        except Exception:
            previos = {}
    orden = [(ref.get("categoria") or "referencias",
              ref.get("nombre") or Path(str(ref["video"])).stem) for ref in refs]
    todos = [nuevos.get(k) or previos.get(k) for k in orden]
    todos = [x for x in todos if x]
    indice = {"raiz": str(raiz_d), "videos": datos.get("videos") or {},
              "referencias": todos}
    indice_path.write_text(json.dumps(indice, ensure_ascii=False, indent=2), encoding="utf-8")
    escribir_leeme(datos, todos, raiz_d)
    return {"ok": all(r["ok"] for r in resultados), "cuantas": len(resultados),
            "referencias": resultados, "indice": str(indice_path)}


def escribir_leeme(manifiesto: dict, resultados: list[dict], raiz_d: Path) -> str:
    """Índice legible de la biblioteca de referencias (LEEME.md en la raíz)."""
    videos = manifiesto.get("videos") or {}
    cats: dict[str, list[dict]] = {}
    for r in resultados:
        cats.setdefault(r["categoria"], []).append(r)
    lineas = ["# Referencias de video — Animavector", "",
              "Cuadros, SVG planos (modo `capas`), hojas de contacto y GIFs generados con el",
              "comando `video` del Animavector a partir de videos de flag football / tocho.",
              "Cada carpeta tiene `cuadros/` (PNG), `svg/` (trazado plano), `hoja.png`,",
              "`animacion.gif`, `atlas.json`, `referencia.json` y `LEEME.md`.", ""]
    if videos:
        lineas += ["## Videos fuente", ""]
        for vid, d in videos.items():
            lineas.append(f"- **{vid}** — {d.get('titulo', '')} · {d.get('url', '')}")
        lineas.append("")
    for cat in sorted(cats):
        lineas += [f"## {cat.replace('_', ' ').capitalize()}", "",
                   "| Referencia | Clip | Duración | Cuadros | Vectorización | Tags | Notas |",
                   "|---|---|---|---|---|---|---|"]
        for r in cats[cat]:
            clip = f"{r.get('inicio', 0):.2f}–{r.get('fin', 0):.2f}s"
            vec = r.get("vectorizacion") or {}
            vtxt = f"{vec.get('cuantos', 0)} SVG · {vec.get('nodos_promedio', 0)} nodos" if vec else "—"
            tags = ", ".join(r.get("tags") or [])
            notas = (r.get("notas") or "").replace("|", "/")
            estado = "" if r.get("ok", True) else " ⚠"
            lineas.append(f"| [{r['nombre']}]({r['categoria']}/{r['nombre']}/) | {clip} | "
                          f"{r.get('duracion', 0):.1f}s | {r.get('cuadros', 0)} | {vtxt} | {tags} | {notas}{estado} |")
        lineas.append("")
    lineas += ["## Regenerar", "",
               "```powershell",
               "py cli.py video biblioteca --manifiesto referencias/manifiesto.json --json",
               "py cli.py video referencia --video referencias/_videos/<id>.mp4 --inicio 0 --fin 3 -o referencias/movimientos/nuevo --json",
               "```", ""]
    ruta = raiz_d / "LEEME.md"
    ruta.write_text("\n".join(lineas), encoding="utf-8")
    return str(ruta)
