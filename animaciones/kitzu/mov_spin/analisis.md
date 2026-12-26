# Kitzu · mov_spin — análisis de la referencia y mapeo a keyframes

_Generado por `animaciones/kitzu/generar_kitzu_animacion.py` (no editar a mano: se regenera)._

## Referencia

- Clip: `referencias/movimientos/mov_spin` (video `qB2221xHjeg.mp4`, 10.40–12.27 s, **1.87 s**).
- 9 cuadros a 5 fps (200 ms c/u), recortados a 384×384 con YOLO.
- Nota del manifiesto: Spin: giro completo de 360° sobre el pivote para librar el intento de quitar bandera. · tags: esquive, spin, giro.
- Kitzu: **24 cuadros a 12 fps = 2.00 s** (referencia 1.87 s).

> Los clips son cortes de redes sociales: hay cortes de camara, primeros planos, rotulos rojos, otros atletas y tarjetas finales; el atleta se ve de perfil o 3/4 y Kitzu es un rig frontal. Las inclinaciones hacia delante se traducen en escorzo (sy) y caida de cadera.

## Observación cuadro a cuadro

| # | t ref | qué se ve (ángulos estimados a ojo, ±10°) | uso |
|---|---|---|---|
| 1 | 10.4 s | Corre hacia la derecha del encuadre (de espalda a 3/4) con otra atleta al fondo; rótulo «SP». | aproximación |
| 2 | 10.6 s | Igual; tronco inclinado ~10°, rótulo «SPI». | aproximación |
| 3 | 10.8 s | Se acerca la defensora (a la izquierda) y él sigue corriendo; rótulo «SPIN». | aproximación |
| 4 | 11.0 s | Hombros girados: se ve la espalda de la camiseta negra, brazo izquierdo extendido hacia atrás; empieza el giro. | CLAVE: inicio del spin |
| 5 | 11.2 s | A mitad del giro; la defensora se lanza a la bandera desde la izquierda; brazo libre abierto. | CLAVE: giro |
| 6 | 11.4 s | La defensora, con el torso casi horizontal, se pasa de largo; el atleta ya está de frente con el brazo derecho levantado. | salida |
| 7 | 11.6 s | De frente: balón en la mano derecha sobre el hombro; la defensora cae. | CLAVE: salida |
| 8 | 11.8 s | La defensora agachada ya pasó; plano más cercano. | follow-through |
| 9 | 12.0 s | Primer plano con la tarjeta «SUBSCRIBE». | ⚠ NO UTILIZABLE |

## Ritmo y fases (referencia → Kitzu)

| fase | referencia | Kitzu | qué hace Kitzu |
|---|---|---|---|
| Aproximación | #1-#3 · 10.4-10.8 s | 0.00-0.50 s | Carrera de 2 pasos de 0.25 s con el balón abrazado. |
| Plantada y apertura | #4 · 11.0 s | 0.50-0.65 s | El eje pasa sobre el pie derecho (+54 px) y el brazo libre se abre (80°). |
| Giro de 360° | #4-#6 · 11.0-11.4 s | 0.55-1.18 s | 360° en 0.63 s (~570°/s) con el balón pegado y el pie izquierdo libre a 10 px del suelo. |
| Salida con balón en alto | #7 · 11.6 s | 1.18-2.00 s | De frente, balón sobre el hombro y grito; 3 zancadas de 0.2 s alejándose hacia la izquierda. |

## Claves de Kitzu (generadas)

`cx`, `cy` en px del lienzo de la plantilla; `inc` y `giro` en grados; `cuadro` = índice a 12 fps.

| t (s) | cuadro | cx | cy | inc | giro | nota |
|---|---|---|---|---|---|---|
| 0.00 | 1 | 0 | 20 | 0 | 0 | aproximacion corriendo con el balon (ref #1-#3) |
| 0.55 | 8 | 54 | 34 | 6 | 0 | planta el pie der. y abre el brazo libre (ref #4) |
| 0.65 | 9 | 54 | 34 | 6 | 40 | empieza el giro |
| 0.78 | 10 | 54 | 40 | 6 | 120 | de espalda (ref #5) |
| 0.92 | 12 | 54 | 40 | 6 | 215 | sigue el giro |
| 1.06 | 14 | 54 | 40 | 6 | 310 | casi de frente |
| 1.18 | 15 | 54 | 26 | -6 | 360 | de frente: sale con el balon en alto (ref #7) |

## Límites y avisos

- La vuelta ocurre en ~0.6 s en la referencia; Kitzu la conserva (a 12 fps son ~7 cuadros de giro).

## Validación automática

- pies_plantados_error_ik_max_px: 0.0
- pies_plantados_deslizamiento_max_px_entre_cuadros: 0.01
- suela_vs_suelo_max_px_pie_plantado: 0.77
- cadera_bajada_automatica_max_px: 0.0
- cuadros_de_espalda: 3
- cuadros_recortados_por_el_lienzo: []
- cuadros: 24
