# Kitzu · mov_cut_back — análisis de la referencia y mapeo a keyframes

_Generado por `animaciones/kitzu/generar_kitzu_animacion.py` (no editar a mano: se regenera)._

## Referencia

- Clip: `referencias/movimientos/mov_cut_back` (video `qB2221xHjeg.mp4`, 7.40–9.80 s, **2.40 s**).
- 12 cuadros a 5 fps (200 ms c/u), recortados a 384×384 con YOLO.
- Nota del manifiesto: Cut back: frena, revira y corta al lado contrario cuando el defensor sobrepersigue. · tags: esquive, cut_back, reverso.
- Kitzu: **29 cuadros a 12 fps = 2.42 s** (referencia 2.40 s).

> Los clips son cortes de redes sociales: hay cortes de camara, primeros planos, rotulos rojos, otros atletas y tarjetas finales; el atleta se ve de perfil o 3/4 y Kitzu es un rig frontal. Las inclinaciones hacia delante se traducen en escorzo (sy) y caida de cadera.

## Observación cuadro a cuadro

| # | t ref | qué se ve (ángulos estimados a ojo, ±10°) | uso |
|---|---|---|---|
| 1 | 7.4 s | Trote hacia la cámara con el balón a la cadera; tronco inclinado ~10° al frente. | trote |
| 2 | 7.6 s | Pequeño salto: ambos pies casi juntos, un brazo atrás con la mano abierta. | trote / salto |
| 3 | 7.8 s | Ambos brazos extendidos a los lados a la altura del hombro, rodillas flexionadas, pies juntos (aterrizaje). | CLAVE: frenado |
| 4 | 8.0 s | Balón junto al hombro, una pierna en el aire hacia atrás, tronco ligeramente atrás. | frenado |
| 5 | 8.2 s | De frente, balón al pecho con ambas manos, rodillas ligeramente flexionadas. | CLAVE: set |
| 6 | 8.4 s | De frente, peso atrás, balón a la altura de la cintura; la mano libre rechaza el brazo del defensor (derecha del encuadre). | frenado |
| 7 | 8.6 s | Plantada profunda: tronco inclinado ~45° al frente, pie exterior muy abierto, manos bajas, defensor encima. | CLAVE: plantada |
| 8 | 8.8 s | El corte: el tronco se inclina al lado contrario, balón alto con una mano, el defensor pasa de largo. | CLAVE: corte |
| 9 | 9.0 s | Agachado e inclinado sobre la pierna de apoyo, el brazo con el balón arriba. | corte |
| 10 | 9.2 s | Torso girado (de espalda parcial: se ve el short azul), balón al hombro; el defensor sobrepasa. | giro |
| 11 | 9.4 s | Inclinado fuerte hacia un lado con un brazo extendido; el defensor queda atrás. | salida |
| 12 | 9.6 s | Tarjeta final: de pie de frente, manos a la cintura. | ⚠ NO UTILIZABLE |

## Ritmo y fases (referencia → Kitzu)

| fase | referencia | Kitzu | qué hace Kitzu |
|---|---|---|---|
| Aproximación | #1-#2 · 7.4-7.6 s | 0.00-0.44 s | 2 pasos de 0.22 s con el balón; el cuerpo se desplaza a la derecha (de -40 a +10 px). |
| Frenado | #3-#4 · 7.8-8.0 s | 0.44-0.76 s | Brazos abiertos y luego balón al hombro con un pie atrás en el aire. |
| Set y apertura | #5-#6 · 8.2-8.4 s | 0.76-1.00 s | Balón al pecho; el apoyo se abre a ±75 px y la cadera baja; la mano libre queda al frente. |
| Plantada | #7 · 8.6 s | 1.00-1.40 s | Cadera 96 px más baja, torso +12° hacia afuera, escorzo sy 0.94 y expresión de grito. |
| Corte y giro | #8-#10 · 8.8-9.2 s | 1.40-1.95 s | El peso pasa al pie derecho (pivote); salto de giro con los dos pies en el aire; giro de 0° a 180° mientras el torso se inclina -14° al lado contrario. |
| Salida de espalda | #11 · 9.4 s | 1.95-2.42 s | Cae de espalda y corre alejándose hacia la izquierda de pantalla (2 pasos de 0.2 s). |

## Claves de Kitzu (generadas)

`cx`, `cy` en px del lienzo de la plantilla; `inc` y `giro` en grados; `cuadro` = índice a 12 fps.

| t (s) | cuadro | cx | cy | inc | giro | nota |
|---|---|---|---|---|---|---|
| 0.00 | 1 | -40 | 18 | -2 | 0 | trote de aproximacion con el balon (ref #1-#2) |
| 0.52 | 7 | 10 | 24 | -2 | 0 | frena con los brazos abiertos (ref #3) |
| 0.64 | 9 | 10 | 16 | -6 | 0 | balon al hombro, un pie atras en el aire (ref #4) |
| 0.76 | 10 | 10 | 26 | -2 | 0 | set: balon al pecho (ref #5) |
| 1.00 | 13 | 10 | 44 | -6 | 0 | frena: peso atras, mano libre al frente (ref #6) |
| 1.20 | 15 | 10 | 96 | 12 | 0 | plantada profunda para cortar (ref #7) |
| 1.40 | 18 | 70 | 90 | -4 | 25 | el peso pasa al pie der., la cadera empieza a girar (ref #8) |
| 1.58 | 20 | 70 | 70 | -12 | 80 | salto de giro: los dos pies en el aire (ref #9) |
| 1.78 | 22 | 58 | 40 | -14 | 150 | en el aire, casi de espalda (ref #10) |
| 1.95 | 24 | 45 | 24 | -12 | 180 | cae de espalda: corta al lado contrario (ref #11) |

## Límites y avisos

- La referencia no muestra de espalda completa al atleta; la vuelta de 180° y la salida alejándose son una lectura de «revira y corta al lado contrario» (#10-#11).

## Validación automática

- pies_plantados_error_ik_max_px: 0.0
- pies_plantados_deslizamiento_max_px_entre_cuadros: 0.67
- suela_vs_suelo_max_px_pie_plantado: 1.64
- cadera_bajada_automatica_max_px: 5.1
- cuadros_de_espalda: 9
- cuadros_recortados_por_el_lienzo: []
- cuadros: 29
