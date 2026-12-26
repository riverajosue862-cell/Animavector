"""Pruebas del generador de animaciones vectoriales de Kitzu (v1.5).

Cubre el contrato que usa la skill `animavector-animar-rig`: listar clips, generar un clip
completo con sus métricas de validación, fusionar `indice.json` con `--solo` y reproducir
los PNG byte a byte.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GENERADOR = ROOT / "animaciones" / "kitzu" / "generar_kitzu_animacion.py"
CLIPS = ["mov_dip", "mov_hip_flip", "mov_dip_spin", "mov_cut_back", "mov_s", "mov_spin"]


def correr(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(GENERADOR), *args],
        cwd=ROOT,
        text=True,
        encoding="utf-8",
        capture_output=True,
    )


class PruebaAnimacionKitzu(unittest.TestCase):
    def test_listar_clips(self):
        r = correr("--listar")
        self.assertEqual(r.returncode, 0, r.stderr)
        for nombre in CLIPS:
            self.assertIn(nombre, r.stdout)

    @classmethod
    def setUpClass(cls):
        """Dos salidas independientes a la vez: A = mov_s; B = mov_s y después mov_spin (fusiona el índice)."""
        cls._temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls._temp.cleanup)
        cls.a, cls.b = Path(cls._temp.name) / "a", Path(cls._temp.name) / "b"

        def generar(destino: Path, *clips: str):
            return [correr("--solo", c, "--sin-8bit", "--salida", str(destino)) for c in clips]
        with ThreadPoolExecutor(2) as pool:
            a, b = pool.submit(generar, cls.a, "mov_s"), pool.submit(generar, cls.b, "mov_s", "mov_spin")
            for r in a.result() + b.result():
                if r.returncode:
                    raise AssertionError(r.stderr)

    def test_clip_completo_y_validacion(self):
        base = self.a / "mov_s"
        for rel in ("anim.json", "atlas.json", "hoja.png", "animacion.gif", "animacion.apng", "analisis.md"):
            self.assertTrue((base / rel).is_file(), rel)
        atlas = json.loads((base / "atlas.json").read_text(encoding="utf-8"))
        self.assertEqual(atlas["cuadros"], len(atlas["frames"]))
        self.assertEqual(atlas["fps"], 12)
        for f in atlas["frames"]:
            self.assertTrue((base / "cuadros" / f["png"]).is_file(), f["png"])
            self.assertTrue((base / "svg" / f["svg"]).is_file(), f["svg"])
        indice = json.loads((self.a / "indice.json").read_text(encoding="utf-8"))
        val = indice["clips"][0]["validacion"]
        self.assertEqual(val["pies_plantados_error_ik_max_px"], 0.0)
        self.assertEqual(val["cuadros_recortados_por_el_lienzo"], [])
        self.assertLessEqual(val["pies_plantados_deslizamiento_max_px_entre_cuadros"], 1.0)

    def test_solo_fusiona_indice(self):
        indice = json.loads((self.b / "indice.json").read_text(encoding="utf-8"))
        self.assertEqual([c["nombre"] for c in indice["clips"]], ["mov_s", "mov_spin"])

    def test_reproducible(self):
        png_a = sorted((self.a / "mov_s" / "cuadros").glob("*.png"))
        self.assertEqual(len(png_a), 24)
        for p in png_a:
            self.assertEqual(p.read_bytes(), (self.b / "mov_s" / "cuadros" / p.name).read_bytes(), p.name)


if __name__ == "__main__":
    unittest.main()
