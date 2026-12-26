"""Geometría común: trazos como listas de curvas cúbicas.

Un *subtrazo* es (punto_inicial, [(c1, c2, fin), ...]) y siempre se considera
cerrado. Todo (potrace, vtracer, rectas) se normaliza a cúbicas para que SVG,
PDF y DXF salgan del mismo modelo.
"""
from __future__ import annotations

import math
import re

Punto = tuple[float, float]
Cubica = tuple[Punto, Punto, Punto]
Subtrazo = tuple[Punto, list[Cubica]]


def recta(p0: Punto, p1: Punto) -> Cubica:
    """Segmento recto expresado como cúbica (puntos de control a 1/3 y 2/3)."""
    return (
        (p0[0] + (p1[0] - p0[0]) / 3, p0[1] + (p1[1] - p0[1]) / 3),
        (p0[0] + 2 * (p1[0] - p0[0]) / 3, p0[1] + 2 * (p1[1] - p0[1]) / 3),
        p1,
    )


def es_recta(p0: Punto, c: Cubica, tol: float = 1e-6) -> bool:
    l1 = recta(p0, c[2])
    return all(abs(a[0] - b[0]) < tol and abs(a[1] - b[1]) < tol for a, b in zip(l1[:2], c[:2]))


# ---------------------------------------------------------------- parser SVG
_TOKEN = re.compile(r"[MmLlHhVvCcSsQqTtZzAa]|[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?")


def parsear_d(d: str, dx: float = 0.0, dy: float = 0.0) -> list[Subtrazo]:
    """Convierte el atributo `d` de un <path> en subtrazos cúbicos absolutos."""
    toks = _TOKEN.findall(d)
    i = 0
    subtrazos: list[Subtrazo] = []
    actual: list[Cubica] = []
    inicio: Punto = (0.0, 0.0)
    p: Punto = (0.0, 0.0)
    ultimo_ctrl: Punto | None = None
    ultimo_q: Punto | None = None
    cmd = ""

    def num() -> float:
        nonlocal i
        v = float(toks[i])
        i += 1
        return v

    def cerrar():
        nonlocal actual
        if actual:
            if abs(p[0] - inicio[0]) > 1e-9 or abs(p[1] - inicio[1]) > 1e-9:
                actual.append(recta(p, inicio))
            subtrazos.append(((inicio[0] + dx, inicio[1] + dy),
                              [tuple((q[0] + dx, q[1] + dy) for q in c) for c in actual]))
        actual = []

    while i < len(toks):
        t = toks[i]
        if t.isalpha():
            cmd = t
            i += 1
            if cmd in "Zz":
                cerrar()
                p = inicio
                ultimo_ctrl = ultimo_q = None
                continue
        rel = cmd.islower()
        ox, oy = (p if rel else (0.0, 0.0))
        C = cmd.upper()
        if C == "M":
            cerrar()
            p = (num() + ox, num() + oy)
            inicio = p
            cmd = "l" if rel else "L"  # coordenadas extra = lineto implícito
            ultimo_ctrl = ultimo_q = None
        elif C == "L":
            q = (num() + ox, num() + oy)
            actual.append(recta(p, q)); p = q
            ultimo_ctrl = ultimo_q = None
        elif C == "H":
            q = (num() + (p[0] if rel else 0.0), p[1])
            actual.append(recta(p, q)); p = q
            ultimo_ctrl = ultimo_q = None
        elif C == "V":
            q = (p[0], num() + (p[1] if rel else 0.0))
            actual.append(recta(p, q)); p = q
            ultimo_ctrl = ultimo_q = None
        elif C == "C":
            c1 = (num() + ox, num() + oy); c2 = (num() + ox, num() + oy); q = (num() + ox, num() + oy)
            actual.append((c1, c2, q)); p = q
            ultimo_ctrl, ultimo_q = c2, None
        elif C == "S":
            c1 = (2 * p[0] - ultimo_ctrl[0], 2 * p[1] - ultimo_ctrl[1]) if ultimo_ctrl else p
            c2 = (num() + ox, num() + oy); q = (num() + ox, num() + oy)
            actual.append((c1, c2, q)); p = q
            ultimo_ctrl, ultimo_q = c2, None
        elif C in "QT":
            if C == "Q":
                k = (num() + ox, num() + oy)
            else:
                k = (2 * p[0] - ultimo_q[0], 2 * p[1] - ultimo_q[1]) if ultimo_q else p
            q = (num() + ox, num() + oy)
            c1 = (p[0] + 2 / 3 * (k[0] - p[0]), p[1] + 2 / 3 * (k[1] - p[1]))
            c2 = (q[0] + 2 / 3 * (k[0] - q[0]), q[1] + 2 / 3 * (k[1] - q[1]))
            actual.append((c1, c2, q)); p = q
            ultimo_q, ultimo_ctrl = k, None
        elif C == "A":  # arcos: se aproximan con recta (vtracer/potrace no los emiten)
            for _ in range(5):
                num()
            q = (num() + ox, num() + oy)
            actual.append(recta(p, q)); p = q
        else:
            i += 1
    cerrar()
    return subtrazos


# ---------------------------------------------------------------- escritura
def _f(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def a_d(subtrazos: list[Subtrazo]) -> str:
    """Subtrazos -> atributo `d` compacto (usa L para tramos rectos)."""
    partes = []
    for p0, cubs in subtrazos:
        partes.append(f"M{_f(p0[0])} {_f(p0[1])}")
        p = p0
        for c in cubs:
            if es_recta(p, c, 1e-3):
                partes.append(f"L{_f(c[2][0])} {_f(c[2][1])}")
            else:
                partes.append("C" + " ".join(f"{_f(x)} {_f(y)}" for x, y in c))
            p = c[2]
        partes.append("Z")
    return "".join(partes)


def aplanar(p0: Punto, cubs: list[Cubica], tol: float = 0.25) -> list[Punto]:
    """Polilínea que aproxima el subtrazo con error ~tol (mismas unidades)."""
    pts = [p0]
    p = p0
    for c1, c2, q in cubs:
        if es_recta(p, (c1, c2, q), 1e-6):
            pts.append(q)
        else:
            largo = math.dist(p, c1) + math.dist(c1, c2) + math.dist(c2, q)
            n = max(2, min(64, int(math.ceil(math.sqrt(largo / max(tol, 1e-6)) * 1.5))))
            for k in range(1, n + 1):
                t = k / n
                u = 1 - t
                pts.append((
                    u * u * u * p[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t * t * t * q[0],
                    u * u * u * p[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t * t * t * q[1],
                ))
        p = q
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) < 1e-9:
        pts.pop()
    return pts


def contar_nodos(subtrazos: list[Subtrazo]) -> int:
    return sum(len(c) for _, c in subtrazos)
