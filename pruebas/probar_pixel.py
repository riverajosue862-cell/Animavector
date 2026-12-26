"""Imagen a pixel art: rejilla, colores y paleta.

    py pruebas/probar_pixel.py
"""
import base64
import io
import json
import re
import shutil
import subprocess
import sys
import unittest
import zipfile
import zlib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
import numpy as np  # noqa: E402
import servidor  # noqa: E402
from PIL import Image  # noqa: E402
from vectorizador import pixelar, pixelart  # noqa: E402


def sprite(lado=24) -> np.ndarray:
    """Pixel art con fondo transparente: un cuerpo con contorno y zonas de 6 colores, sin simetrías que ayuden."""
    azar = np.random.default_rng(3)
    cols = np.array([[20, 24, 40], [57, 213, 210], [255, 255, 255], [200, 60, 40], [240, 180, 60], [90, 50, 120]], np.uint8)
    a = np.zeros((lado, lado, 4), np.uint8)
    a[3:-3, 4:-4, :3] = cols[azar.integers(0, 6, (lado - 6, lado - 8))]
    a[3:-3, 4:-4, 3] = 255
    return a


def png(a: np.ndarray, tam=None, filtro=Image.NEAREST, fondo=None) -> bytes:
    im = Image.fromarray(a, "RGBA")
    if fondo:
        im = Image.alpha_composite(Image.new("RGBA", im.size, fondo), im)
    if tam:
        im = im.resize(tam, filtro)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def abrir(b: bytes) -> np.ndarray:
    return np.array(Image.open(io.BytesIO(b)).convert("RGBA"))


class Pixelar(unittest.TestCase):
    def test_recupera_la_rejilla_exacta(self):
        a = sprite()
        r = pixelar.candidatos(png(a, (240, 240)))[0]
        self.assertIn("Rejilla original", r["titulo"])
        self.assertTrue((abrir(r["png"]) == a).all())

    def test_recupera_celdas_que_no_miden_un_numero_entero(self):
        a = sprite()
        for lado in (260, 333):                                  # celdas de 10.83 y 13.875 px
            with self.subTest(lado=lado):
                r = pixelar.candidatos(png(a, (lado, lado)))[0]
                self.assertIn("Rejilla original", r["titulo"])
                self.assertEqual((r["ancho"], r["alto"]), (24, 24))
                self.assertGreater((abrir(r["png"]) == a).all(2).mean(), 0.97)

    def test_una_foto_no_tiene_rejilla(self):
        y, x = np.mgrid[0:300, 0:400]
        foto = np.dstack([x * 255 // 400, y * 255 // 300, (x + y) * 255 // 700, np.full_like(x, 255)]).astype(np.uint8)
        r = pixelar.candidatos(png(foto), colores=8)
        self.assertEqual([c["titulo"] for c in r], ["32 px", "48 px", "64 px", "96 px", "128 px"])
        self.assertEqual((r[0]["ancho"], r[0]["alto"]), (32, 24))
        self.assertTrue(all(c["colores"] <= 8 for c in r))

    def test_paleta_fija_y_fondo(self):
        r = pixelar.candidatos(png(sprite(), (240, 240), fondo="#ff00ff"), paleta=["#000000", "#ffffff"], quitar_fondo=True)
        a = abrir(r[0]["png"])
        self.assertEqual(a[0, 0, 3], 0)
        self.assertLessEqual({tuple(c) for c in a[a[..., 3] > 0][:, :3].tolist()}, {(0, 0, 0), (255, 255, 255)})

    def test_vacia_y_paleta_mala(self):
        with self.assertRaisesRegex(ValueError, "vacía"):
            pixelar.candidatos(png(np.zeros((40, 40, 4), np.uint8)))
        with self.assertRaisesRegex(ValueError, "paleta"):
            pixelar.candidatos(png(sprite()), paleta=["rojo"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
