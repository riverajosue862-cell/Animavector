"""Coreografías: movimientos de un personaje por claves semánticas -> animación vectorial y sprites 8 bits.

Generaliza el generador de los esquives de Kitzu (`animaciones/kitzu/generar_kitzu_animacion.py`) para que
cualquier movimiento salga del mismo motor, desde la biblioteca o desde un JSON:

    claves dispersas -> estados por cuadro (PCHIP u otra interpolación) -> pose del rig con IK de piernas
    (pies plantados en coordenadas del mundo) -> SVG + PNG por cuadro -> validación -> 8 bits con escala común.

Claves (espacio de pantalla, px de un lienzo de 640x960 con las medidas de Kitzu, que `personajes.adaptar` lleva al
cuerpo de cada personaje; las extremidades se escriben
"físicas": izq/der son las del frente y el motor las espeja solo cuando el personaje está de espalda):
    t        tiempo en segundos
    cx, cy   desplazamiento del eje del cuerpo / caída de cadera (cy > 0 = abajo)
    inc      inclinación del torso (grados, + = hacia la derecha de pantalla)
    giro     giro sobre el eje vertical (0 frente, 180 espalda, 360 frente); el cuerpo se aplasta con cos(giro)
    sy       aplastamiento vertical del torso (escorzo al agacharse hacia la cámara)
    cab, cola   giro extra de cabeza y colas (además del secundario automático)
    bi/abi   brazo/antebrazo izquierdo; bd/abd los de la derecha; rmi/rmd giro de la mano
    pix_i/pix_d, alt_i/alt_d   objetivo del pie (x absoluto en el lienzo de la plantilla, altura sobre el suelo)
    man_i/man_d, ex, balon, bandera   variante de mano, expresión y mano que lleva el balón o la bandera
    brazos   atajo de pose de brazos: cuna | alas | lleva_izq | lleva_der | listo | diamante | arriba | puños | cadera
    corto    true: los ángulos de brazos de esta clave y de la siguiente giran por el camino corto (+-360);
             lo ponen solas `mano_en`/`manos_en` (IK de la muñeca a un punto)
Cada clave solo declara lo que cambia; lo demás se mantiene desde la clave anterior. Una clave que solo trae
campos discretos (ex, man_*, balon, bandera) cambia esos campos sin congelar los continuos.
"""
from __future__ import annotations

import io
import json
import math
import re
import time
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Callable

import numpy as np
from PIL import Image, ImageDraw
from scipy.interpolate import Akima1DInterpolator, CubicHermiteSpline, PchipInterpolator

from . import animacion, avance, creativo, limites, personajes, pixelart, plantillas, sprites8bit
from . import piezas as pz
from .personajes import Personaje

RAIZ = Path(__file__).resolve().parents[1]
FPS = 12
FONDO_GIF = (222, 242, 245)
LINEA_SUELO = (131, 196, 203)
INTERPOLACIONES = ("pchip", "lineal", "suave", "catmull", "akima", "neural")


# ====================================================================== personaje
PERSONAJES, PERSONAJES_CON_ERROR = personajes.disponibles()     # plantillas/ con FICHA
KITZU = PERSONAJES.get("kitzu") or personajes.desde_plantilla("kitzu_ilustrado")     # si falla, que diga por qué


def releer_personajes() -> None:
    """Vuelve a leer plantillas/: un personaje nuevo o corregido aparece sin reiniciar el programa."""
    global PERSONAJES, PERSONAJES_CON_ERROR
    PERSONAJES, PERSONAJES_CON_ERROR = personajes.disponibles()


@lru_cache(maxsize=None)
def gira(accion: str) -> bool:
    """¿El movimiento enseña la espalda? (necesita la vista de espalda del personaje)."""
    sp = spec_de_accion(accion)
    return _muestra_espalda(sp)


def _muestra_espalda(sp: dict, interpolacion: str | None = None) -> bool:
    return any(math.cos(math.radians(s["giro"])) < 0 for s in estados_por_cuadro(
        sp["claves"], sp["cuadros"], sp["fps"], interpolacion=interpolacion or sp["interpolacion"]))


def buscar_personaje(nombre: str) -> Personaje:
    """Por id ("kitzu"), por plantilla ("kitzu_ilustrado") o por ruta de una plantilla .py/.json."""
    pj = PERSONAJES.get(nombre) or next((p for p in PERSONAJES.values() if p.plantilla == nombre), None)
    if pj is None and Path(nombre).suffix.lower() in (".py", ".json") and Path(nombre).is_file():
        pj = personajes.desde_plantilla(nombre)
    if pj is None:
        rota = PERSONAJES_CON_ERROR.get(nombre)
        otras = "".join(f". Error en {n}: {e}" for n, e in PERSONAJES_CON_ERROR.items())
        raise ValueError(f"El personaje {nombre!r} tiene un error: {rota}" if rota else
                         f"Personaje desconocido: {nombre!r}. Disponibles: {', '.join(PERSONAJES)}{otras}")
    return pj


PIE_REPOSO = {lado: personajes.CANON.efector[lado][0] for lado in ("izq", "der")}
LARGO_BRAZO = sum(math.dist(a, b) for a, b in zip(personajes.CANON.brazo["izq"], personajes.CANON.brazo["izq"][1:]))

ESTADO_BASE = {
    "cx": 0.0, "cy": 0.0, "inc": 0.0, "giro": 0.0, "sy": 1.0, "cab": 0.0, "cola": 0.0,
    "bi": 6.0, "abi": -6.0, "bd": -6.0, "abd": 6.0, "rmi": 0.0, "rmd": 0.0,
    "pix_i": PIE_REPOSO["izq"], "alt_i": 0.0, "pix_d": PIE_REPOSO["der"], "alt_d": 0.0,
}
DISCRETOS_BASE = {"man_i": "abierta", "man_d": "abierta", "ex": "alegre", "balon": None, "bandera": None}


def _pieza_balon(lado: str, ancla: list[float], padre: pz.Pieza, esc: float, rot: float) -> pz.Pieza:
    ax, ay = ancla
    interior = re.search(r"<svg[^>]*>(.*)</svg>", creativo.accesorio_svg("balon"), re.S).group(1)
    giro = -rot if lado == "izq" else rot
    svg = (f'<g transform="translate({ax:.1f} {ay:.1f}) rotate({giro}) scale({esc}) translate(-128 -128)">'
           f'{interior}</g>')
    return pz.Pieza(id=f"balon-{lado}", nombre=f"Balon ({lado})", padre=padre.id, z=padre.z - 1, pivote=[ax, ay],
                    bbox=[int(ax - 60), int(ay - 60), 120, 120], centroide=[ax, ay], area=9000,
                    colores=["#083C47", "#0B7279", "#FFFFFF"], svg_raw=svg, visible=False)


def _pieza_bandera(lado: str, ancla: list[float], padre: pz.Pieza, col: dict, esc: float = 1.0) -> pz.Pieza:
    """Bandera del rival (cinta de flag football) que cuelga del puño; `estado_a_pose` la endereza con la gravedad."""
    ax, ay = ancla
    ink = col["tinta"]
    tam = "" if abs(esc - 1.0) < 1e-9 else f" scale({esc:.3f})"
    svg = (f'<g transform="translate({ax:.1f} {ay:.1f}){tam}">'
           f'<path d="M-9 -6 L9 -6 Q16 50 12 112 L0 126 L-12 110 Q-14 50 -9 -6 Z" fill="{col["bandera"]}" '
           f'stroke="{ink}" stroke-width="4.5" stroke-linejoin="round"/>'
           f'<path d="M-2 6 Q2 56 0 104" fill="none" stroke="{col["brillo"]}" stroke-width="3.5" stroke-linecap="round"/>'
           f'</g>')
    return pz.Pieza(id=f"bandera-{lado}", nombre=f"Bandera ({lado})", padre=padre.id, z=padre.z + 1, pivote=[ax, ay],
                    bbox=[int(ax - 16 * esc), int(ay - 8 * esc), int(32 * esc), int(136 * esc)],
                    centroide=[ax, ay + 60 * esc], area=2800,
                    colores=[col["bandera"], ink], svg_raw=svg, visible=False)


def construir(personaje: str | Personaje = "kitzu"):
    """Modelo del personaje + vista de espalda + balones y banderas, en el lienzo ampliado. No toca la plantilla.
    Devuelve (modelo, meta); `meta["coreo"]` es el `Personaje`."""
    pj = personaje if isinstance(personaje, Personaje) else buscar_personaje(personaje)
    modelo, meta = plantillas.construir_modelo(pj.plantilla, paleta=pj.paleta)
    malas = personajes.problemas_de_piezas(modelo)
    if malas:
        raise ValueError(f"{pj.nombre} no se puede animar: {'; '.join(malas)}.")
    personajes.completar_anclas(modelo)
    por_id = {p.id: p for p in modelo.piezas}
    espalda = meta.get("vista_espalda") or {}
    meta["tiene_espalda"] = True
    for pid in ("torso", "cabeza"):
        p = por_id[pid]
        if pid in espalda:
            p.variantes_svg = {"frente": p.svg_raw, "espalda": espalda[pid]}
        elif "espalda" not in {*p.variantes_svg, *p.variantes}:
            meta["tiene_espalda"] = False
    tam = sum(math.dist(a, b) for a, b in zip(pj.brazo["izq"], pj.brazo["izq"][1:])) / LARGO_BRAZO
    cfg = (meta.get("anclas_accesorio") or {}).get("balon") or {}
    pal = modelo.paleta
    col = {"tinta": pal.get("tinta", "#083C47"), "bandera": pal.get("aqua", "#7BE2E1"), "brillo": pal.get("pelaje", "#FFFFFF"),
           # la ficha da un color o el nombre de uno de su paleta
           **{k: pal.get(v, v) for k, v in ((meta.get("ficha") or {}).get("colores") or {}).items()}}
    manos = [(lado, por_id[f"mano-{lado}"]) for lado in ("izq", "der")]
    modelo.piezas += [_pieza_balon(lado, m.anclas[f"mano_{lado}"], m, cfg.get("escala", round(0.56 * tam, 3)),
                                   cfg.get("rot", 18)) for lado, m in manos]
    modelo.piezas += [_pieza_bandera(lado, m.anclas[f"mano_{lado}"], m, col, tam) for lado, m in manos]
    cadenas = meta["cadenas_ik"] = dict(meta.get("cadenas_ik") or {})
    for lado in ("izq", "der"):
        cadenas[f"pierna_{lado}"] = {"doblar_izquierda": lado == "izq", **cadenas.get(f"pierna_{lado}", {}),
                                     "superior": f"muslo-{lado}", "inferior": f"pierna-{lado}", "efector": None,
                                     "efector_punto": list(pj.efector[lado])}
    modelo.ancho, modelo.alto = pj.lienzo
    meta["coreo"] = pj
    return modelo, meta


# ====================================================================== claves -> estados por cuadro
# Cadena del brazo en las medidas de la biblioteca: hombro, codo y muñeca. `personajes.adaptar` la lleva a cada cuerpo.
BRAZO = personajes.CANON.brazo


def mano_en(lado: str, x: float, y: float, codo: str = "arriba") -> dict:
    """Ángulos de brazo y antebrazo para que la muñeca llegue a (x, y) del lienzo de la plantilla con el torso
    derecho (IK de 2 huesos). `codo="arriba"`: codo afuera y alto (manos sobre los hombros, recepción);
    `codo="abajo"`: codo colgando (manos al pecho o la cintura)."""
    hombro, c, muneca = BRAZO[lado]
    doblar = (lado == "der") if codo == "arriba" else (lado == "izq")
    r1, r2 = animacion.resolver_ik_2huesos(hombro, c, muneca, (x, y), doblar_izquierda=doblar)
    # `corto`: la IK puede devolver el ángulo envuelto (+-360); esta clave y la siguiente giran por el camino corto.
    return {f"b{lado[0]}": r1, f"ab{lado[0]}": r2, "corto": True}


def manos_en(izq: tuple[float, float], der: tuple[float, float], codo: str = "arriba", **extra) -> dict:
    return {**mano_en("izq", *izq, codo=codo), **mano_en("der", *der, codo=codo), **extra}


ANGULOS_BRAZO = ("bi", "abi", "bd", "abd", "rmi", "rmd")


POSES_BRAZOS = {
    "cuna": dict(bi=-22, abi=-120, bd=22, abd=120, man_i="agarra", man_d="agarra"),
    "alas": dict(bi=78, abi=6, bd=-78, abd=-6),
    "lleva_izq": dict(bi=-22, abi=-118, man_i="agarra", balon="izq"),
    "lleva_der": dict(bd=22, abd=118, man_d="agarra", balon="der"),
    "listo": manos_en((282, 452), (358, 452), codo="abajo", man_i="abierta", man_d="abierta"),
    "diamante": manos_en((294, 318), (346, 318), man_i="abierta", man_d="abierta"),
    "arriba": dict(bi=150, abi=6, bd=-150, abd=-6, man_i="abierta", man_d="abierta"),
    "puños": dict(bi=36, abi=-68, bd=-36, abd=68, man_i="puno", man_d="puno"),
    "cadera": dict(bi=36, abi=-68, bd=-36, abd=68, man_i="puno", man_d="puno"),
    "reposo": dict(bi=6.0, abi=-6.0, bd=-6.0, abd=6.0, man_i="abierta", man_d="abierta"),
}


def _expandir(c: dict) -> dict:
    """Aplica el atajo `brazos` (los campos explícitos de la clave ganan)."""
    if "brazos" not in c:
        return c
    nombre = c["brazos"]
    if nombre not in POSES_BRAZOS:
        raise ValueError(f"brazos={nombre!r} desconocido. Usa: {', '.join(POSES_BRAZOS)}")
    return {**POSES_BRAZOS[nombre], **{k: v for k, v in c.items() if k != "brazos"}}


def completar_claves(claves: list[dict]) -> list[dict]:
    """Cada clave solo declara lo que cambia; el resto se hereda de la anterior (valores base al inicio).
    Claves con el mismo tiempo se fusionan (la última gana). Las que solo cambian campos discretos se marcan
    `_discreta` para que no congelen la interpolación de los continuos."""
    fusion: dict[float, dict] = {}
    for c in claves:
        c = _expandir(c)
        t = round(float(c["t"]), 4)
        fusion.setdefault(t, {}).update(c)
        fusion[t]["t"] = t
    out, actual, prev_corto = [], {**ESTADO_BASE, **DISCRETOS_BASE}, False
    for t in sorted(fusion):
        nueva = fusion[t]
        corto = bool(nueva.get("corto"))
        if corto or prev_corto:      # el mismo ángulo +-360: se toma el más cercano a la clave anterior
            for k in ANGULOS_BRAZO:
                if k in nueva and abs(nueva[k] - actual[k]) > 180.0:
                    nueva = {**nueva, k: nueva[k] - 360.0 * round((nueva[k] - actual[k]) / 360.0)}
        prev_corto = corto
        actual = {**actual, **nueva}
        actual.pop("corto", None)
        actual["nota"] = fusion[t].get("nota", "")
        actual.pop("_discreta", None)
        if out and not any(k in ESTADO_BASE for k in fusion[t]):
            actual["_discreta"] = True
        out.append(dict(actual))
    return out


class _Tramos:
    """Interpolación por tramos con una curva de suavizado u -> f(u) (lineal o smoothstep)."""

    def __init__(self, ts, ys, f):
        self.ts, self.ys, self.f = np.asarray(ts, float), np.asarray(ys, float), f

    def __call__(self, t):
        ts, ys = self.ts, self.ys
        i = int(np.clip(np.searchsorted(ts, t, side="right") - 1, 0, len(ts) - 2))
        h = ts[i + 1] - ts[i]
        u = 0.0 if h <= 0 else min(1.0, max(0.0, (t - ts[i]) / h))
        return ys[i] + (ys[i + 1] - ys[i]) * self.f(u)


def _pendientes_catmull(ts: np.ndarray, ys: np.ndarray) -> np.ndarray:
    m = np.zeros_like(ys)
    m[1:-1] = (ys[2:] - ys[:-2]) / np.maximum(ts[2:] - ts[:-2], 1e-9)
    m[0] = (ys[1] - ys[0]) / max(ts[1] - ts[0], 1e-9)
    m[-1] = (ys[-1] - ys[-2]) / max(ts[-1] - ts[-2], 1e-9)
    return m


def _interpoladores(claves: list[dict], metodo: str = "pchip"):
    """Un interpolador por campo continuo. `pchip` (por defecto) no sobrepasa las claves: un pie plantado con el
    mismo x en dos claves queda quieto entre ellas. `suave` es lo que hace `animar_rig` (frena en cada clave)."""
    claves = [c for c in claves if not c.get("_discreta")]
    ts = [c["t"] for c in claves]
    if len(ts) == 1:
        return {k: (lambda t, v=claves[0][k]: v) for k in ESTADO_BASE}
    if metodo == "pchip":
        return {k: PchipInterpolator(ts, [c[k] for c in claves]) for k in ESTADO_BASE}
    if metodo == "lineal":
        return {k: _Tramos(ts, [c[k] for c in claves], lambda u: u) for k in ESTADO_BASE}
    if metodo == "suave":
        return {k: _Tramos(ts, [c[k] for c in claves], lambda u: u * u * (3 - 2 * u)) for k in ESTADO_BASE}
    if metodo == "catmull":
        tsa = np.asarray(ts, float)
        out = {}
        for k in ESTADO_BASE:
            ys = np.asarray([c[k] for c in claves], float)
            out[k] = CubicHermiteSpline(tsa, ys, _pendientes_catmull(tsa, ys))
        return out
    if metodo == "akima":
        if len(ts) < 3:
            return _interpoladores(claves, "pchip")
        return {k: Akima1DInterpolator(ts, [c[k] for c in claves], method="makima") for k in ESTADO_BASE}
    if metodo.startswith("neural"):
        from . import intercalado
        modelo = metodo.split(":", 1)[1] if ":" in metodo else None
        return {k: intercalado.interpolador(ts, [c[k] for c in claves], modelo) for k in ESTADO_BASE}
    raise ValueError(f"Interpolación desconocida: {metodo!r}. Usa: {', '.join(INTERPOLACIONES)}")


def _discreto(claves: list[dict], campo: str, t: float):
    valor = claves[0][campo]
    for c in claves:
        if c["t"] <= t + 1e-9:
            valor = c[campo]
    return valor


def estados_por_cuadro(claves: list[dict], n: int, fps: int = FPS, tiempos: list[float] | None = None,
                       interpolacion: str = "pchip") -> list[dict]:
    claves = completar_claves(claves)
    inter = _interpoladores(claves, interpolacion)
    continuas = [c for c in claves if not c.get("_discreta")]
    ini, fin = continuas[0]["t"], continuas[-1]["t"]
    estados = []
    for t in (tiempos if tiempos is not None else [i / fps for i in range(n)]):
        tc = min(max(t, ini), fin)
        s = {k: float(inter[k](tc)) for k in ESTADO_BASE}
        s["t"] = t
        for k in DISCRETOS_BASE:
            s[k] = _discreto(claves, k, t)
        s["nota"] = next((c["nota"] for c in claves if abs(c["t"] - t) < 1e-6 and c["nota"]), "")
        # Movimiento secundario: las colas llegan tarde a la inclinación y la cabeza compensa un poco.
        s["cola_t"] = s["cola"] - 0.45 * float(inter["inc"](min(max(t - 0.10, ini), fin)))
        s["cab_t"] = s["cab"] - 0.30 * s["inc"]
        estados.append(s)
    return estados


def _a_pantalla(s: dict) -> dict:
    """De espalda las extremidades físicas cambian de lado en pantalla (y los giros se invierten).
    Los objetivos de pie son coordenadas del mundo: no se espejan, solo cambia qué pierna los maneja."""
    m = dict(s)
    m["bi"], m["abi"], m["rmi"] = -s["bd"], -s["abd"], -s["rmd"]
    m["bd"], m["abd"], m["rmd"] = -s["bi"], -s["abi"], -s["rmi"]
    m["man_i"], m["man_d"] = s["man_d"], s["man_i"]
    m["balon"] = {"izq": "der", "der": "izq"}.get(s["balon"])
    m["bandera"] = {"izq": "der", "der": "izq"}.get(s.get("bandera"))
    m["pix_i"], m["pix_d"] = s["pix_d"], s["pix_i"]
    m["alt_i"], m["alt_d"] = s["alt_d"], s["alt_i"]
    return m


def _a_local(mats: dict, pieza: str, xw: float, yw: float) -> tuple[float, float]:
    a, b, c, d, e, f = mats[pieza]
    det = a * d - b * c
    ox, oy = xw - e, yw - f
    return (d * ox - c * oy) / det, (-b * ox + a * oy) / det


def _objetivo_alcanzable(modelo, pose: dict, lado: str, xw: float, yw: float, pj: Personaje = KITZU) -> tuple[float, float]:
    """Acerca el objetivo del pie en x lo mínimo para que el muslo+pierna lo alcancen (en el espacio del torso)."""
    a, b, c, d, e, f = pz._matrices_mundo(modelo, pose)["torso"]
    det = a * d - b * c
    ox, oy = xw - e, yw - f
    lx, ly = (d * ox - c * oy) / det, (-b * ox + a * oy) / det
    px, py = pj.cadera_pierna[lado]
    dx, dy = lx - px, ly - py
    dxm = math.sqrt(pj.alcance * pj.alcance - dy * dy) if abs(dy) < pj.alcance else 0.0
    lx = px + max(-dxm, min(dxm, dx))
    return (a * lx + c * ly + e, b * lx + d * ly + f)


def _bajar_cadera(modelo, pose: dict, sy: float, objetivos: dict, pj: Personaje = KITZU) -> float:
    """Baja la cadera lo mínimo para que los pies plantados lleguen al suelo (inclinar el torso sube una cadera)."""
    ALCANCE = pj.alcance
    total = 0.0
    for _ in range(3):
        a, b, c, d, e, f = pz._matrices_mundo(modelo, pose)["torso"]
        det = a * d - b * c
        falta = 0.0
        for lado, (xw, yw, alt) in objetivos.items():
            if alt >= personajes.apoyo(pj):
                continue
            ox, oy = xw - e, yw - f
            lx, ly = (d * ox - c * oy) / det, (-b * ox + a * oy) / det
            dx, dy = lx - pj.cadera_pierna[lado][0], ly - pj.cadera_pierna[lado][1]
            dist = math.hypot(dx, dy)
            if dist > ALCANCE - 1.0 and dy > 1.0:
                falta = max(falta, (dist - (ALCANCE - 1.0)) * dist / dy)
        if falta < 0.3:
            break
        falta = min(falta, 60.0)
        pose["torso"]["dy"] += falta * sy
        if "colas" in pose:
            pose["colas"]["dy"] += falta * sy
        total += falta
    return total


def _expresion(tiene: dict, nombre: str) -> dict:
    """La expresión pedida o la más parecida que el personaje tenga dibujada."""
    if nombre in tiene:
        return tiene[nombre]
    if nombre not in personajes.EXPRESIONES:
        raise ValueError(f"Expresión desconocida: {nombre!r}. Usa: {', '.join(tiene) or ', '.join(personajes.EXPRESIONES)}")
    return next((tiene[e] for e in personajes.EXPRESIONES[nombre] if e in tiene), {})


def estado_a_pose(modelo, meta, s: dict) -> tuple[dict, dict]:
    """Estado físico -> (pose del rig con la IK de piernas ya horneada, info de apoyos del cuadro)."""
    pj: Personaje = meta.get("coreo", KITZU)
    OFF_X, OFF_Y = pj.off
    EJE = pj.eje_x
    s = personajes.adaptar(s, pj)
    tiene = {p.id for p in modelo.piezas}
    z_torso = modelo.por_id("torso").z
    z_cara = max(modelo.por_id(pid).z for pid in ("cabeza", "ojos", "boca") if pid in tiene)
    c = math.cos(math.radians(s["giro"]))
    sx, espalda = max(pj.sx_min, abs(c)), c < 0
    v = _a_pantalla(s) if espalda else s
    ox, oy = OFF_X + v["cx"], OFF_Y + v["cy"]
    ex = _expresion(meta.get("expresiones") or {}, v["ex"])
    pose = {
        "torso": {"dx": ox, "dy": oy, "rot": v["inc"], "sx": sx, "sy": v["sy"],
                  "variante": "espalda" if espalda else "frente"},
        "colas": {"dx": ox, "dy": oy, "rot": v["cola_t"], "sx": sx, "sy": v["sy"], "z": z_torso + 2 if espalda else (modelo.por_id("colas").z if "colas" in tiene else 0)},
        "cabeza": {"rot": v["cab_t"], "variante": "espalda" if espalda else "frente"},
        "ojos": {"visible": False} if espalda else {"visible": True, **ex.get("ojos", {})},
        "boca": {"visible": False} if espalda else {"visible": True, **ex.get("boca", {})},
        "brazo-izq": {"rot": v["bi"]}, "antebrazo-izq": {"rot": v["abi"]},
        "mano-izq": {"rot": v["rmi"], "variante": v["man_i"]},
        "brazo-der": {"rot": v["bd"]}, "antebrazo-der": {"rot": v["abd"]},
        "mano-der": {"rot": v["rmd"], "variante": v["man_d"]},
        "balon-izq": {"visible": v["balon"] == "izq"},
        "balon-der": {"visible": v["balon"] == "der"},
    }
    pose = {pid: e for pid, e in pose.items() if pid in tiene}        # cola, ojos y boca son opcionales
    con_bandera = "bandera-izq" in tiene
    if con_bandera:
        pose["bandera-izq"] = {"visible": v.get("bandera") == "izq"}
        pose["bandera-der"] = {"visible": v.get("bandera") == "der"}
    # `pose_en` hereda z del cuadro anterior si falta: se declara siempre para las piezas cuyo z cambia.
    for pid in ("brazo-izq", "antebrazo-izq", "mano-izq", "brazo-der", "antebrazo-der", "mano-der",
                "balon-izq", "balon-der") + (("bandera-izq", "bandera-der") if con_bandera else ()):
        pose[pid]["z"] = modelo.por_id(pid).z
    objetivos = {lado: (OFF_X + v[f"pix_{lado[0]}"], OFF_Y + pj.efector[lado][1] - v[f"alt_{lado[0]}"],
                        v[f"alt_{lado[0]}"]) for lado in ("izq", "der")}
    extra = _bajar_cadera(modelo, pose, v["sy"], objetivos, pj)
    # Las colas cuelgan de la cadera: si está baja mucho se recogen en vertical para no atravesar el suelo.
    if "colas" in pose:
        pose["colas"]["sy"] = v["sy"] * min(1.0, max(0.5, (pj.cola_abajo_max - pj.cola_pivote_y - v["cy"] - extra) / pj.cola_largo))
    ik = {}
    for lado, (xw, yw, _alt) in objetivos.items():
        xa, ya = _objetivo_alcanzable(modelo, pose, lado, xw, yw, pj)
        ik[f"pierna_{lado}"] = {"objetivo": [xa, ya]}
    pose = animacion.aplicar_ik_a_pose(modelo, pose, ik, cadenas=meta["cadenas_ik"])
    if espalda:
        _cuna_detras_del_torso(modelo, pose, ox + EJE, sx, pj.torso_ancho, z_torso - 2)
    mats = pz._matrices_mundo(modelo, pose)
    for lado in ("izq", "der"):    # balón alzado por encima de la barbilla: se dibuja delante de la cabeza
        if pose[f"balon-{lado}"]["visible"]:
            hx, hy = _punto(mats, f"mano-{lado}", modelo.por_id(f"mano-{lado}").anclas[f"mano_{lado}"])
            if hy < OFF_Y + v["cy"] + pj.barbilla and abs(hx - (ox + EJE)) < pj.cabeza_ancho * max(sx, 0.6):
                pose[f"balon-{lado}"]["z"] = z_cara + 2
        if con_bandera and pose[f"bandera-{lado}"]["visible"]:
            # La cinta cuelga con la gravedad: se contrarresta el giro acumulado de la mano.
            a, b = mats[f"mano-{lado}"][:2]
            pose[f"bandera-{lado}"]["rot"] = -math.degrees(math.atan2(b, a)) + 8.0 * math.sin(4.0 * s["t"])
            hx, hy = _punto(mats, f"mano-{lado}", modelo.por_id(f"mano-{lado}").anclas[f"mano_{lado}"])
            if hy < OFF_Y + v["cy"] + (pj.barbilla + 40.0):      # mano alzada: brazo, mano y cinta por delante de la cabeza
                for pid in (f"brazo-{lado}", f"antebrazo-{lado}", f"mano-{lado}"):
                    pose[pid]["z"] = z_cara + 1 + (pid == f"mano-{lado}")
                pose[f"bandera-{lado}"]["z"] = z_cara + 3
    return pose, {"objetivos": objetivos, "espalda": espalda, "sx": sx, "cy_extra": extra}


def _cuna_detras_del_torso(modelo, pose: dict, eje_x: float, sx: float, ancho: float, z: int) -> None:
    """De espalda, un brazo que cruza el pecho queda oculto por el torso (y su balón no se ve)."""
    mats = pz._matrices_mundo(modelo, pose)
    for lado in ("izq", "der"):
        mano = modelo.por_id(f"mano-{lado}").anclas[f"mano_{lado}"]
        hx, _ = _punto(mats, f"mano-{lado}", mano)
        if abs(hx - eje_x) < ancho * max(sx, 0.6):
            for pid in (f"brazo-{lado}", f"antebrazo-{lado}", f"mano-{lado}"):
                pose[pid]["z"] = z
            pose[f"balon-{lado}"]["visible"] = False


def _punto(mats: dict, pieza: str, punto) -> tuple[float, float]:
    a, b, c, d, e, f = mats[pieza]
    return (a * punto[0] + c * punto[1] + e, b * punto[0] + d * punto[1] + f)


def punto_mundo(modelo, pose: dict, pieza: str, punto) -> tuple[float, float]:
    return _punto(pz._matrices_mundo(modelo, pose), pieza, punto)


# ====================================================================== vocabulario de poses y ayudantes
CUNA = dict(bi=-22, abi=-120, bd=22, abd=120, man_i="agarra", man_d="agarra")
ALAS = dict(bi=78, abi=6, bd=-78, abd=-6)
LLEVA = {
    "izq": dict(bi=-22, abi=-118, man_i="agarra", balon="izq"),
    "der": dict(bd=22, abd=118, man_d="agarra", balon="der"),
}
ARR_I, ABA_I = dict(bi=-26, abi=-100), dict(bi=16, abi=-14)
ARR_D, ABA_D = dict(bd=26, abd=100), dict(bd=-16, abd=14)
# Estilos de braceo: (brazo adelantado izq, atrasado izq, adelantado der, atrasado der).
BRACEO = {
    "trote": (ARR_I, ABA_I, ARR_D, ABA_D),
    "caminar": (dict(bi=-8, abi=-42), dict(bi=12, abi=-8), dict(bd=8, abd=42), dict(bd=-12, abd=8)),
    "sprint": (dict(bi=-34, abi=-112), dict(bi=26, abi=-22), dict(bd=34, abd=112), dict(bd=-26, abd=22)),
}


def _brazos_trote(pie_aire: str, lleva: str | None, estilo: str = "trote") -> dict:
    arr_i, aba_i, arr_d, aba_d = BRACEO[estilo]
    izq = arr_i if pie_aire == "der" else aba_i
    der = arr_d if pie_aire == "izq" else aba_d
    out = {"man_i": "puno", "man_d": "puno"} if estilo != "caminar" else {"man_i": "abierta", "man_d": "abierta"}
    if lleva != "izq":
        out.update(izq)
    if lleva != "der":
        out.update(der)
    if lleva:
        out.update(LLEVA[lleva])
    return out


def _prom(a: dict, b: dict) -> dict:
    return {k: (a[k] + b[k]) / 2 for k in a if k in b and isinstance(a[k], (int, float))}


def trote(t0: float, n: int, T: float = 0.28, x0: tuple[float, float] = (266.0, 374.0), cx=None, inc=None,
          primer_pie: str = "izq", lleva: str | None = None, cy_c: float = 18.0, cy_a: float = 8.0,
          alt: float = 46.0, ancho: float = 54.0, brazos: bool = True, espalda: bool = False,
          estilo: str = "trote") -> list[dict]:
    """n pasos de T s. Un pie siempre queda plantado (sin patinar) mientras el otro sube y baja.
    Los pies aterrizan a `ancho` px del eje del cuerpo (en coordenadas del mundo; con `espalda` el pie
    izquierdo físico cae a la derecha de pantalla); los brazos bombean alternados (o abrazan el balón).
    `estilo` del braceo: trote | caminar | sprint."""
    cx = cx or (lambda t: 0.0)
    inc = inc or (lambda t: 0.0)
    pos = {"izq": x0[0], "der": x0[1]}
    sig, otro = ({"izq": 1.0, "der": -1.0} if espalda else {"izq": -1.0, "der": 1.0}), {"izq": "der", "der": "izq"}
    claves = []
    for k in range(n):
        t = t0 + k * T
        W = primer_pie if k % 2 == 0 else otro[primer_pie]
        S = otro[W]
        aterriza = 320.0 + cx(t + T) + sig[W] * ancho
        a_k = _brazos_trote(W, lleva, estilo)
        a_n = _brazos_trote(otro[W], lleva, estilo)
        c0 = dict(t=t, cx=cx(t), inc=inc(t), cy=cy_c, pix_i=pos["izq"], pix_d=pos["der"], alt_i=0.0, alt_d=0.0)
        c1 = dict(t=t + T / 2, cx=cx(t + T / 2), inc=inc(t + T / 2), cy=cy_a,
                  **{f"pix_{W[0]}": (pos[W] + aterriza) / 2, f"alt_{W[0]}": alt, f"pix_{S[0]}": pos[S], f"alt_{S[0]}": 0.0})
        if brazos:
            c0.update(a_k)
            c1.update(_prom(a_k, a_n))
        claves += [c0, c1]
        pos[W] = aterriza
    t = t0 + n * T
    fin = dict(t=t, cx=cx(t), inc=inc(t), cy=cy_c, pix_i=pos["izq"], pix_d=pos["der"], alt_i=0.0, alt_d=0.0)
    if brazos:
        fin.update(_brazos_trote(primer_pie if n % 2 == 0 else otro[primer_pie], lleva, estilo))
    claves.append(fin)
    return claves


def paso(lado: str, t_a: float, t_b: float, x_ant: float, x_nuevo: float, alt: float = 18.0) -> list[dict]:
    """Un pie se levanta en t_a y se vuelve a plantar en t_b en otro sitio (cambio de apoyo sin patinar)."""
    p, a = f"pix_{lado[0]}", f"alt_{lado[0]}"
    return [{"t": t_a, p: x_ant, a: 0.0}, {"t": (t_a + t_b) / 2, p: (x_ant + x_nuevo) / 2, a: alt},
            {"t": t_b, p: x_nuevo, a: 0.0}]


def pies_finales(claves: list[dict]) -> tuple[float, float]:
    ult = completar_claves(claves)[-1]
    return ult["pix_i"], ult["pix_d"]


# ====================================================================== biblioteca: esquives (referencias/movimientos)
def claves_dip() -> list[dict]:
    k = trote(0.0, 2, T=0.30, lleva="der", inc=lambda t: -3.0, primer_pie="izq")
    k[0].update(ex="determinada", nota="trote de aproximacion con el balon (ref #1-#3)")
    k += [
        dict(t=0.85, cy=22, inc=-7, cab=4, bi=26, abi=-30, nota="los hombros giran hacia el lado del quiebre (ref #6)"),
        dict(t=1.00, cy=32, inc=-4, bi=20, abi=-6, bd=-30, abd=10, nota="se carga para el salto lateral"),
        dict(t=1.10, cy=6, inc=0, alt_i=34, alt_d=34, pix_i=236, pix_d=404, bi=60, abi=6, bd=-62, abd=-6, nota="vuelo corto"),
        dict(t=1.20, cy=72, inc=4, alt_i=0, alt_d=0, pix_i=205, pix_d=435, bi=72, abi=8, bd=-72, abd=-8,
             nota="aterriza ancho con los brazos abiertos (ref #7)"),
        dict(t=1.40, cy=140, sy=0.92, inc=-14, bi=62, abi=8, bd=-150, abd=-10, ex="grito",
             nota="dip maximo con el balon arriba (ref #8)"),
        dict(t=1.60, cy=150, sy=0.90, inc=-18, bi=36, abi=22, bd=-38, abd=-8, ex="determinada",
             nota="sostiene abajo, balon bajo (ref #9)"),
        dict(t=1.80, cy=100, sy=0.97, inc=-10, bi=20, abi=-30, bd=20, abd=116, nota="empuje para salir (inferido)"),
    ]
    k += paso("izq", 1.76, 1.94, 205.0, 250.0, 24) + paso("der", 1.82, 2.0, 435.0, 390.0, 24)
    k += trote(2.0, 2, T=0.17, x0=(250.0, 390.0), cx=lambda t: -60 * min(max(t - 1.8, 0.0), 0.55),
               inc=lambda t: -11.0, lleva="der", primer_pie="izq", cy_c=24, alt=40)
    return k


def claves_hip_flip() -> list[dict]:
    k = trote(0.0, 1, T=0.25, primer_pie="izq")
    k[0].update(ex="determinada", nota="trote de aproximacion (ref #1-#2)")
    k += [
        dict(t=0.33, cy=44, bi=20, abi=-10, bd=-20, abd=10, man_i="abierta", man_d="abierta", nota="se carga para saltar"),
        dict(t=0.45, cy=-40, alt_i=40, alt_d=40, sy=1.03, bi=120, abi=6, bd=-120, abd=-6, ex="sorpresa",
             nota="despegue (ref #3)"),
        dict(t=0.58, cy=-78, alt_i=88, alt_d=88, sy=1.05, bi=158, abi=4, bd=-158, abd=-4, ex="feliz",
             balon="der", man_d="agarra", man_i="agarra", nota="pico: recibe el balon con los brazos arriba (ref #4)"),
        dict(t=0.75, cy=40, alt_i=0, alt_d=0, sy=1.0, pix_i=250, pix_d=374, bi=30, abi=-70, bd=-105, abd=-85,
             ex="determinada", nota="aterriza: balon junto al hombro (ref #5)"),
        dict(t=0.95, cy=22, nota="balon en cuna al pecho (ref #6)", **CUNA),
        dict(t=1.15, cy=36, inc=6, nota="flexiona rodillas con el balon (ref #7-#8)"),
        dict(t=1.22, pix_i=250, alt_i=3.0),
        dict(t=1.35, cx=54, cy=42, inc=4, giro=12, pix_i=360, alt_i=10, bd=20, abd=62, bi=78, abi=6,
             nota="carga el peso en el pie der.; brazo libre abierto (ref #9)"),
        dict(t=1.55, cy=50, inc=-8, giro=55, nota="la cadera gira (ref #10)"),
        dict(t=1.75, cy=56, inc=-4, giro=120, nota="de espalda: la cadera sigue girando (ref #11)"),
        dict(t=1.95, cy=46, inc=0, giro=190, nota="espalda a la camara (ref #12)"),
        dict(t=2.15, cy=36, giro=285, nota="completa el giro"),
        dict(t=2.35, cy=28, inc=4, giro=360, nota="de frente otra vez, balon a la cadera (ref #13)"),
        dict(t=2.60, cx=0, cy=20, pix_i=266, alt_i=0, ex="feliz", bi=40, abi=6, bd=-100, abd=-62,
             nota="se asienta y muestra el balon"),
    ]
    return k


def claves_dip_spin() -> list[dict]:
    k = [
        dict(t=0.0, cx=-26, cy=28, inc=5, pix_i=222, pix_d=366, bi=40, abi=6, bd=14, abd=52, man_d="agarra",
             balon="der", ex="seria", nota="apoyo ancho, balon al costado (ref #1)"),
        dict(t=0.22, cx=-6, cy=22, inc=0, pix_i=240, alt_i=26, nota="cambia el peso; el pie izq. se adelanta (ref #2)"),
        dict(t=0.38, cx=14, cy=6, alt_i=30, alt_d=30, pix_i=262, pix_d=380, ex="determinada", nota="salto corto (ref #3)"),
        dict(t=0.55, cx=54, cy=28, inc=9, alt_i=52, alt_d=0, pix_i=330, pix_d=374,
             nota="cae sobre el pie de apoyo der.; el otro queda atras (ref #4-#5)"),
        dict(t=0.78, cy=80, inc=4, alt_i=8, pix_i=360, bi=25, abi=20, nota="empieza el dip sobre el pie de apoyo"),
        dict(t=0.95, cy=140, giro=35, nota="dip profundo, el giro arranca (ref #6)"),
        dict(t=1.15, cy=150, giro=130, nota="giro bajo, de espalda (ref #7-#8)"),
        dict(t=1.35, cy=125, giro=235, nota="sigue girando y se levanta (ref #8)"),
        dict(t=1.50, cy=85, giro=320, nota="casi de frente"),
        dict(t=1.62, cy=62, giro=360, inc=-8, alt_i=0, nota="de frente: empuja para salir (ref #9)"),
    ]
    k += trote(1.75, 3, T=0.19, x0=(360.0, 374.0), primer_pie="izq", lleva="der", inc=lambda t: -14.0,
               cx=lambda t: 54 - 99 * min(max((t - 1.62) / 0.58, 0.0), 1.0), cy_c=26, alt=40)
    return k


def claves_cut_back() -> list[dict]:
    k = trote(0.0, 2, T=0.22, x0=(226.0, 334.0), lleva="der",
              cx=lambda t: -40 + 50 * min(t / 0.44, 1.0), inc=lambda t: -2.0, primer_pie="izq")
    k[0].update(ex="determinada", nota="trote de aproximacion con el balon (ref #1-#2)")
    fi, fd = pies_finales(k)
    k += [
        dict(t=0.52, cy=24, ex="determinada", nota="frena con los brazos abiertos (ref #3)", **ALAS),
        dict(t=0.64, cy=16, alt_d=34, inc=-6, bi=60, abi=-10, bd=-105, abd=-85, man_d="agarra", balon="der",
             nota="balon al hombro, un pie atras en el aire (ref #4)"),
        dict(t=0.76, cy=26, alt_d=0, pix_d=fd, inc=-2, ex="seria", nota="set: balon al pecho (ref #5)", **CUNA),
    ]
    k += paso("izq", 0.84, 0.98, fi, 240.0, 16) + paso("der", 0.88, 1.02, fd, 390.0, 16)
    k += [
        dict(t=1.00, cy=44, inc=-6, ex="determinada", bi=64, abi=-28, man_i="abierta", bd=22, abd=118,
             nota="frena: peso atras, mano libre al frente (ref #6)"),
        dict(t=1.20, cy=96, sy=0.94, inc=12, ex="grito", bi=30, abi=10, bd=10, abd=30,
             nota="plantada profunda para cortar (ref #7)"),
        dict(t=1.40, cx=70, cy=90, sy=1.0, inc=-4, giro=25, pix_i=330, alt_i=14, bi=60, abi=8, bd=-130, abd=-30,
             nota="el peso pasa al pie der., la cadera empieza a girar (ref #8)"),
        dict(t=1.58, cx=70, cy=70, inc=-12, giro=80, alt_i=16, alt_d=16, nota="salto de giro: los dos pies en el aire (ref #9)"),
        dict(t=1.78, cx=58, cy=40, inc=-14, giro=150, alt_i=24, alt_d=24, pix_i=380, pix_d=350,
             nota="en el aire, casi de espalda (ref #10)"),
        dict(t=1.95, cx=45, cy=30, inc=-12, giro=180, alt_i=0, alt_d=0, pix_i=419, pix_d=311, ex="determinada",
             nota="cae de espalda: corta al lado contrario (ref #11)"),
    ]
    k += trote(1.95, 2, T=0.2, x0=(419.0, 311.0), cx=lambda t: 45 - 190 * (t - 1.95), inc=lambda t: -12.0,
               primer_pie="izq", lleva="der", cy_c=24, alt=44, espalda=True)
    return k


def claves_s() -> list[dict]:
    k = [
        dict(t=0.0, cy=40, pix_i=250, pix_d=390, bi=-24, abi=-105, bd=-40, abd=-70, man_i="abierta", man_d="abierta",
             ex="determinada", nota="postura de espera con las manos arriba (ref #1)"),
        dict(t=0.25, cy=48, balon="der", man_d="agarra", nota="el balon llega a la mano (ref #2: estaba al hombro)"),
        dict(t=0.33, cy=52, inc=3, nota="balon al pecho con ambas manos, rodillas mas flexionadas (ref #3)", **CUNA),
    ]
    cxs = lambda t: 90 * math.sin(2 * math.pi * (t - 0.5) / 1.4) if 0.5 <= t <= 1.9 else 0.0  # noqa: E731
    inc = lambda t: 0.05 * (cxs(t + 0.02) - cxs(t - 0.02)) / 0.04  # noqa: E731
    k += trote(0.5, 5, T=0.28, x0=(250.0, 390.0), cx=cxs, inc=inc, lleva="der", primer_pie="izq", cy_c=26)
    return k


def claves_spin() -> list[dict]:
    k = trote(0.0, 2, T=0.25, lleva="der", primer_pie="izq", cy_c=20)
    k[0].update(ex="determinada", nota="aproximacion corriendo con el balon (ref #1-#3)")
    k += [
        dict(t=0.55, cx=54, cy=34, inc=6, pix_i=360, alt_i=10, giro=0, bi=80, abi=6,
             nota="planta el pie der. y abre el brazo libre (ref #4)"),
        dict(t=0.65, giro=40, nota="empieza el giro"),
        dict(t=0.78, cy=40, giro=120, nota="de espalda (ref #5)"),
        dict(t=0.92, giro=215, nota="sigue el giro"),
        dict(t=1.06, giro=310, nota="casi de frente"),
        dict(t=1.18, cy=26, giro=360, inc=-6, bd=-138, abd=-35, ex="grito",
             nota="de frente: sale con el balon en alto (ref #7)"),
    ]
    k += trote(1.35, 3, T=0.2, x0=(360.0, 374.0), cx=lambda t: 54 - 70 * min(max((t - 1.18) / 0.6, 0.0), 1.0),
               inc=lambda t: -8.0, primer_pie="izq", brazos=False, cy_c=24, alt=40)
    return k


# ====================================================================== biblioteca: acciones de juego
def claves_reposo() -> list[dict]:
    return [
        dict(t=0.0, cy=4, ex="alegre", nota="respira: cadera arriba", **POSES_BRAZOS["reposo"]),
        dict(t=0.667, cy=10, sy=0.985, cab=2, bi=9, abi=-10, bd=-9, abd=10, nota="exhala: baja la cadera"),
        dict(t=0.9, ex="parpadeo"),
        dict(t=1.0, ex="alegre"),
        dict(t=1.333, cy=4, sy=1.0, cab=0, bi=6, abi=-6, bd=-6, abd=6),
    ]


def claves_caminar() -> list[dict]:
    k = trote(0.0, 2, T=0.5, alt=22, cy_c=8, cy_a=0, estilo="caminar")
    k[0].update(ex="alegre", nota="ciclo de caminata hacia la cámara (2 pasos)")
    return k


def claves_trotar() -> list[dict]:
    k = trote(0.0, 2, T=1 / 3, alt=40, cy_c=16, cy_a=5)
    k[0].update(ex="alegre", nota="ciclo de trote (2 pasos)")
    return k


def _balanceo(T: float, amp: float = 3.0):
    return lambda t: amp * math.sin(math.pi * t / T)


def claves_correr() -> list[dict]:
    k = trote(0.0, 2, T=0.25, alt=58, cy_c=26, cy_a=0, ancho=50, inc=_balanceo(0.25), estilo="sprint")
    k[0].update(ex="determinada", sy=0.97, nota="ciclo de carrera (2 zancadas, cuerpo se mece hacia el pie de apoyo)")
    return k


def claves_correr_balon() -> list[dict]:
    k = trote(0.0, 2, T=0.25, alt=54, cy_c=24, cy_a=2, ancho=50, inc=_balanceo(0.25, 2.5), lleva="der",
              estilo="sprint")
    k[0].update(ex="determinada", sy=0.97, nota="carrera con el balón abrazado en el brazo derecho")
    return k


def claves_saltar() -> list[dict]:
    return [
        dict(t=0.0, cy=4, ex="alegre", nota="de pie", **POSES_BRAZOS["reposo"]),
        dict(t=0.25, cy=58, sy=0.95, bi=26, abi=-16, bd=-26, abd=16, ex="determinada",
             nota="anticipación: se agacha y lleva los brazos atrás"),
        dict(t=0.42, cy=-34, sy=1.04, alt_i=34, alt_d=34, bi=122, abi=12, bd=-122, abd=-12, ex="feliz",
             nota="despegue: brazos arriba"),
        dict(t=0.58, cy=-88, sy=1.05, alt_i=92, alt_d=92, bi=152, abi=6, bd=-152, abd=-6, nota="ápice"),
        dict(t=0.75, cy=-40, sy=1.02, alt_i=36, alt_d=36, bi=112, abi=10, bd=-112, abd=-10, nota="cae"),
        dict(t=0.88, cy=56, sy=0.94, alt_i=0, alt_d=0, bi=62, abi=8, bd=-62, abd=-8, ex="determinada",
             nota="aterriza: amortigua con las rodillas"),
        dict(t=1.06, cy=18, sy=1.0, bi=24, abi=-8, bd=-24, abd=8, ex="feliz", nota="se levanta"),
        dict(t=1.333, cy=4, ex="alegre", nota="de pie", **POSES_BRAZOS["reposo"]),
    ]


def claves_celebrar() -> list[dict]:
    abajo = dict(bi=40, abi=-72, bd=-40, abd=72, man_i="puno", man_d="puno")
    return [
        dict(t=0.0, cy=26, ex="feliz", nota="rebote abajo, puños a la cadera", **abajo),
        dict(t=0.25, cy=-34, alt_i=34, alt_d=34, bd=-150, abd=-14, bi=26, abi=-50, ex="grito",
             nota="salta y golpea el aire con el puño derecho"),
        dict(t=0.5, cy=26, alt_i=0, alt_d=0, ex="feliz", nota="cae", **abajo),
        dict(t=0.75, cy=-34, alt_i=34, alt_d=34, bi=150, abi=14, bd=-26, abd=50, ex="grito",
             nota="otro salto con el puño izquierdo"),
        dict(t=1.0, cy=26, alt_i=0, alt_d=0, ex="feliz", nota="cae (cierra el ciclo)", **abajo),
    ]


def claves_lanzar() -> list[dict]:
    k = [
        dict(t=0.0, cy=24, pix_i=252, pix_d=388, ex="seria", balon="der", nota="set: balón al pecho", **CUNA),
        dict(t=0.12, cy=26, inc=-3, bi=10, abi=-60, man_d="agarra", nota="sube el balón junto al hombro",
             **mano_en("der", 404, 330)),
        dict(t=0.25, cy=28, inc=-6, cab=6, bd=-112, abd=-44, man_d="agarra", bi=50, abi=-10, man_i="senala",
             ex="determinada", nota="arma el brazo: balón atrás de la cabeza, la otra mano apunta"),
        dict(t=0.42, cy=34, inc=-11, bd=-136, abd=-58, nota="carga máxima; da el paso con el pie izquierdo"),
        dict(t=0.55, cy=30, inc=2, bd=-80, abd=-24, ex="grito", nota="suelta el balón por encima del hombro"),
        dict(t=0.56, balon=None, man_d="abierta"),
        dict(t=0.72, cy=44, inc=10, bd=14, abd=44, bi=26, abi=-30, man_i="puno", nota="acompaña: el brazo cruza el cuerpo"),
        dict(t=1.05, cy=18, inc=0, cab=0, bd=-10, abd=12, bi=14, abi=-12, man_i="abierta", ex="feliz",
             nota="se recupera"),
        dict(t=1.5, cy=10, nota="mira el pase", **POSES_BRAZOS["reposo"]),
    ]
    k += paso("izq", 0.25, 0.42, 252.0, 236.0, 16) + paso("der", 0.68, 0.98, 388.0, 376.0, 16)
    return k


def claves_atrapar() -> list[dict]:
    return [
        dict(t=0.0, cy=34, pix_i=248, pix_d=392, ex="determinada", nota="listo: rodillas flexionadas, manos al pecho",
             **POSES_BRAZOS["listo"]),
        dict(t=0.3, cy=22, sy=1.02, ex="sorpresa", nota="sube las manos frente a la cara (diamante)",
             **POSES_BRAZOS["diamante"]),
        dict(t=0.42, cy=30, man_i="agarra", man_d="agarra", balon="der", nota="atrapa con las dos manos",
             **manos_en((298, 326), (342, 326))),
        dict(t=0.62, cy=40, sy=1.0, ex="determinada", nota="lleva el balón al pecho", **CUNA),
        dict(t=0.9, cy=30, inc=-3, nota="lo asegura bajo el brazo", **LLEVA["der"], bi=16, abi=-14),
        dict(t=1.25, cy=22, inc=0, ex="feliz", nota="listo para correr"),
    ]


def claves_jump_ball() -> list[dict]:
    k = trote(0.0, 1, T=0.25, primer_pie="izq")
    k[0].update(ex="determinada", nota="aproximación (ref jump_ball)")
    k += [
        dict(t=0.33, cy=48, sy=0.96, bi=22, abi=-12, bd=-22, abd=12, man_i="abierta", man_d="abierta",
             nota="se carga para saltar"),
        dict(t=0.47, cy=-44, sy=1.04, alt_i=44, alt_d=44, bi=126, abi=8, bd=-126, abd=-8, ex="sorpresa",
             nota="despegue con los brazos arriba"),
        dict(t=0.62, cy=-90, sy=1.05, alt_i=96, alt_d=96, bi=164, abi=10, bd=-164, abd=-10, nota="ápice: alcanza el balón"),
        dict(t=0.67, balon="der", man_i="agarra", man_d="agarra", ex="determinada"),
        dict(t=0.82, cy=-30, alt_i=40, alt_d=40, sy=1.02, nota="baja el balón frente a la cara con las dos manos",
             **manos_en((298, 300), (342, 300))),
        dict(t=0.97, cy=56, sy=0.95, alt_i=0, alt_d=0, pix_i=254, pix_d=386, inc=6, nota="aterriza ancho",
             **CUNA),
        dict(t=1.17, cy=44, giro=-40, inc=-6, nota="gira la cadera para proteger el balón del defensor"),
        dict(t=1.37, cy=34, giro=-50, nota="se cubre con el hombro"),
        dict(t=1.6, cy=24, giro=0, inc=0, ex="feliz", nota="de frente con el balón asegurado", **LLEVA["der"],
             bi=20, abi=-16),
        dict(t=1.83, cy=16),
    ]
    return k


def claves_quitar_bandera() -> list[dict]:
    k = [
        dict(t=0.0, cy=46, pix_i=236, pix_d=404, inc=0, bi=40, abi=-22, bd=-40, abd=22, ex="determinada",
             nota="postura defensiva: apoyo ancho, brazos listos"),
    ]
    k += paso("der", 0.08, 0.24, 404.0, 430.0, 18) + paso("izq", 0.2, 0.36, 236.0, 262.0, 18)
    k += [
        dict(t=0.36, cx=26, cy=48, nota="desliza hacia la derecha siguiendo al corredor"),
        dict(t=0.56, cx=48, cy=96, sy=0.95, inc=12, bd=-22, abd=-8, bi=56, abi=-6, ex="grito",
             nota="se lanza: brazo derecho abajo hacia la cadera del corredor"),
        dict(t=0.68, man_d="agarra", bandera="der", nota="arranca la bandera"),
        dict(t=0.9, cx=36, cy=40, sy=1.0, inc=0, bd=-118, abd=-14, bi=30, abi=-30, ex="feliz",
             nota="se levanta mostrando la bandera"),
        dict(t=1.25, cx=30, cy=24, bd=-132, abd=-10, nota="la presume en alto"),
        dict(t=1.75, cx=30, cy=20),
    ]
    k += paso("der", 0.4, 0.56, 430.0, 450.0, 22) + paso("der", 1.0, 1.25, 450.0, 404.0, 18)
    return k


# ====================================================================== catálogo
@dataclass
class Movimiento:
    nombre: str
    claves: Callable[[], list[dict]]
    cuadros: int
    titulo: str
    categoria: str
    bucle: bool = False
    referencia: str = ""          # carpeta en referencias/ de donde sale el ritmo
    descripcion: str = ""

    @property
    def duracion(self) -> float:
        return self.cuadros / FPS


def _ref(cat: str, nombre: str) -> str:
    return f"referencias/{cat}/{nombre}"


MOVIMIENTOS: dict[str, Movimiento] = {m.nombre: m for m in [
    Movimiento("mov_dip", claves_dip, 28, "dip", "esquive", referencia=_ref("movimientos", "mov_dip")),
    Movimiento("mov_hip_flip", claves_hip_flip, 34, "hip flip", "esquive", referencia=_ref("movimientos", "mov_hip_flip")),
    Movimiento("mov_dip_spin", claves_dip_spin, 28, "dip y spin", "esquive", referencia=_ref("movimientos", "mov_dip_spin")),
    Movimiento("mov_cut_back", claves_cut_back, 29, "cut back", "esquive", referencia=_ref("movimientos", "mov_cut_back")),
    Movimiento("mov_s", claves_s, 24, "corte en S", "esquive", referencia=_ref("movimientos", "mov_s")),
    Movimiento("mov_spin", claves_spin, 24, "spin", "esquive", referencia=_ref("movimientos", "mov_spin")),
    Movimiento("reposo", claves_reposo, 16, "reposo (respira y parpadea)", "basico", bucle=True),
    Movimiento("caminar", claves_caminar, 12, "caminar", "carrera", bucle=True),
    Movimiento("trotar", claves_trotar, 8, "trotar", "carrera", bucle=True),
    Movimiento("correr", claves_correr, 6, "correr", "carrera", bucle=True, referencia=_ref("torneo", "carrera_abierta")),
    Movimiento("correr_balon", claves_correr_balon, 6, "correr con el balón", "carrera", bucle=True,
               referencia=_ref("torneo", "carrera_bandera")),
    Movimiento("saltar", claves_saltar, 17, "saltar", "salto"),
    Movimiento("celebrar", claves_celebrar, 12, "celebrar (saltos con puño)", "festejo", bucle=True,
               referencia=_ref("torneo", "celebracion_equipo")),
    Movimiento("lanzar", claves_lanzar, 19, "lanzar un pase", "pase"),
    Movimiento("atrapar", claves_atrapar, 16, "atrapar un pase", "recepcion", referencia=_ref("torneo", "atrapada_trex")),
    Movimiento("jump_ball", claves_jump_ball, 23, "jump ball (atrapa en el aire y protege)", "recepcion",
               referencia=_ref("jump_ball", "jump_ball")),
    Movimiento("quitar_bandera", claves_quitar_bandera, 22, "quitar la bandera", "defensa",
               referencia=_ref("jugadas", "jugada_07_flag_pull")),
]}

# Jugadas: secuencias de movimientos de la biblioteca (se encadenan con pasos de reacomodo).
SECUENCIAS: dict[str, dict] = {
    "touchdown": {"partes": [{"usar": "correr_balon", "repetir": 3}, "celebrar"], "titulo": "carrera y anotación",
                  "referencia": _ref("jugadas", "jugada_09_td")},
    "ruta_atrapada": {"partes": [{"usar": "trotar", "repetir": 2}, "atrapar", {"usar": "correr_balon", "repetir": 2}],
                      "titulo": "ruta, atrapada y carrera", "referencia": _ref("torneo", "ruta_carrera")},
    "defensa": {"partes": [{"usar": "correr", "repetir": 2}, "quitar_bandera"], "titulo": "persecución y quita de bandera",
                "referencia": _ref("jugadas", "jugada_10_flag_pull")},
    "pase_completo": {"partes": ["reposo", "lanzar", "celebrar"], "titulo": "pase y festejo",
                      "referencia": _ref("jugadas", "jugada_02_ruta")},
}

# Nombres de acción en lenguaje natural y de los clips de referencias/ -> movimiento o secuencia.
ALIAS = {
    "esquivar": "mov_dip", "dip": "mov_dip", "hip_flip": "mov_hip_flip", "dip_spin": "mov_dip_spin",
    "cut_back": "mov_cut_back", "corte_s": "mov_s", "spin": "mov_spin", "girar": "mov_spin",
    "idle": "reposo", "parado": "reposo", "correr_con_balon": "correr_balon", "pase": "lanzar", "recibir": "atrapar",
    "festejar": "celebrar", "quitar_flag": "quitar_bandera", "flag_pull": "quitar_bandera", "anotar": "touchdown",
    "jump_ball_wide": "jump_ball", "jump_ball_cierre": "jump_ball", "atrapada_trex": "atrapar",
    "carrera_bandera": "correr_balon", "ruta_carrera": "ruta_atrapada", "carrera_abierta": "correr",
    "celebracion_equipo": "celebrar", "jugada_01_sorteo": "reposo", "jugada_02_ruta": "pase_completo",
    "jugada_03_ruta": "pase_completo", "jugada_04_atrapada": "ruta_atrapada", "jugada_05_carrera_td": "touchdown",
    "jugada_06_ruta": "ruta_atrapada", "jugada_07_flag_pull": "defensa", "jugada_08_atrapada": "ruta_atrapada",
    "jugada_09_td": "touchdown", "jugada_10_flag_pull": "defensa", "jugada_11_carrera": "correr_balon",
    "jugada_12_td": "touchdown", "jugada_13_cierre": "celebrar",
}


def resolver(accion: str) -> str:
    a = accion.strip().lower().replace("-", "_").replace(" ", "_")
    a = ALIAS.get(a, a)
    if a not in MOVIMIENTOS and a not in SECUENCIAS:
        raise ValueError(f"Acción desconocida: {accion!r}. Usa una de: {', '.join(list(MOVIMIENTOS) + list(SECUENCIAS))} "
                         f"(o un alias: {', '.join(sorted(ALIAS))}), o --claves archivo.json")
    return a


def listar() -> list[dict]:
    out = [{"nombre": m.nombre, "titulo": m.titulo, "categoria": m.categoria, "cuadros": m.cuadros,
            "duracion": round(m.duracion, 3), "bucle": m.bucle, "referencia": m.referencia} for m in MOVIMIENTOS.values()]
    out += [{"nombre": n, "titulo": s["titulo"], "categoria": "jugada", "partes": s["partes"],
             "referencia": s.get("referencia", "")} for n, s in SECUENCIAS.items()]
    return out


# ====================================================================== encadenar y JSON
CONTINUOS_X = ("cx", "pix_i", "pix_d")


def _desplazar(claves: list[dict], dt: float, dgiro: float = 0.0) -> list[dict]:
    out = []
    for c in claves:
        c = dict(c)
        c["t"] = round(c["t"] + dt, 4)
        if dgiro:
            c["giro"] = c["giro"] + dgiro
        out.append(c)
    return out


def _parte(p) -> tuple[list[dict], float, bool]:
    """Una parte de una secuencia -> (claves completas, duración, es_bucle)."""
    if isinstance(p, str):
        p = {"usar": p}
    nombre = resolver(p["usar"])
    if nombre in SECUENCIAS:
        claves, dur = encadenar(SECUENCIAS[nombre]["partes"])
        return claves, dur, False
    m = MOVIMIENTOS[nombre]
    base = completar_claves(m.claves())
    rep = max(1, int(p.get("repetir", 1)))
    if rep == 1:
        return base, m.duracion, m.bucle
    if not m.bucle:
        raise ValueError(f"{nombre} no es un ciclo: no se puede repetir")
    claves = []
    for i in range(rep):
        claves += _desplazar(base, i * m.duracion)
    return claves, rep * m.duracion, True


def _reacomodo(fin: dict, ini: dict, t0: float) -> tuple[list[dict], float]:
    """Pasos para que los pies pasen de donde terminó una parte a donde empieza la siguiente (sin patinar)."""
    mover = [lado for lado in ("izq", "der") if abs(fin[f"pix_{lado[0]}"] - ini[f"pix_{lado[0]}"]) > 2.0]
    if not mover:
        return [], 0.17
    claves, dur = [], 0.12 + 0.12 * len(mover)
    for i, lado in enumerate(mover):
        a = t0 + i * 0.12
        claves += paso(lado, a, a + 0.12, fin[f"pix_{lado[0]}"], ini[f"pix_{lado[0]}"], 18.0)
    return claves, dur


def encadenar(partes: list) -> tuple[list[dict], float]:
    """Une movimientos de la biblioteca en una sola lista de claves completas. Cada parte vuelve al centro del
    lienzo (sprites en el sitio) y entre partes hay 2-3 cuadros de reacomodo: los campos continuos se mezclan
    y los pies que no coinciden dan un paso; los giros completos se acumulan para no desenrollarse."""
    claves: list[dict] = []
    t = 0.0
    for p in partes:
        cl, dur, _bucle = _parte(p)
        if claves:
            fin, ini = claves[-1], cl[0]
            igual = all(abs(fin[k] - ini[k]) < 1e-6 for k in ESTADO_BASE if k != "giro") and all(
                fin[k] == ini[k] for k in DISCRETOS_BASE)
            dgiro = 360.0 * round(fin["giro"] / 360.0)
            if igual:
                cl = _desplazar(cl, t, dgiro)[1:]
                hueco = 0.0
            else:
                pasos, hueco = _reacomodo(fin, ini, t)
                claves = completar_claves(claves + pasos) if pasos else claves
                cl = _desplazar(cl, t + hueco, dgiro)
            t += hueco
        else:
            cl = _desplazar(cl, 0.0)
        claves += cl
        t += dur
    return completar_claves(claves), t


def _macro(c: dict) -> list[dict]:
    """Claves de un JSON: claves normales, o macros {"trote": {...}}, {"paso": {...}}, {"usar": "mov", "desde": t}."""
    if "trote" in c:
        kw = dict(c["trote"])
        for campo in ("cx", "inc"):
            if campo in kw and not callable(kw[campo]):
                v = kw[campo]
                if isinstance(v, (int, float)):
                    kw[campo] = (lambda val: (lambda t: float(val)))(v)
                else:                             # [[t, valor], ...] lineal por tramos
                    ts, vs = zip(*v)
                    kw[campo] = (lambda ts, vs: (lambda t: float(np.interp(t, ts, vs))))(ts, vs)
        if "x0" in kw:
            kw["x0"] = tuple(kw["x0"])
        return trote(**kw)
    if "paso" in c:
        return paso(**c["paso"])
    if "usar" in c:
        nombre = resolver(c["usar"])
        base = MOVIMIENTOS[nombre].claves() if nombre in MOVIMIENTOS else encadenar(SECUENCIAS[nombre]["partes"])[0]
        return _desplazar(base, float(c.get("desde", 0.0)))
    return [c]


def spec_desde_json(spec: dict | str | Path) -> dict:
    """Normaliza un JSON de movimiento: {"nombre", "claves": [...]} o {"nombre", "secuencia": [...]};
    opcionales "cuadros", "fps", "bucle", "interpolacion", "personaje"."""
    if isinstance(spec, (str, Path)):
        s = str(spec).strip()
        spec = json.loads(s) if s[:1] in "{[" else json.loads(Path(s).read_text(encoding="utf-8-sig"))
    if isinstance(spec, list):
        spec = {"claves": spec}
    fps = int(spec.get("fps", FPS))
    if not 1 <= fps <= 60:
        raise ValueError(f"'fps' debe estar entre 1 y 60 (llegó {fps}).")
    if "secuencia" in spec:
        claves, dur = encadenar(spec["secuencia"])
    else:
        claves = []
        for c in spec.get("claves", []):
            claves += _macro(c)
        if not claves:
            raise ValueError("El JSON no trae 'claves' ni 'secuencia'.")
        dur = max(float(c["t"]) for c in claves)
    bucle = bool(spec.get("bucle", False))
    cuadros = int(spec.get("cuadros") or (round(dur * fps) + (0 if bucle else 1)))
    return {"nombre": str(spec.get("nombre", "movimiento")), "claves": claves, "cuadros": max(1, cuadros), "fps": fps,
            "bucle": bucle, "interpolacion": spec.get("interpolacion_claves") or spec.get("interpolacion", "pchip"),  # anim.json trae las dos
            "personaje": spec.get("personaje"), "titulo": spec.get("titulo", spec.get("nombre", "")),
            "referencia": spec.get("referencia", "")}


def spec_de_accion(accion: str) -> dict:
    nombre = resolver(accion)
    if nombre in SECUENCIAS:
        s = SECUENCIAS[nombre]
        claves, dur = encadenar(s["partes"])
        ultimo = s["partes"][-1]
        ultimo = resolver(ultimo if isinstance(ultimo, str) else ultimo["usar"])
        bucle_fin = ultimo in MOVIMIENTOS and MOVIMIENTOS[ultimo].bucle
        return {"nombre": nombre, "claves": claves, "cuadros": round(dur * FPS) + (0 if bucle_fin else 1), "fps": FPS,
                "bucle": False, "interpolacion": "pchip", "titulo": s["titulo"],
                "referencia": s.get("referencia", "")}
    m = MOVIMIENTOS[nombre]
    return {"nombre": nombre, "claves": m.claves(), "cuadros": m.cuadros, "fps": FPS, "bucle": m.bucle,
            "interpolacion": "pchip", "titulo": m.titulo, "referencia": m.referencia}


# ====================================================================== render, validación y exportación
def _png_a_img(b: bytes) -> Image.Image:
    return Image.open(io.BytesIO(b)).convert("RGBA")


def sobre_fondo(im: Image.Image, pj: Personaje = KITZU) -> Image.Image:
    bg = Image.new("RGBA", im.size, FONDO_GIF + (255,))
    ys = int(round((pj.off[1] + pj.suelo) * im.height / pj.lienzo[1]))
    ImageDraw.Draw(bg).line([(0, ys), (im.width, ys)], fill=LINEA_SUELO, width=max(1, int(round(im.height / 270))))
    bg.alpha_composite(im)
    return bg.convert("RGB")


def hoja_contacto(imgs: list[Image.Image], etiquetas: list[str], cols: int = 8, ancho_celda: int = 170,
                  pj: Personaje = KITZU) -> Image.Image:
    cel = [sobre_fondo(im, pj).resize((ancho_celda, int(round(im.height * ancho_celda / im.width))), Image.LANCZOS)
           for im in imgs]
    cw, ch = cel[0].size
    filas = (len(cel) + cols - 1) // cols
    hoja = Image.new("RGB", (cols * cw, filas * ch), FONDO_GIF)
    d = ImageDraw.Draw(hoja)
    for i, (im, et) in enumerate(zip(cel, etiquetas)):
        x, y = (i % cols) * cw, (i // cols) * ch
        hoja.paste(im, (x, y))
        d.rectangle([x, y, x + 92, y + 13], fill=(8, 60, 71))
        d.text((x + 3, y + 1), et, fill=(255, 255, 255))
    return hoja


def _indexar(fr: list[Image.Image]) -> list[Image.Image] | None:
    """Cuadros RGB con <= 256 colores en total (sprites 8 bits) -> modo P con una paleta común exacta.
    Evita que Pillow cuantice cada cuadro por median-cut (mismos píxeles, ~10x más rápido)."""
    claves, colores = [], np.zeros(0, np.uint32)
    for f in fr:
        a = np.asarray(f, dtype=np.uint32)
        c = (a[..., 0] << 16) | (a[..., 1] << 8) | a[..., 2]
        colores = np.union1d(colores, np.unique(c))
        if len(colores) > 256:           # ilustración con antialias: que Pillow cuantice como siempre
            return None
        claves.append(c)
    pal = np.stack([(colores >> 16) & 255, (colores >> 8) & 255, colores & 255], axis=1).astype(np.uint8).ravel()
    out = []
    for c in claves:
        im = Image.fromarray(np.searchsorted(colores, c).astype(np.uint8), "P")
        im.putpalette(pal.tolist())
        out.append(im)
    return out


def gif(imgs: list[Image.Image], dur_ms: int, pj: Personaje = KITZU) -> bytes:
    buf = io.BytesIO()
    fr = [sobre_fondo(im, pj) for im in imgs]
    fr = _indexar(fr) or fr
    fr[0].save(buf, format="GIF", save_all=True, append_images=fr[1:], duration=dur_ms, loop=0, disposal=2)
    return buf.getvalue()


def validar(modelo, estados, poses, infos, imgs, pj: Personaje = KITZU) -> dict:
    """Mide pies plantados que no flotan ni patinan, lienzo sin recortes y giros."""
    errores, deslizamientos, suelas = [], [], []
    apoyo = personajes.apoyo(pj)
    prev: dict[str, tuple] = {}
    for s, pose, info in zip(estados, poses, infos):
        mats = pz._matrices_mundo(modelo, pose)
        for lado in ("izq", "der"):
            x, y = _punto(mats, f"pierna-{lado}", pj.efector[lado])
            ox, oy, alt = info["objetivos"][lado]
            fis = ("der" if lado == "izq" else "izq") if info["espalda"] else lado
            if alt < apoyo:
                errores.append(math.hypot(x - ox, y - oy))
                sx_, sy_ = _punto(mats, f"pierna-{lado}", modelo.por_id(f"pierna-{lado}").anclas[f"pie_{lado}"])
                suelas.append(abs(sy_ - (pj.off[1] + pj.suelo)))
                if fis in prev and prev[fis][2] < apoyo:
                    deslizamientos.append(math.hypot(x - prev[fis][0], y - prev[fis][1]))
            prev[fis] = (x, y, alt)
    recortados = []
    for i, im in enumerate(imgs):
        bb = im.getchannel("A").getbbox()
        if bb and (bb[0] <= 1 or bb[1] <= 1 or bb[2] >= im.width - 1 or bb[3] >= im.height - 1):
            recortados.append(i + 1)
    f = lambda v: round(max(v), 2) if v else 0.0  # noqa: E731
    return {
        "pies_plantados_error_ik_max_px": f(errores),
        "pies_plantados_deslizamiento_max_px_entre_cuadros": f(deslizamientos),
        "suela_vs_suelo_max_px_pie_plantado": f(suelas),
        "cadera_bajada_automatica_max_px": round(max(i["cuadro_cadera_extra"] for i in infos), 1),
        "cuadros_de_espalda": sum(1 for i in infos if i["espalda"]),
        "cuadros_recortados_por_el_lienzo": recortados,
        "cuadros": len(estados),
    }


def hornear(modelo, meta, claves: list[dict], n: int, fps: int = FPS, interpolacion: str = "pchip"):
    """Claves -> (estados, poses con IK, infos de apoyo) cuadro por cuadro."""
    estados = estados_por_cuadro(claves, n, fps, interpolacion=interpolacion)
    poses, infos = [], []
    for s in estados:
        pose, info = estado_a_pose(modelo, meta, s)
        info["cuadro_cadera_extra"] = info.pop("cy_extra")
        poses.append(pose)
        infos.append(info)
    if not personajes.es_canon(meta.get("coreo", KITZU)):
        _desenrollar_brazos(estados, poses, infos)
    return estados, poses, infos


def _desenrollar_brazos(estados: list[dict], poses: list[dict], infos: list[dict]) -> None:
    """Al adaptar, cada cuadro se resuelve solo y un ángulo puede salir 360 más allá: aquí cada brazo gira hacia donde
    gira en la biblioteca, para que anim.json no dé la vuelta larga al interpolar entre cuadros."""
    canon = [_a_pantalla(s) if i["espalda"] else s for s, i in zip(estados, infos)]
    for pid, clave in (("brazo-izq", "bi"), ("antebrazo-izq", "abi"), ("brazo-der", "bd"), ("antebrazo-der", "abd")):
        for c0, c1, p0, p1 in zip(canon, canon[1:], poses, poses[1:]):
            espera = p0[pid]["rot"] + c1[clave] - c0[clave]
            p1[pid]["rot"] -= 360.0 * round((p1[pid]["rot"] - espera) / 360.0)


def caja_8bit(pj: Personaje = KITZU) -> tuple[float, float, float, float]:
    """Cuadrado común centrado en el eje del cuerpo en reposo: misma escala y pies a la misma altura en todos
    los movimientos (la caja es la misma para la biblioteca entera)."""
    lado = float(max(pj.lienzo))
    return (pj.off[0] + pj.eje_x - lado / 2, 0.0, lado, lado)


def exportar_8bit(modelo, svg_frames, poses, infos, destino: Path, nombre: str, fps: int = FPS, alto_px: int = 64,
                  paleta_8bit: str | None = None, numero: str | None = None, escala_px: int = 6, bucle: bool = True,
                  pj: Personaje = KITZU) -> dict:
    """Misma receta que `sprites8bit.generar_hoja_8bit` (escala común y pies alineados) sobre cuadros ya horneados."""
    numero = pj.numero if numero is None else numero
    paleta_8bit = paleta_8bit or pj.paleta_8bit
    (destino / "cuadros").mkdir(parents=True, exist_ok=True)
    for viejo in (destino / "cuadros").glob("cuadro_*.png"):
        viejo.unlink()
    caja = caja_8bit(pj)
    nums, anclas = [], []
    for pose, info in zip(poses, infos):
        anc = pz.anclas_mundo(modelo, pose)
        num = numero if (info["sx"] >= 0.6 and "pecho" in anc) else ""
        nums.append(num)
        anclas.append(tuple(anc["pecho"]) if num else None)
    sprites = sprites8bit.svgs_a_8bit(
        list(svg_frames), alto_px=alto_px, ancho_px=alto_px, paleta=paleta_8bit, paleta_modelo=modelo.paleta,
        escala=escala_px, contorno=True, dither=0.0, caja_fija=caja, numeros_jersey=nums,
        numeros_ancla_svg=anclas, filtro_calidos=pj.filtro_calidos, solo_imagen=True)
    esc = [sp["imagen"] for sp in sprites]
    nat = [sp["imagen_nativa"] for sp in sprites]
    paleta = set()
    for sp in sprites:
        paleta.update(sp["paleta"])
    n = len(esc)
    nombres = [f"cuadro_{i + 1:04d}" for i in range(n)]
    for nom, im in zip(nombres, esc):
        im.save(destino / "cuadros" / f"{nom}.png")
    cols = 8
    hoja, meta = pixelart.sprite_sheet(esc, cols)
    hoja_n, _ = pixelart.sprite_sheet(nat, cols)
    hoja.save(destino / "hoja.png")
    hoja_n.save(destino / "hoja_nativa.png")
    durs = [int(round(1000 / fps))] * n
    (destino / "animacion.gif").write_bytes(gif(esc, durs[0], pj))
    (destino / "animacion.apng").write_bytes(pixelart.png_apng(esc, durs))
    fw, fh = esc[0].size
    atlas = {nom: {"frame": {"x": (i % cols) * fw, "y": (i // cols) * fh, "w": fw, "h": fh},
                   "pivot": {"x": 0.5, "y": 1.0}} for i, nom in enumerate(nombres)}
    datos = {"plantilla": pj.plantilla, "clip": nombre, "escala_comun": True, "alineado": "pies",
             "celda_px": [alto_px, alto_px], "escala": escala_px, "fps": fps, "cuadros": n,
             "paleta_8bit": paleta_8bit, "numero": numero, "paleta": sorted(paleta), "frames": nombres,
             "atlas": atlas, "animations": {nombre: {"frames": nombres, "ms": durs, "bucle": bucle}},
             "hoja": {k: v for k, v in meta.items() if k != "celdas"}}
    (destino / "hoja.json").write_text(json.dumps(datos, ensure_ascii=False, indent=2), encoding="utf-8")
    return {"carpeta": f"{nombre}/8bit", "celda_px": [alto_px, alto_px], "colores": len(paleta), "cuadros": n}


def info_referencia(ruta: str) -> dict:
    base = RAIZ / ruta if ruta else None
    leer = lambda p: json.loads(p.read_text(encoding="utf-8")) if p and p.is_file() else {}  # noqa: E731
    try:
        ref, atlas = leer(base / "referencia.json") if base else {}, leer(base / "atlas.json") if base else {}
    except (OSError, ValueError):
        ref, atlas = {}, {}
    return {"nombre": Path(ruta).name if ruta else "", "ruta": ruta, "disponible": bool(ref),
            "video": ref.get("video_archivo", ""), "inicio": ref.get("inicio"), "fin": ref.get("fin"),
            "duracion": ref.get("duracion"), "fps": ref.get("fps"), "cuadros": ref.get("cuadros"),
            "notas": ref.get("notas", ""), "tags": ref.get("tags", []),
            "t_cuadros": [f["t"] for f in atlas.get("frames", [])]}


def exportar_clip(nombre: str, claves: list[dict], n: int, modelo, meta, destino: Path, escala: float = 0.5,
                  con_8bit: bool = True, fps: int = FPS, interpolacion: str = "pchip", referencia: str = "",
                  generado_por: str = "py cli.py movimiento", bucle: bool = False, alto_px: int = 64,
                  paleta_8bit: str | None = None) -> dict:
    """Hornea, valida y escribe <destino>/<nombre>/: cuadros PNG, SVG, hoja, GIF, APNG, atlas.json, anim.json y
    8bit/. Devuelve el resumen (con `estados` para quien quiera escribir más, p. ej. analisis.md)."""
    t0 = time.perf_counter()
    nombre = limites.nombre_seguro(nombre, "nombre del movimiento")
    pj: Personaje = meta.get("coreo", KITZU)
    dur = n / fps
    avance.marcar("Calculando las poses")
    estados, poses, infos = hornear(modelo, meta, claves, n, fps, interpolacion)
    kfs = [{"t": s["t"], "piezas": p} for s, p in zip(estados, poses)]
    res = animacion.animar_rig(modelo, {"duracion": dur, "fps": fps, "keyframes": kfs},
                               {"escala": escala, "fondo": "", "interpolacion": "lineal", "fps": fps,
                                "duracion": dur, "svg_animado": False, "solo_cuadros": True})
    avance.marcar("Revisando y guardando los cuadros")
    imgs = [_png_a_img(b) for b in res["frames_png"]]
    val = validar(modelo, estados, poses, infos, imgs, pj)
    ref = info_referencia(referencia)

    carp = destino / nombre
    for sub, patron in (("cuadros", "cuadro_*.png"), ("svg", "cuadro_*.svg")):
        (carp / sub).mkdir(parents=True, exist_ok=True)
        for viejo in (carp / sub).glob(patron):
            viejo.unlink()
    frames = []
    for i, (png, svg, s, info) in enumerate(zip(res["frames_png"], res["svg_frames"], estados, infos)):
        nom = f"cuadro_{i + 1:04d}"
        (carp / "cuadros" / f"{nom}.png").write_bytes(png)
        (carp / "svg" / f"{nom}.svg").write_text(svg, encoding="utf-8")
        frames.append({"indice": i, "t": round(s["t"], 4), "duracion_ms": int(round(1000 / fps)), "png": f"{nom}.png",
                       "svg": f"{nom}.svg", "ancho": imgs[i].width, "alto": imgs[i].height,
                       "vista": "espalda" if info["espalda"] else "frente", "nota": s["nota"]})
    etiquetas = [f"{i + 1}  {s['t']:.2f}s" for i, s in enumerate(estados)]
    hoja_contacto(imgs, etiquetas, pj=pj).save(carp / "hoja.png")
    durs = [int(round(1000 / fps))] * n
    avance.marcar("Armando GIF, APNG y hoja")
    (carp / "animacion.gif").write_bytes(gif(imgs, durs[0], pj))
    (carp / "animacion.apng").write_bytes(pixelart.png_apng(imgs, durs))
    atlas = {"nombre": nombre, "personaje": pj.plantilla, "paleta": pj.paleta, "fps": fps, "cuadros": n,
             "duracion": round(dur, 4), "lienzo": {"ancho": pj.lienzo[0], "alto": pj.lienzo[1]}, "escala": escala,
             "suelo_y": pj.off[1] + pj.suelo, "bucle": bucle, "interpolacion": interpolacion,
             "referencia": {k: ref[k] for k in ("nombre", "ruta", "duracion", "fps", "cuadros")},
             "frames": frames, "validacion": val}
    (carp / "atlas.json").write_text(json.dumps(atlas, ensure_ascii=False, indent=2), encoding="utf-8")
    anim = {"version": 1, "tipo": "kitzu-anim", "nombre": nombre, "personaje": pj.plantilla, "paleta": pj.paleta,
            "rig": f"../{pj.id}_rig.json", "duracion": round(dur, 4), "fps": fps, "interpolacion": "lineal",
            "interpolacion_claves": interpolacion, "generado_por": generado_por,
            "claves": [{k: v for k, v in c.items() if not k.startswith("_")} for c in claves], "keyframes": kfs}
    (carp / "anim.json").write_text(json.dumps(anim, ensure_ascii=False, indent=1), encoding="utf-8")
    sprite = (exportar_8bit(modelo, res["svg_frames"], poses, infos, carp / "8bit", nombre, fps=fps, alto_px=alto_px,
                            paleta_8bit=paleta_8bit, bucle=bucle, pj=pj) if con_8bit else None)
    return {"nombre": nombre, "cuadros": n, "fps": fps, "duracion": round(dur, 3), "bucle": bucle,
            "interpolacion": interpolacion,
            "referencia": {k: ref[k] for k in ("ruta", "duracion", "cuadros", "fps")},
            "archivos": {"cuadros": f"{nombre}/cuadros", "svg": f"{nombre}/svg", "hoja": f"{nombre}/hoja.png",
                         "gif": f"{nombre}/animacion.gif", "apng": f"{nombre}/animacion.apng",
                         "atlas": f"{nombre}/atlas.json", "anim": f"{nombre}/anim.json"},
            "sprites_8bit": sprite, "validacion": val, "segundos": round(time.perf_counter() - t0, 1),
            "_estados": estados, "_ref": ref}


def generar(acciones: list[str] | None = None, claves: dict | str | Path | None = None, salida: str | Path | None = None,
            personaje: str | None = None, escala: float = 0.5, con_8bit: bool = True, interpolacion: str | None = None,
            alto_px: int = 64, paleta_8bit: str | None = None) -> dict:
    """API de la CLI `movimiento`: genera acciones de la biblioteca (o un JSON de claves) en <salida>/<nombre>/ y
    fusiona <salida>/indice.json. Sin `salida`, cada personaje usa su carpeta salida/movimientos/<id>; una carpeta con
    clips de otro personaje se rechaza. Escribe también <salida>/<personaje>_rig.json para reproducir con `animar-rig`.
    Personaje: el argumento, si no el campo "personaje" del JSON, si no kitzu."""
    specs = [spec_desde_json(claves)] if claves is not None else [spec_de_accion(a) for a in (acciones or [])]
    if not specs:
        raise ValueError("Indica --accion (o varias separadas por coma) o --claves archivo.json")
    for sp in specs:                 # antes de crear nada: el nombre es la carpeta que se escribe y se limpia
        sp["nombre"] = limites.nombre_seguro(sp["nombre"], "nombre del movimiento")
        limites.revisar_cuadros(sp["cuadros"])
    personaje = personaje or specs[0].get("personaje") or "kitzu"
    pj = buscar_personaje(personaje)      # anim.json guarda el nombre de la plantilla: también vale
    destino = Path(salida) if salida else Path("salida/movimientos") / limites.nombre_seguro(pj.id, "id del personaje")
    ruta_indice = destino / "indice.json"
    try:
        indice_previo = json.loads(ruta_indice.read_text(encoding="utf-8"))
        previo = {c["nombre"]: c for c in indice_previo.get("movimientos", [])}
    except (OSError, ValueError):
        indice_previo, previo = {}, {}
    # los índices anteriores a la v1.8 no llevan "id"
    mismo = (indice_previo["id"] == pj.id if indice_previo.get("id") else
             indice_previo.get("plantilla") in (None, pj.plantilla))
    if indice_previo.get("clips"):        # carpeta de generar_kitzu_animacion.py: guarda la plantilla con su ruta
        ajeno = Path(str(indice_previo.get("plantilla"))).stem != Path(pj.plantilla).stem
    else:
        ajeno = bool(previo) and not mismo
    if ajeno:
        raise ValueError(f"{destino} ya guarda las animaciones de {indice_previo.get('personaje')}: usa otra carpeta para "
                         f"{pj.nombre}, para que no se mezclen.")
    modelo, meta = construir(pj)
    omitidos = [] if meta["tiene_espalda"] else [
        sp["nombre"] for sp in specs if _muestra_espalda(sp, interpolacion)]
    aviso = (f"{pj.nombre} no tiene vista de espalda y gira hasta ella en: {', '.join(omitidos)}. Dibújala en la plantilla "
             "(vista_espalda) o usa un movimiento sin giro.")
    specs = [sp for sp in specs if sp["nombre"] not in omitidos]
    if not specs:                    # antes de escribir nada
        raise ValueError(aviso)
    destino.mkdir(parents=True, exist_ok=True)
    (destino / f"{pj.id}_rig.json").write_text(modelo.rig_json(), encoding="utf-8")
    hechos = []
    for sp in specs:
        r = exportar_clip(sp["nombre"], sp["claves"], sp["cuadros"], modelo, meta, destino, escala=escala,
                          con_8bit=con_8bit, fps=sp["fps"], interpolacion=interpolacion or sp["interpolacion"],
                          referencia=sp["referencia"], bucle=sp["bucle"], alto_px=alto_px, paleta_8bit=paleta_8bit)
        r = {k: v for k, v in r.items() if not k.startswith("_")}
        r["titulo"] = sp["titulo"]
        previo[sp["nombre"]] = r
        hechos.append(r)
        _escribir_indice(ruta_indice, pj, escala, previo)        # tras cada clip: un corte no deja carpetas sin índice
    return {"ok": True, "comando": "movimiento", "salida": str(destino), "movimientos": hechos,
            "rig": str(destino / f"{pj.id}_rig.json"), "indice": str(ruta_indice),
            **({"omitidos": omitidos, "avisos": [aviso]} if omitidos else {})}


def _escribir_indice(ruta: Path, pj: Personaje, escala: float, clips: dict) -> None:
    indice = {"personaje": pj.nombre, "id": pj.id, "plantilla": pj.plantilla, "paleta": pj.paleta, "fps": FPS,
              "lienzo": {"ancho": pj.lienzo[0], "alto": pj.lienzo[1]}, "escala_png": escala,
              "caja_8bit": caja_8bit(pj), "generador": "vectorizador/coreografia.py (py cli.py movimiento)",
              "movimientos": list(clips.values())}
    ruta.write_text(json.dumps(indice, ensure_ascii=False, indent=2), encoding="utf-8")
