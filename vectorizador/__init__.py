"""Animavector local: raster -> SVG / DXF / PDF / EPS, pixel art, piezas rig y modelo 3D."""
from . import plantillas, sprites8bit
from .animacion import OpcionesAnim, animar_rig, aplicar_ik_a_pose, preset_keyframes, resolver_ik_2huesos
from .modelo3d import Opciones3D, modelo_3d
from .motor import PRESETS, Opciones, Resultado, vectorizar
from .piezas import ModeloRig, OpcionesPiezas, actualizar_piezas, anclas_mundo, vectorizar_piezas
from .pixelart import (OpcionesPixel, ResultadoPixel, animar_sprites, cortar_hoja, frames_desde_entrada,
                       leer_frames, vectorizar_pixel)

__all__ = [
    "vectorizar", "Opciones", "Resultado", "PRESETS",
    "vectorizar_pixel", "OpcionesPixel", "ResultadoPixel",
    "animar_sprites", "cortar_hoja", "leer_frames", "frames_desde_entrada",
    "vectorizar_piezas", "actualizar_piezas", "OpcionesPiezas", "ModeloRig", "anclas_mundo",
    "animar_rig", "OpcionesAnim", "preset_keyframes", "resolver_ik_2huesos", "aplicar_ik_a_pose",
    "modelo_3d", "Opciones3D",
    "plantillas", "sprites8bit",
]
__version__ = "1.10.0"      # única: la leen la CLI, el MCP y el servidor
