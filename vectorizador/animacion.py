"""Animación por piezas (rig cut-out): keyframes -> cuadros PNG, GIF, APNG, hoja de sprites y SVG.

Formato de animación (JSON):
  {
    "duracion": 1.0,                       // segundos (opcional; 1.0 por defecto)
    "fps": 12,                             // opcional; 12 por defecto
    "keyframes": [
      {"t": 0.0, "piezas": {"brazo-i": {"rot": 0}}},
      {"t": 0.5, "piezas": {"brazo-i": {"rot": -45, "dx": 4, "dy": -2}}},
      {"t": 1.0, "piezas": {"brazo-i": {"rot": 0}}}
    ]
  }
o bien:
  {"preset": uno de PRESETS ("respirar", "caminar", "saltar"...), "duracion": 1.0}

Transformación de cada pieza (relativa a su pivote, en el espacio de su padre):
  rot (grados, + = horario en pantalla), dx, dy (px), sx, sy (factores), escala (uniforme).
Las piezas hijas heredan la transformación de su padre.
"""
from __future__ import annotations

import io
import json
import math
import re
import time
from dataclasses import asdict, dataclass

import numpy as np
from PIL import Image

from . import geometria as g
from . import pixelart as pa
from . import piezas as pz
from . import avance, limites, raster

DEFAULT = {"rot": 0.0, "dx": 0.0, "dy": 0.0, "sx": 1.0, "sy": 1.0, "escala": 1.0}
CANALES = tuple(DEFAULT.keys())


@dataclass
class OpcionesAnim:
    fps: int = 0               # 0 = usa animación / 12
    duracion: float = 0.0      # 0 = usa animación / 1.0
    escala: float = 1.0        # multiplicador de resolución de salida
    fondo: str = ""            # "" = transparente; "#rrggbb"
    interpolacion: str = "suave"   # lineal | suave (smoothstep)
    bucle: bool = True
    columnas_hoja: int = 0     # 0 = automático
    nitido: bool = False       # render a resolución nativa y ampliar con vecino más cercano (escala entera)
    svg_animado: bool = True   # incluir SVG animado (SMIL)
    compositar: bool = False   # incluir también PNG de cada cuadro compuesto sobre `fondo` si hay fondo
    solo_cuadros: bool = False  # solo cuadros PNG/SVG y poses (sin GIF, APNG, hoja ni SVG animado)
    rasterizar: bool = True    # False: solo SVG y poses por cuadro (implica solo_cuadros; frames_png vacío)

    @classmethod
    def desde_dict(cls, d: dict | None) -> "OpcionesAnim":
        o = cls()
        for k, v in (d or {}).items():
            if hasattr(o, k) and v is not None and v != "":
                tipo = type(getattr(o, k))
                if tipo is bool:
                    v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "si", "sí", "on")
                setattr(o, k, tipo(v))
        o.fps = max(0, min(60, o.fps))
        o.duracion = max(0.0, min(600.0, o.duracion))
        o.escala = max(0.1, min(8.0, o.escala))
        o.columnas_hoja = max(0, min(200, o.columnas_hoja))
        return o


# ====================================================================== IK 2 huesos
def resolver_ik_2huesos(p_hombro: tuple[float, float], p_codo: tuple[float, float],
                       p_efector: tuple[float, float], objetivo: tuple[float, float],
                       doblar_izquierda: bool = False) -> tuple[float, float]:
    """Calcula las rotaciones relativas (grados) [rot_padre, rot_hijo] para alcanzar `objetivo`.

    Usa la ley de cosenos en el plano 2D (sentido horario positivo, convención SVG).
    """
    x0, y0 = float(p_hombro[0]), float(p_hombro[1])
    x1, y1 = float(p_codo[0]), float(p_codo[1])
    x2, y2 = float(p_efector[0]), float(p_efector[1])
    tx, ty = float(objetivo[0]), float(objetivo[1])

    L1 = math.hypot(x1 - x0, y1 - y0)
    L2 = math.hypot(x2 - x1, y2 - y1)
    if L1 < 1e-4 or L2 < 1e-4:
        return 0.0, 0.0

    # Ángulos de reposo de cada segmento.
    a1_rest = math.atan2(y1 - y0, x1 - x0)
    a2_rest = math.atan2(y2 - y1, x2 - x1)
    rel_rest = a2_rest - a1_rest

    dx, dy = tx - x0, ty - y0
    dist = math.hypot(dx, dy)
    dist_clamp = max(abs(L1 - L2) + 1e-4, min(L1 + L2 - 1e-4, dist))
    ang_obj = math.atan2(dy, dx)

    cos_hombro = max(-1.0, min(1.0, (L1 * L1 + dist_clamp * dist_clamp - L2 * L2) / (2.0 * L1 * dist_clamp)))
    cos_codo = max(-1.0, min(1.0, (L1 * L1 + L2 * L2 - dist_clamp * dist_clamp) / (2.0 * L1 * L2)))
    ang_hombro = math.acos(cos_hombro)
    ang_codo = math.pi - math.acos(cos_codo)

    signo = -1.0 if doblar_izquierda else 1.0
    a1 = ang_obj - signo * ang_hombro
    a2_rel = signo * ang_codo

    def _norm_deg(rad: float) -> float:
        deg = math.degrees(rad) % 360.0
        if deg > 180.0:
            deg -= 360.0
        return round(deg, 3)

    return _norm_deg(a1 - a1_rest), _norm_deg(a2_rel - rel_rest)


def aplicar_ik_a_pose(modelo: pz.ModeloRig, pose: dict, ik: dict,
                      cadenas: dict | None = None) -> dict:
    """Aplica objetivos IK declarativos {cadena: {objetivo:[x,y], flip?:bool}} sobre una pose.

    Cada cadena puede venir definida en `cadenas` ({nombre: {superior, inferior, efector_ancla}})
    o directamente dentro del bloque IK.
    """
    import copy
    out = copy.deepcopy(pose)
    por_id = {p.id: p for p in modelo.piezas}
    cadenas_map = dict(cadenas or {})

    # Cadenas por defecto para rigs estándar (brazos y piernas).
    for lado in ("izq", "der"):
        if f"brazo_{lado}" not in cadenas_map and f"brazo-{lado}" in por_id and f"antebrazo-{lado}" in por_id:
            cadenas_map[f"brazo_{lado}"] = {
                "superior": f"brazo-{lado}",
                "inferior": f"antebrazo-{lado}",
                "efector": f"mano-{lado}" if f"mano-{lado}" in por_id else None,
                "doblar_izquierda": (lado == "der"),
            }
        if f"pierna_{lado}" not in cadenas_map and f"muslo-{lado}" in por_id and f"pierna-{lado}" in por_id:
            cadenas_map[f"pierna_{lado}"] = {
                "superior": f"muslo-{lado}",
                "inferior": f"pierna-{lado}",
                "efector": None,
                "doblar_izquierda": (lado == "izq"),
            }

    for nombre_cad, spec in (ik or {}).items():
        if not isinstance(spec, dict) or "objetivo" not in spec:
            continue
        cfg = cadenas_map.get(nombre_cad) or spec
        sup_id = cfg.get("superior")
        inf_id = cfg.get("inferior")
        if sup_id not in por_id or inf_id not in por_id:
            continue
        p_sup = por_id[sup_id]
        p_inf = por_id[inf_id]
        ef_id = cfg.get("efector")
        if ef_id and ef_id in por_id:
            p_ef = tuple(por_id[ef_id].pivote)
        elif cfg.get("efector_punto"):
            p_ef = tuple(cfg["efector_punto"])
        else:
            bx, by, bw, bh = p_inf.bbox
            p_ef = (p_inf.pivote[0], float(by + bh * 0.92))

        # Transformar objetivo al espacio del padre de `p_sup` si el padre está movido.
        obj = (float(spec["objetivo"][0]), float(spec["objetivo"][1]))
        if p_sup.padre and p_sup.padre in por_id:
            mats = pz._matrices_mundo(modelo, out)
            a, b, c, d, e, f = mats[p_sup.padre]
            det = a * d - b * c
            if abs(det) > 1e-6:
                ox, oy = obj[0] - e, obj[1] - f
                obj = ((d * ox - c * oy) / det, (-b * ox + a * oy) / det)

        flip = bool(spec.get("flip", spec.get("doblar_izquierda", cfg.get("doblar_izquierda", False))))
        r_sup, r_inf = resolver_ik_2huesos(p_sup.pivote, p_inf.pivote, p_ef, obj, doblar_izquierda=flip)
        out.setdefault(sup_id, {})["rot"] = r_sup
        out.setdefault(inf_id, {})["rot"] = r_inf
    return out


# ====================================================================== presets
def _tokens(texto: str) -> set[str]:
    s = str(texto or "").lower()
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ñ", "n"), ("ü", "u")):
        s = s.replace(a, b)
    return set(re.findall(r"[a-z]+", s))


_ARM = {"brazo", "brazos", "arm", "arms", "ala", "alas", "mano", "manos", "antebrazo"}
_LEG = {"pierna", "piernas", "leg", "legs", "pata", "patas", "pie", "pies", "foot", "feet", "bota", "botas", "muslo"}
_TAIL = {"cola", "colas", "tail", "tails", "capa", "cape"}
_HEAD = {"cabeza", "head", "rostro", "cara"}
_EYES = {"ojos", "ojo", "eyes", "eye"}


def _tiene(p: pz.Pieza, vocab: set[str]) -> bool:
    return bool(_tokens(p.id) & vocab or _tokens(p.nombre) & vocab)


def _osc(dur: float, amp: float, n: int = 4, fase: float = 0.0, canal: str = "rot", base: float = 0.0):
    """n keyframes repartidos en [0, dur] con una onda seno en un canal. Devuelve [(t, {canal: v})]."""
    out = []
    for i in range(n + 1):
        t = dur * i / n
        v = base + amp * math.sin(2 * math.pi * (i / n) + fase)
        out.append((t, {canal: round(v, 4)}))
    return out


# Lista única: la usan la ventana, la CLI, el MCP y el servidor (cada preset acepta además sinónimos).
PRESETS = ("respirar", "flotar", "girar", "balanceo", "saludar", "caminar",
           "correr", "saltar", "celebrar", "lanzar", "parpadear")


def preset_keyframes(preset: str, modelo: pz.ModeloRig, duracion: float = 1.0, amplitud: float = 1.0) -> list[dict]:
    """Genera keyframes a partir de nombres de piezas (brazo, pierna, ...)."""
    pre = (preset or "").strip().lower()
    D = float(duracion)
    a = float(amplitud)
    raices = [p for p in modelo.piezas if not p.padre]
    hijos = [p for p in modelo.piezas if p.padre]
    brazos = [p for p in modelo.piezas if _tiene(p, _ARM)]
    piernas = [p for p in modelo.piezas if _tiene(p, _LEG)]

    def armar(tracks: dict[str, list[tuple[float, dict]]]) -> list[dict]:
        ts = sorted({round(t, 4) for tr in tracks.values() for t, _ in tr})
        kfs = []
        for t in ts:
            piezas_t = {}
            for pid, tr in tracks.items():
                # valor del keyframe exacto o del más cercano anterior/siguiente
                d = {k: v for tt, vv in tr if abs(tt - t) < 1e-6 for k, v in vv.items()}
                if not d:
                    continue
                piezas_t[pid] = d
            if piezas_t:
                kfs.append({"t": t, "piezas": piezas_t})
        return kfs

    if pre in ("respirar", "respira", "breath", "idle"):
        tracks = {}
        for p in raices or modelo.piezas:
            tr = [(t, {"sy": 1 + v * a, "sx": 1 + v * a * 0.35}) for t, v in
                  [(0.0, 0.0), (D * 0.25, 0.03), (D * 0.5, 0.0), (D * 0.75, -0.012), (D, 0.0)]]
            tracks[p.id] = tr
        return armar(tracks)
    if pre in ("flotar", "flota", "float", "volar"):
        dy = max(2.0, modelo.alto * 0.025 * a)
        tracks = {}
        for p in raices or modelo.piezas:
            tracks[p.id] = [(t, {"dy": round(v, 3)}) for t, v in
                            [(0.0, 0.0), (D * 0.25, -dy), (D * 0.5, 0.0), (D * 0.75, dy), (D, 0.0)]]
        return armar(tracks)
    if pre in ("girar", "gira", "spin", "rotar"):
        tracks = {p.id: [(0.0, {"rot": 0.0}), (D, {"rot": 360.0})] for p in (raices or modelo.piezas)}
        return armar(tracks)
    if pre in ("balanceo", "balancear", "sway", "wave"):
        grupo = hijos or modelo.piezas
        tracks = {}
        for i, p in enumerate(grupo):
            fase = math.pi * (i % 2)
            tracks[p.id] = _osc(D, 10 * a, 4, fase, "rot")
        return armar(tracks)
    if pre in ("saludar", "saludo", "saluda", "wave-arm"):
        if not brazos:
            raise ValueError("El preset 'saludar' necesita una pieza con nombre de brazo/ala/mano (ej. 'brazo-derecho').")
        p = brazos[0]
        # si el pivote quedó al centro de la pieza, moverlo al extremo superior para que cuelgue del hombro
        clave = [(0.0, 0.0), (D * 0.15, 35 * a), (D * 0.35, -8 * a), (D * 0.55, 35 * a),
                 (D * 0.75, -8 * a), (D * 0.9, 35 * a), (D, 0.0)]
        tracks = {p.id: [(t, {"rot": round(v, 3)}) for t, v in clave]}
        return armar(tracks)
    if pre in ("caminar", "camina", "walk"):
        if not piernas:
            raise ValueError("El preset 'caminar' necesita piezas con nombre de pierna/pata (ej. 'pierna-izq').")
        tracks = {}
        muslos = [p for p in modelo.piezas if "muslo" in _tokens(p.id)]
        inf_piernas = [p for p in piernas if "muslo" not in _tokens(p.id)]
        principales = muslos[:2] if len(muslos) >= 2 else piernas[:2]
        for i, p in enumerate(principales[:2]):
            fase = 0.0 if i == 0 else math.pi
            tracks[p.id] = _osc(D, 24 * a, 8, fase, "rot")
        if muslos and inf_piernas:
            for i, p in enumerate(inf_piernas[:2]):
                fase = 0.45 if i == 0 else math.pi + 0.45
                tracks[p.id] = _osc(D, 14 * a, 8, fase, "rot", base=10 * a)
        sup_brazos = [p for p in brazos if "brazo" in _tokens(p.id) and "antebrazo" not in _tokens(p.id)]
        for i, p in enumerate((sup_brazos or brazos)[:2]):
            fase = math.pi if i == 0 else 0.0
            tracks[p.id] = _osc(D, 20 * a, 8, fase, "rot")
        dy = max(1.5, modelo.alto * 0.015 * a)
        for p in raices or []:
            if "cola" in _tokens(p.id):
                continue
            tracks[p.id] = _osc(D, dy, 8, -math.pi / 2, "dy", base=-dy * 0.4)
        for p in modelo.piezas:
            if _tiene(p, _TAIL):
                tracks[p.id] = _osc(D, 6 * a, 8, 0.6, "rot")
        return armar(tracks)
    if pre in ("correr", "corre", "run"):
        if not piernas:
            raise ValueError("El preset 'correr' necesita piezas de pierna/muslo.")
        tracks = {}
        muslos = [p for p in modelo.piezas if "muslo" in _tokens(p.id)]
        inf_piernas = [p for p in piernas if "muslo" not in _tokens(p.id)]
        sup_brazos = [p for p in brazos if "brazo" in _tokens(p.id) and "antebrazo" not in _tokens(p.id)]
        antebrazos = [p for p in brazos if "antebrazo" in _tokens(p.id)]
        for i, p in enumerate((muslos if len(muslos) >= 2 else piernas)[:2]):
            fase = 0.0 if i == 0 else math.pi
            tracks[p.id] = _osc(D, 38 * a, 8, fase, "rot")
        if muslos and inf_piernas:
            for i, p in enumerate(inf_piernas[:2]):
                fase = 0.5 if i == 0 else math.pi + 0.5
                tracks[p.id] = _osc(D, 22 * a, 8, fase, "rot", base=18 * a)
        for i, p in enumerate((sup_brazos or brazos)[:2]):
            fase = math.pi if i == 0 else 0.0
            tracks[p.id] = _osc(D, 36 * a, 8, fase, "rot")
        for i, p in enumerate(antebrazos[:2]):
            lado_sgn = -1.0 if "izq" in p.id else 1.0
            tracks[p.id] = _osc(D, 12 * a, 8, i * math.pi, "rot", base=lado_sgn * 38 * a)
        dy = max(4.0, modelo.alto * 0.035 * a)
        for p in raices or []:
            if "cola" in _tokens(p.id):
                continue
            tracks[p.id] = [(t, {"dy": round(v, 3), "rot": round(5.0 * a, 2)}) for t, v in
                            [(0.0, 0.0), (D * 0.25, -dy), (D * 0.5, 0.0), (D * 0.75, -dy), (D, 0.0)]]
        for p in modelo.piezas:
            if _tiene(p, _TAIL):
                tracks[p.id] = _osc(D, 10 * a, 8, 0.8, "rot")
        return armar(tracks)
    if pre in ("saltar", "salta", "jump"):
        dy = max(12.0, modelo.alto * 0.12 * a)
        tracks = {}
        tor = [p for p in modelo.piezas if "torso" in _tokens(p.id)] or raices
        for p in tor:
            tracks[p.id] = [
                (0.0, {"dy": 0.0, "sx": 1.0, "sy": 1.0}),
                (D * 0.20, {"dy": dy * 0.14, "sx": 1.08, "sy": 0.90}),
                (D * 0.50, {"dy": -dy, "sx": 0.94, "sy": 1.08}),
                (D * 0.80, {"dy": dy * 0.10, "sx": 1.08, "sy": 0.90}),
                (D, {"dy": 0.0, "sx": 1.0, "sy": 1.0}),
            ]
        sup_brazos = [p for p in brazos if "brazo" in _tokens(p.id) and "antebrazo" not in _tokens(p.id)]
        for p in (sup_brazos or brazos)[:2]:
            sgn = 1.0 if "izq" in p.id else -1.0
            tracks[p.id] = [
                (0.0, {"rot": 0.0}),
                (D * 0.20, {"rot": round(-20 * sgn * a, 2)}),
                (D * 0.50, {"rot": round(115 * sgn * a, 2)}),
                (D * 0.80, {"rot": round(-15 * sgn * a, 2)}),
                (D, {"rot": 0.0}),
            ]
        for p in modelo.piezas:
            if _tiene(p, _TAIL):
                tracks[p.id] = [(0.0, {"rot": 0.0}), (D * 0.50, {"rot": round(8 * a, 2)}), (D, {"rot": 0.0})]
        return armar(tracks)
    if pre in ("celebrar", "festejar", "victoria", "cheer"):
        tracks = {}
        dy = max(6.0, modelo.alto * 0.045 * a)
        tor = [p for p in modelo.piezas if "torso" in _tokens(p.id)] or raices
        for p in tor:
            tracks[p.id] = [(0.0, {"dy": 0.0, "sy": 1.0}), (D * 0.25, {"dy": -dy, "sy": 1.04}),
                            (D * 0.5, {"dy": 0.0, "sy": 0.97}), (D * 0.75, {"dy": -dy, "sy": 1.04}),
                            (D, {"dy": 0.0, "sy": 1.0})]
        sup_brazos = [p for p in brazos if "brazo" in _tokens(p.id) and "antebrazo" not in _tokens(p.id)]
        for p in (sup_brazos or brazos)[:2]:
            sgn = 1.0 if "izq" in p.id else -1.0
            tracks[p.id] = _osc(D, 16 * a, 6, 0.0 if sgn > 0 else math.pi, "rot", base=126 * sgn * a)
        for p in modelo.piezas:
            if _tiene(p, _EYES) and "feliz" in p.variantes_svg:
                tracks[p.id] = [(0.0, {"variante": "feliz"}), (D, {"variante": "feliz"})]
            elif _tiene(p, _TAIL):
                tracks[p.id] = _osc(D, 8 * a, 6, 0.3, "rot")
        return armar(tracks)
    if pre in ("lanzar", "lanza", "throw"):
        tracks = {}
        sup_brazos = [p for p in brazos if "brazo" in _tokens(p.id) and "antebrazo" not in _tokens(p.id)]
        der = [p for p in sup_brazos if "der" in p.id]
        izq = [p for p in sup_brazos if "izq" in p.id]
        if der:
            tracks[der[0].id] = [
                (0.0, {"rot": 0.0}), (D * 0.30, {"rot": round(-135 * a, 2)}),
                (D * 0.58, {"rot": round(45 * a, 2)}), (D, {"rot": 0.0}),
            ]
        elif sup_brazos:
            tracks[sup_brazos[0].id] = [
                (0.0, {"rot": 0.0}), (D * 0.30, {"rot": round(-130 * a, 2)}),
                (D * 0.58, {"rot": round(45 * a, 2)}), (D, {"rot": 0.0}),
            ]
        if izq:
            tracks[izq[0].id] = [
                (0.0, {"rot": 0.0}), (D * 0.30, {"rot": round(68 * a, 2)}),
                (D * 0.58, {"rot": round(-20 * a, 2)}), (D, {"rot": 0.0}),
            ]
        tor = [p for p in modelo.piezas if "torso" in _tokens(p.id)] or raices
        for p in tor:
            tracks[p.id] = [
                (0.0, {"rot": 0.0}), (D * 0.30, {"rot": round(-10 * a, 2)}),
                (D * 0.58, {"rot": round(12 * a, 2)}), (D, {"rot": 0.0}),
            ]
        return armar(tracks)
    if pre in ("parpadear", "blink"):
        ojos = [p for p in modelo.piezas if _tiene(p, _EYES)]
        if not ojos:
            raise ValueError("El preset 'parpadear' necesita una pieza de ojos con variantes.")
        p = ojos[0]
        v_open = "normal" if "normal" in p.variantes_svg else (next(iter(p.variantes_svg), ""))
        v_shut = "cerrado" if "cerrado" in p.variantes_svg else ("feliz" if "feliz" in p.variantes_svg else v_open)
        return armar({p.id: [
            (0.0, {"variante": v_open}),
            (D * 0.72, {"variante": v_open}),
            (D * 0.80, {"variante": v_shut}),
            (D * 0.90, {"variante": v_shut}),
            (D, {"variante": v_open}),
        ]})
    raise ValueError(
        f"Preset desconocido: {preset!r}. Usa: {', '.join(PRESETS)}."
    )


# ====================================================================== interpolación
def normalizar_animacion(anim: dict | str | None, modelo: pz.ModeloRig) -> dict:
    """Acepta dict, JSON o nombre de preset; devuelve {'duracion', 'fps', 'keyframes'}."""
    if anim is None:
        anim = {"preset": "respirar"}
    if isinstance(anim, str):
        s = anim.strip()
        if s.startswith("{"):
            anim = json.loads(s)
        else:
            anim = {"preset": s}
    if not isinstance(anim, dict):
        raise ValueError("Animación inválida: usa un objeto con 'keyframes' o 'preset'.")
    dur = anim.get("duracion")
    fps = anim.get("fps")
    if anim.get("preset") and not anim.get("keyframes"):
        D = float(dur) if dur else 1.0
        kfs = preset_keyframes(str(anim["preset"]), modelo, D, float(anim.get("amplitud", 1.0)))
        keyframes = kfs
    else:
        crudos = anim.get("keyframes") or []
        if not crudos:
            raise ValueError("La animación no tiene 'keyframes' ni 'preset'.")
        keyframes = []
        for kf in crudos:
            if not isinstance(kf, dict):
                raise ValueError("Cada keyframe debe ser un objeto {'t': s, 'piezas': {...}}.")
            t = float(kf.get("t", kf.get("tiempo", 0.0)))
            pzas = kf.get("piezas") or kf.get("tracks") or {}
            keyframes.append({"t": t, "piezas": pzas})
        keyframes.sort(key=lambda k: k["t"])
        if not dur:
            dur = max(k["t"] for k in keyframes) if keyframes else 1.0
    D = float(dur or 1.0)
    if D <= 0:
        raise ValueError("La duración debe ser > 0.")
    F = int(fps or anim.get("fps") or 12)
    return {"duracion": D, "fps": max(1, min(60, F)), "keyframes": keyframes,
            "preset": anim.get("preset"), "amplitud": anim.get("amplitud")}


def _tracks_por_pieza(keyframes: list[dict], modelo: pz.ModeloRig) -> dict[str, list[tuple[float, dict]]]:
    validos = {p.id for p in modelo.piezas}
    tracks: dict[str, list[tuple[float, dict]]] = {}
    for kf in keyframes:
        for pid, tr in (kf.get("piezas") or {}).items():
            pid = pz._slug(pid)
            if pid not in validos:
                continue
            if not isinstance(tr, dict):
                continue
            d = dict(DEFAULT)
            for c in CANALES:
                if c in tr and tr[c] is not None:
                    d[c] = float(tr[c])
            if tr.get("variante") is not None:
                d["variante"] = str(tr["variante"])
            for extra_k in ("z", "opacidad", "visible"):
                if extra_k in tr and tr[extra_k] is not None:
                    d[extra_k] = tr[extra_k]
            # si dan 'escala' sin sx/sy, se aplica uniforme (DEFAULT ya es 1)
            tracks.setdefault(pid, []).append((float(kf["t"]), d))
    for pid in tracks:
        tracks[pid].sort(key=lambda x: x[0])
    return tracks


def pose_en(t: float, tracks: dict[str, list[tuple[float, dict]]], interpolacion: str = "suave") -> dict[str, dict]:
    pose: dict[str, dict] = {}
    for pid, tr in tracks.items():
        if not tr:
            continue
        if t <= tr[0][0]:
            pose[pid] = dict(tr[0][1])
            continue
        if t >= tr[-1][0]:
            pose[pid] = dict(tr[-1][1])
            continue
        for i in range(len(tr) - 1):
            t0, d0 = tr[i]
            t1, d1 = tr[i + 1]
            if t0 <= t <= t1:
                u = 0.0 if t1 == t0 else (t - t0) / (t1 - t0)
                if interpolacion == "suave":
                    u = u * u * (3 - 2 * u)
                elif interpolacion not in ("lineal", "linear"):
                    raise ValueError(f"Interpolación desconocida: {interpolacion!r} (lineal | suave)")
                d = {c: d0[c] + (d1[c] - d0[c]) * u for c in CANALES}
                if "variante" in d0 or "variante" in d1:
                    v0 = d0.get("variante")
                    v1 = d1.get("variante", v0)
                    d["variante"] = v0 if u < 0.5 else v1
                if "opacidad" in d0 or "opacidad" in d1:
                    o0 = float(d0.get("opacidad", 1.0))
                    o1 = float(d1.get("opacidad", o0))
                    d["opacidad"] = o0 + (o1 - o0) * u
                for extra_k in ("z", "visible"):
                    if extra_k in d0 or extra_k in d1:
                        d[extra_k] = d0.get(extra_k) if u < 0.5 else d1.get(extra_k, d0.get(extra_k))
                pose[pid] = d
                break
    return pose


# ====================================================================== render
def _render_svg_png(svg: str, ancho: int, alto: int, fondo: str = "") -> bytes:
    try:
        import resvg_py
    except Exception as e:  # pragma: no cover
        raise RuntimeError("Falta resvg_py para renderizar el rig a PNG (pip install resvg-py).") from e
    kw = {"svg_string": svg, "width": int(ancho), "height": int(alto)}
    if fondo:
        kw["background"] = fondo
    return bytes(resvg_py.svg_to_bytes(**kw))


def _svg_animado_frames(svg_frames: list[str], duraciones: list[int], W: int, H: int,
                        salida_w: int, salida_h: int) -> str:
    n = len(svg_frames)
    total = sum(duraciones) / 1000.0
    kt = [0.0]
    for d in duraciones[:-1]:
        kt.append(kt[-1] + d / 1000.0 / total)
    kt_txt = ";".join(f"{t:.5f}" for t in kt)
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{salida_w}" height="{salida_h}" viewBox="0 0 {W} {H}">']
    for i, s in enumerate(svg_frames):
        cuerpo = s.split(">", 1)[1].rsplit("</svg>", 1)[0].strip()
        vals = ";".join("inline" if j == i else "none" for j in range(n))
        out.append(f'<g id="cuadro{i}" style="display:{"inline" if i == 0 else "none"}">'
                   f'<animate attributeName="display" values="{vals}" keyTimes="{kt_txt}" '
                   f'dur="{total:.4f}s" begin="0s" repeatCount="indefinite" calcMode="discrete"/>{cuerpo}</g>')
    out.append("</svg>")
    return "\n".join(out)


def animar_rig(modelo: pz.ModeloRig, animacion: dict | str | None = None,
               opciones: OpcionesAnim | dict | None = None) -> dict:
    """Rig + animación -> cuadros, GIF, APNG, hoja de sprites, SVG animado y poses."""
    t0 = time.perf_counter()
    op = opciones if isinstance(opciones, OpcionesAnim) else OpcionesAnim.desde_dict(opciones)
    anim = normalizar_animacion(animacion, modelo)
    D = op.duracion or anim["duracion"]
    fps = op.fps or anim["fps"]
    tracks = _tracks_por_pieza(anim["keyframes"], modelo)
    if not tracks:
        raise ValueError("La animación no menciona ninguna pieza existente. Piezas: "
                         + ", ".join(p.id for p in modelo.piezas))
    n = max(1, int(round(D * fps)))
    durs = [int(round(1000.0 / fps))] * n
    W, H = modelo.ancho, modelo.alto
    escala = float(op.escala)
    nitido = bool(op.nitido and escala >= 1)
    if nitido:
        escala_nativa = max(1, int(round(escala)))
        salida_w, salida_h = W * escala_nativa, H * escala_nativa
    else:
        salida_w, salida_h = max(1, int(round(W * escala))), max(1, int(round(H * escala)))

    if op.rasterizar:
        limites.revisar_salida(salida_w, salida_h, n)
    else:
        limites.revisar_cuadros(n)

    svg_frames, poses = [], []
    for i in range(n):
        t = i / fps
        pose = pose_en(t, tracks, op.interpolacion)
        poses.append({"t": round(t, 4), "piezas": {k: {
            **{c: round(v, 3) for c, v in d.items()
               if c in ("rot", "dx", "dy", "sx", "sy", "escala") and abs(v - DEFAULT[c]) > 1e-6},
            **({"variante": d["variante"]} if d.get("variante") else {})}
            for k, d in pose.items()}})
        svg_frames.append(pz.svg_frame(modelo, pose, fondo=""))

    avance.marcar("Dibujando los cuadros", 0, n)
    # resvg no suelta el GIL: el lote se reparte entre procesos (raster.py), no entre hilos.
    if not op.rasterizar:
        png_frames = []
    elif nitido:
        png_frames = []
        for png in raster.rasterizar([(s, W, H, op.fondo) for s in svg_frames]):
            im = Image.open(io.BytesIO(png)).convert("RGBA")
            if escala_nativa > 1:
                im = im.resize((salida_w, salida_h), Image.NEAREST)
            buf = io.BytesIO()
            im.save(buf, "PNG")
            png_frames.append(buf.getvalue())
    else:
        png_frames = raster.rasterizar([(s, salida_w, salida_h, op.fondo) for s in svg_frames])

    salida = {
        "ancho": salida_w, "alto": salida_h, "lienzo_w": W, "lienzo_h": H,
        "cuadros": n, "fps": fps, "duracion": round(D, 4), "duraciones_ms": durs,
        "escala": escala, "fondo": op.fondo, "interpolacion": op.interpolacion,
        "preset": anim.get("preset"), "poses": poses,
        "frames_png": png_frames, "svg_frames": svg_frames,
    }
    if op.solo_cuadros or not op.rasterizar:
        salida["segundos"] = round(time.perf_counter() - t0, 2)
        return salida
    avance.marcar("Armando GIF, APNG y hoja")
    ims = [Image.open(io.BytesIO(b)).convert("RGBA") for b in png_frames]
    # GIF necesita frames opacos o con transparencia indexada; Pillow lo resuelve con disposal=2
    hoja, meta_hoja = pa.sprite_sheet(ims, op.columnas_hoja or None)
    meta_hoja.update({"fps": fps, "duraciones_ms": durs, "cuadros": n})
    buf = io.BytesIO()
    hoja.save(buf, "PNG")
    salida.update({
        "sheet_png": buf.getvalue(), "sheet_meta": meta_hoja,
        "gif": pa.png_gif(ims, durs), "apng": pa.png_apng(ims, durs),
        "segundos": round(time.perf_counter() - t0, 2),
    })
    if op.svg_animado:
        salida["svg_animado"] = _svg_animado_frames(svg_frames, durs, W, H, salida_w, salida_h)
    return salida


def posar_rig(modelo: pz.ModeloRig, pose: dict | str, alto: int = 2000) -> dict:
    """Aplica una pose/keyframe y devuelve un SVG y PNG transparentes a la altura pedida."""
    if isinstance(pose, str):
        pose = json.loads(pose)
    if not isinstance(pose, dict):
        raise ValueError("La pose debe ser un objeto JSON con 'piezas' o 'keyframes'.")
    if isinstance(pose.get("pose"), dict):
        pose = pose["pose"]
    if "keyframes" in pose:
        anim = normalizar_animacion(pose, modelo)
        tracks = _tracks_por_pieza(anim["keyframes"], modelo)
        tiempo = float(pose.get("tiempo", 0.0))
        pose_piezas = pose_en(tiempo, tracks, str(pose.get("interpolacion") or "suave"))
    else:
        pose_piezas = pose.get("piezas", pose)
    if not isinstance(pose_piezas, dict):
        raise ValueError("'piezas' debe ser un objeto {id: {rot, dx, dy, ...}}.")
    ids = {p.id for p in modelo.piezas}
    desconocidas = [str(k) for k in pose_piezas if str(k) not in ids]
    if desconocidas:
        raise ValueError("La pose menciona piezas inexistentes: " + ", ".join(desconocidas))
    normal = {}
    for pid, valores in pose_piezas.items():
        if not isinstance(valores, dict):
            raise ValueError(f"La pose de {pid!r} debe ser un objeto.")
        d = {k: float(valores[k]) for k in CANALES if k in valores and valores[k] is not None}
        if valores.get("variante") is not None:
            d["variante"] = str(valores["variante"])
        for extra_k in ("z", "opacidad", "visible"):
            if extra_k in valores and valores[extra_k] is not None:
                d[extra_k] = valores[extra_k]
        normal[str(pid)] = d
    alto = max(1, min(12000, int(alto)))
    # Bounds transformed per piece prevent raised arms/legs from being clipped at the
    # original sprite canvas. The small margin keeps antialiasing inside the viewBox.
    svg = pz.svg_frame(modelo, normal, fondo="")
    matrices = pz._matrices_mundo(modelo, normal)
    cajas = []
    for pieza in modelo.piezas:
        x, y, w, h = pieza.bbox
        a, b, c, d, e, f = matrices[pieza.id]
        esquinas = [(a * xx + c * yy + e, b * xx + d * yy + f)
                    for xx, yy in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))]
        cajas.extend(esquinas)
        radio = float((pieza.articulacion or {}).get("radio", 0))
        if radio:
            px, py = pieza.pivote
            cajas.extend(((a * px + c * py + e - radio, b * px + d * py + f - radio),
                          (a * px + c * py + e + radio, b * px + d * py + f + radio)))
    if cajas:
        marg = max(2.0, max(modelo.ancho, modelo.alto) * .006)
        x0, y0 = min(x for x, _ in cajas) - marg, min(y for _, y in cajas) - marg
        x1, y1 = max(x for x, _ in cajas) + marg, max(y for _, y in cajas) + marg
    else:
        x0, y0, x1, y1 = 0.0, 0.0, float(modelo.ancho), float(modelo.alto)
    vbw, vbh = max(1.0, x1 - x0), max(1.0, y1 - y0)
    factor = alto / vbh
    ancho = max(1, int(round(vbw * factor)))
    limites.revisar_salida(ancho, alto)
    svg = svg.replace(f'width="{modelo.ancho}" height="{modelo.alto}" viewBox="0 0 {modelo.ancho} {modelo.alto}"',
                      f'width="{ancho}" height="{alto}" viewBox="{x0:.4f} {y0:.4f} {vbw:.4f} {vbh:.4f}"', 1)
    png = _render_svg_png(svg, ancho, alto, fondo="")
    return {"ancho": ancho, "alto": alto, "svg": svg, "png": png, "pose": normal,
            "piezas": len(normal)}


def animacion_de_dict(d: dict) -> dict:
    """Normaliza un dict de animación para guardarlo/exportarlo (sin tocar el modelo)."""
    return {"version": 1, "tipo": "rig-anim", **{k: v for k, v in d.items() if k in ("duracion", "fps", "preset", "amplitud", "keyframes")}}
