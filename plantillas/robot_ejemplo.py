"""Personaje de ejemplo: Tuerca, un robot de cabeza grande, brazos largos y piernas cortas, sin cola.

Sirve de base para hacer otro personaje: copia este archivo, cambia los puntos de `M` y los dibujos, y revisa el
resultado con `py cli.py personaje --revisar <id>`. Las reglas:

- Dibújalo de frente, de pie y con los brazos caídos. Izquierda y derecha son las de la PANTALLA.
- Piezas y de quién cuelgan: torso > cabeza (> ojos, boca), brazo > antebrazo > mano, muslo > pierna. Cola opcional
  (`colas`, sin padre).
- El `pivote` de cada pieza es su articulación; de ahí salen las medidas. No hay que copiar las de Kitzu.
- `vista_espalda` dibuja torso y cabeza por detrás; sin ella no podrá hacer los movimientos con giro.
"""
from __future__ import annotations

from vectorizador import piezas as pz
from vectorizador.plantillas import capsula, espejar_grupo_x

NOMBRE = "robot_ejemplo"
DESCRIPCION = "Tuerca: robot de ejemplo con proporciones distintas a Kitzu, base para crear personajes."
LIENZO = (520, 620)
CX = 260.0

FICHA = {"id": "robot", "nombre": "Tuerca (robot de ejemplo)", "numero": "7",
         "colores": {"bandera": "acento", "brillo": "placa"}}

PALETA_BASE = {"tinta": "#2B2140", "metal": "#E8A33D", "metal_sombra": "#B8742A", "placa": "#FFF1D6",
               "junta": "#6B5B95", "acento": "#D7443E", "pantalla": "#1F3B4D", "luz": "#7CF5C4"}
PALETAS = {"naranja": dict(PALETA_BASE),
           "azul": {**PALETA_BASE, "metal": "#5B9BD5", "metal_sombra": "#2F6DA8", "placa": "#EAF4FF"}}

# Articulaciones del lado izquierdo de la pantalla; el derecho es su espejo.
M = {"hombro": (158, 300), "codo": (134, 372), "muneca": (134, 446), "cadera": (212, 462), "rodilla": (206, 522),
     "tobillo": (206, 578)}

EXPRESIONES = {
    "alegre": {"ojos": {"variante": "normal"}, "boca": {"variante": "sonrisa"}},
    "feliz": {"ojos": {"variante": "feliz"}, "boca": {"variante": "abierta"}},
    "seria": {"ojos": {"variante": "normal"}, "boca": {"variante": "recta"}},
    "determinada": {"ojos": {"variante": "enojado"}, "boca": {"variante": "recta"}},
    "grito": {"ojos": {"variante": "enojado"}, "boca": {"variante": "abierta"}},
    "sorpresa": {"ojos": {"variante": "normal"}, "boca": {"variante": "abierta"}},
    "parpadeo": {"ojos": {"variante": "cerrado"}, "boca": {"variante": "sonrisa"}},
}
POSES = {"reposo": {}, "saludar": {"brazo-der": {"rot": -130}, "antebrazo-der": {"rot": -20}, "ojos": {"variante": "feliz"}}}


def _caja(x: float, y: float, w: float, h: float, r: float, relleno: str, tinta: str, grosor: float = 5) -> str:
    return (f'<rect x="{x:g}" y="{y:g}" width="{w:g}" height="{h:g}" rx="{r:g}" fill="{relleno}" stroke="{tinta}" '
            f'stroke-width="{grosor:g}"/>')


def _tubo(a, b, radio: float, relleno: str, p: dict) -> str:
    return (f'<path d="{capsula(a, b, radio, radio * 0.85)}" fill="{relleno}" stroke="{p["tinta"]}" stroke-width="5"/>'
            f'<circle cx="{a[0]:g}" cy="{a[1]:g}" r="{radio * 0.5:g}" fill="{p["junta"]}"/>')


def _torso(p: dict, espalda: bool = False) -> str:
    frente = (f'<circle cx="212" cy="438" r="7" fill="{p["acento"]}"/><circle cx="236" cy="438" r="7" fill="{p["luz"]}"/>')
    rejilla = "".join(f'<path d="M208 {y} H312" stroke="{p["tinta"]}" stroke-width="5"/>' for y in (412, 426, 440))
    return (_caja(236, 262, 48, 36, 8, p["junta"], p["tinta"]) + _caja(160, 284, 200, 186, 34, p["metal"], p["tinta"])
            + _caja(190, 312, 140, 88, 16, p["placa"], p["tinta"], 4)
            + f'<text x="260" y="378" text-anchor="middle" font-family="Arial Black, Impact, sans-serif" font-size="60" '
              f'font-weight="900" fill="{p["acento"]}">7</text>' + (rejilla if espalda else frente))


def _cabeza(p: dict, espalda: bool = False) -> str:
    antena = (f'<path d="M260 62 V28" stroke="{p["tinta"]}" stroke-width="8"/>'
              f'<circle cx="260" cy="24" r="13" fill="{p["acento"]}" stroke="{p["tinta"]}" stroke-width="5"/>')
    orejas = _caja(98, 138, 30, 60, 10, p["junta"], p["tinta"]) + _caja(392, 138, 30, 60, 10, p["junta"], p["tinta"])
    cara = (_caja(204, 110, 112, 80, 14, p["metal_sombra"], p["tinta"], 4) if espalda
            else _caja(148, 96, 224, 142, 34, p["pantalla"], p["tinta"], 4))
    return antena + orejas + _caja(120, 62, 280, 206, 56, p["metal"], p["tinta"]) + cara


def _ojos(v: str, p: dict) -> str:
    trazo = f'fill="none" stroke="{p["luz"]}" stroke-width="10" stroke-linecap="round"'
    if v == "feliz":
        return f'<path d="M184 156 Q206 128 228 156 M292 156 Q314 128 336 156" {trazo}/>'
    if v == "cerrado":
        return f'<path d="M184 150 H228 M292 150 H336" {trazo}/>'
    ojos = f'<circle cx="206" cy="148" r="20" fill="{p["luz"]}"/><circle cx="314" cy="148" r="20" fill="{p["luz"]}"/>'
    if v == "enojado":
        ojos += f'<path d="M180 118 L234 138 M340 118 L286 138" stroke="{p["acento"]}" stroke-width="10" stroke-linecap="round"/>'
    return ojos


def _boca(v: str, p: dict) -> str:
    if v == "abierta":
        return f'<rect x="234" y="190" width="52" height="28" rx="12" fill="{p["luz"]}"/>'
    d = "M232 204 H288" if v == "recta" else "M228 196 Q260 224 292 196"
    return f'<path d="{d}" fill="none" stroke="{p["luz"]}" stroke-width="8" stroke-linecap="round"/>'


def _mano(v: str, p: dict) -> str:
    x, y = M["muneca"]
    t = p["tinta"]
    palma = f'<circle cx="{x}" cy="{y + 18}" r="19" fill="{p["junta"]}" stroke="{t}" stroke-width="5"/>'
    if v == "puno":
        return palma + f'<path d="M{x - 9} {y + 18} H{x + 9}" stroke="{t}" stroke-width="4"/>'
    if v == "senala":
        return _caja(x - 6, y + 28, 12, 36, 6, p["junta"], t, 4) + palma
    abre = 9 if v == "agarra" else 16
    return (f'<path d="M{x - 8} {y + 30} L{x - abre} {y + 52} M{x + 8} {y + 30} L{x + abre} {y + 52}" stroke="{t}" '
            f'stroke-width="14" stroke-linecap="round"/>' + palma)


def _pierna(p: dict) -> str:
    (x, y), suela = M["tobillo"], M["tobillo"][1] + 12
    return (_tubo(M["rodilla"], (x, y - 8), 17, p["metal"], p)
            + f'<path d="M{x - 26} {suela} V{suela - 12} Q{x - 24} {suela - 32} {x} {suela - 32} Q{x + 22} {suela - 32} {x + 22} '
              f'{suela - 12} V{suela} Z" fill="{p["acento"]}" stroke="{p["tinta"]}" stroke-width="5"/>')


def vista_espalda(paleta: dict) -> dict[str, str]:
    p = {**PALETA_BASE, **(paleta or {})}
    return {"torso": _torso(p, espalda=True), "cabeza": _cabeza(p, espalda=True)}


def construir(paleta: dict | None = None, opciones: dict | None = None) -> pz.ModeloRig:
    p = {**PALETA_BASE, **(paleta or {})}
    colores = list(p.values())

    def pieza(pid, padre, z, pivote, bbox, svg, **kw):
        x, y, w, h = bbox
        return pz.Pieza(id=pid, nombre=pid.replace("-", " ").capitalize(), padre=padre, z=z, pivote=list(pivote),
                        bbox=[int(v) for v in bbox], centroide=[x + w / 2, y + h / 2], area=int(w * h * 0.7),
                        colores=colores, svg_raw=svg, **kw)

    def par(base, padre, z, pivote, bbox, svg, ancla=None, variantes=None):
        """La pieza izquierda y su espejo."""
        x, y, w, h = bbox
        izq = pieza(f"{base}-izq", padre if padre == "torso" else f"{padre}-izq", z, pivote, bbox, svg,
                    variantes_svg=variantes or {}, anclas={f"{ancla[0]}_izq": list(ancla[1])} if ancla else {})
        der = pieza(f"{base}-der", padre if padre == "torso" else f"{padre}-der", z, (2 * CX - pivote[0], pivote[1]),
                    (2 * CX - x - w, y, w, h), espejar_grupo_x(svg, CX),
                    variantes_svg={k: espejar_grupo_x(v, CX) for k, v in (variantes or {}).items()},
                    anclas={f"{ancla[0]}_der": [2 * CX - ancla[1][0], ancla[1][1]]} if ancla else {})
        return [izq, der]

    def alrededor(a, b, r):
        return (min(a[0], b[0]) - r, min(a[1], b[1]) - r, abs(a[0] - b[0]) + 2 * r, abs(a[1] - b[1]) + 2 * r)

    manos = {v: _mano(v, p) for v in ("abierta", "puno", "agarra", "senala")}
    mx, my = M["muneca"]
    tx, ty = M["tobillo"]
    piezas = [
        pieza("torso", None, 20, (CX, 452), (158, 262, 204, 210), _torso(p),
              anclas={"cuello": [CX, 272], "pecho": [CX, 356], "cadera": [CX, 456], "suelo": [CX, ty + 12]}),
        pieza("cabeza", "torso", 40, (CX, 268), (98, 10, 324, 260), _cabeza(p), anclas={"cabeza_top": [CX, 62]}),
        pieza("ojos", "cabeza", 41, (CX, 148), (176, 112, 168, 60), _ojos("normal", p),
              variantes_svg={v: _ojos(v, p) for v in ("normal", "feliz", "cerrado", "enojado")}, anclas={"ojos": [CX, 148]}),
        pieza("boca", "cabeza", 42, (CX, 204), (224, 188, 72, 34), _boca("sonrisa", p),
              variantes_svg={v: _boca(v, p) for v in ("sonrisa", "abierta", "recta")}, anclas={"boca": [CX, 204]}),
        *par("muslo", "torso", 14, M["cadera"], alrededor(M["cadera"], M["rodilla"], 20),
             _tubo(M["cadera"], M["rodilla"], 19, p["metal_sombra"], p)),
        *par("pierna", "muslo", 15, M["rodilla"], (tx - 29, M["rodilla"][1] - 18, 54, ty + 12 - M["rodilla"][1] + 18), _pierna(p),
             ancla=("pie", (tx, ty + 12))),
        *par("brazo", "torso", 26, M["hombro"], alrededor(M["hombro"], M["codo"], 22),
             _tubo(M["hombro"], M["codo"], 21, p["metal_sombra"], p)),
        *par("antebrazo", "brazo", 27, M["codo"], alrededor(M["codo"], M["muneca"], 20),
             _tubo(M["codo"], M["muneca"], 18, p["metal"], p)),
        *par("mano", "antebrazo", 28, M["muneca"], (mx - 24, my, 48, 60), manos["abierta"],
             ancla=("mano", (mx, my + 26)), variantes=manos),
    ]
    return pz.ModeloRig(ancho=LIENZO[0], alto=LIENZO[1], piezas=piezas, paleta=p, plantilla=NOMBRE)
