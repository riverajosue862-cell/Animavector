"""Plantilla maestra ilustrada: Kitzu (zorra blanca ártica #23, White Foxies).

Dibujada 100 % con código vectorial orgánico (curvas Catmull-Rom, cel-shading,
gradientes, articulaciones con tapa redondeada, variantes de manos/ojos/boca y
anclas semánticas automáticas). Sin huecos rectangulares al rotar ninguna pieza.
"""
from __future__ import annotations

from vectorizador import piezas as pz
from vectorizador.plantillas import (
    aclarar,
    capsula,
    cel_path,
    curva_catmull_rom,
    espejar_grupo_x,
    forma_simetrica,
    gradiente_lineal,
    gradiente_radial,
    mezclar_hex,
    oscurecer,
)

NOMBRE = "kitzu_ilustrado"
DESCRIPCION = "Mascota Kitzu (#23) ilustrada con curvas orgánicas, cel-shading, rig completo sin huecos, expresiones y skins."
LIENZO = (640, 960)
CX = 320.0

# Ficha de personaje (vectorizador/personajes.py). Los movimientos se escribieron con estas medidas: las que no coinciden
# con lo que se calcula del rig van fijas para que sus animaciones no cambien.
FICHA = {
    "id": "kitzu", "nombre": "Kitzu #23 (White Foxies)", "paleta": "whitefoxies", "numero": "23",
    "paleta_8bit": "wf", "filtro_calidos": True,
    "colores": {"bandera": "aqua", "brillo": "pelaje", "tinta": "tinta"},
    "medidas": {
        "lienzo": (800, 1080), "off": (80, 120), "suelo": 902, "alcance": 299.0, "cola_largo": 222.0, "cola_abajo_max": 896.0,
        "barbilla": 360.0, "cabeza_ancho": 170.0, "torso_ancho": 85.0,
    },
}

PALETA_BASE = {
    "tinta": "#083C47",
    "pelaje": "#FFFFFF",
    "pelaje_sombra": "#CBEBF0",
    "pelaje_brillo": "#FFFFFF",
    "teal": "#0B7279",
    "cian": "#39D5D2",
    "aqua": "#7BE2E1",
    "short": "#142429",
    "short_luz": "#254047",
    "jersey": "#F7FCFD",
    "jersey_sombra": "#D2EEF2",
    "ojo_top": "#083C47",
    "ojo_mid": "#0B7279",
    "ojo_bot": "#39D5D2",
    "lengua": "#E66B8A",
    "mejilla": "#9FE8EA",
}

PALETAS = {
    "whitefoxies": dict(PALETA_BASE),
    "nocturno": {
        **PALETA_BASE,
        "tinta": "#0A1020",
        "pelaje": "#E6EEFA",
        "pelaje_sombra": "#A9BCD9",
        "teal": "#1D4E89",
        "cian": "#4EA8DE",
        "aqua": "#90E0EF",
        "short": "#0E1629",
        "short_luz": "#1E3156",
        "jersey": "#162447",
        "jersey_sombra": "#0E1833",
        "ojo_top": "#0A1020",
        "ojo_mid": "#1D4E89",
        "ojo_bot": "#64DFDF",
    },
    "fuego": {
        **PALETA_BASE,
        "tinta": "#3A140D",
        "pelaje": "#FFF8F0",
        "pelaje_sombra": "#F5D2BA",
        "teal": "#B9382C",
        "cian": "#FF7A3D",
        "aqua": "#FFC15E",
        "short": "#2B1816",
        "short_luz": "#4A2A26",
        "jersey": "#FFF6ED",
        "jersey_sombra": "#F4DAC2",
        "ojo_top": "#3A140D",
        "ojo_mid": "#C84B31",
        "ojo_bot": "#FF9F1C",
        "mejilla": "#FFB5A7",
    },
    "dorado": {
        **PALETA_BASE,
        "tinta": "#2D230E",
        "pelaje": "#FFFDF7",
        "pelaje_sombra": "#E8DFC5",
        "teal": "#8B6914",
        "cian": "#E0B341",
        "aqua": "#F4DF90",
        "short": "#221D14",
        "short_luz": "#3F3524",
        "jersey": "#FFFBF0",
        "jersey_sombra": "#EAE0C3",
        "ojo_top": "#2D230E",
        "ojo_mid": "#8B6914",
        "ojo_bot": "#F4C430",
        "mejilla": "#F6E2A5",
    },
}

CADENAS_IK = {
    "brazo_izq": {"superior": "brazo-izq", "inferior": "antebrazo-izq", "efector": "mano-izq", "doblar_izquierda": False},
    "brazo_der": {"superior": "brazo-der", "inferior": "antebrazo-der", "efector": "mano-der", "doblar_izquierda": True},
    "pierna_izq": {"superior": "muslo-izq", "inferior": "pierna-izq", "efector_punto": [266, 892], "doblar_izquierda": True},
    "pierna_der": {"superior": "muslo-der", "inferior": "pierna-der", "efector_punto": [374, 892], "doblar_izquierda": False},
}

ANCLAS_ACCESORIO = {
    "gorra": {"ancla": "cabeza_top", "escala": 0.92, "rot": -4, "z": 50},
    "mascara": {"ancla": "ojos", "escala": 0.88, "rot": 0, "z": 50},
    "megafono": {"ancla": "mano_der", "escala": 0.82, "rot": -16, "z": 35},
    "balon": {"ancla": "mano_der", "escala": 0.56, "rot": 18, "z": 35},
    "podio": {"ancla": "suelo", "escala": 1.35, "rot": 0, "z": 60},
    "cinta": {"ancla": "mano_izq", "escala": 0.65, "rot": 0, "z": 35},
    "confeti": {"ancla": "cabeza_top", "escala": 1.6, "rot": 0, "z": 2},
}

EXPRESIONES = {
    "alegre": {"ojos": {"variante": "normal"}, "boca": {"variante": "sonrisa"}},
    "feliz": {"ojos": {"variante": "feliz"}, "boca": {"variante": "abierta"}},
    "guino": {"ojos": {"variante": "guino"}, "boca": {"variante": "sonrisa"}},
    "seria": {"ojos": {"variante": "serio"}, "boca": {"variante": "neutra"}},
    "determinada": {"ojos": {"variante": "enojado"}, "boca": {"variante": "abierta"}},
    "grito": {"ojos": {"variante": "enojado"}, "boca": {"variante": "grito"}},
    "sorpresa": {"ojos": {"variante": "sorpresa"}, "boca": {"variante": "o"}},
    "parpadeo": {"ojos": {"variante": "cerrado"}, "boca": {"variante": "sonrisa"}},
}

POSES = {
    "reposo": {
        "brazo-izq": {"rot": 6}, "antebrazo-izq": {"rot": -6},
        "brazo-der": {"rot": -6}, "antebrazo-der": {"rot": 6},
    },
    "saludar_mano": {
        "cabeza": {"rot": -4},
        "brazo-izq": {"rot": 10}, "antebrazo-izq": {"rot": -8},
        "brazo-der": {"rot": -118}, "antebrazo-der": {"rot": -28}, "mano-der": {"rot": -10, "variante": "abierta"},
        "ojos": {"variante": "feliz"}, "boca": {"variante": "abierta"},
    },
    "puno_arriba": {
        "cabeza": {"rot": 3},
        "brazo-izq": {"rot": 22}, "antebrazo-izq": {"rot": -26}, "mano-izq": {"variante": "puno"},
        "brazo-der": {"rot": -132}, "antebrazo-der": {"rot": -18}, "mano-der": {"variante": "puno"},
        "ojos": {"variante": "enojado"}, "boca": {"variante": "grito"},
    },
    "saludo_militar": {
        "cabeza": {"rot": 2},
        "brazo-izq": {"rot": 8}, "antebrazo-izq": {"rot": -10},
        "brazo-der": {"rot": -78}, "antebrazo-der": {"rot": -106}, "mano-der": {"rot": -20, "variante": "abierta"},
        "ojos": {"variante": "serio"}, "boca": {"variante": "neutra"},
    },
    "senalar": {
        "cabeza": {"rot": -5},
        "brazo-izq": {"rot": 18}, "antebrazo-izq": {"rot": -34}, "mano-izq": {"variante": "puno"},
        "brazo-der": {"rot": -84}, "antebrazo-der": {"rot": -10}, "mano-der": {"rot": 8, "variante": "senala"},
        "ojos": {"variante": "guino"}, "boca": {"variante": "sonrisa"},
    },
    "flexionar_ambos": {
        "torso": {"dy": -4},
        "brazo-izq": {"rot": 78}, "antebrazo-izq": {"rot": 82}, "mano-izq": {"variante": "puno"},
        "brazo-der": {"rot": -78}, "antebrazo-der": {"rot": -82}, "mano-der": {"variante": "puno"},
        "muslo-izq": {"rot": 8}, "muslo-der": {"rot": -8},
        "ojos": {"variante": "enojado"}, "boca": {"variante": "grito"},
    },
    "manos_cadera": {
        "cabeza": {"rot": -4},
        "brazo-izq": {"rot": 36}, "antebrazo-izq": {"rot": -68}, "mano-izq": {"variante": "puno"},
        "brazo-der": {"rot": -36}, "antebrazo-der": {"rot": 68}, "mano-der": {"variante": "puno"},
        "ojos": {"variante": "guino"}, "boca": {"variante": "sonrisa"},
    },
    "correr_a": {
        "torso": {"rot": 6, "dy": -8},
        "colas": {"rot": -8},
        "cabeza": {"rot": -6},
        "brazo-izq": {"rot": 44}, "antebrazo-izq": {"rot": -36}, "mano-izq": {"variante": "puno"},
        "brazo-der": {"rot": -42}, "antebrazo-der": {"rot": -28}, "mano-der": {"variante": "puno"},
        "muslo-izq": {"rot": -28}, "pierna-izq": {"rot": 22},
        "muslo-der": {"rot": 26}, "pierna-der": {"rot": 16},
        "ojos": {"variante": "enojado"}, "boca": {"variante": "abierta"},
    },
    "correr_b": {
        "torso": {"rot": 6, "dy": -14},
        "colas": {"rot": 8},
        "cabeza": {"rot": -4},
        "brazo-izq": {"rot": -38}, "antebrazo-izq": {"rot": -26}, "mano-izq": {"variante": "puno"},
        "brazo-der": {"rot": 42}, "antebrazo-der": {"rot": 34}, "mano-der": {"variante": "puno"},
        "muslo-izq": {"rot": 26}, "pierna-izq": {"rot": 18},
        "muslo-der": {"rot": -28}, "pierna-der": {"rot": 24},
        "ojos": {"variante": "enojado"}, "boca": {"variante": "abierta"},
    },
    "saltar": {
        "torso": {"dy": -46, "sx": 0.96, "sy": 1.05},
        "colas": {"rot": 10},
        "brazo-izq": {"rot": 122}, "antebrazo-izq": {"rot": 12}, "mano-izq": {"variante": "abierta"},
        "brazo-der": {"rot": -122}, "antebrazo-der": {"rot": -12}, "mano-der": {"variante": "abierta"},
        "muslo-izq": {"rot": 22}, "pierna-izq": {"rot": -30},
        "muslo-der": {"rot": -22}, "pierna-der": {"rot": 30},
        "ojos": {"variante": "feliz"}, "boca": {"variante": "grito"},
    },
    "lanzar": {
        "torso": {"rot": -6},
        "cabeza": {"rot": 6},
        "brazo-izq": {"rot": 58}, "antebrazo-izq": {"rot": -12}, "mano-izq": {"variante": "senala"},
        "brazo-der": {"rot": -118}, "antebrazo-der": {"rot": -40}, "mano-der": {"variante": "agarra"},
        "muslo-izq": {"rot": 12}, "muslo-der": {"rot": -14},
        "ojos": {"variante": "serio"}, "boca": {"variante": "abierta"},
    },
}


# ====================================================================== partes
def _dibujar_cola_unica(pts_contorno: list[tuple[float, float]], tip_pts: list[tuple[float, float]],
                        sombra_pts: list[tuple[float, float]], p: dict, stroke_w: float = 5.0) -> str:
    d = curva_catmull_rom(pts_contorno, cerrada=True, tension=0.5)
    t_d = curva_catmull_rom(tip_pts, cerrada=True, tension=0.5)
    s_d = curva_catmull_rom(sombra_pts, cerrada=True, tension=0.5)
    return (
        f'<path d="{d}" fill="{p["pelaje"]}"/>'
        f'<path d="{s_d}" fill="{p["pelaje_sombra"]}" opacity="0.85"/>'
        f'<path d="{t_d}" fill="{p["cian"]}"/>'
        f'<path d="{d}" fill="none" stroke="{p["tinta"]}" stroke-width="{stroke_w:.1f}" stroke-linejoin="round" stroke-linecap="round"/>'
    )


def _svg_colas(p: dict) -> str:
    # 5 colas mullidas dispuestas en abanico detrás de la cadera.
    cola_sup_izq = _dibujar_cola_unica(
        [(286, 616), (214, 594), (124, 540), (96, 472), (126, 492), (168, 496), (176, 468), (206, 514), (258, 558), (298, 592)],
        [(96, 472), (126, 492), (168, 496), (176, 468), (192, 512), (164, 538), (128, 540)],
        [(286, 616), (214, 594), (144, 548), (172, 542), (222, 568), (288, 602)],
        p,
    )
    cola_mid_izq = _dibujar_cola_unica(
        [(292, 646), (206, 650), (112, 636), (56, 592), (96, 588), (146, 578), (156, 552), (208, 584), (264, 608), (304, 622)],
        [(56, 592), (96, 588), (146, 578), (156, 552), (170, 596), (138, 628), (102, 634)],
        [(292, 646), (206, 650), (122, 634), (166, 618), (224, 622), (296, 632)],
        p,
    )
    cola_low_izq = _dibujar_cola_unica(
        [(300, 676), (224, 704), (136, 738), (78, 718), (116, 696), (158, 668), (170, 644), (220, 658), (268, 658), (308, 652)],
        [(78, 718), (116, 696), (158, 668), (170, 644), (174, 686), (152, 722), (120, 734)],
        [(300, 676), (224, 704), (142, 732), (176, 704), (232, 686), (302, 666)],
        p,
    )
    cola_centro = (
        f'<path d="{forma_simetrica([(320, 640), (288, 708), (282, 782), (306, 822), (320, 846)], CX)}" fill="{p["pelaje"]}"/>'
        f'<path d="{forma_simetrica([(320, 756), (294, 786), (306, 822), (320, 846)], CX)}" fill="{p["aqua"]}"/>'
        f'<path d="{forma_simetrica([(320, 786), (306, 814), (320, 846)], CX)}" fill="{p["cian"]}"/>'
        f'<path d="{forma_simetrica([(320, 640), (288, 708), (282, 782), (306, 822), (320, 846)], CX)}" fill="none" stroke="{p["tinta"]}" stroke-width="5" stroke-linejoin="round"/>'
    )
    return (
        cola_centro
        + cola_low_izq + espejar_grupo_x(cola_low_izq, CX)
        + cola_mid_izq + espejar_grupo_x(cola_mid_izq, CX)
        + cola_sup_izq + espejar_grupo_x(cola_sup_izq, CX)
    )


def _svg_torso(p: dict, espalda: bool = False) -> str:
    """De espalda: sin escote en V ni flama (solo van al frente); el 23 queda también atrás."""
    ink = p["tinta"]
    # Cuello completo que entra bajo la cabeza (cero huecos al inclinarla).
    cuello = (
        f'<path d="{forma_simetrica([(320, 326), (288, 336), (286, 396), (320, 412)], CX)}" fill="{p["pelaje"]}" '
        f'stroke="{ink}" stroke-width="5.2" stroke-linejoin="round"/>'
        f'<path d="M292 346 Q320 374 348 346 L348 370 Q320 390 292 370 Z" fill="{p["pelaje_sombra"]}" opacity="0.9"/>'
    )
    # Jersey atlético completo (los hombros continúan suaves bajo los brazos).
    jersey_d = forma_simetrica([
        (320, 368), (262, 372), (228, 386), (222, 434),
        (246, 488), (250, 560), (260, 580), (320, 584),
    ], CX)
    jersey_sombra_d = curva_catmull_rom([
        (376, 382), (402, 404), (394, 488), (386, 560),
        (380, 578), (350, 578), (366, 514), (366, 436),
    ], cerrada=True)
    # Patrón de malla deportiva sutil en el jersey.
    puntos_malla = []
    for yy in range(406, 560, 14):
        off = 4 if (yy // 14) % 2 else 0
        for xx in range(258 + off, 384, 14):
            puntos_malla.append(f'<circle cx="{xx}" cy="{yy}" r="1.4" fill="{p["aqua"]}" opacity="0.48"/>')
    cuello_v = (
        f'<path d="M276 372 L320 422 L364 372 L348 370 L320 400 L292 370 Z" fill="{p["teal"]}" stroke="{ink}" stroke-width="4" stroke-linejoin="round"/>'
        f'<path d="M282 372 L320 412 L358 372" fill="none" stroke="{p["cian"]}" stroke-width="3.5"/>'
    )
    # Número 23 dibujado con geometría deportiva limpia (alto contraste automático).
    num_color = p.get("numero", p["teal"])
    num_borde = p.get("numero_borde", ink)
    if p["jersey"].upper() in ("#162447", "#0E1629", "#142429"):
        num_color = p.get("numero", p["aqua"])
        num_borde = p["tinta"]
    num_23 = (
        f'<g transform="translate(320 494)">'
        f'<text x="0" y="18" text-anchor="middle" font-family="Arial Black, Impact, sans-serif" '
        f'font-size="82" font-weight="900" letter-spacing="-4" fill="{num_color}" '
        f'stroke="{num_borde}" stroke-width="3.5" paint-order="stroke fill">23</text>'
        f'</g>'
    )
    borde_jersey = (
        f'<path d="M254 558 Q320 572 386 558" fill="none" stroke="{p["cian"]}" stroke-width="6" stroke-linecap="round"/>'
    )
    # Short atlético completo + flama blanca + cintas flag-football teal.
    short_d = forma_simetrica([
        (320, 560), (252, 562), (242, 608), (232, 686),
        (294, 694), (316, 636), (320, 628),
    ], CX)
    short_luz_d = curva_catmull_rom([(254, 576), (282, 574), (274, 668), (244, 672)], cerrada=True)
    flama = (
        f'<g transform="translate(268 648) scale(0.9)">'
        f'<path d="M0 18 C-14 14 -16 -4 -6 -16 C-8 -4 0 -4 2 -14 C14 -6 16 14 0 18 Z" fill="{p["pelaje"]}"/>'
        f'<path d="M0 14 C-6 12 -6 4 -2 -2 C4 2 6 12 0 14 Z" fill="{p["cian"]}"/>'
        f'</g>'
    )
    franja_izq = f'<path d="M248 568 L236 686" fill="none" stroke="{p["pelaje"]}" stroke-width="6" stroke-linecap="round"/>'
    franja_der = f'<path d="M392 568 L404 686" fill="none" stroke="{p["pelaje"]}" stroke-width="6" stroke-linecap="round"/>'
    cinturon = f'<path d="M252 564 Q320 576 388 564 L388 584 Q320 596 252 584 Z" fill="{p["short_luz"]}" stroke="{ink}" stroke-width="4.5" stroke-linejoin="round"/>'
    bandera_izq = (
        f'<path d="M262 580 L252 582 L238 696 L254 708 L268 692 Z" fill="{p["cian"]}" stroke="{ink}" stroke-width="4.5" stroke-linejoin="round"/>'
        f'<path d="M256 592 L246 684" fill="none" stroke="{p["aqua"]}" stroke-width="3.5" stroke-linecap="round"/>'
    )
    bandera_der = (
        f'<path d="M378 580 L388 582 L404 700 L388 712 L374 694 Z" fill="{p["cian"]}" stroke="{ink}" stroke-width="4.5" stroke-linejoin="round"/>'
        f'<path d="M384 592 L396 686" fill="none" stroke="{p["aqua"]}" stroke-width="3.5" stroke-linecap="round"/>'
    )
    if espalda:
        cuello_v = flama = ""
    return (
        cuello
        + cel_path(jersey_d, p["jersey"], stroke=ink, stroke_width=5.4,
                   sombra_d=jersey_sombra_d, sombra_color=p["jersey_sombra"], sombra_op=0.95)
        + "".join(puntos_malla)
        + cuello_v + borde_jersey + num_23
        + cel_path(short_d, p["short"], stroke=ink, stroke_width=5.2,
                   luz_d=short_luz_d, luz_color=p["short_luz"], luz_op=0.75)
        + franja_izq + franja_der + flama + cinturon + bandera_izq + bandera_der
    )


def _svg_muslo_partes(lado: str, p: dict) -> tuple[str, str]:
    ink = p["tinta"]
    px, py = (274, 592) if lado == "izq" else (366, 592)
    kx, ky = (270, 742) if lado == "izq" else (370, 742)
    d = capsula((px, py), (kx, ky), 30, 23)
    sombra = f'<path d="{capsula((px + (10 if lado == "izq" else -10), py + 24), (kx + (8 if lado == "izq" else -8), ky - 6), 11, 9)}" fill="{p["pelaje_sombra"]}" opacity="0.85"/>'
    contorno = f'<path d="{d}" fill="none" stroke="{ink}" stroke-width="10.4" stroke-linejoin="round" stroke-linecap="round"/>'
    relleno = f'<path d="{d}" fill="{p["pelaje"]}"/>{sombra}'
    return contorno, relleno


def _svg_pierna_partes(lado: str, p: dict) -> tuple[str, str]:
    ink = p["tinta"]
    sgn = -1 if lado == "izq" else 1
    kx, ky = (270, 742) if lado == "izq" else (370, 742)
    fx, fy = kx + sgn * 8, 886
    d_leg = capsula((kx, ky), (fx, fy - 12), 23, 18)
    pie_pts = [
        (fx - sgn * 22, fy - 24),
        (fx - sgn * 26, fy + 4),
        (fx - sgn * 10, fy + 16),
        (fx + sgn * 18, fy + 16),
        (fx + sgn * 34, fy + 6),
        (fx + sgn * 26, fy - 18),
        (fx + sgn * 12, fy - 28),
    ]
    d_pie = curva_catmull_rom(pie_pts, cerrada=True)
    dedo1 = f'<path d="M{fx + sgn * 2:.1f} {fy + 15:.1f} Q{fx + sgn * 2:.1f} {fy - 2:.1f} {fx + sgn * 6:.1f} {fy - 6:.1f}" fill="none" stroke="{ink}" stroke-width="3.6" stroke-linecap="round"/>'
    dedo2 = f'<path d="M{fx + sgn * 18:.1f} {fy + 13:.1f} Q{fx + sgn * 18:.1f} {fy - 2:.1f} {fx + sgn * 20:.1f} {fy - 6:.1f}" fill="none" stroke="{ink}" stroke-width="3.6" stroke-linecap="round"/>'
    calceta = (
        f'<path d="M{fx - 19:.1f} {fy - 44:.1f} Q{fx:.1f} {fy - 36:.1f} {fx + 19:.1f} {fy - 44:.1f} '
        f'L{fx + 18:.1f} {fy - 26:.1f} Q{fx:.1f} {fy - 18:.1f} {fx - 18:.1f} {fy - 26:.1f} Z" fill="{p["teal"]}"/>'
        f'<path d="M{fx - 18:.1f} {fy - 35:.1f} Q{fx:.1f} {fy - 28:.1f} {fx + 18:.1f} {fy - 35:.1f}" fill="none" stroke="{p["aqua"]}" stroke-width="3.5"/>'
    )
    contorno = (
        f'<path d="{d_leg}" fill="none" stroke="{ink}" stroke-width="10.4" stroke-linejoin="round" stroke-linecap="round"/>'
        f'<path d="{d_pie}" fill="none" stroke="{ink}" stroke-width="10.4" stroke-linejoin="round"/>'
    )
    relleno = (
        f'<path d="{d_leg}" fill="{p["pelaje"]}"/>'
        f'<path d="{capsula((kx - sgn * 7, ky + 12), (fx - sgn * 5, fy - 24), 9, 7)}" fill="{p["pelaje_sombra"]}" opacity="0.8"/>'
        f'{calceta}'
        f'<path d="{d_pie}" fill="{p["pelaje"]}"/>'
        f'{dedo1}{dedo2}'
    )
    return contorno, relleno


def _svg_brazo_partes(lado: str, p: dict) -> tuple[str, str]:
    ink = p["tinta"]
    sx, sy = (236, 396) if lado == "izq" else (404, 396)
    ex, ey = (208, 496) if lado == "izq" else (432, 496)
    dx, dy = ex - sx, ey - sy
    L = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    s_len = 50.0
    mx, my = sx + ux * s_len, sy + uy * s_len
    d_arm = capsula((sx, sy), (ex, ey), 21, 18)
    d_sleeve = capsula((sx, sy), (mx, my), 26, 24)
    c_l = (mx + nx * 21.5 - ux * 6, my + ny * 21.5 - uy * 6)
    c_r = (mx - nx * 21.5 - ux * 6, my - ny * 21.5 - uy * 6)
    c_m = (mx + ux * 1.5, my + uy * 1.5)
    contorno = (
        f'<path d="{d_arm}" fill="none" stroke="{ink}" stroke-width="10.0" stroke-linejoin="round" stroke-linecap="round"/>'
        f'<path d="{d_sleeve}" fill="none" stroke="{ink}" stroke-width="10.4" stroke-linejoin="round" stroke-linecap="round"/>'
    )
    relleno = (
        f'<path d="{d_arm}" fill="{p["pelaje"]}"/>'
        f'<path d="{capsula((sx + nx * 5, sy + ny * 5 + 16), (ex + nx * 4, ey + ny * 4 - 4), 7.5, 6)}" fill="{p["pelaje_sombra"]}" opacity="0.8"/>'
        f'<path d="{d_sleeve}" fill="{p["jersey"]}"/>'
        f'<path d="M{c_l[0]:.1f} {c_l[1]:.1f} Q{c_m[0]:.1f} {c_m[1]:.1f} {c_r[0]:.1f} {c_r[1]:.1f}" '
        f'fill="none" stroke="{p["cian"]}" stroke-width="5.2" stroke-linecap="round"/>'
    )
    return contorno, relleno


def _svg_antebrazo_partes(lado: str, p: dict) -> tuple[str, str]:
    ink = p["tinta"]
    ex, ey = (208, 496) if lado == "izq" else (432, 496)
    wx, wy = (180, 588) if lado == "izq" else (460, 588)
    dx, dy = wx - ex, wy - ey
    L = (dx * dx + dy * dy) ** 0.5 or 1.0
    ux, uy = dx / L, dy / L
    nx, ny = -uy, ux
    d = capsula((ex, ey), (wx, wy), 18, 13.5)
    w1x, w1y = wx - ux * 16, wy - uy * 16
    w2x, w2y = wx - ux * 4, wy - uy * 4
    pts_band = [
        (w1x + nx * 15, w1y + ny * 15),
        (w1x - nx * 15, w1y - ny * 15),
        (w2x - nx * 14, w2y - ny * 14),
        (w2x + nx * 14, w2y + ny * 14),
    ]
    d_band = " ".join(
        [f"M{pts_band[0][0]:.1f} {pts_band[0][1]:.1f}"]
        + [f"L{qx:.1f} {qy:.1f}" for qx, qy in pts_band[1:]]
        + ["Z"]
    )
    contorno = f'<path d="{d}" fill="none" stroke="{ink}" stroke-width="10.0" stroke-linejoin="round" stroke-linecap="round"/>'
    relleno = (
        f'<path d="{d}" fill="{p["pelaje"]}"/>'
        f'<path d="{capsula((ex + nx * 4, ey + ny * 4 + 10), (wx + nx * 3, wy + ny * 3 - 10), 6, 4.5)}" fill="{p["pelaje_sombra"]}" opacity="0.8"/>'
        f'<path d="{d_band}" fill="{p["teal"]}" stroke="{ink}" stroke-width="3.6" stroke-linejoin="round"/>'
    )
    return contorno, relleno


def _svg_mano_variante(lado: str, variante: str, p: dict) -> str:
    ink = p["tinta"]
    wx, wy = (180, 588) if lado == "izq" else (460, 588)
    # Dibujar mano base orientada para la izquierda y espejar para la derecha.
    if variante == "puno":
        inner = (
            f'<path d="{curva_catmull_rom([(166, 586), (192, 586), (196, 616), (186, 632), (164, 628), (158, 608)], True)}" '
            f'fill="{p["pelaje"]}" stroke="{ink}" stroke-width="4.6" stroke-linejoin="round"/>'
            f'<path d="M167 606 H192 M173 606 V624 M182 606 V624" fill="none" stroke="{ink}" stroke-width="3.2" stroke-linecap="round"/>'
            f'<path d="M192 598 Q200 604 192 614" fill="none" stroke="{ink}" stroke-width="3.5" stroke-linecap="round"/>'
        )
    elif variante == "senala":
        inner = (
            f'<path d="{curva_catmull_rom([(166, 586), (190, 586), (194, 616), (186, 628), (184, 660), (176, 664), (172, 658), (172, 628), (158, 614)], True)}" '
            f'fill="{p["pelaje"]}" stroke="{ink}" stroke-width="4.5" stroke-linejoin="round"/>'
            f'<path d="M166 610 H188 M175 612 V626" fill="none" stroke="{ink}" stroke-width="3" stroke-linecap="round"/>'
        )
    elif variante == "agarra":
        inner = (
            f'<path d="{curva_catmull_rom([(166, 586), (194, 586), (200, 612), (192, 634), (174, 640), (158, 628), (156, 606)], True)}" '
            f'fill="{p["pelaje"]}" stroke="{ink}" stroke-width="4.6" stroke-linejoin="round"/>'
            f'<path d="M162 604 C172 612 184 612 194 606 M166 620 C176 626 186 626 192 620" fill="none" stroke="{ink}" stroke-width="3.2" stroke-linecap="round"/>'
        )
    elif variante == "paz":
        inner = (
            f'<path d="{curva_catmull_rom([(166, 586), (192, 586), (195, 618), (186, 628), (190, 662), (180, 664), (176, 630), (168, 664), (158, 660), (164, 626), (158, 608)], True)}" '
            f'fill="{p["pelaje"]}" stroke="{ink}" stroke-width="4.4" stroke-linejoin="round"/>'
            f'<path d="M174 612 H190" fill="none" stroke="{ink}" stroke-width="3" stroke-linecap="round"/>'
        )
    else:  # abierta
        inner = (
            f'<path d="{curva_catmull_rom([(166, 586), (192, 586), (198, 608), (192, 624), (184, 650), (177, 650), (177, 628), (171, 654), (163, 652), (165, 628), (158, 648), (150, 644), (156, 616), (144, 624), (141, 616), (156, 598)], True)}" '
            f'fill="{p["pelaje"]}" stroke="{ink}" stroke-width="4.3" stroke-linejoin="round"/>'
        )
    if lado == "der":
        return espejar_grupo_x(inner, CX)
    return inner


def _svg_cabeza(p: dict, espalda: bool = False) -> str:
    """De espalda: mismas orejas y silueta, sin cara, con la nuca dibujada."""
    ink = p["tinta"]
    # Orejas altas de zorra con 3 capas (exterior, interior claro, cavidad cian/teal).
    oreja_izq_d = curva_catmull_rom([
        (232, 214), (200, 146), (204, 48), (242, 78), (278, 140), (288, 198),
    ], cerrada=True)
    oreja_in_izq = curva_catmull_rom([
        (238, 196), (214, 140), (218, 82), (246, 108), (270, 158), (272, 196),
    ], cerrada=True)
    mechon_oreja = curva_catmull_rom([
        (202, 174), (174, 144), (202, 144), (188, 118), (222, 126), (240, 168),
    ], cerrada=True)
    oreja_izq = (
        f'<path d="{oreja_izq_d}" fill="{p["pelaje"]}" stroke="{ink}" stroke-width="5.6" stroke-linejoin="round"/>'
        + ("" if espalda else f'<path d="{oreja_in_izq}" fill="url(#kz_ear_grad)"/>') +
        f'<path d="{mechon_oreja}" fill="{p["aqua"]}" stroke="{ink}" stroke-width="4.2" stroke-linejoin="round"/>'
    )
    # Silueta orgánica de la cabeza con mechones en las mejillas.
    cabeza_d = forma_simetrica([
        (320, 176), (272, 184), (224, 214), (210, 250),
        (180, 266), (208, 286), (196, 304), (232, 314),
        (266, 336), (320, 348),
    ], CX)
    sombra_mejilla = (
        f'<path d="{curva_catmull_rom([(224, 292), (266, 326), (320, 338), (374, 326), (416, 292), (402, 320), (320, 346), (238, 320)], True)}" '
        f'fill="{p["pelaje_sombra"]}" opacity="0.72"/>'
    )
    # Marcas tribales/deportivas en la frente.
    marcas = (
        f'<path d="M320 194 C312 208 312 222 320 236 C328 222 328 208 320 194 Z" fill="{p["cian"]}"/>'
        f'<path d="M298 204 C294 214 296 226 302 232 C305 222 304 212 298 204 Z" fill="{p["aqua"]}"/>'
        f'<path d="M342 204 C346 214 344 226 338 232 C335 222 336 212 342 204 Z" fill="{p["aqua"]}"/>'
    )
    # Rubor sutil en mejillas.
    rubor = (
        f'<ellipse cx="256" cy="296" rx="16" ry="7" fill="{p["mejilla"]}" opacity="0.45"/>'
        f'<ellipse cx="384" cy="296" rx="16" ry="7" fill="{p["mejilla"]}" opacity="0.45"/>'
    )
    # Hocico y nariz brillante.
    nariz = (
        f'<path d="M306 286 Q320 278 334 286 Q332 298 320 301 Q308 298 306 286 Z" fill="{ink}"/>'
        f'<ellipse cx="315" cy="287" rx="4.5" ry="2.2" fill="#FFFFFF" opacity="0.8"/>'
    )
    base = (oreja_izq + espejar_grupo_x(oreja_izq, CX)
            + cel_path(cabeza_d, p["pelaje"], stroke=ink, stroke_width=5.6, sombra_d="", luz_d=""))
    if espalda:
        return base + (
            f'<path d="M236 318 Q320 352 404 318 Q320 336 236 318 Z" fill="{p["pelaje_sombra"]}" opacity="0.85"/>'
            f'<path d="M300 204 Q320 190 340 204" fill="none" stroke="{p["cian"]}" stroke-width="5" stroke-linecap="round"/>'
            f'<path d="M320 214 Q314 266 320 322" fill="none" stroke="{p["pelaje_sombra"]}" stroke-width="6" stroke-linecap="round"/>'
            f'<path d="M262 266 Q276 290 270 314 M378 266 Q364 290 370 314" fill="none" stroke="{p["pelaje_sombra"]}" '
            f'stroke-width="5" stroke-linecap="round"/>')
    return (
        base
        + sombra_mejilla + marcas + rubor + nariz
    )


def _ojo_abierto(cx_ojo: float, cy_ojo: float, espejo: bool, p: dict,
                 pupila_escala: float = 1.0, parpado: float = 0.0) -> str:
    ink = p["tinta"]
    g = (
        f'<ellipse cx="{cx_ojo:.1f}" cy="{cy_ojo:.1f}" rx="22" ry="20" fill="#FFFFFF" stroke="{ink}" stroke-width="4.2"/>'
        f'<ellipse cx="{cx_ojo + (-2 if espejo else 2):.1f}" cy="{cy_ojo + 1:.1f}" rx="12.5" ry="15" fill="url(#kz_eye_grad)"/>'
        f'<ellipse cx="{cx_ojo + (-2 if espejo else 2):.1f}" cy="{cy_ojo + 2:.1f}" rx="{6.2 * pupila_escala:.1f}" ry="{7.8 * pupila_escala:.1f}" fill="{ink}"/>'
        f'<circle cx="{cx_ojo + (-6 if espejo else -3):.1f}" cy="{cy_ojo - 5:.1f}" r="4.8" fill="#FFFFFF"/>'
        f'<circle cx="{cx_ojo + (5 if espejo else 7):.1f}" cy="{cy_ojo + 6:.1f}" r="2.3" fill="#FFFFFF" opacity="0.9"/>'
        f'<path d="M{cx_ojo - 24:.1f} {cy_ojo - 4:.1f} Q{cx_ojo:.1f} {cy_ojo - 27 + parpado * 18:.1f} {cx_ojo + 25:.1f} {cy_ojo - 2:.1f}" '
        f'fill="none" stroke="{ink}" stroke-width="6.8" stroke-linecap="round"/>'
    )
    if parpado > 0.05:
        h = 18 * parpado
        g += (
            f'<path d="M{cx_ojo - 23:.1f} {cy_ojo - 18:.1f} L{cx_ojo + 23:.1f} {cy_ojo - 18:.1f} '
            f'L{cx_ojo + 23:.1f} {cy_ojo - 18 + h:.1f} Q{cx_ojo:.1f} {cy_ojo - 14 + h:.1f} {cx_ojo - 23:.1f} {cy_ojo - 18 + h:.1f} Z" '
            f'fill="{p["pelaje"]}"/>'
            f'<path d="M{cx_ojo - 23:.1f} {cy_ojo - 18 + h:.1f} Q{cx_ojo:.1f} {cy_ojo - 13 + h:.1f} {cx_ojo + 23:.1f} {cy_ojo - 18 + h:.1f}" '
            f'fill="none" stroke="{ink}" stroke-width="6" stroke-linecap="round"/>'
        )
    return g


def _svg_ojos(variante: str, p: dict) -> str:
    ink = p["tinta"]
    if variante == "feliz":
        return (
            f'<path d="M254 268 Q276 244 298 268" fill="none" stroke="{ink}" stroke-width="7" stroke-linecap="round"/>'
            f'<path d="M342 268 Q364 244 386 268" fill="none" stroke="{ink}" stroke-width="7" stroke-linecap="round"/>'
        )
    if variante == "cerrado":
        return (
            f'<path d="M254 264 Q276 276 298 264" fill="none" stroke="{ink}" stroke-width="6.5" stroke-linecap="round"/>'
            f'<path d="M342 264 Q364 276 386 264" fill="none" stroke="{ink}" stroke-width="6.5" stroke-linecap="round"/>'
        )
    if variante == "guino":
        return (
            _ojo_abierto(276, 260, False, p)
            + f'<path d="M342 264 Q364 246 386 264" fill="none" stroke="{ink}" stroke-width="7" stroke-linecap="round"/>'
        )
    if variante == "serio":
        return _ojo_abierto(276, 262, False, p, parpado=0.45) + _ojo_abierto(364, 262, True, p, parpado=0.45)
    if variante == "enojado":
        return (
            _ojo_abierto(276, 262, False, p, pupila_escala=0.88, parpado=0.35)
            + _ojo_abierto(364, 262, True, p, pupila_escala=0.88, parpado=0.35)
            + f'<path d="M252 238 L302 252 M388 238 L338 252" stroke="{ink}" stroke-width="6.2" stroke-linecap="round"/>'
        )
    if variante == "sorpresa":
        return (
            _ojo_abierto(276, 258, False, p, pupila_escala=0.72)
            + _ojo_abierto(364, 258, True, p, pupila_escala=0.72)
            + f'<path d="M254 232 Q276 222 296 232 M344 232 Q364 222 386 232" fill="none" stroke="{ink}" stroke-width="4.5" stroke-linecap="round"/>'
        )
    return _ojo_abierto(276, 260, False, p) + _ojo_abierto(364, 260, True, p)


def _svg_boca(variante: str, p: dict) -> str:
    ink = p["tinta"]
    if variante == "abierta":
        return (
            f'<path d="M294 310 Q320 338 346 310 Q320 318 294 310 Z" fill="{ink}"/>'
            f'<path d="M306 320 Q320 331 334 320 Q320 316 306 320 Z" fill="{p["lengua"]}"/>'
            f'<path d="M294 310 Q320 338 346 310" fill="none" stroke="{ink}" stroke-width="4" stroke-linecap="round"/>'
        )
    if variante == "grito":
        return (
            f'<path d="M290 308 Q320 304 350 308 Q346 340 320 342 Q294 340 290 308 Z" fill="{ink}"/>'
            f'<path d="M298 310 H342 L338 318 Q320 321 302 318 Z" fill="#FFFFFF"/>'
            f'<path d="M304 331 Q320 322 336 331 Q320 341 304 331 Z" fill="{p["lengua"]}"/>'
        )
    if variante == "neutra":
        return f'<path d="M302 314 Q320 318 338 314" fill="none" stroke="{ink}" stroke-width="4.6" stroke-linecap="round"/>'
    if variante == "o":
        return (
            f'<ellipse cx="320" cy="318" rx="10" ry="12" fill="{ink}"/>'
            f'<ellipse cx="320" cy="323" rx="6" ry="5" fill="{p["lengua"]}"/>'
        )
    # sonrisa
    return (
        f'<path d="M320 300 V308 M296 310 Q308 323 320 308 Q332 323 344 310" '
        f'fill="none" stroke="{ink}" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round"/>'
    )


def vista_espalda(paleta: dict) -> dict[str, str]:
    """Dibujo de espalda de las piezas que cambian; el motor lo usa en los giros."""
    p = {**PALETA_BASE, **(paleta or {})}
    return {"torso": _svg_torso(p, espalda=True), "cabeza": _svg_cabeza(p, espalda=True)}


def construir(paleta: dict | None = None, opciones: dict | None = None) -> pz.ModeloRig:
    """Construye el rig completo de Kitzu con capas orgánicas, sin huecos y con anclas."""
    p = {**PALETA_BASE, **(paleta or {})}
    del opciones
    ink = p["tinta"]
    defs = (
        gradiente_lineal("kz_ear_grad", [(0.0, p["teal"]), (0.55, p["cian"]), (1.0, p["aqua"])], 0, 0, 0, 1)
        + gradiente_linear_eye(p)
    )
    mi_c, mi_r = _svg_muslo_partes("izq", p)
    md_c, md_r = _svg_muslo_partes("der", p)
    pi_c, pi_r = _svg_pierna_partes("izq", p)
    pd_c, pd_r = _svg_pierna_partes("der", p)
    bi_c, bi_r = _svg_brazo_partes("izq", p)
    bd_c, bd_r = _svg_brazo_partes("der", p)
    ai_c, ai_r = _svg_antebrazo_partes("izq", p)
    ad_c, ad_r = _svg_antebrazo_partes("der", p)
    lista_piezas = [
        pz.Pieza(
            id="colas", nombre="Colas", padre=None, z=0, pivote=[CX, 624],
            bbox=[54, 464, 532, 386], centroide=[CX, 650], area=82000,
            colores=[ink, p["pelaje"], p["cian"], p["aqua"]],
            svg_raw=_svg_colas(p),
        ),
        pz.Pieza(
            id="muslo-izq", nombre="Muslo izquierdo", padre="torso", z=16, pivote=[274, 592],
            bbox=[238, 560, 74, 210], centroide=[272, 668], area=11000,
            colores=[ink, p["pelaje"]],
            svg_raw=mi_r, svg_contorno=mi_c, grupo_contorno="pierna-izq-cad",
        ),
        pz.Pieza(
            id="muslo-der", nombre="Muslo derecho", padre="torso", z=16, pivote=[366, 592],
            bbox=[328, 560, 74, 210], centroide=[368, 668], area=11000,
            colores=[ink, p["pelaje"]],
            svg_raw=md_r, svg_contorno=md_c, grupo_contorno="pierna-der-cad",
        ),
        pz.Pieza(
            id="pierna-izq", nombre="Pierna izquierda", padre="muslo-izq", z=18, pivote=[270, 742],
            bbox=[228, 720, 82, 186], centroide=[266, 820], area=9500,
            colores=[ink, p["pelaje"], p["teal"]],
            svg_raw=pi_r, svg_contorno=pi_c, grupo_contorno="pierna-izq-cad",
            anclas={"pie_izq": [262, 902]},
        ),
        pz.Pieza(
            id="pierna-der", nombre="Pierna derecha", padre="muslo-der", z=18, pivote=[370, 742],
            bbox=[330, 720, 82, 186], centroide=[374, 820], area=9500,
            colores=[ink, p["pelaje"], p["teal"]],
            svg_raw=pd_r, svg_contorno=pd_c, grupo_contorno="pierna-der-cad",
            anclas={"pie_der": [378, 902]},
        ),
        pz.Pieza(
            id="torso", nombre="Torso", padre=None, z=22, pivote=[CX, 560],
            bbox=[220, 326, 200, 390], centroide=[CX, 520], area=42000,
            colores=[ink, p["jersey"], p["teal"], p["cian"], p["short"]],
            svg_raw=_svg_torso(p),
            anclas={"cuello": [CX, 366], "pecho": [CX, 494], "cadera": [CX, 568], "suelo": [CX, 904]},
        ),
        pz.Pieza(
            id="brazo-izq", nombre="Brazo izquierdo", padre="torso", z=28, pivote=[236, 396],
            bbox=[186, 372, 78, 146], centroide=[222, 444], area=6800,
            colores=[ink, p["pelaje"], p["jersey"], p["cian"]],
            svg_raw=bi_r, svg_contorno=bi_c, grupo_contorno="brazo-izq-cad",
        ),
        pz.Pieza(
            id="brazo-der", nombre="Brazo derecho", padre="torso", z=28, pivote=[404, 396],
            bbox=[376, 372, 78, 146], centroide=[418, 444], area=6800,
            colores=[ink, p["pelaje"], p["jersey"], p["cian"]],
            svg_raw=bd_r, svg_contorno=bd_c, grupo_contorno="brazo-der-cad",
        ),
        pz.Pieza(
            id="antebrazo-izq", nombre="Antebrazo izquierdo", padre="brazo-izq", z=29, pivote=[208, 496],
            bbox=[164, 476, 62, 126], centroide=[194, 540], area=4600,
            colores=[ink, p["pelaje"], p["teal"]],
            svg_raw=ai_r, svg_contorno=ai_c, grupo_contorno="brazo-izq-cad",
        ),
        pz.Pieza(
            id="antebrazo-der", nombre="Antebrazo derecho", padre="brazo-der", z=29, pivote=[432, 496],
            bbox=[414, 476, 62, 126], centroide=[446, 540], area=4600,
            colores=[ink, p["pelaje"], p["teal"]],
            svg_raw=ad_r, svg_contorno=ad_c, grupo_contorno="brazo-der-cad",
        ),
        pz.Pieza(
            id="mano-izq", nombre="Mano izquierda", padre="antebrazo-izq", z=30, pivote=[180, 588],
            bbox=[140, 582, 62, 76], centroide=[174, 616], area=2800,
            colores=[ink, p["pelaje"]],
            svg_raw=_svg_mano_variante("izq", "abierta", p),
            variantes_svg={v: _svg_mano_variante("izq", v, p) for v in ("abierta", "puno", "senala", "agarra", "paz")},
            anclas={"mano_izq": [174, 618]},
        ),
        pz.Pieza(
            id="mano-der", nombre="Mano derecha", padre="antebrazo-der", z=30, pivote=[460, 588],
            bbox=[438, 582, 62, 76], centroide=[466, 616], area=2800,
            colores=[ink, p["pelaje"]],
            svg_raw=_svg_mano_variante("der", "abierta", p),
            variantes_svg={v: _svg_mano_variante("der", v, p) for v in ("abierta", "puno", "senala", "agarra", "paz")},
            anclas={"mano_der": [466, 618]},
        ),
        pz.Pieza(
            id="cabeza", nombre="Cabeza", padre="torso", z=40, pivote=[CX, 344],
            bbox=[176, 66, 288, 286], centroide=[CX, 240], area=48000,
            colores=[ink, p["pelaje"], p["cian"], p["aqua"], p["teal"]],
            svg_raw=_svg_cabeza(p),
            anclas={"cabeza_top": [CX, 178], "rostro": [CX, 266]},
        ),
        pz.Pieza(
            id="ojos", nombre="Ojos", padre="cabeza", z=42, pivote=[CX, 260],
            bbox=[250, 226, 140, 56], centroide=[CX, 260], area=3200,
            colores=[ink, p["ojo_mid"], p["ojo_bot"]],
            svg_raw=_svg_ojos("normal", p),
            variantes_svg={v: _svg_ojos(v, p) for v in ("normal", "feliz", "guino", "serio", "enojado", "sorpresa", "cerrado")},
            anclas={"ojos": [CX, 260]},
        ),
        pz.Pieza(
            id="boca", nombre="Boca", padre="cabeza", z=43, pivote=[CX, 314],
            bbox=[288, 300, 64, 46], centroide=[CX, 318], area=900,
            colores=[ink, p["lengua"]],
            svg_raw=_svg_boca("sonrisa", p),
            variantes_svg={v: _svg_boca(v, p) for v in ("sonrisa", "abierta", "grito", "neutra", "o")},
            anclas={"boca": [CX, 316]},
        ),
    ]
    return pz.ModeloRig(
        ancho=LIENZO[0], alto=LIENZO[1], piezas=lista_piezas,
        defs_svg=defs, paleta=dict(p), plantilla=NOMBRE,
    )


def gradiente_linear_eye(p: dict) -> str:
    return gradiente_lineal("kz_eye_grad", [(0.0, p["ojo_top"]), (0.45, p["ojo_mid"]), (1.0, p["ojo_bot"])], 0, 0, 0, 1)
