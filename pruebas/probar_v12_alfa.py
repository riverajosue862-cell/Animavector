from __future__ import annotations

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vectorizador import motor  # noqa: E402


class PruebaAlfa(unittest.TestCase):
    def test_transparencia_real_es_el_unico_fondo_aunque_la_prenda_blanca_toque_el_borde(self):
        rgba = np.zeros((10, 10, 4), dtype=np.uint8)
        rgba[:, :, :3] = 255
        rgba[1:9, 0:6, 3] = 255  # playera blanca conectada al borde izquierdo

        fondo = motor._mascara_fondo(rgba, 28)

        self.assertTrue(fondo[0, 9])
        self.assertFalse(fondo[4, 0])
        self.assertFalse(fondo[4, 5])

    def test_un_solo_pixel_con_alfa_menor_que_128_activa_el_modo_alfa(self):
        rgba = np.full((10, 10, 4), 255, dtype=np.uint8)
        rgba[0, 0, 3] = 127

        self.assertTrue(motor._tiene_alfa(rgba))


if __name__ == "__main__":
    unittest.main()
