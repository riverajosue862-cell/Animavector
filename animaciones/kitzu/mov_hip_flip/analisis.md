# Kitzu · mov_hip_flip — análisis de la referencia y mapeo a keyframes

_Generado por `animaciones/kitzu/generar_kitzu_animacion.py` (no editar a mano: se regenera)._

## Referencia

- Clip: `referencias/movimientos/mov_hip_flip` (video `qB2221xHjeg.mp4`, 2.27–5.10 s, **2.83 s**).
- 14 cuadros a 5 fps (200 ms c/u), recortados a 384×384 con YOLO.
- Nota del manifiesto: Hip flip: arranca con recepción en salto y gira la cadera 180° para cambiar de dirección con el balón. · tags: esquive, hip_flip, cadera, recepcion.
- Kitzu: **34 cuadros a 12 fps = 2.83 s** (referencia 2.83 s).

> Los clips son cortes de redes sociales: hay cortes de camara, primeros planos, rotulos rojos, otros atletas y tarjetas finales; el atleta se ve de perfil o 3/4 y Kitzu es un rig frontal. Las inclinaciones hacia delante se traducen en escorzo (sy) y caida de cadera.

## Observación cuadro a cuadro

| # | t ref | qué se ve (ángulos estimados a ojo, ±10°) | uso |
|---|---|---|---|
| 1 | 2.3 s | Trote hacia la cámara, tronco vertical, mano libre con guante. | trote |
| 2 | 2.5 s | Paso con tronco vertical, un brazo adelantado a la cintura, rodillas flexionadas; la mirada sube. | preparación del salto |
| 3 | 2.7 s | Salto: ambos pies fuera del suelo, brazos casi verticales arriba (recepción en el aire), cuerpo estirado. | CLAVE: despegue |
| 4 | 2.9 s | Cima del salto: cuerpo extendido, piernas colgando detrás, brazos arriba. | CLAVE: pico |
| 5 | 3.1 s | Aterrizaje: balón junto al hombro (mano cerca de la oreja, codo ~90°), otro brazo flexionado; rodillas ligeramente flexionadas. | CLAVE: aterrizaje |
| 6 | 3.3 s | Balón en cuna (pecho/cintura) con ambas manos; tronco girado 15-20°. | cuna |
| 7 | 3.5 s | Plano medio: balón al pecho con ambas manos, cadera baja (rodilla ~120°), pie trasero apoyado en la punta. | cuna |
| 8 | 3.7 s | Igual que el 7, más cerca de la cámara y más frontal. | cuna |
| 9 | 3.9 s | Tronco rotado ~30°; balón en la mano derecha bajo junto a la cadera; brazo izquierdo extendido horizontal; cadera baja. | CLAVE: inicio del giro |
| 10 | 4.1 s | Cadera de perfil (60-90°), brazo libre abierto; el defensor llega por la derecha del encuadre buscando la bandera. | giro |
| 11 | 4.3 s | Ya casi de espalda (120-150°): camiseta negra y bandera azul visibles; aparece un balón alto en el aire al borde del encuadre. | giro |
| 12 | 4.5 s | De espalda completa (~180°), brazos a los lados. | CLAVE: espalda |
| 13 | 4.7 s | De frente otra vez: balón en la mano derecha a la altura de la cadera, brazo izquierdo extendido (como en #9). | CLAVE: cierra la vuelta |
| 14 | 4.9 s | Primer plano del balón. | ⚠ NO UTILIZABLE |

## Ritmo y fases (referencia → Kitzu)

| fase | referencia | Kitzu | qué hace Kitzu |
|---|---|---|---|
| Trote de aproximación | #1-#2 · 2.27-2.47 s | 0.00-0.25 s | 1 paso de 0.25 s, sin balón. |
| Salto y recepción | #3-#4 · 2.67-2.87 s | 0.33-0.75 s | Se carga (cadera +44 px), despega con los brazos en V, pico a 88 px de altura con los brazos arriba; el balón aparece al cerrarse las manos. |
| Aterrizaje y cuna | #5-#8 · 3.07-3.67 s | 0.75-1.15 s | Balón junto al hombro y luego en cuna; rodillas flexionadas. |
| Giro de cadera | #9-#12 · 3.87-4.47 s | 1.15-2.35 s | El peso pasa al pie derecho (pivote, eje +54 px); giro continuo 0°→360° con la espalda a la cámara hacia t=1.95 s; balón en la mano derecha a la cadera y brazo izquierdo abierto. |
| Cierre | #13 · 4.67 s | 2.35-2.83 s | De frente otra vez, el pie izquierdo vuelve a plantarse y Kitzu muestra el balón. |

## Claves de Kitzu (generadas)

`cx`, `cy` en px del lienzo de la plantilla; `inc` y `giro` en grados; `cuadro` = índice a 12 fps.

| t (s) | cuadro | cx | cy | inc | giro | nota |
|---|---|---|---|---|---|---|
| 0.00 | 1 | 0 | 18 | 0 | 0 | trote de aproximacion (ref #1-#2) |
| 0.33 | 5 | 0 | 44 | 0 | 0 | se carga para saltar |
| 0.45 | 6 | 0 | -40 | 0 | 0 | despegue (ref #3) |
| 0.58 | 8 | 0 | -78 | 0 | 0 | pico: recibe el balon con los brazos arriba (ref #4) |
| 0.75 | 10 | 0 | 40 | 0 | 0 | aterriza: balon junto al hombro (ref #5) |
| 0.95 | 12 | 0 | 22 | 0 | 0 | balon en cuna al pecho (ref #6) |
| 1.15 | 15 | 0 | 36 | 6 | 0 | flexiona rodillas con el balon (ref #7-#8) |
| 1.35 | 17 | 54 | 42 | 4 | 12 | carga el peso en el pie der.; brazo libre abierto (ref #9) |
| 1.55 | 20 | 54 | 50 | -8 | 55 | la cadera gira (ref #10) |
| 1.75 | 22 | 54 | 56 | -4 | 120 | de espalda: la cadera sigue girando (ref #11) |
| 1.95 | 24 | 54 | 46 | 0 | 190 | espalda a la camara (ref #12) |
| 2.15 | 27 | 54 | 36 | 0 | 285 | completa el giro |
| 2.35 | 29 | 54 | 28 | 4 | 360 | de frente otra vez, balon a la cadera (ref #13) |
| 2.60 | 32 | 0 | 20 | 4 | 360 | se asienta y muestra el balon |

## Límites y avisos

- La referencia muestra una vuelta completa de frente a frente (#9 → #12 → #13); la nota del manifiesto habla de 180°. Kitzu sigue lo que se ve (360°).
- En #11 el balón aparece alto en el aire; Kitzu no lo reproduce (conserva el balón en la mano).

## Validación automática

- pies_plantados_error_ik_max_px: 0.0
- pies_plantados_deslizamiento_max_px_entre_cuadros: 0.29
- suela_vs_suelo_max_px_pie_plantado: 0.77
- cadera_bajada_automatica_max_px: 0.0
- cuadros_de_espalda: 6
- cuadros_recortados_por_el_lienzo: []
- cuadros: 34
