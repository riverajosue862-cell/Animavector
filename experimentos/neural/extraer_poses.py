"""Poses 2D densas de los clips de referencia con YOLO11n-pose (CPU, gratis).

    py experimentos/neural/extraer_poses.py                    # movimientos, jump_ball y torneo a 24 fps
    py experimentos/neural/extraer_poses.py --categorias jugadas --fps 12

Lee los MP4 de `referencias/_videos/` (solo lectura), saca cuadros con ffmpeg entre `inicio` y `fin` de cada clip
del manifiesto, detecta personas con `modelos/yolo11n-pose.pt` y sigue al atleta principal (caja más grande al
empezar y luego la de mayor IoU con la anterior). Un corte de cámara (diferencia de imagen grande) o perder al
atleta abre un segmento nuevo. Salida: `experimentos/neural/datos/poses/<clip>.json` con, por cuadro, t (s desde
`inicio`), segmento, caja y 17 keypoints COCO (x, y, confianza) en px del cuadro.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image

RAIZ = Path(__file__).resolve().parents[2]
DATOS = Path(__file__).resolve().parent / "datos" / "poses"
TMP = Path("C:/Temp/av_frames")       # rutas cortas: la scratchpad pasa de 260 caracteres


def _iou(a, b) -> float:
    x0, y0, x1, y1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    inter = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    area = lambda r: max(0.0, r[2] - r[0]) * max(0.0, r[3] - r[1])  # noqa: E731
    return inter / max(1e-6, area(a) + area(b) - inter)


def _cuadros(video: Path, inicio: float, fin: float, fps: float, carpeta: Path) -> list[Path]:
    if carpeta.exists():
        shutil.rmtree(carpeta)
    carpeta.mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{inicio:.3f}", "-to", f"{fin:.3f}", "-i", str(video),
                    "-vf", f"fps={fps},scale=-2:640", "-q:v", "3", str(carpeta / "%05d.jpg")], check=True)
    return sorted(carpeta.glob("*.jpg"))


def _gris(p: Path) -> np.ndarray:
    return np.asarray(Image.open(p).convert("L").resize((64, 36)), dtype=np.float32)


def extraer_clip(modelo, ref: dict, video: Path, fps: float, alto_min: float = 0.18) -> dict:
    cuadros = _cuadros(video, float(ref["inicio"]), float(ref["fin"]), fps, TMP / ref["nombre"])
    salida, seg, prev_box, prev_gris = [], -1, None, None
    for i, ruta in enumerate(cuadros):
        g = _gris(ruta)
        corte = prev_gris is not None and float(np.abs(g - prev_gris).mean()) > 28.0
        prev_gris = g
        r = modelo.predict(str(ruta), device="cpu", verbose=False)[0]
        H = r.orig_shape[0]
        dets = []
        if r.keypoints is not None and len(r.boxes):
            for box, conf, kp in zip(r.boxes.xyxy.numpy(), r.boxes.conf.numpy(), r.keypoints.data.numpy()):
                if conf >= 0.35 and (box[3] - box[1]) >= alto_min * H:
                    dets.append((box.tolist(), float(conf), kp.tolist()))
        elegido = None
        if dets and prev_box is not None and not corte:
            mejor = max(dets, key=lambda d: _iou(d[0], prev_box))
            if _iou(mejor[0], prev_box) >= 0.25:
                elegido = mejor
        if elegido is None and dets:
            elegido = max(dets, key=lambda d: (d[0][2] - d[0][0]) * (d[0][3] - d[0][1]))
            seg += 1                         # nuevo segmento: corte, pérdida o cambio de atleta
        if elegido is None:
            prev_box = None
            salida.append({"t": round(i / fps, 4), "seg": None})
            continue
        prev_box = elegido[0]
        salida.append({"t": round(i / fps, 4), "seg": seg, "caja": [round(v, 1) for v in elegido[0]],
                       "conf": round(elegido[1], 3), "kp": [[round(x, 1), round(y, 1), round(c, 3)] for x, y, c in elegido[2]]})
    w, h = Image.open(cuadros[0]).size if cuadros else (0, 0)
    shutil.rmtree(TMP / ref["nombre"], ignore_errors=True)
    return {"clip": ref["nombre"], "categoria": ref["categoria"], "video": ref["video"], "inicio": ref["inicio"],
            "fin": ref["fin"], "fps": fps, "ancho": w, "alto": h, "cuadros": salida,
            "detectados": sum(1 for c in salida if c["seg"] is not None),
            "segmentos": len({c["seg"] for c in salida if c["seg"] is not None})}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--categorias", default="movimientos,jump_ball,torneo")
    ap.add_argument("--fps", type=float, default=24.0)
    ap.add_argument("--forzar", action="store_true")
    a = ap.parse_args(argv)
    from ultralytics import YOLO
    modelo = YOLO(str(RAIZ / "modelos" / "yolo11n-pose.pt"))
    man = json.loads((RAIZ / "referencias" / "manifiesto.json").read_text(encoding="utf-8"))
    cats = {c.strip() for c in a.categorias.split(",")}
    DATOS.mkdir(parents=True, exist_ok=True)
    for ref in man["referencias"]:
        if ref["categoria"] not in cats:
            continue
        dst = DATOS / f"{ref['nombre']}.json"
        if dst.exists() and not a.forzar:
            continue
        video = RAIZ / "referencias" / "_videos" / f"{ref['video']}.mp4"
        t0 = time.perf_counter()
        d = extraer_clip(modelo, {**ref}, video, a.fps)
        dst.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        print(f"{ref['nombre']}: {len(d['cuadros'])} cuadros, {d['detectados']} con atleta, {d['segmentos']} segmentos "
              f"· {time.perf_counter() - t0:.0f} s", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
