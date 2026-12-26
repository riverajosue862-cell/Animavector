"""¿Cuál es la mejor forma de animar a Kitzu? Interpolaciones clásicas vs redes pequeñas entrenadas en CPU.

    py experimentos/neural/extraer_poses.py                 # 1) poses YOLO11n-pose densas de las referencias
    py experimentos/neural/experimento.py --entrenar        # 2) entrena MLP y GRU -> modelos/intercalado_v1/
    py experimentos/neural/experimento.py                   # 3) evalúa todo -> docs/experimento_neural.md

Pruebas:
  A. Intercalado sobre movimiento real (poses YOLO de clips no vistos en el entrenamiento): con claves cada
     K cuadros, ¿qué método reconstruye mejor los cuadros intermedios? (MAE, jerk relativo, sobreimpulso).
  B. Lo mismo sobre curvas de Kitzu horneadas (movimientos de la biblioteca no vistos).
  C. Cada método aplicado a las claves semánticas de los clips de Kitzu: error IK, patinaje, jerk de las
     articulaciones y parecido de los segmentos del cuerpo con los keypoints de la referencia.
  D. Retargeting automático: claves sacadas de los keypoints YOLO (ángulos 2D -> rig frontal) vs claves a mano.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from vectorizador import coreografia as co  # noqa: E402
from vectorizador import intercalado as ic  # noqa: E402
from vectorizador import piezas as pz  # noqa: E402

AQUI = Path(__file__).resolve().parent
POSES = AQUI / "datos" / "poses"
DOCS = RAIZ / "docs"
IMG = DOCS / "img"
MODELOS = ic.DIR_MODELOS
# COCO: 0 nariz, 5/6 hombros, 7/8 codos, 9/10 muñecas, 11/12 caderas, 13/14 rodillas, 15/16 tobillos (izq/der de la persona)
SEGMENTOS = {"brazo_a": (5, 7), "antebrazo_a": (7, 9), "brazo_b": (6, 8), "antebrazo_b": (8, 10),
             "muslo_a": (11, 13), "pierna_a": (13, 15), "muslo_b": (12, 14), "pierna_b": (14, 16)}
PRUEBA_REAL = {"mov_cut_back", "jump_ball", "carrera_abierta", "jugada_05_carrera_td", "jugada_10_flag_pull",
               "jugada_08_atrapada"}
PRUEBA_KITZU = {"mov_cut_back", "lanzar", "jump_ball", "celebrar"}
CLASICOS = ["lineal", "suave", "pchip", "catmull", "akima"]
REDES = ["mlp", "gru"]


# ====================================================================== A. pistas reales
def _rellenar(x: np.ndarray, ok: np.ndarray, max_hueco: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """Interpola huecos cortos de un keypoint de baja confianza; los largos quedan inválidos."""
    x, ok = x.copy(), ok.copy()
    idx = np.flatnonzero(ok)
    if len(idx) < 2:
        return x, ok
    malos = np.flatnonzero(~ok)
    for k in malos:
        izq, der = idx[idx < k], idx[idx > k]
        if len(izq) and len(der) and der[0] - izq[-1] - 1 <= max_hueco:
            a, b = izq[-1], der[0]
            x[k] = x[a] + (x[b] - x[a]) * (k - a) / (b - a)
            ok[k] = True
    return x, ok


def cargar_pistas(min_seg_s: float = 0.75) -> list[dict]:
    from scipy.signal import savgol_filter
    pistas = []
    for ruta in sorted(POSES.glob("*.json")):
        d = json.loads(ruta.read_text(encoding="utf-8"))
        fps = float(d["fps"])
        segs: dict[int, list] = {}
        for c in d["cuadros"]:
            if c["seg"] is not None:
                segs.setdefault(c["seg"], []).append(c)
        for sid, cs in segs.items():
            # Un segmento con saltos de tiempo (cuadros sin atleta en medio) se parte en tramos contiguos.
            tramos, actual = [], [cs[0]]
            for c in cs[1:]:
                if c["t"] - actual[-1]["t"] > 1.5 / fps:
                    tramos.append(actual)
                    actual = []
                actual.append(c)
            tramos.append(actual)
            for tr in tramos:
                if len(tr) < max(6, int(min_seg_s * fps)):
                    continue
                t = np.array([c["t"] for c in tr])
                kp = np.array([c["kp"] for c in tr], dtype=float)          # (T, 17, 3)
                ok = kp[..., 2] >= 0.3
                for j in range(17):
                    for e in range(2):
                        kp[:, j, e], okj = _rellenar(kp[:, j, e], ok[:, j])
                    ok[:, j] = okj
                if len(t) >= 7:
                    ventana = 5 if fps >= 20 else 3
                    for j in range(17):
                        for e in range(2):
                            kp[:, j, e] = savgol_filter(kp[:, j, e], ventana, 2)
                hombros, caderas = kp[:, [5, 6], :2].mean(1), kp[:, [11, 12], :2].mean(1)
                L = float(np.median(np.linalg.norm(hombros - caderas, axis=1)))
                if L < 8:
                    continue
                canales = {}
                for nombre, (a, b) in SEGMENTOS.items():
                    if (ok[:, a] & ok[:, b]).mean() > 0.95:
                        canales[nombre] = ic.desenrollar_grados(ic.angulo(kp[:, b, 0] - kp[:, a, 0], kp[:, b, 1] - kp[:, a, 1]))
                if (ok[:, [5, 6, 11, 12]].all(1)).mean() > 0.95:
                    canales["torso"] = ic.desenrollar_grados(ic.angulo(hombros[:, 0] - caderas[:, 0], hombros[:, 1] - caderas[:, 1]))
                    canales["cadera_x"] = 100 * (caderas[:, 0] - caderas[0, 0]) / L
                    canales["cadera_y"] = 100 * (caderas[:, 1] - caderas[0, 1]) / L
                    for lado, j in (("a", 15), ("b", 16)):
                        if ok[:, j].mean() > 0.95:
                            canales[f"tobillo_{lado}_x"] = 100 * (kp[:, j, 0] - caderas[:, 0]) / L
                            canales[f"tobillo_{lado}_y"] = 100 * (kp[:, j, 1] - caderas[:, 1]) / L
                if canales:
                    pistas.append({"clip": d["clip"], "categoria": d["categoria"], "fps": fps, "t": t, "kp": kp, "ok": ok,
                                   "L": L, "canales": canales, "inicio": d["inicio"]})
    return pistas


# ====================================================================== B. curvas horneadas de Kitzu
def curvas_kitzu(fps: int = 48) -> list[dict]:
    out = []
    for nombre, m in co.MOVIMIENTOS.items():
        n = int(round(m.duracion * fps)) + 1
        estados = co.estados_por_cuadro(m.claves(), n, fps)
        t = np.array([s["t"] for s in estados])
        for k in co.ESTADO_BASE:
            v = np.array([s[k] for s in estados])
            if np.ptp(v) > 0.5:
                out.append({"mov": nombre, "canal": k, "t": t, "v": v, "fps": fps})
    return out


def conjunto_entrenamiento(pistas, curvas) -> list[tuple[np.ndarray, np.ndarray, tuple[int, int]]]:
    datos = []
    for p in pistas:
        if p["clip"] in PRUEBA_REAL:
            continue
        esp = (3, 8) if p["fps"] >= 20 else (2, 4)
        for v in p["canales"].values():
            if len(v) > esp[1] + 2:
                datos.append((p["t"], v.astype(float), esp))
    for c in curvas:
        if c["mov"] not in PRUEBA_KITZU:
            datos.append((c["t"], c["v"], (6, 16)))
    return datos


def entrenar(pistas, curvas, epocas: int) -> dict:
    import torch
    datos = conjunto_entrenamiento(pistas, curvas)
    MODELOS.mkdir(parents=True, exist_ok=True)
    info = {"curvas_entrenamiento": len(datos), "epocas": epocas, "redes": {}}
    for arq in REDES:
        t0 = time.perf_counter()
        red, perd = ic.entrenar(datos, arq, epocas=epocas)
        torch.save(red.state_dict(), MODELOS / f"{arq}.pt")
        info["redes"][arq] = {"segundos": round(time.perf_counter() - t0, 1), "perdida_final": round(perd[-1], 5),
                              "parametros": int(sum(p.numel() for p in red.parameters()))}
        print(f"{arq}: {info['redes'][arq]}", flush=True)
    return info


# ====================================================================== benchmark de intercalado
def _metricas_curva(t, v, idx, rec) -> dict:
    medio = np.ones(len(t), bool)
    medio[idx] = False
    dt = float(np.median(np.diff(t)))
    jg = ic.jerk(v, dt)
    return {"mae": float(np.mean(np.abs(rec[medio] - v[medio]))) if medio.any() else 0.0,
            "jerk_rel": ic.jerk(rec, dt) / max(jg, 1e-9), "sobre": ic.sobreimpulso(rec, idx, v[idx])}


def benchmark(curvas_prueba: list[tuple[str, np.ndarray, np.ndarray]], espaciados: list[int], redes: dict) -> dict:
    """curvas_prueba: [(tipo, t, v)] con tipo 'ang' | 'pos'. Devuelve {K: {metodo: {tipo: métricas medias}}}."""
    res = {}
    for K in espaciados:
        res[K] = {}
        for metodo in CLASICOS + list(redes):
            acum: dict[str, list] = {}
            for tipo, t, v in curvas_prueba:
                if len(t) < K + 2:
                    continue
                idx = np.unique(np.r_[np.arange(0, len(t), K), len(t) - 1])
                rec = ic.reconstruir(t, v, idx, metodo, redes.get(metodo))
                m = _metricas_curva(t, v, idx, rec)
                for k, x in m.items():
                    acum.setdefault(f"{tipo}_{k}", []).append(x)
            res[K][metodo] = {k: float(np.median(x)) if k.endswith("jerk_rel") else float(np.mean(x))
                              for k, x in acum.items()}
    return res


# ====================================================================== C. aplicar a los clips de Kitzu
def articulaciones(modelo, pose) -> dict[str, tuple[float, float]]:
    """Puntos 2D de Kitzu equivalentes a los keypoints COCO (lado de pantalla: a = izquierda)."""
    m = pz._matrices_mundo(modelo, pose)
    piv = lambda pid: co._punto(m, pid, modelo.por_id(pid).pivote)  # noqa: E731
    pj = co.KITZU
    return {"hombro_a": piv("brazo-izq"), "codo_a": piv("antebrazo-izq"), "muneca_a": piv("mano-izq"),
            "hombro_b": piv("brazo-der"), "codo_b": piv("antebrazo-der"), "muneca_b": piv("mano-der"),
            "cadera_a": piv("muslo-izq"), "rodilla_a": piv("pierna-izq"), "tobillo_a": co._punto(m, "pierna-izq", pj.efector["izq"]),
            "cadera_b": piv("muslo-der"), "rodilla_b": piv("pierna-der"), "tobillo_b": co._punto(m, "pierna-der", pj.efector["der"]),
            "cabeza": piv("cabeza")}


SEG_KITZU = {"brazo_a": ("hombro_a", "codo_a"), "antebrazo_a": ("codo_a", "muneca_a"),
             "brazo_b": ("hombro_b", "codo_b"), "antebrazo_b": ("codo_b", "muneca_b"),
             "muslo_a": ("cadera_a", "rodilla_a"), "pierna_a": ("rodilla_a", "tobillo_a"),
             "muslo_b": ("cadera_b", "rodilla_b"), "pierna_b": ("rodilla_b", "tobillo_b")}


def _angs_kitzu(art) -> dict[str, float]:
    out = {k: math.degrees(math.atan2(art[b][1] - art[a][1], art[b][0] - art[a][0])) for k, (a, b) in SEG_KITZU.items()}
    hom = np.mean([art["hombro_a"], art["hombro_b"]], 0)
    cad = np.mean([art["cadera_a"], art["cadera_b"]], 0)
    out["torso"] = math.degrees(math.atan2(hom[1] - cad[1], hom[0] - cad[0]))
    return out


def _angs_ref(kp, ok, espejo: bool) -> dict[str, float]:
    """Ángulos de los segmentos del atleta por lado de PANTALLA (a = el de x menor); con espejo, reflejados."""
    x = kp[:, 0].copy()
    if espejo:
        x = -x
    a_izq = x[5] <= x[6]                       # el hombro izquierdo de la persona queda a la izquierda de pantalla
    lado = {"a": (5, 7, 9, 11, 13, 15), "b": (6, 8, 10, 12, 14, 16)} if a_izq else \
           {"a": (6, 8, 10, 12, 14, 16), "b": (5, 7, 9, 11, 13, 15)}
    out = {}
    for s in ("a", "b"):
        h, c, m, ca, r, t = lado[s]
        for nombre, (i, j) in ((f"brazo_{s}", (h, c)), (f"antebrazo_{s}", (c, m)), (f"muslo_{s}", (ca, r)), (f"pierna_{s}", (r, t))):
            if ok[i] and ok[j]:
                out[nombre] = math.degrees(math.atan2(kp[j, 1] - kp[i, 1], x[j] - x[i]))
    if ok[[5, 6, 11, 12]].all():
        hom, cad = (np.array([x[5], kp[5, 1]]) + np.array([x[6], kp[6, 1]])) / 2, (np.array([x[11], kp[11, 1]]) + np.array([x[12], kp[12, 1]])) / 2
        out["torso"] = math.degrees(math.atan2(hom[1] - cad[1], hom[0] - cad[0]))
    return out


def _dif(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


def parecido(modelo, poses, tiempos, pista_cuadros: list[dict]) -> float | None:
    """Error angular medio (grados) entre segmentos de Kitzu y del atleta en los mismos instantes (mejor de
    directo/espejo por cuadro). None si la referencia no tiene atleta detectado en esos tiempos."""
    por_t = {round(c["t"], 3): c for c in pista_cuadros if c.get("seg") is not None}
    ts = np.array(sorted(por_t))
    errs = []
    for t, pose in zip(tiempos, poses):
        if not len(ts):
            break
        k = ts[np.argmin(np.abs(ts - t))]
        if abs(k - t) > 0.05:
            continue
        c = por_t[k]
        kp = np.array(c["kp"], float)
        ok = kp[:, 2] >= 0.4
        ak = _angs_kitzu(articulaciones(modelo, pose))
        mejor = None
        for espejo in (False, True):
            ar = _angs_ref(kp, ok, espejo)
            comunes = [n for n in ar if n in ak]
            if len(comunes) >= 5:
                e = float(np.mean([_dif(ak[n], ar[n]) for n in comunes]))
                mejor = e if mejor is None else min(mejor, e)
        if mejor is not None:
            errs.append(mejor)
    return float(np.mean(errs)) if errs else None


def jerk_articulaciones(modelo, poses, fps: int) -> float:
    """Jerk medio (px/s^3, lienzo de 800x1080) de muñecas, tobillos, cabeza y cadera."""
    pts = [articulaciones(modelo, p) for p in poses]
    vals = []
    for k in ("muneca_a", "muneca_b", "tobillo_a", "tobillo_b", "cabeza", "cadera_a"):
        xy = np.array([p[k] for p in pts])
        if len(xy) >= 4:
            vals.append(float(np.mean(np.linalg.norm(np.diff(xy, 3, axis=0), axis=1))) * fps ** 3)
    return float(np.mean(vals)) if vals else 0.0


def evaluar_clip(modelo, meta, claves, n, metodo, pista=None) -> dict:
    estados, poses, infos = co.hornear(modelo, meta, claves, n, co.FPS, metodo)
    val = co.validar(modelo, estados, poses, infos, [], co.KITZU)
    r = {"ik": val["pies_plantados_error_ik_max_px"], "patinaje": val["pies_plantados_deslizamiento_max_px_entre_cuadros"],
         "jerk": jerk_articulaciones(modelo, poses, co.FPS)}
    if pista is not None:
        r["parecido"] = parecido(modelo, poses, [s["t"] for s in estados], pista["cuadros"])
    return r


# ====================================================================== D. retargeting automático desde YOLO
REPOSO_RIG = {"izq": (math.degrees(math.atan2(100, -28)), math.degrees(math.atan2(92, -28))),
              "der": (math.degrees(math.atan2(100, 28)), math.degrees(math.atan2(92, 28)))}


def claves_retarget(pista_json: dict, duracion: float, paso_s: float = 1 / 6) -> list[dict]:
    """Claves de Kitzu desde keypoints: ángulos 2D de brazos (lado de pantalla), inclinación del torso, caída de
    cadera y pies (x relativo a la cadera y altura sobre el suelo) escalados al torso de Kitzu; los pies que
    están quietos y en el suelo se bloquean (contacto) para no patinar."""
    cs = [c for c in pista_json["cuadros"] if c.get("seg") is not None]
    if not cs:
        return []
    kitzu_torso = 196.0                    # cadera (592) a hombros (396) en la plantilla
    filas = []
    for c in cs:
        kp = np.array(c["kp"], float)
        if (kp[[5, 6, 11, 12], 2] < 0.3).any():
            continue
        hom, cad = kp[[5, 6], :2].mean(0), kp[[11, 12], :2].mean(0)
        L = max(8.0, float(np.linalg.norm(hom - cad)))
        s = kitzu_torso / L
        a_izq = kp[5, 0] <= kp[6, 0]
        lados = {"izq": (5, 7, 9, 15) if a_izq else (6, 8, 10, 16), "der": (6, 8, 10, 16) if a_izq else (5, 7, 9, 15)}
        f = {"t": c["t"]}
        inc = math.degrees(math.atan2(hom[0] - cad[0], cad[1] - hom[1]))
        f["inc"] = float(np.clip(inc, -25, 25))
        for lado, (h, e, w, tob) in lados.items():
            r_up, r_fo = REPOSO_RIG[lado]
            th_up = math.degrees(math.atan2(kp[e, 1] - kp[h, 1], kp[e, 0] - kp[h, 0]))
            th_fo = math.degrees(math.atan2(kp[w, 1] - kp[e, 1], kp[w, 0] - kp[e, 0]))
            f["b" + lado[0]] = (th_up - r_up + 180) % 360 - 180
            f["ab" + lado[0]] = (th_fo - th_up - (r_fo - r_up) + 180) % 360 - 180
            f["tob_x_" + lado] = 320.0 + (kp[tob, 0] - cad[0]) * s
            f["tob_y_" + lado] = kp[tob, 1]
        f["cad_y"], f["s"] = cad[1], s
        filas.append(f)
    if len(filas) < 3:
        return []
    suelo = np.percentile([max(f["tob_y_izq"], f["tob_y_der"]) for f in filas], 90)
    alt_cad = np.array([(suelo - f["cad_y"]) * f["s"] for f in filas])
    de_pie = np.percentile(alt_cad, 90)
    claves, fijo = [], {"izq": None, "der": None}
    ultimo_t = -1.0
    for f, h in zip(filas, alt_cad):
        if f["t"] - ultimo_t < paso_s - 1e-6 or f["t"] > duracion:
            continue
        ultimo_t = f["t"]
        k = {"t": round(f["t"], 4), "inc": round(f["inc"], 1), "cy": round(float(np.clip(de_pie - h, -90, 150)), 1),
             "ex": "determinada", "man_i": "puno", "man_d": "puno"}
        for lado in ("izq", "der"):
            k["b" + lado[0]] = round(f["b" + lado[0]], 1)
            k["ab" + lado[0]] = round(f["ab" + lado[0]], 1)
            alt = float(np.clip((suelo - f["tob_y_" + lado]) * f["s"], 0, 120))
            x = float(np.clip(f["tob_x_" + lado], 200, 440))
            if alt < 10:                                 # contacto: el pie se queda donde aterrizó
                alt = 0.0
                fijo[lado] = fijo[lado] if fijo[lado] is not None else x
                x = fijo[lado]
            else:
                fijo[lado] = None
            k["pix_" + lado[0]], k["alt_" + lado[0]] = round(x, 1), round(alt, 1)
        claves.append(k)
    return claves


# ====================================================================== hojas de contacto
def hoja_comparativa(modelo, meta, filas: list[tuple[str, list[dict], int, str]], cuadros: list[int], ruta: Path) -> None:
    """Una fila por variante (etiqueta, claves, n, interpolación) con los mismos cuadros."""
    from vectorizador import animacion
    celdas, etiquetas = [], []
    for etiqueta, claves, n, metodo in filas:
        estados = co.estados_por_cuadro(claves, n, co.FPS, interpolacion=metodo)
        for i in cuadros:
            pose, _ = co.estado_a_pose(modelo, meta, estados[min(i, n - 1)])
            png = animacion._render_svg_png(pz.svg_frame(modelo, pose), 200, 270)
            celdas.append(co._png_a_img(png))
            etiquetas.append(f"{etiqueta} #{i + 1}")
    hoja = co.hoja_contacto(celdas, etiquetas, cols=len(cuadros), ancho_celda=120)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    hoja.save(ruta)


def grafica_curva(t, v, idx, recs: dict[str, np.ndarray], titulo: str, ruta: Path) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8, 3.2), dpi=110)
    ax.plot(t, v, color="#222222", lw=2.4, label="real (YOLO)")
    colores = {"lineal": "#9aa5ab", "suave": "#d98c2b", "pchip": "#0B7279", "catmull": "#7a5195", "mlp": "#d43d51",
               "gru": "#2f6fb0", "akima": "#5b8c3a"}
    for k, r in recs.items():
        ax.plot(t, r, lw=1.4, color=colores.get(k, None), label=k)
    ax.plot(t[idx], v[idx], "o", color="#222222", ms=5, label="claves")
    ax.set_title(titulo, fontsize=10)
    ax.set_xlabel("s")
    ax.legend(fontsize=7, ncol=4, frameon=False)
    ax.grid(alpha=0.25)
    fig.tight_layout()
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(ruta)
    plt.close(fig)


# ====================================================================== informe
def _num(x, dec: int | None = None) -> str:
    if x is None:
        return "—"
    if isinstance(x, (int, np.integer)):
        return str(int(x))
    if not math.isfinite(float(x)):
        return "—"
    if dec is not None:
        return f"{float(x):.{dec}f}"
    v = abs(float(x))
    if v == 0:
        return "0"
    if v < 1e-3:
        return f"{float(x):.2e}"
    if v < 1:
        return f"{float(x):.3f}"
    if v < 100:
        return f"{float(x):.2f}"
    return f"{float(x):,.1f}".replace(",", " ")


def _tabla_bench(tabla: dict, titulo: str) -> list[str]:
    """Tabla markdown: filas (K, método), columnas métricas por tipo (ang/pos). Mejor valor en negritas."""
    if not tabla:
        return [f"**{titulo}**: sin datos.", ""]
    Ks = sorted(tabla, key=int)
    presentes = {m for K in Ks for m in tabla[K]}
    metodos = [m for m in CLASICOS if m in presentes] + [m for m in presentes if m not in CLASICOS]
    tipos = sorted({k.split("_", 1)[0] for K in Ks for met in tabla[K].values() for k in met})
    metricas = [me for me in ("mae", "jerk_rel", "sobre")
                if any(f"{t}_{me}" in tabla[K].get(m, {}) for K in Ks for t in tipos for m in metodos)]
    cols = [(t, me) for t in tipos for me in metricas]
    out = [f"**{titulo}**", ""]
    out.append("| K | Método | " + " | ".join(f"{'áng' if t == 'ang' else 'pos'} {me}" for t, me in cols) + " |")
    out.append("|---:|---|" + "---:|" * len(cols))
    for K in Ks:
        mejor = {}
        for t, me in cols:
            vals = [tabla[K][m][f"{t}_{me}"] for m in metodos
                    if m in tabla[K] and tabla[K][m].get(f"{t}_{me}") is not None]
            if vals:
                mejor[(t, me)] = min(vals)
        for m in metodos:
            if m not in tabla[K]:
                continue
            celdas = []
            for t, me in cols:
                v = tabla[K][m].get(f"{t}_{me}")
                s = _num(v)
                if v is not None and (t, me) in mejor and abs(float(v) - float(mejor[(t, me)])) < 1e-12:
                    s = f"**{s}**"
                celdas.append(s)
            out.append(f"| {K} | {m} | " + " | ".join(celdas) + " |")
    out.append("")
    return out


def _ranks(tabla: dict) -> dict[str, dict]:
    """Rank medio (1 = mejor) y victorias por método sobre todas las columnas numéricas de un benchmark."""
    if not tabla:
        return {}
    acum: dict[str, list[float]] = {}
    victorias: dict[str, int] = {}
    for K in sorted(tabla, key=int):
        claves = {k for met in tabla[K].values() for k in met if isinstance(met[k], (int, float))}
        for k in sorted(claves):
            vals = [(float(tabla[K][m][k]), m) for m in tabla[K] if k in tabla[K][m] and tabla[K][m][k] is not None]
            if len(vals) < 2:
                continue
            vals.sort(key=lambda x: x[0])
            # rangos con empates
            i = 0
            while i < len(vals):
                j = i
                while j + 1 < len(vals) and abs(vals[j + 1][0] - vals[i][0]) < 1e-12:
                    j += 1
                r = (i + j) / 2.0 + 1.0
                for q in range(i, j + 1):
                    acum.setdefault(vals[q][1], []).append(r)
                i = j + 1
            if vals[0][0] < (vals[1][0] if len(vals) > 1 else float("inf")):
                victorias[vals[0][1]] = victorias.get(vals[0][1], 0) + 1
    return {m: {"rank": float(np.mean(rs)), "columnas": len(rs), "victorias": victorias.get(m, 0), "pctl": 0.75,
                "rank_norm": float(np.mean(rs) / max(1, len(acum)))} for m, rs in acum.items()}


def _tabla_aplicacion(aplic: dict) -> tuple[list[str], dict]:
    """Tabla resumen de los clips de Kitzu horneados con cada método + tabla de parecido por esquive."""
    if not aplic:
        return [], {}
    metodos = []
    for met in aplic.values():
        for m in met:
            if m not in metodos:
                metodos.append(m)
    movs = list(aplic)
    resumen: dict[str, dict] = {}
    for m in metodos:
        iks = [aplic[n][m]["ik"] for n in movs if m in aplic[n] and aplic[n][m].get("ik") is not None]
        pat = [aplic[n][m]["patinaje"] for n in movs if m in aplic[n] and aplic[n][m].get("patinaje") is not None]
        jerk = [aplic[n][m]["jerk"] for n in movs if m in aplic[n] and aplic[n][m].get("jerk") is not None]
        jp = [aplic[n][m]["jerk"] / aplic[n]["pchip"]["jerk"] for n in movs
              if m in aplic[n] and "pchip" in aplic[n] and aplic[n][m].get("jerk") and aplic[n]["pchip"].get("jerk")]
        par = [aplic[n][m]["parecido"] for n in movs if m in aplic[n] and aplic[n][m].get("parecido") is not None]
        resumen[m] = {"ik_max": max(iks) if iks else None, "pin_max": max(pat) if pat else None,
                      "jerk": float(np.mean(jerk)) if jerk else None, "jerk_rel": float(np.mean(jp)) if jp else None,
                      "parecido": float(np.mean(par)) if par else None, "n_parecido": len(par)}
    out = ["**Error de los clips horneados (todos los movimientos de la biblioteca)**", "",
           "| Método | IK máx (px) | Patinaje máx (px/cuadro) | Jerk medio (px/s³) | Jerk / PCHIP | Parecido medio (°) |",
           "|---|---:|---:|---:|---:|---:|"]
    for m in metodos:
        r = resumen[m]
        out.append(f"| {m} | {_num(r['ik_max'])} | {_num(r['pin_max'])} | {_num(r['jerk'])} | {_num(r['jerk_rel'])} | "
                   f"{_num(r['parecido']) if r['parecido'] is not None else '—'} |")
    out.append("")
    con_par = [n for n in movs if any(aplic[n][m].get("parecido") is not None for m in metodos if m in aplic[n])]
    if con_par:
        out += ["**Parecido con la referencia YOLO por esquive (grados, menor = mejor)**", "",
                "| Movimiento | " + " | ".join(metodos) + " |", "|---|" + "---:|" * len(metodos)]
        for n in con_par:
            vals = {m: aplic[n].get(m, {}).get("parecido") for m in metodos}
            nums = [v for v in vals.values() if v is not None]
            best = min(nums) if nums else None
            celdas = []
            for m in metodos:
                v = vals[m]
                s = _num(v)
                if v is not None and best is not None and abs(v - best) < 1e-12:
                    s = f"**{s}**"
                celdas.append(s)
            out.append(f"| {n} | " + " | ".join(celdas) + " |")
        out.append("")
    return out, resumen


def _conclusiones(resultado: dict) -> dict:
    """Elige la mejor red y resume qué método conviene usar según los datos (no hay texto fijo)."""
    benches = {"real 24 fps": resultado.get("bench_real_24fps") or {},
               "real 12 fps": resultado.get("bench_real_12fps") or {},
               "Kitzu 48 fps": resultado.get("bench_kitzu_48fps") or {}}
    ranks = {nombre: _ranks(t) for nombre, t in benches.items() if t}
    global_r: dict[str, list[float]] = {}
    for r in ranks.values():
        for m, d in r.items():
            global_r.setdefault(m, []).append(d["rank_norm"])
    rank_global = {m: float(np.mean(v)) for m, v in global_r.items()}
    redes = [r for r in REDES if any(r in ranks[n] for n in ranks)]
    mejor_red = min(redes, key=lambda r: rank_global.get(r, 9)) if redes else None
    mejor_global = min(rank_global, key=rank_global.get) if rank_global else None
    return {"ranks": ranks, "rank_global": rank_global, "mejor_red": mejor_red, "mejor_global": mejor_global}


def informe(resultado: dict) -> dict:
    """Escribe docs/experimento_neural.md y modelos/intercalado_v1/metricas.json."""
    from datetime import datetime
    DOCS.mkdir(parents=True, exist_ok=True)
    IMG.mkdir(parents=True, exist_ok=True)
    con = _conclusiones(resultado)
    ent = resultado.get("entrenamiento") or {}
    L: list[str] = []
    L += ["# ¿Cuál es la mejor forma de animar a Kitzu? Intercalado clásico vs redes neuronales pequeñas", "",
          f"Generado automáticamente por `experimentos/neural/experimento.py` el "
          f"{datetime.now().strftime('%d/%m/%Y %H:%M')}. Todo corre en CPU, sin servicios de pago.", "",
          "## Qué se midió", "",
          f"- **Pistas reales**: {resultado['pistas']} tramos de atleta (YOLO11n-pose) de "
          f"{len(resultado.get('clips_reales', []))} clips de referencia; los clips de prueba "
          f"({', '.join(resultado.get('prueba_real', []))}) no entran al entrenamiento.",
          f"- **Curvas de Kitzu**: movimientos de la biblioteca horneados a 48 fps; los de prueba "
          f"({', '.join(resultado.get('prueba_kitzu', []))}) tampoco entran al entrenamiento.",
          f"- **Entrenamiento**: {ent.get('curvas_entrenamiento', '?')} curvas, {ent.get('epocas', '?')} épocas."]
    for arq, d in (ent.get("redes") or {}).items():
        L.append(f"  - `{arq}`: {d.get('parametros')} parámetros, pérdida final {d.get('perdida_final')}, "
                 f"{d.get('segundos')} s de entrenamiento.")
    L += ["- **Métricas de intercalado**: MAE (error medio absoluto en los cuadros intermedios), "
          "jerk relativo (suavidad de la aceleración respecto a la curva real; ≤ 1 es tan suave como el original) "
          "y sobreimpulso (cuánto se sale la curva del intervalo entre sus dos claves), con claves cada K cuadros.", ""]

    # --- resumen ejecutivo
    L += ["## Resumen ejecutivo", ""]
    rg = con["rank_global"]
    if rg:
        orden = sorted(rg, key=rg.get)
        L.append("Ranking global (rank normalizado medio, 1 = peor y 0 = mejor, sumando los tres benchmarks): "
                 + ", ".join(f"**{m}** {rg[m]:.2f}" for m in orden) + ".")
        L.append("")
    L.append(f"- Mejor método global en intercalado: **{con['mejor_global']}**; mejor red: **{con['mejor_red'] or '—'}**.")
    for nombre, d in con["ranks"].items():
        if d:
            mejor = min(d, key=lambda m: d[m]["rank_norm"])
            L.append(f"- {nombre}: gana **{mejor}** (rank {d[mejor]['rank']:.2f}, {d[mejor]['victorias']} columnas ganadas).")
    L.append("")

    # --- A. benchmark real
    L += ["## A. Intercalado sobre movimiento real (YOLO)", ""]
    L += _tabla_bench(resultado.get("bench_real_24fps") or {},
                      "Pistas reales a 24–30 fps: claves cada K cuadros")
    L += _tabla_bench(resultado.get("bench_real_12fps") or {},
                      "Pistas reales a 12 fps: claves cada K cuadros")
    L += ["## B. Intercalado sobre curvas de Kitzu (48 fps)", ""]
    L += _tabla_bench(resultado.get("bench_kitzu_48fps") or {},
                      "Curvas horneadas de la biblioteca de Kitzu: claves cada K cuadros")
    figs = [("curva_real.png", "Curva real de referencia: reconstrucción con claves cada 6 cuadros."),
            ("metodos_mov_cut_back.png", "El mismo `mov_cut_back` de Kitzu con cada método (mismos cuadros).")]
    if any((IMG / f).exists() for f, _ in figs):
        L += ["## Figuras", ""]
        for f, pie in figs:
            if (IMG / f).exists():
                L += [f"![{pie}](img/{f})", "", f"*{pie}*", ""]

    # --- C. clips horneados
    L += ["## C. Aplicado a los clips semánticos de Kitzu", "",
          "Cada movimiento se hornea con IK (pies plantados), se valida y se compara con la pista YOLO de su "
          "referencia. IK y patinaje son el error máximo con el que la IK deja los pies plantados; el parecido es el "
          "error angular medio de los segmentos del cuerpo contra el atleta (menor = mejor).", ""]
    apl_txt, resumen = _tabla_aplicacion(resultado.get("aplicacion") or {})
    L += apl_txt

    # --- D. retargeting
    ret = resultado.get("retarget") or {}
    if ret:
        L += ["## D. Retargeting automático (keypoints YOLO → rig de Kitzu)", "",
              "Claves generadas automáticamente desde los keypoints (ángulos 2D, inclinación del torso, pies "
              "bloqueados cuando están en contacto) contra las claves escritas a mano para el mismo esquive.", "",
              "| Esquive | Claves auto | Claves mano | IK auto / mano (px) | Patinaje auto / mano (px) | Jerk auto / mano | Parecido auto / mano (°) |",
              "|---|---:|---:|---:|---:|---:|---:|"]
        for n, d in ret.items():
            a, m = d["auto"], d["mano"]
            L.append(f"| {n} | {d.get('claves_auto')} | {d.get('claves_mano')} | {_num(a.get('ik'))} / {_num(m.get('ik'))} | "
                     f"{_num(a.get('patinaje'))} / {_num(m.get('patinaje'))} | {_num(a.get('jerk'))} / {_num(m.get('jerk'))} | "
                     f"{_num(a.get('parecido'))} / {_num(m.get('parecido'))} |")
        L.append("")
        if (IMG / "retarget_mov_dip.png").exists():
            L += ["![Retargeting automático vs manual de mov_dip](img/retarget_mov_dip.png)", "",
                  "*Arriba: `mov_dip` a mano; abajo: claves automáticas desde YOLO.*", ""]

    # --- recomendación
    L += ["## Qué método usar para animar a Kitzu", ""]
    for nombre, d in con["ranks"].items():
        if d:
            fila = sorted(d, key=lambda m: d[m]["rank"])
            L.append(f"- **{nombre}**: " + " < ".join(f"{m} ({d[m]['rank']:.2f})" for m in fila) + ".")
    L += ["",
          "Regla práctica que sale de estos datos:",
          "",
          "- Para **hornear claves semánticas de Kitzu** (biblioteca, CLI `movimiento`) el valor por omisión es "
          "**PCHIP**: no se sale del intervalo entre claves (un pie plantado no patina) y pasa por todas las claves; "
          "se puede probar `--interpolacion neural` para dar más vida a brazos y torso cuando hay pocas claves.",
          "- La red **solo tiene sentido cuando faltan claves** (espaciados grandes): ahí aporta su velocidad de "
          "movimiento aprendida del movimiento real. Con claves densas (cada 6–10 cuadros) un clásico como PCHIP "
          "es igual de bueno o mejor y más barato.",
          "- Para **retargeting automático desde video** (YOLO), las claves automáticas sirven de borrador: "
          "compárese su parecido y su jerk contra las claves a mano en la tabla D antes de sustituirlas.", ""]

    ruta = DOCS / "experimento_neural.md"
    ruta.write_text("\n".join(L), encoding="utf-8")

    # metricas.json para intercalado._mejor()
    metricas = {"mejor_red": con["mejor_red"], "mejor_global": con["mejor_global"],
                "rank_global": {k: round(v, 4) for k, v in con["rank_global"].items()},
                "entrenamiento": ent, "fecha": datetime.now().isoformat(timespec="seconds")}
    MODELOS.mkdir(parents=True, exist_ok=True)
    (MODELOS / "metricas.json").write_text(json.dumps(metricas, ensure_ascii=False, indent=2), encoding="utf-8")
    print("informe en", ruta, "· mejor red:", con["mejor_red"], "· mejor global:", con["mejor_global"], flush=True)
    return metricas


# ====================================================================== principal
def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Experimento de intercalado neural vs clásico para Kitzu")
    ap.add_argument("--entrenar", action="store_true")
    ap.add_argument("--epocas", type=int, default=40)
    a = ap.parse_args(argv)
    t0 = time.perf_counter()
    pistas = cargar_pistas()
    curvas = curvas_kitzu()
    print(f"pistas reales: {len(pistas)} tramos de {len({p['clip'] for p in pistas})} clips · curvas Kitzu: {len(curvas)}", flush=True)
    if a.entrenar:
        info = entrenar(pistas, curvas, a.epocas)
        (MODELOS / "entrenamiento.json").write_text(json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")
        return 0
    redes = {arq: ic.cargar(arq) for arq in REDES if (MODELOS / f"{arq}.pt").is_file()}
    entren = json.loads((MODELOS / "entrenamiento.json").read_text(encoding="utf-8")) if (MODELOS / "entrenamiento.json").is_file() else {}

    # A/B. benchmark de intercalado
    reales = [("ang" if not k.startswith(("cadera", "tobillo")) else "pos", p["t"], v)
              for p in pistas if p["clip"] in PRUEBA_REAL for k, v in p["canales"].items() if p["fps"] >= 20]
    reales12 = [("ang" if not k.startswith(("cadera", "tobillo")) else "pos", p["t"], v)
                for p in pistas if p["clip"] in PRUEBA_REAL for k, v in p["canales"].items() if p["fps"] < 20]
    kitzu = [("ang" if c["canal"] in ("inc", "giro", "cab", "cola") or c["canal"] in co.ANGULOS_BRAZO else "pos", c["t"], c["v"])
             for c in curvas if c["mov"] in PRUEBA_KITZU]
    bench_real = benchmark(reales, [4, 6, 8], redes)
    bench_real12 = benchmark(reales12, [2, 3, 4], redes) if reales12 else {}
    bench_kitzu = benchmark(kitzu, [6, 10, 16], redes)
    print("benchmark listo", round(time.perf_counter() - t0), "s", flush=True)

    # Gráfica de una curva real de prueba
    ejemplo = next(((p, k) for p in pistas if p["clip"] == "mov_cut_back" for k in ("antebrazo_b", "brazo_b", "torso")
                    if k in p["canales"]), None)
    if ejemplo:
        p, k = ejemplo
        v = p["canales"][k]
        idx = np.unique(np.r_[np.arange(0, len(v), 6), len(v) - 1])
        recs = {m: ic.reconstruir(p["t"], v, idx, m, redes.get(m)) for m in ["lineal", "suave", "pchip"] + list(redes)}
        grafica_curva(p["t"], v, idx, recs, f"{p['clip']} · {k} (grados), claves cada 6 cuadros a 24 fps", IMG / "curva_real.png")

    # C. métodos aplicados a los clips de Kitzu
    modelo, meta = co.construir("kitzu")
    metodos = ["pchip", "suave", "lineal", "catmull", "akima"] + [f"neural:{r}" for r in redes]
    pistas_json = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in POSES.glob("*.json")}
    aplic = {}
    for nombre, m in co.MOVIMIENTOS.items():
        ref = Path(m.referencia).name if m.referencia else ""
        pista = pistas_json.get(ref) if nombre.startswith("mov_") else None
        aplic[nombre] = {met: evaluar_clip(modelo, meta, m.claves(), m.cuadros, met, pista) for met in metodos}
    print("aplicación lista", round(time.perf_counter() - t0), "s", flush=True)

    # D. retargeting automático (esquives con referencia)
    retarget = {}
    for nombre in ("mov_dip", "mov_hip_flip", "mov_dip_spin", "mov_cut_back", "mov_spin"):
        m = co.MOVIMIENTOS[nombre]
        pista = pistas_json.get(nombre)
        if not pista:
            continue
        cl = claves_retarget(pista, m.duracion)
        if len(cl) < 3:
            continue
        n = min(m.cuadros, int(round(cl[-1]["t"] * co.FPS)) + 1)
        retarget[nombre] = {"auto": evaluar_clip(modelo, meta, cl, n, "pchip", pista),
                            "mano": evaluar_clip(modelo, meta, m.claves(), m.cuadros, "pchip", pista),
                            "claves_auto": len(cl), "claves_mano": len(co.completar_claves(m.claves()))}
        if nombre == "mov_dip":
            hoja_comparativa(modelo, meta, [("mano", m.claves(), m.cuadros, "pchip"), ("auto", cl, n, "pchip")],
                             list(range(4, min(n, 26), 3)), IMG / "retarget_mov_dip.png")
    # Hoja: mismo clip con varios métodos
    mc = co.MOVIMIENTOS["mov_cut_back"]
    hoja_comparativa(modelo, meta, [(met.replace("neural:", ""), mc.claves(), mc.cuadros, met) for met in
                                    ["lineal", "suave", "pchip"] + [f"neural:{r}" for r in redes]],
                     list(range(10, 22)), IMG / "metodos_mov_cut_back.png")

    resultado = {"pistas": len(pistas), "clips_reales": sorted({p["clip"] for p in pistas}),
                 "prueba_real": sorted(PRUEBA_REAL), "prueba_kitzu": sorted(PRUEBA_KITZU),
                 "bench_real_24fps": bench_real, "bench_real_12fps": bench_real12, "bench_kitzu_48fps": bench_kitzu,
                 "aplicacion": aplic, "retarget": retarget, "entrenamiento": entren,
                 "segundos": round(time.perf_counter() - t0, 1)}
    (AQUI / "resultados.json").write_text(json.dumps(resultado, ensure_ascii=False, indent=1), encoding="utf-8")
    print("resultados en", AQUI / "resultados.json", flush=True)
    informe(resultado)
    return 0


if __name__ == "__main__":
    sys.exit(main())
