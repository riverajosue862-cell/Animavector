# Animaciones de Kitzu (#23, White Foxies)

Seis esquives de flag football animados con el rig vectorial de Kitzu (`plantillas/kitzu_ilustrado.py`, paleta
`whitefoxies`), con el ritmo tomado de la biblioteca `referencias/movimientos/`. Todo se genera en local con el
motor de Animavector (sin IA de pago): plantilla procedural + `vectorizador/animacion.py` + Pillow.

## Qué hay
| clip | duración | cuadros | referencia | validación (IK / patinaje) |
|---|---|---|---|---|
| [`mov_dip`](mov_dip/hoja.png) · dip | 2.333 s | 28 @ 12 fps | 2.27 s | 0.0 px / 0.18 px |
| [`mov_hip_flip`](mov_hip_flip/hoja.png) · hip flip | 2.833 s | 34 @ 12 fps | 2.83 s | 0.0 px / 0.29 px |
| [`mov_dip_spin`](mov_dip_spin/hoja.png) · dip y spin | 2.333 s | 28 @ 12 fps | 2.3 s | 0.0 px / 0.01 px |
| [`mov_cut_back`](mov_cut_back/hoja.png) · cut back | 2.417 s | 29 @ 12 fps | 2.4 s | 0.0 px / 0.67 px |
| [`mov_s`](mov_s/hoja.png) · corte en S | 2.0 s | 24 @ 12 fps | 0.6 s | 0.0 px / 0.43 px |
| [`mov_spin`](mov_spin/hoja.png) · spin | 2.0 s | 24 @ 12 fps | 1.87 s | 0.0 px / 0.01 px |

Cada carpeta `<movimiento>/` trae:

| archivo | qué es |
|---|---|
| `analisis.md` | lectura de la referencia cuadro a cuadro, fases y mapeo a las claves de Kitzu |
| `anim.json` | definición reutilizable: `claves` (lo que se escribió) y `keyframes` (una pose por cuadro, ya con IK) |
| `cuadros/cuadro_0001.png…` | PNG transparentes (escala 0.5) |
| `svg/cuadro_0001.svg…` | SVG vectorial de cada cuadro (viewBox 800×1080) |
| `hoja.png` | hoja de contacto con índice y tiempo; la línea es el suelo |
| `animacion.gif` / `animacion.apng` | GIF sobre fondo claro con la línea de suelo / APNG transparente |
| `atlas.json` | fps, cuadros, frames (`t`, `duracion_ms`, `png`, `svg`, `vista`) y validación |
| `8bit/` | versión 8 bits 64×64 (paleta `wf`, número 23): cuadros, `hoja.png`, `hoja.json`, GIF, APNG |

En la raíz: `indice.json` (resumen y validación de todos), `kitzu_rig.json` (el rig de Kitzu con vista de espalda y
balones, para reproducir con la CLI) y `generar_kitzu_animacion.py`.

## Regenerar

```powershell
py animaciones\kitzu\generar_kitzu_animacion.py                       # los 6 clips + 8 bits
py animaciones\kitzu\generar_kitzu_animacion.py --solo mov_dip,mov_spin --sin-8bit
py animaciones\kitzu\generar_kitzu_animacion.py --claves <carpeta>      # hoja de poses clave (depuración)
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
- **Lienzo**: 800×1080 (la plantilla es 640×960) para dar margen a saltos, brazos arriba y desplazamientos.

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
