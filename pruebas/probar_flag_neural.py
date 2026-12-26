import importlib.util
import sys
import json
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from vectorizador import flag_neural as f


class TestFlag(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cfg = f.leer_config(ROOT/"config/whitefoxies_flag.json")
        cls.datos = f.cargar(cls.cfg)

    def test_biblioteca_original(self):
        b = f.biblioteca(self.cfg)
        self.assertIn("00_reposo",b)
        self.assertIn("07_lanza",b)
        self.assertTrue(all(Path(p).is_file() for p in b.values()))

    def test_render_y_balon(self):
        r = f.render(self.datos,{})
        self.assertEqual(r.shape,(112,112,4))
        self.assertGreater(int((r[...,3]>0).sum()),100)
        sin = f.render(self.datos,{},{"visible":False})
        libre = f.render(self.datos,{},{"independiente":True,"posicion":[100,300]})
        self.assertGreater(int((r!=sin).sum()),0)
        self.assertGreater(int((libre!=sin).sum()),0)

    def test_paleta_y_secuencia(self):
        with tempfile.TemporaryDirectory() as d:
            r = f.generar(self.cfg,"centro",d)
            self.assertEqual(r["cuadros"],4)
            self.assertTrue((Path(d)/"animacion.gif").is_file())
            with self.assertRaises(ValueError):
                f.generar(self.cfg,"centro",d)

    def test_ajuste_modelo(self):
        pesos = ROOT/"modelos/flag_whitefoxies_v1/modelo.pt"
        if not pesos.exists():
            self.skipTest("Modelo local ausente")
        if importlib.util.find_spec("torch") is None:
            self.skipTest("Falta torch (requirements-opcional.txt)")
        with tempfile.TemporaryDirectory() as d:
            f.generar(self.cfg,"centro",Path(d)/"gen")
            r = f.ajustar(self.cfg,Path(d)/"gen/00.png",pesos,pasos=2,salida=Path(d)/"fit")
            self.assertLessEqual(r["error_ajustado"],r["error_red"])
            self.assertTrue((Path(d)/"fit/pose.json").is_file())
            p=json.loads((Path(d)/"fit/pose.json").read_text(encoding="utf-8"))
            self.assertIn("angulos",p)


if __name__ == "__main__":
    unittest.main(verbosity=2)
