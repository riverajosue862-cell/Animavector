# Kitzu · mov_dip_spin — análisis de la referencia y mapeo a keyframes

_Generado por `animaciones/kitzu/generar_kitzu_animacion.py` (no editar a mano: se regenera)._

## Referencia

- Clip: `referencias/movimientos/mov_dip_spin` (video `qB2221xHjeg.mp4`, 5.10–7.40 s, **2.30 s**).
- 12 cuadros a 5 fps (200 ms c/u), recortados a 384×384 con YOLO.
- Nota del manifiesto: Dip & Spin: se agacha, gira sobre el pie de apoyo y sale en la dirección opuesta. · tags: esquive, dip, spin.
- Kitzu: **28 cuadros a 12 fps = 2.33 s** (referencia 2.30 s).

> Los clips son cortes de redes sociales: hay cortes de camara, primeros planos, rotulos rojos, otros atletas y tarjetas finales; el atleta se ve de perfil o 3/4 y Kitzu es un rig frontal. Las inclinaciones hacia delante se traducen en escorzo (sy) y caida de cadera.

## Observación cuadro a cuadro

| # | t ref | qué se ve (ángulos estimados a ojo, ±10°) | uso |
|---|---|---|---|
| 1 | 5.1 s | Postura ancha de frente, rodillas ligeramente flexionadas, brazos bajos; guantes rojos. | apoyo ancho |
| 2 | 5.3 s | Plano recortado: zancada ancha, un pie adelante con zapatilla blanca, tronco ladeado. | paso |
| 3 | 5.5 s | Atleta pequeña a media distancia en un paso en el aire, un pie levantado; rótulo «DIP & SPIN». | salto corto |
| 4 | 5.7 s | Apoyada en una pierna, la otra levantada hacia atrás; tronco vertical. | apoyo en un pie |
| 5 | 5.9 s | Casi de espaldas; bandera roja en la cadera; empieza a agacharse (la parte baja queda cortada por el rótulo). | inicio del dip |
| 6 | 6.1 s | Dip profundo de frente: balón al costado/cadera en una mano, una rodilla casi en el suelo, el otro pie plantado; tronco casi vertical. | CLAVE: dip |
| 7 | 6.3 s | Plano general: agachada muy baja, una mano toca el pasto, balón en la otra; un defensor se lanza por detrás. | CLAVE: spin bajo |
| 8 | 6.5 s | Plano cerrado con el defensor encima; ella sigue agachada con el balón al frente. | spin |
| 9 | 6.7 s | Salida: tronco girado, balón a un lado, un pie empuja el suelo. | CLAVE: salida |
| 10 | 6.9 s | Salida de carrera: tronco inclinado ~45° al frente, pierna trasera extendida, brazos atrás. | CLAVE: salida |
| 11 | 7.1 s | Primer plano de un zapato. | ⚠ NO UTILIZABLE |
| 12 | 7.3 s | Campo vacío con el rótulo (tarjeta final). | ⚠ NO UTILIZABLE |

## Ritmo y fases (referencia → Kitzu)

| fase | referencia | Kitzu | qué hace Kitzu |
|---|---|---|---|
| Apoyo ancho | #1-#4 · 5.1-5.7 s | 0.00-0.55 s | Apoyo ancho (pies a ±72 px), cambio de peso, salto corto y caída sobre el pie derecho; el cuerpo se desplaza a la derecha. |
| Dip | #5-#6 · 5.9-6.1 s | 0.55-0.95 s | El eje del cuerpo se coloca sobre el pie de apoyo (+54 px); la cadera baja de 28 a 140 px. |
| Spin bajo | #7-#8 · 6.3-6.5 s | 0.78-1.62 s | Giro de 360° sobre el pie derecho con la cadera a 125-150 px y el pie izquierdo libre a 8 px del suelo. |
| Salida opuesta | #9-#10 · 6.7-6.9 s | 1.62-2.33 s | De frente, empuje y 3 zancadas con inclinación -14° hacia la izquierda de pantalla (la aproximación fue hacia la derecha). |

## Claves de Kitzu (generadas)

`cx`, `cy` en px del lienzo de la plantilla; `inc` y `giro` en grados; `cuadro` = índice a 12 fps.

| t (s) | cuadro | cx | cy | inc | giro | nota |
|---|---|---|---|---|---|---|
| 0.00 | 1 | -26 | 28 | 5 | 0 | apoyo ancho, balon al costado (ref #1) |
| 0.22 | 4 | -6 | 22 | 0 | 0 | cambia el peso; el pie izq. se adelanta (ref #2) |
| 0.38 | 6 | 14 | 6 | 0 | 0 | salto corto (ref #3) |
| 0.55 | 8 | 54 | 28 | 9 | 0 | cae sobre el pie de apoyo der.; el otro queda atras (ref #4-#5) |
| 0.78 | 10 | 54 | 80 | 4 | 0 | empieza el dip sobre el pie de apoyo |
| 0.95 | 12 | 54 | 140 | 4 | 35 | dip profundo, el giro arranca (ref #6) |
| 1.15 | 15 | 54 | 150 | 4 | 130 | giro bajo, de espalda (ref #7-#8) |
| 1.35 | 17 | 54 | 125 | 4 | 235 | sigue girando y se levanta (ref #8) |
| 1.50 | 19 | 54 | 85 | 4 | 320 | casi de frente |
| 1.62 | 20 | 54 | 62 | -8 | 360 | de frente: empuja para salir (ref #9) |

## Límites y avisos

- Los cuadros 11 y 12 no sirven. En #6-#8 la atleta apoya una rodilla y una mano; Kitzu no tiene rodilla en el suelo (el rig frontal solo flexiona hacia afuera) y usa cadera baja + pie libre.

## Validación automática

- pies_plantados_error_ik_max_px: 0.0
- pies_plantados_deslizamiento_max_px_entre_cuadros: 0.01
- suela_vs_suelo_max_px_pie_plantado: 4.86
- cadera_bajada_automatica_max_px: 6.3
- cuadros_de_espalda: 4
- cuadros_recortados_por_el_lienzo: []
- cuadros: 28
