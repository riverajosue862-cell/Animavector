# Kitzu · mov_dip — análisis de la referencia y mapeo a keyframes

_Generado por `animaciones/kitzu/generar_kitzu_animacion.py` (no editar a mano: se regenera)._

## Referencia

- Clip: `referencias/movimientos/mov_dip` (video `qB2221xHjeg.mp4`, 0.00–2.27 s, **2.27 s**).
- 11 cuadros a 5 fps (200 ms c/u), recortados a 384×384 con YOLO.
- Nota del manifiesto: Dip: amague bajando el cuerpo/cadera para engañar al defensor y ganar el borde. · tags: esquive, dip, quiebre.
- Kitzu: **28 cuadros a 12 fps = 2.33 s** (referencia 2.27 s).

> Los clips son cortes de redes sociales: hay cortes de camara, primeros planos, rotulos rojos, otros atletas y tarjetas finales; el atleta se ve de perfil o 3/4 y Kitzu es un rig frontal. Las inclinaciones hacia delante se traducen en escorzo (sy) y caida de cadera.

## Observación cuadro a cuadro

| # | t ref | qué se ve (ángulos estimados a ojo, ±10°) | uso |
|---|---|---|---|
| 1 | 0.0 s | Trote de perfil hacia el borde izquierdo; tronco casi vertical (5-10° al frente); codos a ~90° con las manos junto a la cadera; pierna trasera extendida. No se ve balón. | trote |
| 2 | 0.2 s | Tronco vertical; el brazo adelantado se extiende a la altura del hombro con la mano abierta (alcance); la otra pierna carga atrás. | trote |
| 3 | 0.4 s | Lleva/recibe el balón con ambas manos a la altura del pecho; tronco vertical; rodillas ~30-40° de flexión y pies casi juntos cerca del suelo. | trote con balón |
| 4 | 0.6 s | Plano recortado por el rótulo «DIP»: tronco inclinado, balón junto a la cabeza, zancada con pierna trasera atrás. | parcial |
| 5 | 0.8 s | Primer plano del rostro (corte de cámara). | ⚠ NO UTILIZABLE |
| 6 | 1.0 s | Medio plano: hombros girados hacia la cámara, balón en la mano adelantada a la altura del pecho, el otro brazo doblado cruzando el cuerpo. | giro de hombros |
| 7 | 1.2 s | Plano completo casi frontal: apoyo ancho (1.5-2× el ancho de hombros), rodillas ~100-120°, tronco vertical con ladeo de ~8°, brazos abiertos casi horizontales (balón en una mano). | CLAVE: preparación del quiebre |
| 8 | 1.4 s | Dip máximo: cadera a la altura de las rodillas, tronco inclinado 35-45° y rotado; un brazo por encima de la cabeza con el balón, el otro extendido al costado. | CLAVE: dip |
| 9 | 1.6 s | Mantiene el dip: cadera baja, tronco 40-50°, balón bajado hacia el suelo en la mano del lado de la cámara, mano libre al costado; la bandera azul cuelga de la cadera. | CLAVE: sostén |
| 10 | 1.8 s | Encuadre cortado en el borde derecho: solo media figura agachada. | parcial |
| 11 | 2.0 s | Primer plano de un zapato sobre el pasto. | ⚠ NO UTILIZABLE |

## Ritmo y fases (referencia → Kitzu)

| fase | referencia | Kitzu | qué hace Kitzu |
|---|---|---|---|
| Aproximación con balón | #1-#4 · 0.0-0.8 s | 0.00-0.60 s | Trote de 2 pasos de 0.30 s con el balón abrazado en el brazo derecho; tronco casi vertical (-3°). |
| Giro de hombros | #6 · 1.0 s | 0.60-1.00 s | La cadera baja 20-30 px y el torso se inclina -7° hacia el lado del quiebre; el brazo libre se separa. |
| Salto lateral y apoyo ancho | #7 · 1.2 s | 1.00-1.20 s | Vuelo corto (34 px de altura) y aterrizaje con los pies a ±115 px del eje y brazos casi horizontales. |
| Dip | #8-#9 · 1.4-1.8 s | 1.20-1.80 s | Cadera 140-150 px más baja (rodillas por fuera de los pies), torso -14°/-18° con escorzo (sy 0.90-0.92); el balón sube sobre la cabeza y luego baja. |
| Salida (inferida) | no legible (#10 recortado, #11 zapato) | 1.80-2.33 s | Empuje, los pies vuelven a ±70 px del eje y 2 zancadas rápidas de 0.17 s con inclinación -11°. No hay cuadros utilizables que respalden la salida. |

## Claves de Kitzu (generadas)

`cx`, `cy` en px del lienzo de la plantilla; `inc` y `giro` en grados; `cuadro` = índice a 12 fps.

| t (s) | cuadro | cx | cy | inc | giro | nota |
|---|---|---|---|---|---|---|
| 0.00 | 1 | 0 | 18 | -3 | 0 | trote de aproximacion con el balon (ref #1-#3) |
| 0.85 | 11 | 0 | 22 | -7 | 0 | los hombros giran hacia el lado del quiebre (ref #6) |
| 1.00 | 13 | 0 | 32 | -4 | 0 | se carga para el salto lateral |
| 1.10 | 14 | 0 | 6 | 0 | 0 | vuelo corto |
| 1.20 | 15 | 0 | 72 | 4 | 0 | aterriza ancho con los brazos abiertos (ref #7) |
| 1.40 | 18 | 0 | 140 | -14 | 0 | dip maximo con el balon arriba (ref #8) |
| 1.60 | 20 | 0 | 150 | -18 | 0 | sostiene abajo, balon bajo (ref #9) |
| 1.80 | 23 | 0 | 100 | -10 | 0 | empuje para salir (inferido) |

## Límites y avisos

- El balón no se ve en #1-#2; Kitzu lo lleva desde el inicio.
- Los cuadros 5, 10 y 11 no sirven; entre 0.8 s y 1.0 s y después de 1.8 s la referencia no muestra el cuerpo completo.

## Validación automática

- pies_plantados_error_ik_max_px: 0.0
- pies_plantados_deslizamiento_max_px_entre_cuadros: 0.18
- suela_vs_suelo_max_px_pie_plantado: 0.77
- cadera_bajada_automatica_max_px: 15.8
- cuadros_de_espalda: 0
- cuadros_recortados_por_el_lienzo: []
- cuadros: 28
