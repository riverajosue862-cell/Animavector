"""Pruebas v1.4: referencias de video (info, cortes de escena, cuadros, SVG plano, hoja, GIF, atlas y biblioteca)."""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vectorizador import video as vd


def _crear_clip(ruta: Path) -> bool:
    """Clip sintético 3.2 s con un corte de escena en 1.6 s (color plano → testsrc2)."""
    ff = shutil.which("ffmpeg")
    if not ff:
        return False
    cmd = [ff, "-y", "-v", "error",
           "-f", "lavfi", "-i", "color=c=0x204060:s=240x320:r=15:d=1.6",
           "-f", "lavfi", "-i", "testsrc2=s=240x320:r=15:d=1.6",
           "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0",
           "-pix_fmt", "yuv420p", str(ruta)]
    r = subprocess.run(cmd, capture_output=True)
    return r.returncode == 0 and ruta.exists()


class TestVideoReferencias(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="animavector_video_"))
        cls.clip = cls.tmp / "clip_prueba.mp4"
        if not _crear_clip(cls.clip):
            raise unittest.SkipTest("ffmpeg no disponible para generar el clip sintético")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_info(self):
        d = vd.info(self.clip)
        self.assertEqual((d["ancho"], d["alto"]), (240, 320))
        self.assertAlmostEqual(d["duracion"], 3.2, delta=0.4)
        self.assertGreater(d["fps"], 0)

    def test_tomas_detecta_corte(self):
        r = vd.detectar_tomas(self.clip, umbral=0.3, min_duracion=0.3)
        self.assertTrue(r["ok"])
        self.assertGreaterEqual(r["cuantas"], 2)
        inicios = [t["inicio"] for t in r["tomas"]]
        self.assertTrue(any(1.2 <= t <= 2.0 for t in inicios), inicios)

    def test_referencia_sin_recorte_y_clave(self):
        salida = self.tmp / "ref_sin_recorte"
        r = vd.referencia(self.clip, salida, inicio=0.0, fin=1.5, notas="prueba",
                          tags=["test", "video"],
                          opciones={"fps": 4, "alto": 160, "recortar": False,
                                    "vectorizar": "clave", "clave": 2, "colores": 4, "aplanar": 4})
        self.assertTrue(r["ok"])
        self.assertEqual(r["cuadros"], 6)
        self.assertEqual(len(r["svg"]), 2)
        self.assertFalse(r["recortado"])
        for nombre in ("hoja.png", "animacion.gif", "atlas.json", "referencia.json", "LEEME.md"):
            self.assertTrue((salida / nombre).exists(), nombre)
        self.assertTrue(all(Path(p).exists() and Path(p).stat().st_size > 200 for p in r["svg"]))
        atlas = json.loads((salida / "atlas.json").read_text(encoding="utf-8"))
        self.assertEqual(atlas["cuadros"], 6)
        self.assertEqual(atlas["fps"], 4)
        con_svg = [f for f in atlas["frames"] if "svg" in f]
        self.assertEqual(len(con_svg), 2)
        self.assertTrue(all((salida / "svg" / f["svg"]).exists() for f in con_svg))
        # caché: sin forzar devuelve el mismo resultado sin reprocesar
        r2 = vd.referencia(self.clip, salida)
        self.assertEqual(r2["cuadros"], 6)
        self.assertEqual(r2["nombre"], "ref_sin_recorte")

    def test_referencia_con_recorte_y_fallback_sin_yolo(self):
        salida = self.tmp / "ref_fallback"
        original = vd.detectar_cajas
        try:
            def _falla(*a, **k):
                raise RuntimeError("yolo simulado ausente")
            vd.detectar_cajas = _falla
            r = vd.referencia(self.clip, salida, inicio=1.6, fin=2.8,
                              opciones={"fps": 4, "alto": 160, "recortar": True,
                                        "vectorizar": "ninguno"})
        finally:
            vd.detectar_cajas = original
        self.assertTrue(r["ok"])
        self.assertFalse(r["recortado"])
        self.assertIn("yolo simulado ausente", r["aviso"] or "")
        self.assertIsNone(r["vectorizacion"])
        self.assertTrue((salida / "cuadros").exists())

    def test_biblioteca_e_indice(self):
        raiz = self.tmp / "biblioteca"
        raiz.mkdir()
        manifiesto = {
            "videos": {"sintetico": {"url": "local", "titulo": "clip de prueba"}},
            "categorias": {"demo": {"fps": 3, "alto": 128, "recortar": False, "vectorizar": "clave",
                                    "clave": 1, "colores": 4, "aplanar": 4}},
            "referencias": [
                {"nombre": "demo_a", "categoria": "demo", "video": str(self.clip),
                 "inicio": 0.0, "fin": 1.2, "tags": ["a"], "notas": "primera"},
                {"nombre": "demo_b", "categoria": "demo", "video": str(self.clip),
                 "inicio": 1.6, "fin": 2.6, "tags": ["b"], "notas": "segunda"},
            ],
        }
        ruta_m = raiz / "manifiesto.json"
        ruta_m.write_text(json.dumps(manifiesto, ensure_ascii=False), encoding="utf-8")
        r = vd.biblioteca(ruta_m, raiz)
        self.assertTrue(r["ok"])
        self.assertEqual(r["cuantas"], 2)
        self.assertTrue(all(x["ok"] for x in r["referencias"]))
        self.assertTrue((raiz / "indice.json").exists())
        leeme = (raiz / "LEEME.md").read_text(encoding="utf-8")
        self.assertIn("demo_a", leeme)
        self.assertIn("demo_b", leeme)
        self.assertTrue((raiz / "demo" / "demo_a" / "atlas.json").exists())
        # --solo procesa únicamente la referencia pedida, pero conserva el índice completo
        r_solo = vd.biblioteca(ruta_m, raiz, solo="demo_b", forzar=True)
        self.assertEqual([x["nombre"] for x in r_solo["referencias"]], ["demo_b"])
        indice = json.loads((raiz / "indice.json").read_text(encoding="utf-8"))
        self.assertEqual(sorted(x["nombre"] for x in indice["referencias"]), ["demo_a", "demo_b"])
        leeme2 = (raiz / "LEEME.md").read_text(encoding="utf-8")
        self.assertIn("demo_a", leeme2)
        self.assertIn("demo_b", leeme2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
