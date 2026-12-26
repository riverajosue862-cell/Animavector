#!/usr/bin/env python
"""Animaciones vectoriales de Kitzu (#23, White Foxies): los 6 esquives de la biblioteca de referencias.

Uso (desde C:\\ruta\\a\\Animavector):
    py animaciones\\kitzu\\generar_kitzu_animacion.py                      # los 6 esquives (+ 8 bits)
    py animaciones\\kitzu\\generar_kitzu_animacion.py --solo mov_dip,mov_spin --sin-8bit
    py animaciones\\kitzu\\generar_kitzu_animacion.py --claves <dir>       # hoja de poses clave (depuracion)

El motor (claves -> PCHIP -> IK de piernas con pies plantados -> SVG/PNG -> validacion -> 8 bits) y las claves de
cada esquive viven en `vectorizador/coreografia.py`, el mismo que usa `py cli.py movimiento` para cualquier otra
accion. Aqui queda lo propio de estos 6 clips: el analisis cuadro a cuadro de la referencia, `analisis.md`,
`indice.json` y `LEEME.md`.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from vectorizador import animacion  # noqa: E402
from vectorizador import coreografia as co  # noqa: E402
from vectorizador import piezas as pz  # noqa: E402

AQUI = Path(__file__).resolve().parent
FPS = co.FPS
PALETA = co.KITZU.paleta
LIENZO = co.KITZU.lienzo
CLIPS = {n: co.MOVIMIENTOS[n] for n in ("mov_dip", "mov_hip_flip", "mov_dip_spin", "mov_cut_back", "mov_s", "mov_spin")}
GENERADOR = "animaciones/kitzu/generar_kitzu_animacion.py"


def construir_kitzu():
    return co.construir("kitzu")


def info_referencia(nombre: str) -> dict:
    return co.info_referencia(f"referencias/movimientos/{nombre}")


# ====================================================================== analisis de la referencia (texto)
# Cada cuadro: (n, observado, uso). Los angulos son estimaciones a ojo sobre la hoja a 384 px (+-10 grados).
VISTA_GENERAL = ("Los clips son cortes de redes sociales: hay cortes de camara, primeros planos, rotulos rojos, otros "
                 "atletas y tarjetas finales; el atleta se ve de perfil o 3/4 y Kitzu es un rig frontal. Las "
                 "inclinaciones hacia delante se traducen en escorzo (sy) y caida de cadera.")

ANALISIS = {
    "mov_dip": {
        "cuadros": [
            (1, "Trote de perfil hacia el borde izquierdo; tronco casi vertical (5-10° al frente); codos a ~90° con las manos junto a la cadera; pierna trasera extendida. No se ve balón.", "trote"),
            (2, "Tronco vertical; el brazo adelantado se extiende a la altura del hombro con la mano abierta (alcance); la otra pierna carga atrás.", "trote"),
            (3, "Lleva/recibe el balón con ambas manos a la altura del pecho; tronco vertical; rodillas ~30-40° de flexión y pies casi juntos cerca del suelo.", "trote con balón"),
            (4, "Plano recortado por el rótulo «DIP»: tronco inclinado, balón junto a la cabeza, zancada con pierna trasera atrás.", "parcial"),
            (5, "Primer plano del rostro (corte de cámara).", "NO UTILIZABLE"),
            (6, "Medio plano: hombros girados hacia la cámara, balón en la mano adelantada a la altura del pecho, el otro brazo doblado cruzando el cuerpo.", "giro de hombros"),
            (7, "Plano completo casi frontal: apoyo ancho (1.5-2× el ancho de hombros), rodillas ~100-120°, tronco vertical con ladeo de ~8°, brazos abiertos casi horizontales (balón en una mano).", "CLAVE: preparación del quiebre"),
            (8, "Dip máximo: cadera a la altura de las rodillas, tronco inclinado 35-45° y rotado; un brazo por encima de la cabeza con el balón, el otro extendido al costado.", "CLAVE: dip"),
            (9, "Mantiene el dip: cadera baja, tronco 40-50°, balón bajado hacia el suelo en la mano del lado de la cámara, mano libre al costado; la bandera azul cuelga de la cadera.", "CLAVE: sostén"),
            (10, "Encuadre cortado en el borde derecho: solo media figura agachada.", "parcial"),
            (11, "Primer plano de un zapato sobre el pasto.", "NO UTILIZABLE"),
        ],
        "fases": [
            ("Aproximación con balón", "#1-#4 · 0.0-0.8 s", "0.00-0.60 s", "Trote de 2 pasos de 0.30 s con el balón abrazado en el brazo derecho; tronco casi vertical (-3°)."),
            ("Giro de hombros", "#6 · 1.0 s", "0.60-1.00 s", "La cadera baja 20-30 px y el torso se inclina -7° hacia el lado del quiebre; el brazo libre se separa."),
            ("Salto lateral y apoyo ancho", "#7 · 1.2 s", "1.00-1.20 s", "Vuelo corto (34 px de altura) y aterrizaje con los pies a ±115 px del eje y brazos casi horizontales."),
            ("Dip", "#8-#9 · 1.4-1.8 s", "1.20-1.80 s", "Cadera 140-150 px más baja (rodillas por fuera de los pies), torso -14°/-18° con escorzo (sy 0.90-0.92); el balón sube sobre la cabeza y luego baja."),
            ("Salida (inferida)", "no legible (#10 recortado, #11 zapato)", "1.80-2.33 s", "Empuje, los pies vuelven a ±70 px del eje y 2 zancadas rápidas de 0.17 s con inclinación -11°. No hay cuadros utilizables que respalden la salida."),
        ],
        "limites": ["El balón no se ve en #1-#2; Kitzu lo lleva desde el inicio.",
                    "Los cuadros 5, 10 y 11 no sirven; entre 0.8 s y 1.0 s y después de 1.8 s la referencia no muestra el cuerpo completo."],
    },
    "mov_hip_flip": {
        "cuadros": [
            (1, "Trote hacia la cámara, tronco vertical, mano libre con guante.", "trote"),
            (2, "Paso con tronco vertical, un brazo adelantado a la cintura, rodillas flexionadas; la mirada sube.", "preparación del salto"),
            (3, "Salto: ambos pies fuera del suelo, brazos casi verticales arriba (recepción en el aire), cuerpo estirado.", "CLAVE: despegue"),
            (4, "Cima del salto: cuerpo extendido, piernas colgando detrás, brazos arriba.", "CLAVE: pico"),
            (5, "Aterrizaje: balón junto al hombro (mano cerca de la oreja, codo ~90°), otro brazo flexionado; rodillas ligeramente flexionadas.", "CLAVE: aterrizaje"),
            (6, "Balón en cuna (pecho/cintura) con ambas manos; tronco girado 15-20°.", "cuna"),
            (7, "Plano medio: balón al pecho con ambas manos, cadera baja (rodilla ~120°), pie trasero apoyado en la punta.", "cuna"),
            (8, "Igual que el 7, más cerca de la cámara y más frontal.", "cuna"),
            (9, "Tronco rotado ~30°; balón en la mano derecha bajo junto a la cadera; brazo izquierdo extendido horizontal; cadera baja.", "CLAVE: inicio del giro"),
            (10, "Cadera de perfil (60-90°), brazo libre abierto; el defensor llega por la derecha del encuadre buscando la bandera.", "giro"),
            (11, "Ya casi de espalda (120-150°): camiseta negra y bandera azul visibles; aparece un balón alto en el aire al borde del encuadre.", "giro"),
            (12, "De espalda completa (~180°), brazos a los lados.", "CLAVE: espalda"),
            (13, "De frente otra vez: balón en la mano derecha a la altura de la cadera, brazo izquierdo extendido (como en #9).", "CLAVE: cierra la vuelta"),
            (14, "Primer plano del balón.", "NO UTILIZABLE"),
        ],
        "fases": [
            ("Trote de aproximación", "#1-#2 · 2.27-2.47 s", "0.00-0.25 s", "1 paso de 0.25 s, sin balón."),
            ("Salto y recepción", "#3-#4 · 2.67-2.87 s", "0.33-0.75 s", "Se carga (cadera +44 px), despega con los brazos en V, pico a 88 px de altura con los brazos arriba; el balón aparece al cerrarse las manos."),
            ("Aterrizaje y cuna", "#5-#8 · 3.07-3.67 s", "0.75-1.15 s", "Balón junto al hombro y luego en cuna; rodillas flexionadas."),
            ("Giro de cadera", "#9-#12 · 3.87-4.47 s", "1.15-2.35 s", "El peso pasa al pie derecho (pivote, eje +54 px); giro continuo 0°→360° con la espalda a la cámara hacia t=1.95 s; balón en la mano derecha a la cadera y brazo izquierdo abierto."),
            ("Cierre", "#13 · 4.67 s", "2.35-2.83 s", "De frente otra vez, el pie izquierdo vuelve a plantarse y Kitzu muestra el balón."),
        ],
        "limites": ["La referencia muestra una vuelta completa de frente a frente (#9 → #12 → #13); la nota del manifiesto habla de 180°. Kitzu sigue lo que se ve (360°).",
                    "En #11 el balón aparece alto en el aire; Kitzu no lo reproduce (conserva el balón en la mano)."],
    },
    "mov_dip_spin": {
        "cuadros": [
            (1, "Postura ancha de frente, rodillas ligeramente flexionadas, brazos bajos; guantes rojos.", "apoyo ancho"),
            (2, "Plano recortado: zancada ancha, un pie adelante con zapatilla blanca, tronco ladeado.", "paso"),
            (3, "Atleta pequeña a media distancia en un paso en el aire, un pie levantado; rótulo «DIP & SPIN».", "salto corto"),
            (4, "Apoyada en una pierna, la otra levantada hacia atrás; tronco vertical.", "apoyo en un pie"),
            (5, "Casi de espaldas; bandera roja en la cadera; empieza a agacharse (la parte baja queda cortada por el rótulo).", "inicio del dip"),
            (6, "Dip profundo de frente: balón al costado/cadera en una mano, una rodilla casi en el suelo, el otro pie plantado; tronco casi vertical.", "CLAVE: dip"),
            (7, "Plano general: agachada muy baja, una mano toca el pasto, balón en la otra; un defensor se lanza por detrás.", "CLAVE: spin bajo"),
            (8, "Plano cerrado con el defensor encima; ella sigue agachada con el balón al frente.", "spin"),
            (9, "Salida: tronco girado, balón a un lado, un pie empuja el suelo.", "CLAVE: salida"),
            (10, "Salida de carrera: tronco inclinado ~45° al frente, pierna trasera extendida, brazos atrás.", "CLAVE: salida"),
            (11, "Primer plano de un zapato.", "NO UTILIZABLE"),
            (12, "Campo vacío con el rótulo (tarjeta final).", "NO UTILIZABLE"),
        ],
        "fases": [
            ("Apoyo ancho", "#1-#4 · 5.1-5.7 s", "0.00-0.55 s", "Apoyo ancho (pies a ±72 px), cambio de peso, salto corto y caída sobre el pie derecho; el cuerpo se desplaza a la derecha."),
            ("Dip", "#5-#6 · 5.9-6.1 s", "0.55-0.95 s", "El eje del cuerpo se coloca sobre el pie de apoyo (+54 px); la cadera baja de 28 a 140 px."),
            ("Spin bajo", "#7-#8 · 6.3-6.5 s", "0.78-1.62 s", "Giro de 360° sobre el pie derecho con la cadera a 125-150 px y el pie izquierdo libre a 8 px del suelo."),
            ("Salida opuesta", "#9-#10 · 6.7-6.9 s", "1.62-2.33 s", "De frente, empuje y 3 zancadas con inclinación -14° hacia la izquierda de pantalla (la aproximación fue hacia la derecha)."),
        ],
        "limites": ["Los cuadros 11 y 12 no sirven. En #6-#8 la atleta apoya una rodilla y una mano; Kitzu no tiene rodilla en el suelo (el rig frontal solo flexiona hacia afuera) y usa cadera baja + pie libre."],
    },
    "mov_cut_back": {
        "cuadros": [
            (1, "Trote hacia la cámara con el balón a la cadera; tronco inclinado ~10° al frente.", "trote"),
            (2, "Pequeño salto: ambos pies casi juntos, un brazo atrás con la mano abierta.", "trote / salto"),
            (3, "Ambos brazos extendidos a los lados a la altura del hombro, rodillas flexionadas, pies juntos (aterrizaje).", "CLAVE: frenado"),
            (4, "Balón junto al hombro, una pierna en el aire hacia atrás, tronco ligeramente atrás.", "frenado"),
            (5, "De frente, balón al pecho con ambas manos, rodillas ligeramente flexionadas.", "CLAVE: set"),
            (6, "De frente, peso atrás, balón a la altura de la cintura; la mano libre rechaza el brazo del defensor (derecha del encuadre).", "frenado"),
            (7, "Plantada profunda: tronco inclinado ~45° al frente, pie exterior muy abierto, manos bajas, defensor encima.", "CLAVE: plantada"),
            (8, "El corte: el tronco se inclina al lado contrario, balón alto con una mano, el defensor pasa de largo.", "CLAVE: corte"),
            (9, "Agachado e inclinado sobre la pierna de apoyo, el brazo con el balón arriba.", "corte"),
            (10, "Torso girado (de espalda parcial: se ve el short azul), balón al hombro; el defensor sobrepasa.", "giro"),
            (11, "Inclinado fuerte hacia un lado con un brazo extendido; el defensor queda atrás.", "salida"),
            (12, "Tarjeta final: de pie de frente, manos a la cintura.", "NO UTILIZABLE"),
        ],
        "fases": [
            ("Aproximación", "#1-#2 · 7.4-7.6 s", "0.00-0.44 s", "2 pasos de 0.22 s con el balón; el cuerpo se desplaza a la derecha (de -40 a +10 px)."),
            ("Frenado", "#3-#4 · 7.8-8.0 s", "0.44-0.76 s", "Brazos abiertos y luego balón al hombro con un pie atrás en el aire."),
            ("Set y apertura", "#5-#6 · 8.2-8.4 s", "0.76-1.00 s", "Balón al pecho; el apoyo se abre a ±75 px y la cadera baja; la mano libre queda al frente."),
            ("Plantada", "#7 · 8.6 s", "1.00-1.40 s", "Cadera 96 px más baja, torso +12° hacia afuera, escorzo sy 0.94 y expresión de grito."),
            ("Corte y giro", "#8-#10 · 8.8-9.2 s", "1.40-1.95 s", "El peso pasa al pie derecho (pivote); salto de giro con los dos pies en el aire; giro de 0° a 180° mientras el torso se inclina -14° al lado contrario."),
            ("Salida de espalda", "#11 · 9.4 s", "1.95-2.42 s", "Cae de espalda y corre alejándose hacia la izquierda de pantalla (2 pasos de 0.2 s)."),
        ],
        "limites": ["La referencia no muestra de espalda completa al atleta; la vuelta de 180° y la salida alejándose son una lectura de «revira y corta al lado contrario» (#10-#11)."],
    },
    "mov_s": {
        "cuadros": [
            (1, "Postura de espera de frente: manos arriba cerca del pecho, rodillas flexionadas, pies al ancho de hombros. Arranca el rótulo «S» abajo a la derecha.", "set"),
            (2, "Balón junto al hombro derecho en la mano; tronco erguido; rótulo «S».", "balón al hombro"),
            (3, "Balón al pecho con ambas manos, rodillas más flexionadas; rótulo «Sp».", "cuna"),
        ],
        "fases": [
            ("Postura de espera", "#1 · 9.8 s", "0.00-0.25 s", "Manos arriba al pecho, rodillas flexionadas (cadera +40 px), pies a ±70 px."),
            ("Balón al pecho", "#2-#3 · 10.0-10.2 s", "0.25-0.50 s", "El balón llega a la mano y se abraza al pecho; la cadera baja a +52 px."),
            ("Curva doble (diseño propio)", "— (no se ve en la referencia)", "0.50-1.90 s", "Zigzag de ±90 px primero a la derecha y luego a la izquierda con 5 pasos de 0.28 s; la inclinación del torso sigue la velocidad lateral."),
            ("Recto", "—", "1.90-2.00 s", "El cuerpo vuelve al eje."),
        ],
        "limites": ["HALLAZGO: este clip NO contiene un corte en S. Los 3 cuadros (0.6 s) son el arranque del título: el rótulo «S → Sp» continúa como «SP → SPI → SPIN» en los primeros cuadros de mov_spin. La nota «Corte en S» del manifiesto no se corresponde con lo que se ve.",
                    "Solo la postura inicial (cuadros 1-3) viene de la referencia. La curva doble es diseño propio a partir de la definición del movimiento; por eso dura 2.0 s en vez de 0.6 s."],
    },
    "mov_spin": {
        "cuadros": [
            (1, "Corre hacia la derecha del encuadre (de espalda a 3/4) con otra atleta al fondo; rótulo «SP».", "aproximación"),
            (2, "Igual; tronco inclinado ~10°, rótulo «SPI».", "aproximación"),
            (3, "Se acerca la defensora (a la izquierda) y él sigue corriendo; rótulo «SPIN».", "aproximación"),
            (4, "Hombros girados: se ve la espalda de la camiseta negra, brazo izquierdo extendido hacia atrás; empieza el giro.", "CLAVE: inicio del spin"),
            (5, "A mitad del giro; la defensora se lanza a la bandera desde la izquierda; brazo libre abierto.", "CLAVE: giro"),
            (6, "La defensora, con el torso casi horizontal, se pasa de largo; el atleta ya está de frente con el brazo derecho levantado.", "salida"),
            (7, "De frente: balón en la mano derecha sobre el hombro; la defensora cae.", "CLAVE: salida"),
            (8, "La defensora agachada ya pasó; plano más cercano.", "follow-through"),
            (9, "Primer plano con la tarjeta «SUBSCRIBE».", "NO UTILIZABLE"),
        ],
        "fases": [
            ("Aproximación", "#1-#3 · 10.4-10.8 s", "0.00-0.50 s", "Carrera de 2 pasos de 0.25 s con el balón abrazado."),
            ("Plantada y apertura", "#4 · 11.0 s", "0.50-0.65 s", "El eje pasa sobre el pie derecho (+54 px) y el brazo libre se abre (80°)."),
            ("Giro de 360°", "#4-#6 · 11.0-11.4 s", "0.55-1.18 s", "360° en 0.63 s (~570°/s) con el balón pegado y el pie izquierdo libre a 10 px del suelo."),
            ("Salida con balón en alto", "#7 · 11.6 s", "1.18-2.00 s", "De frente, balón sobre el hombro y grito; 3 zancadas de 0.2 s alejándose hacia la izquierda."),
        ],
        "limites": ["La vuelta ocurre en ~0.6 s en la referencia; Kitzu la conserva (a 12 fps son ~7 cuadros de giro)."],
    },
}


def texto_analisis(nombre: str, ref: dict, claves_completas: list[dict], n: int, val: dict) -> str:
    a = ANALISIS[nombre]
    dur_k = n / FPS
    L = [f"# Kitzu · {nombre} — análisis de la referencia y mapeo a keyframes", "",
         "_Generado por `animaciones/kitzu/generar_kitzu_animacion.py` (no editar a mano: se regenera)._", "",
         "## Referencia", ""]
    if ref["disponible"]:
        L += [f"- Clip: `{ref['ruta']}` (video `{ref['video']}`, {ref['inicio']:.2f}–{ref['fin']:.2f} s, "
              f"**{ref['duracion']:.2f} s**).",
              f"- {ref['cuadros']} cuadros a {ref['fps']} fps (200 ms c/u), recortados a 384×384 con YOLO.",
              f"- Nota del manifiesto: {ref['notas']} · tags: {', '.join(ref['tags'])}."]
    else:
        L += [f"- `{ref['ruta']}` no está disponible en esta copia; el análisis es el de la última lectura."]
    L += [f"- Kitzu: **{n} cuadros a {FPS} fps = {dur_k:.2f} s** (referencia {ref['duracion'] or 0:.2f} s).", "",
          f"> {VISTA_GENERAL}", "", "## Observación cuadro a cuadro", "",
          "| # | t ref | qué se ve (ángulos estimados a ojo, ±10°) | uso |", "|---|---|---|---|"]
    ts = ref["t_cuadros"]
    for num, obs, uso in a["cuadros"]:
        t = f"{ts[num - 1]:.1f} s" if num - 1 < len(ts) else "—"
        marca = "⚠ " if uso.startswith("NO") else ""
        L.append(f"| {num} | {t} | {obs} | {marca}{uso} |")
    L += ["", "## Ritmo y fases (referencia → Kitzu)", "",
          "| fase | referencia | Kitzu | qué hace Kitzu |", "|---|---|---|---|"]
    for fase, rf, kz, que in a["fases"]:
        L.append(f"| {fase} | {rf} | {kz} | {que} |")
    L += ["", "## Claves de Kitzu (generadas)", "",
          "`cx`, `cy` en px del lienzo de la plantilla; `inc` y `giro` en grados; `cuadro` = índice a 12 fps.", "",
          "| t (s) | cuadro | cx | cy | inc | giro | nota |", "|---|---|---|---|---|---|---|"]
    for c in claves_completas:
        if c["nota"]:
            L.append(f"| {c['t']:.2f} | {int(round(c['t'] * FPS)) + 1} | {c['cx']:.0f} | {c['cy']:.0f} | {c['inc']:.0f} | "
                     f"{c['giro']:.0f} | {c['nota']} |")
    L += ["", "## Límites y avisos", ""] + [f"- {x}" for x in a["limites"]]
    L += ["", "## Validación automática", ""] + [f"- {k}: {v}" for k, v in val.items()]
    return "\n".join(L) + "\n"


LEEME = """# Animaciones de Kitzu (#23, White Foxies)

Seis esquives de flag football animados con el rig vectorial de Kitzu (`plantillas/kitzu_ilustrado.py`, paleta
`whitefoxies`), con el ritmo tomado de la biblioteca `referencias/movimientos/`. Todo se genera en local con el
motor de Animavector (sin IA de pago): plantilla procedural + `vectorizador/animacion.py` + Pillow.

## Qué hay
{tabla}

Cada carpeta `<movimiento>/` trae:

| archivo | qué es |
|---|---|
| `analisis.md` | lectura de la referencia cuadro a cuadro, fases y mapeo a las claves de Kitzu |
| `anim.json` | definición reutilizable: `claves` (lo que se escribió) y `keyframes` (una pose por cuadro, ya con IK) |
| `cuadros/cuadro_0001.png…` | PNG transparentes (escala {escala}) |
| `svg/cuadro_0001.svg…` | SVG vectorial de cada cuadro (viewBox {w}×{h}) |
| `hoja.png` | hoja de contacto con índice y tiempo; la línea es el suelo |
| `animacion.gif` / `animacion.apng` | GIF sobre fondo claro con la línea de suelo / APNG transparente |
| `atlas.json` | fps, cuadros, frames (`t`, `duracion_ms`, `png`, `svg`, `vista`) y validación |
| `8bit/` | versión 8 bits 64×64 (paleta `wf`, número 23): cuadros, `hoja.png`, `hoja.json`, GIF, APNG |

En la raíz: `indice.json` (resumen y validación de todos), `kitzu_rig.json` (el rig de Kitzu con vista de espalda y
balones, para reproducir con la CLI) y `generar_kitzu_animacion.py`.

## Regenerar

```powershell
py animaciones\\kitzu\\generar_kitzu_animacion.py                       # los 6 clips + 8 bits
py animaciones\\kitzu\\generar_kitzu_animacion.py --solo mov_dip,mov_spin --sin-8bit
py animaciones\\kitzu\\generar_kitzu_animacion.py --claves <carpeta>      # hoja de poses clave (depuración)
```

Reproducir una animación con la CLI del motor, sin el generador:

```powershell
py cli.py animar-rig --rig animaciones/kitzu/kitzu_rig.json --animacion animaciones/kitzu/mov_dip/anim.json --interpolacion lineal -o salida/mov_dip --json
```

## Cómo está hecho

- **Keyframes horneados**: `animar_rig` interpola con smoothstep y frena en cada clave; aquí cada cuadro se calcula con
  PCHIP (sin sobreimpulso) y se entrega un keyframe por cuadro con `interpolacion: lineal`.
- **Pies plantados**: las piernas se resuelven con `animacion.aplicar_ik_a_pose`. Un pie plantado tiene un objetivo fijo
  en coordenadas del mundo; la cadera baja sola lo mínimo si una inclinación del torso aleja el suelo. Los pasos y saltos
  son claves explícitas (levantar, mover, plantar).
- **Giros**: el cuerpo se aplasta con cos(giro) (perfil mínimo 0.38) y, de espalda, se usa una variante de torso y cabeza
  sin cara ni escote, con las colas por delante. Se añaden en memoria; la plantilla no se modifica.
- **Balón**: accesorio `balon` convertido en pieza hija de cada mano, visible o no según el cuadro.
- **Lienzo**: {w}×{h} (la plantilla es 640×960) para dar margen a saltos, brazos arriba y desplazamientos.

## Referencias

Los clips vienen de `referencias/` (`indice.json`, `manifiesto.json`); los MP4 originales están en
`referencias/_videos/` y se ignoran en git, no se tocan.

**Aviso sobre `mov_s`:** no es un corte en S. Sus 3 cuadros (0.6 s) son el arranque del rótulo «S → Sp» que continúa
como «SP → SPI → SPIN» en `mov_spin`. Solo la postura inicial viene de la referencia; la curva doble es diseño propio a
partir de la definición del movimiento y dura 2.0 s. Detalle en `mov_s/analisis.md`.

## Límites conocidos

- Kitzu es un rig frontal y la referencia está de perfil o 3/4: las inclinaciones hacia delante se traducen en escorzo y
  caída de cadera; no hay rodilla en el suelo.
- Los cuadros de canto durante un giro se ven delgados (es una rotación fingida con aplastamiento, no 3D).
- La salida de `mov_dip` no se ve en la referencia (cuadros recortados o de zapato); es una lectura inferida.
- Los clips de la referencia son cortes de redes con rótulos y otros atletas; los ángulos de `analisis.md` son
  estimaciones a ojo sobre la hoja de 384 px (±10°).
"""


def generar_clip(nombre: str, modelo, meta, destino: Path, escala: float = 0.5, con_8bit: bool = True,
                 interpolacion: str = "pchip") -> dict:
    mov = CLIPS[nombre]
    claves = mov.claves()
    r = co.exportar_clip(nombre, claves, mov.cuadros, modelo, meta, destino, escala=escala, con_8bit=con_8bit,
                         fps=FPS, interpolacion=interpolacion, referencia=mov.referencia, generado_por=GENERADOR,
                         bucle=mov.bucle)
    ref = r.pop("_ref")
    r.pop("_estados")
    completas = co.completar_claves(claves)
    (destino / nombre / "analisis.md").write_text(texto_analisis(nombre, ref, completas, mov.cuadros, r["validacion"]),
                                                  encoding="utf-8")
    r["archivos"]["analisis"] = f"{nombre}/analisis.md"
    return {"nombre": nombre, "expresion": mov.titulo, "cuadros": r["cuadros"], "fps": FPS, "duracion": r["duracion"],
            "referencia": r["referencia"], "archivos": r["archivos"], "sprites_8bit": r["sprites_8bit"],
            "validacion": r["validacion"], "segundos": r["segundos"]}


def hoja_claves(nombre: str, modelo, meta, destino: Path, escala: float = 0.4) -> Path:
    """Hoja de depuracion: una celda por clave (no por cuadro)."""
    mov = CLIPS[nombre]
    completas = co.completar_claves(mov.claves())
    tiempos = [c["t"] for c in completas if c["nota"]]
    estados = co.estados_por_cuadro(mov.claves(), mov.cuadros, FPS, tiempos=tiempos)
    imgs, et = [], []
    for s in estados:
        pose, _ = co.estado_a_pose(modelo, meta, s)
        png = animacion._render_svg_png(pz.svg_frame(modelo, pose, fondo=""), int(LIENZO[0] * escala), int(LIENZO[1] * escala))
        imgs.append(co._png_a_img(png))
        et.append(f"{s['t']:.2f}s")
    destino.mkdir(parents=True, exist_ok=True)
    ruta = destino / f"claves_{nombre}.png"
    co.hoja_contacto(imgs, et, cols=6, ancho_celda=200).save(ruta)
    return ruta


def _leer_json(ruta: Path) -> dict:
    try:
        return json.loads(ruta.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def generar(solo: list[str] | None = None, salida: Path | str = AQUI, escala: float = 0.5,
            con_8bit: bool = True, interpolacion: str = "pchip") -> dict:
    destino = Path(salida)
    destino.mkdir(parents=True, exist_ok=True)
    modelo, meta = construir_kitzu()
    (destino / "kitzu_rig.json").write_text(modelo.rig_json(), encoding="utf-8")
    nombres = solo or list(CLIPS)
    desconocidos = [n for n in nombres if n not in CLIPS]
    if desconocidos:
        raise SystemExit(f"Clips desconocidos: {desconocidos}. Disponibles: {', '.join(CLIPS)}")
    previo = {c["nombre"]: c for c in _leer_json(destino / "indice.json").get("clips", [])}
    for nombre in nombres:
        r = generar_clip(nombre, modelo, meta, destino, escala=escala, con_8bit=con_8bit, interpolacion=interpolacion)
        if r["sprites_8bit"] is None and previo.get(nombre, {}).get("sprites_8bit"):
            r["sprites_8bit"] = previo[nombre]["sprites_8bit"]     # --sin-8bit no borra lo ya generado
        previo[nombre] = r
        v = r["validacion"]
        print(f"{nombre}: {r['cuadros']} cuadros / {r['duracion']} s · IK {v['pies_plantados_error_ik_max_px']} px · "
              f"patinaje {v['pies_plantados_deslizamiento_max_px_entre_cuadros']} px · recortes {v['cuadros_recortados_por_el_lienzo']} "
              f"· {r['segundos']} s")
    clips = [previo[n] for n in CLIPS if n in previo]
    indice = {"personaje": "Kitzu #23 (White Foxies)", "plantilla": "plantillas/kitzu_ilustrado.py", "paleta": PALETA,
              "fps": FPS, "lienzo": {"ancho": LIENZO[0], "alto": LIENZO[1]}, "escala_png": escala,
              "generador": GENERADOR, "motor": "vectorizador/coreografia.py",
              "referencias": "referencias/indice.json (MP4 en referencias/_videos, ignorados por git)",
              "avisos": ["mov_s: la referencia no contiene un corte en S (son 3 cuadros del arranque del rótulo SPIN); "
                         "la curva doble es diseño propio."],
              "clips": clips}
    (destino / "indice.json").write_text(json.dumps(indice, ensure_ascii=False, indent=2), encoding="utf-8")
    filas = ["| clip | duración | cuadros | referencia | validación (IK / patinaje) |", "|---|---|---|---|---|"]
    for c in clips:
        v = c["validacion"]
        filas.append(f"| [`{c['nombre']}`]({c['nombre']}/hoja.png) · {c['expresion']} | {c['duracion']} s | {c['cuadros']} @ {FPS} fps | "
                     f"{c['referencia']['duracion']} s | {v['pies_plantados_error_ik_max_px']} px / "
                     f"{v['pies_plantados_deslizamiento_max_px_entre_cuadros']} px |")
    (destino / "LEEME.md").write_text(LEEME.format(tabla="\n".join(filas), escala=escala, w=LIENZO[0], h=LIENZO[1]),
                                      encoding="utf-8")
    return indice


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Genera las animaciones vectoriales de Kitzu (esquives).")
    ap.add_argument("--solo", default="", help="clips separados por coma (por defecto todos)")
    ap.add_argument("--salida", default=str(AQUI), help="carpeta de salida (por defecto animaciones/kitzu)")
    ap.add_argument("--escala", type=float, default=0.5, help="escala de los PNG sobre el lienzo de 800x1080")
    ap.add_argument("--sin-8bit", action="store_true", help="no generar la versión 8 bits")
    ap.add_argument("--interpolacion", default="pchip", choices=co.INTERPOLACIONES,
                    help="cómo se hornean las claves (pchip por defecto; ver docs/experimento_neural.md)")
    ap.add_argument("--claves", default="", help="solo escribe la hoja de poses clave en esta carpeta (depuración)")
    ap.add_argument("--listar", action="store_true", help="lista los clips y sale")
    a = ap.parse_args(argv)
    if a.listar:
        for n, d in CLIPS.items():
            print(f"{n}: {d.cuadros} cuadros ({d.cuadros / FPS:.2f} s) · {d.titulo}")
        return 0
    solo = [x.strip() for x in a.solo.split(",") if x.strip()] or None
    if a.claves:
        modelo, meta = construir_kitzu()
        for n in solo or list(CLIPS):
            print(hoja_claves(n, modelo, meta, Path(a.claves)))
        return 0
    generar(solo, a.salida, a.escala, not a.sin_8bit, a.interpolacion)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
