# ¿Cuál es la mejor forma de animar a Kitzu? Intercalado clásico vs redes neuronales pequeñas

Generado automáticamente por `experimentos/neural/experimento.py` el 19/12/2026 20:09. Todo corre en CPU, sin servicios de pago.

## Qué se midió

- **Pistas reales**: 45 tramos de atleta (YOLO11n-pose) de 23 clips de referencia; los clips de prueba (carrera_abierta, jugada_05_carrera_td, jugada_08_atrapada, jugada_10_flag_pull, jump_ball, mov_cut_back) no entran al entrenamiento.
- **Curvas de Kitzu**: movimientos de la biblioteca horneados a 48 fps; los de prueba (celebrar, jump_ball, lanzar, mov_cut_back) tampoco entran al entrenamiento.
- **Entrenamiento**: 511 curvas, 40 épocas.
  - `mlp`: 4737 parámetros, pérdida final 0.41962, 35.9 s de entrenamiento.
  - `gru`: 12161 parámetros, pérdida final 0.41895, 233.6 s de entrenamiento.
- **Métricas de intercalado**: MAE (error medio absoluto en los cuadros intermedios), jerk relativo (suavidad de la aceleración respecto a la curva real; ≤ 1 es tan suave como el original) y sobreimpulso (cuánto se sale la curva del intervalo entre sus dos claves), con claves cada K cuadros.

## Resumen ejecutivo

Ranking global (rank normalizado medio, 1 = peor y 0 = mejor, sumando los tres benchmarks): **pchip** 0.40, **mlp** 0.51, **akima** 0.57, **gru** 0.57, **catmull** 0.62, **lineal** 0.66, **suave** 0.66.

- Mejor método global en intercalado: **pchip**; mejor red: **mlp**.
- real 24 fps: gana **pchip** (rank 3.22, 0 columnas ganadas).
- real 12 fps: gana **pchip** (rank 2.61, 2 columnas ganadas).
- Kitzu 48 fps: gana **pchip** (rank 2.50, 4 columnas ganadas).

## A. Intercalado sobre movimiento real (YOLO)

**Pistas reales a 24–30 fps: claves cada K cuadros**

| K | Método | áng mae | áng jerk_rel | áng sobre | pos mae | pos jerk_rel | pos sobre |
|---:|---|---:|---:|---:|---:|---:|---:|
| 4 | lineal | 11.94 | 0.271 | **0** | 4.36 | 0.288 | **0** |
| 4 | suave | 11.99 | 0.266 | **0** | 4.32 | 0.358 | **0** |
| 4 | pchip | 11.87 | 0.162 | **1.69e-16** | 4.25 | 0.170 | **0** |
| 4 | catmull | 12.26 | **0.151** | 0.735 | 4.24 | **0.154** | 0.210 |
| 4 | akima | 12.02 | 0.153 | 0.257 | 4.30 | 0.158 | 0.115 |
| 4 | mlp | 11.84 | 0.169 | 0.002 | **4.23** | 0.180 | **0** |
| 4 | gru | **11.82** | 0.175 | 6.60e-04 | 4.29 | 0.190 | **0** |
| 6 | lineal | 15.53 | 0.175 | **0** | 6.10 | 0.255 | **0** |
| 6 | suave | **15.48** | 0.145 | **0** | 6.22 | 0.234 | **0** |
| 6 | pchip | 15.61 | 0.083 | **5.08e-16** | 6.20 | 0.108 | **0** |
| 6 | catmull | 16.22 | **0.073** | 0.632 | 5.91 | 0.105 | 0.511 |
| 6 | akima | 15.77 | 0.073 | 0.302 | **5.84** | **0.099** | 0.470 |
| 6 | mlp | 15.54 | 0.088 | 0.004 | 6.10 | 0.114 | **0** |
| 6 | gru | 15.53 | 0.092 | 0.004 | 6.18 | 0.121 | **0** |
| 8 | lineal | **17.88** | 0.109 | **0** | 7.80 | 0.113 | **0** |
| 8 | suave | 18.00 | 0.084 | **0** | 7.93 | 0.120 | **0** |
| 8 | pchip | 18.28 | 0.043 | **1.14e-15** | 7.29 | 0.060 | **3.33e-16** |
| 8 | catmull | 18.53 | **0.035** | 0.669 | **6.74** | **0.054** | 0.315 |
| 8 | akima | 18.43 | 0.040 | 0.399 | 6.89 | 0.056 | 0.218 |
| 8 | mlp | 18.21 | 0.048 | 8.08e-04 | 7.26 | 0.062 | **3.33e-16** |
| 8 | gru | 18.30 | 0.053 | 5.00e-04 | 7.33 | 0.072 | **3.33e-16** |

**Pistas reales a 12 fps: claves cada K cuadros**

| K | Método | áng mae | áng jerk_rel | áng sobre | pos mae | pos jerk_rel | pos sobre |
|---:|---|---:|---:|---:|---:|---:|---:|
| 2 | lineal | 7.98 | 0.474 | **0** | 5.98 | 0.494 | **0** |
| 2 | suave | 7.98 | 0.474 | **2.56e-17** | 5.98 | 0.494 | **0** |
| 2 | pchip | **7.92** | 0.400 | **7.20e-17** | 6.06 | 0.430 | **4.36e-16** |
| 2 | catmull | 8.13 | 0.375 | 0.162 | 5.95 | 0.401 | 0.144 |
| 2 | akima | 7.97 | **0.367** | 0.067 | **5.95** | **0.372** | 0.085 |
| 2 | mlp | 7.95 | 0.405 | 6.78e-06 | 6.09 | 0.434 | 1.27e-05 |
| 2 | gru | 7.93 | 0.405 | 1.72e-04 | 6.10 | 0.434 | 1.12e-04 |
| 3 | lineal | 9.80 | 0.241 | **0** | 7.14 | 0.282 | **0** |
| 3 | suave | 9.74 | 0.230 | **0** | 7.35 | 0.329 | **0** |
| 3 | pchip | 9.58 | 0.159 | **2.53e-16** | 7.15 | 0.200 | **2.13e-16** |
| 3 | catmull | 9.88 | **0.148** | 0.315 | 7.11 | 0.197 | 0.246 |
| 3 | akima | 9.71 | 0.151 | 0.155 | **7.04** | **0.189** | 0.102 |
| 3 | mlp | 9.58 | 0.164 | 4.40e-05 | 7.11 | 0.213 | 1.00e-05 |
| 3 | gru | **9.58** | 0.164 | 7.81e-04 | 7.10 | 0.211 | 2.16e-04 |
| 4 | lineal | 10.45 | 0.141 | **0** | 9.05 | 0.165 | **0** |
| 4 | suave | 10.39 | 0.148 | **0** | 9.30 | 0.181 | **0** |
| 4 | pchip | **10.24** | 0.076 | **1.71e-16** | 8.86 | 0.093 | **7.99e-16** |
| 4 | catmull | 10.70 | **0.070** | 0.412 | 8.88 | 0.089 | 0.163 |
| 4 | akima | 10.45 | 0.070 | 0.296 | 8.88 | **0.081** | 0.149 |
| 4 | mlp | 10.25 | 0.083 | 4.41e-05 | 8.87 | 0.109 | 8.91e-05 |
| 4 | gru | 10.25 | 0.087 | 0.002 | **8.85** | 0.111 | 0.003 |

## B. Intercalado sobre curvas de Kitzu (48 fps)

**Curvas horneadas de la biblioteca de Kitzu: claves cada K cuadros**

| K | Método | áng mae | áng jerk_rel | áng sobre | pos mae | pos jerk_rel | pos sobre |
|---:|---|---:|---:|---:|---:|---:|---:|
| 6 | lineal | 4.08 | 1.45 | **0** | 1.71 | 1.50 | **0** |
| 6 | suave | 4.21 | 1.59 | **0** | 1.82 | 1.43 | **0** |
| 6 | pchip | **2.64** | 0.757 | **0** | **1.13** | 0.848 | **0** |
| 6 | catmull | 3.55 | **0.538** | 0.701 | 1.26 | **0.565** | 0.175 |
| 6 | akima | 2.84 | 0.723 | 0.183 | 1.19 | 0.738 | 0.089 |
| 6 | mlp | 2.71 | 0.675 | 8.05e-04 | 1.15 | 0.692 | 1.81e-05 |
| 6 | gru | 2.76 | 0.702 | 0.002 | 1.17 | 0.694 | 7.46e-04 |
| 10 | lineal | 8.09 | 1.03 | **0** | 3.75 | 1.13 | **0** |
| 10 | suave | 8.11 | 0.560 | **0** | 3.80 | 0.612 | **0** |
| 10 | pchip | 6.93 | 0.413 | **7.47e-17** | 3.20 | 0.415 | **7.48e-17** |
| 10 | catmull | 7.57 | **0.266** | 1.15 | 3.20 | **0.331** | 0.273 |
| 10 | akima | 7.69 | 0.323 | 0.575 | 3.37 | 0.409 | 0.093 |
| 10 | mlp | 6.95 | 0.399 | 0.001 | 3.20 | 0.470 | 1.04e-04 |
| 10 | gru | **6.90** | 0.441 | 0.003 | **3.16** | 0.498 | 9.95e-04 |
| 16 | lineal | 15.35 | 0.754 | **0** | 6.73 | 0.720 | **0** |
| 16 | suave | 14.59 | 0.219 | **0** | 6.74 | 0.262 | **0** |
| 16 | pchip | **12.93** | 0.194 | **8.07e-18** | **6.23** | 0.166 | **1.87e-16** |
| 16 | catmull | 15.15 | **0.132** | 2.13 | 6.92 | 0.105 | 0.732 |
| 16 | akima | 13.84 | 0.139 | 1.88 | 6.56 | **0.083** | 0.441 |
| 16 | mlp | 13.27 | 0.247 | 0.001 | 6.29 | 0.185 | 0.004 |
| 16 | gru | 13.42 | 0.270 | 0.015 | 6.34 | 0.227 | 0.001 |

## Figuras

![Curva real de referencia: reconstrucción con claves cada 6 cuadros.](img/curva_real.png)

*Curva real de referencia: reconstrucción con claves cada 6 cuadros.*

![El mismo `mov_cut_back` de Kitzu con cada método (mismos cuadros).](img/metodos_mov_cut_back.png)

*El mismo `mov_cut_back` de Kitzu con cada método (mismos cuadros).*

## C. Aplicado a los clips semánticos de Kitzu

Cada movimiento se hornea con IK (pies plantados), se valida y se compara con la pista YOLO de su referencia. IK y patinaje son el error máximo con el que la IK deja los pies plantados; el parecido es el error angular medio de los segmentos del cuerpo contra el atleta (menor = mejor).

**Error de los clips horneados (todos los movimientos de la biblioteca)**

| Método | IK máx (px) | Patinaje máx (px/cuadro) | Jerk medio (px/s³) | Jerk / PCHIP | Parecido medio (°) |
|---|---:|---:|---:|---:|---:|
| pchip | 0 | 0.670 | 82 410.0 | 1.00 | 37.47 |
| suave | 0 | 1.21 | 91 894.7 | 3.40 | 37.55 |
| lineal | 0 | 6.30 | 82 410.5 | 4.88 | 37.61 |
| catmull | 0 | 6.85 | 84 233.1 | 2.11 | 37.55 |
| akima | 0 | 8.34 | 82 123.2 | 1.52 | 37.45 |
| neural:mlp | 0 | 1.00 | 81 304.9 | 2.17 | 37.48 |
| neural:gru | 0 | 0.990 | 81 493.5 | 2.03 | 37.51 |

**Parecido con la referencia YOLO por esquive (grados, menor = mejor)**

| Movimiento | pchip | suave | lineal | catmull | akima | neural:mlp | neural:gru |
|---|---:|---:|---:|---:|---:|---:|---:|
| mov_dip | 43.10 | **42.99** | 43.21 | 43.08 | 43.10 | 43.08 | 43.08 |
| mov_hip_flip | **33.38** | 34.07 | 34.41 | 34.27 | 33.49 | 33.42 | 33.46 |
| mov_dip_spin | 42.51 | 42.52 | 42.49 | **42.45** | 42.50 | 42.50 | 42.49 |
| mov_cut_back | 38.74 | 38.64 | **38.43** | 38.67 | 38.68 | 38.65 | 38.64 |
| mov_s | 31.32 | 31.27 | 31.35 | **30.65** | 31.11 | 31.41 | 31.54 |
| mov_spin | 35.81 | **35.79** | 35.80 | 36.16 | 35.83 | 35.84 | 35.85 |

## D. Retargeting automático (keypoints YOLO → rig de Kitzu)

Claves generadas automáticamente desde los keypoints (ángulos 2D, inclinación del torso, pies bloqueados cuando están en contacto) contra las claves escritas a mano para el mismo esquive.

| Esquive | Claves auto | Claves mano | IK auto / mano (px) | Patinaje auto / mano (px) | Jerk auto / mano | Parecido auto / mano (°) |
|---|---:|---:|---:|---:|---:|---:|
| mov_dip | 10 | 22 | 0 / 0 | 0 / 0.180 | 85 869.7 / 108 087.2 | 36.17 / 43.10 |
| mov_hip_flip | 15 | 17 | 0 / 0 | 0 / 0.290 | 119 301.2 / 150 658.2 | 35.69 / 33.38 |
| mov_dip_spin | 10 | 17 | 0 / 0 | 0 / 0.010 | 143 399.2 / 58 337.9 | 39.54 / 42.51 |
| mov_cut_back | 13 | 24 | 0 / 0 | 0 / 0.670 | 159 484.5 / 163 711.8 | 41.57 / 38.74 |
| mov_spin | 11 | 18 | 0 / 0 | 0 / 0.010 | 194 265.1 / 117 265.8 | 44.24 / 35.81 |

![Retargeting automático vs manual de mov_dip](img/retarget_mov_dip.png)

*Arriba: `mov_dip` a mano; abajo: claves automáticas desde YOLO.*

## Qué método usar para animar a Kitzu

- **real 24 fps**: pchip (3.22) < mlp (3.56) < akima (4.06) < gru (4.11) < catmull (4.17) < lineal (4.39) < suave (4.50).
- **real 12 fps**: pchip (2.61) < akima (3.61) < mlp (3.94) < gru (4.06) < lineal (4.50) < catmull (4.61) < suave (4.67).
- **Kitzu 48 fps**: pchip (2.50) < mlp (3.28) < gru (3.89) < akima (4.28) < catmull (4.33) < suave (4.78) < lineal (4.94).

Regla práctica que sale de estos datos:

- Para **hornear claves semánticas de Kitzu** (biblioteca, CLI `movimiento`) el valor por omisión es **PCHIP**: no se sale del intervalo entre claves (un pie plantado no patina) y pasa por todas las claves; se puede probar `--interpolacion neural` para dar más vida a brazos y torso cuando hay pocas claves.
- La red **solo tiene sentido cuando faltan claves** (espaciados grandes): ahí aporta su velocidad de movimiento aprendida del movimiento real. Con claves densas (cada 6–10 cuadros) un clásico como PCHIP es igual de bueno o mejor y más barato.
- Para **retargeting automático desde video** (YOLO), las claves automáticas sirven de borrador: compárese su parecido y su jerk contra las claves a mano en la tabla D antes de sustituirlas.
