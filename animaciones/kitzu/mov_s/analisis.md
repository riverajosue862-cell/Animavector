# Kitzu · mov_s — análisis de la referencia y mapeo a keyframes

_Generado por `animaciones/kitzu/generar_kitzu_animacion.py` (no editar a mano: se regenera)._

## Referencia

- Clip: `referencias/movimientos/mov_s` (video `qB2221xHjeg.mp4`, 9.80–10.40 s, **0.60 s**).
- 3 cuadros a 5 fps (200 ms c/u), recortados a 384×384 con YOLO.
- Nota del manifiesto: Corte en S: curva doble para escabullirse por el centro (clip muy corto: 3 cuadros). · tags: esquive, corte, s.
- Kitzu: **24 cuadros a 12 fps = 2.00 s** (referencia 0.60 s).

> Los clips son cortes de redes sociales: hay cortes de camara, primeros planos, rotulos rojos, otros atletas y tarjetas finales; el atleta se ve de perfil o 3/4 y Kitzu es un rig frontal. Las inclinaciones hacia delante se traducen en escorzo (sy) y caida de cadera.

## Observación cuadro a cuadro

| # | t ref | qué se ve (ángulos estimados a ojo, ±10°) | uso |
|---|---|---|---|
| 1 | 9.8 s | Postura de espera de frente: manos arriba cerca del pecho, rodillas flexionadas, pies al ancho de hombros. Arranca el rótulo «S» abajo a la derecha. | set |
| 2 | 10.0 s | Balón junto al hombro derecho en la mano; tronco erguido; rótulo «S». | balón al hombro |
| 3 | 10.2 s | Balón al pecho con ambas manos, rodillas más flexionadas; rótulo «Sp». | cuna |

## Ritmo y fases (referencia → Kitzu)

| fase | referencia | Kitzu | qué hace Kitzu |
|---|---|---|---|
| Postura de espera | #1 · 9.8 s | 0.00-0.25 s | Manos arriba al pecho, rodillas flexionadas (cadera +40 px), pies a ±70 px. |
| Balón al pecho | #2-#3 · 10.0-10.2 s | 0.25-0.50 s | El balón llega a la mano y se abraza al pecho; la cadera baja a +52 px. |
| Curva doble (diseño propio) | — (no se ve en la referencia) | 0.50-1.90 s | Zigzag de ±90 px primero a la derecha y luego a la izquierda con 5 pasos de 0.28 s; la inclinación del torso sigue la velocidad lateral. |
| Recto | — | 1.90-2.00 s | El cuerpo vuelve al eje. |

## Claves de Kitzu (generadas)

`cx`, `cy` en px del lienzo de la plantilla; `inc` y `giro` en grados; `cuadro` = índice a 12 fps.

| t (s) | cuadro | cx | cy | inc | giro | nota |
|---|---|---|---|---|---|---|
| 0.00 | 1 | 0 | 40 | 0 | 0 | postura de espera con las manos arriba (ref #1) |
| 0.25 | 4 | 0 | 48 | 0 | 0 | el balon llega a la mano (ref #2: estaba al hombro) |
| 0.33 | 5 | 0 | 52 | 3 | 0 | balon al pecho con ambas manos, rodillas mas flexionadas (ref #3) |

## Límites y avisos

- HALLAZGO: este clip NO contiene un corte en S. Los 3 cuadros (0.6 s) son el arranque del título: el rótulo «S → Sp» continúa como «SP → SPI → SPIN» en los primeros cuadros de mov_spin. La nota «Corte en S» del manifiesto no se corresponde con lo que se ve.
- Solo la postura inicial (cuadros 1-3) viene de la referencia. La curva doble es diseño propio a partir de la definición del movimiento; por eso dura 2.0 s en vez de 0.6 s.

## Validación automática

- pies_plantados_error_ik_max_px: 0.0
- pies_plantados_deslizamiento_max_px_entre_cuadros: 0.43
- suela_vs_suelo_max_px_pie_plantado: 1.08
- cadera_bajada_automatica_max_px: 15.0
- cuadros_de_espalda: 0
- cuadros_recortados_por_el_lienzo: []
- cuadros: 24
