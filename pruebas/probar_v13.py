"""Pruebas v1.3: plantillas procedurales, rig sin costuras, IK 2-huesos, animaciones y sprites 8 bits."""
from __future__ import annotations

import io
import json
import math
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from vectorizador import animacion, creativo, piezas, plantillas, sprites8bit


class TestVectorizadorV13(unittest.TestCase):
    def test_listar_plantillas(self):
        lista = plantillas.listar_plantillas()
        nombres = [p["nombre"] for p in lista]
        self.assertIn("kitzu_ilustrado", nombres)

    def test_rig_sin_costuras_y_anclas(self):
        modelo, _ = plantillas.construir_modelo("kitzu_ilustrado")
        svg = piezas.svg_frame(modelo, {"brazo-der": {"rot": -120}, "antebrazo-der": {"rot": -30}})
        self.assertIn('id="contorno-brazo-der-cad"', svg)
        self.assertIn('id="contorno-pierna-izq-cad"', svg)
        anclas_rest = piezas.anclas_mundo(modelo, {})
        anclas_rot = piezas.anclas_mundo(modelo, {"brazo-der": {"rot": -120}})
        self.assertIn("mano_der", anclas_rest)
        self.assertIn("cabeza_top", anclas_rest)
        self.assertIn("pecho", anclas_rest)
        # Al levantar el brazo derecho, el ancla mano_der debe subir significativamente (menor Y).
        self.assertLess(anclas_rot["mano_der"][1], anclas_rest["mano_der"][1] - 150)

    def test_render_plantilla_skins_expresiones_accesorios(self):
        for pal in ("whitefoxies", "nocturno", "fuego", "dorado"):
            r = plantillas.render_plantilla("kitzu_ilustrado", paleta=pal, pose="puno_arriba", alto=600)
            im = Image.open(io.BytesIO(r["png"])).convert("RGBA")
            self.assertEqual(im.height, 600)
            self.assertEqual(im.getchannel("A").getextrema()[0], 0)
        r_acc = plantillas.render_plantilla(
            "kitzu_ilustrado", pose="senalar", expresion="guino",
            accesorios=[{"tipo": "gorra"}, {"tipo": "megafono"}], alto=600,
        )
        im_acc = Image.open(io.BytesIO(r_acc["png"])).convert("RGBA")
        self.assertGreater(im_acc.width, 300)

    def test_ik_2_huesos_alcanza_objetivo(self):
        modelo, meta = plantillas.construir_modelo("kitzu_ilustrado")
        objetivo = [540.0, 420.0]
        pose_ik = animacion.aplicar_ik_a_pose(
            modelo, {}, {"brazo_der": {"objetivo": objetivo}}, cadenas=meta["cadenas_ik"],
        )
        mats = piezas._matrices_mundo(modelo, pose_ik)
        mano = modelo.por_id("mano-der")
        a, b, c, d, e, f = mats["mano-der"]
        px, py = mano.pivote
        rx = a * px + c * py + e
        ry = b * px + d * py + f
        err = math.hypot(rx - objetivo[0], ry - objetivo[1])
        self.assertLess(err, 2.5, f"IK no alcanzó objetivo: error={err:.2f}px")

    def test_nuevos_presets_animacion(self):
        modelo, _ = plantillas.construir_modelo("kitzu_ilustrado")
        for preset in ("correr", "saltar", "celebrar", "lanzar", "parpadear"):
            res = animacion.animar_rig(modelo, {"preset": preset}, {"fps": 6, "duracion": 0.5, "escala": 0.25})
            self.assertGreaterEqual(res["cuadros"], 3)
            self.assertGreater(len(res["gif"]), 100)
            self.assertGreater(len(res["apng"]), 100)

    def test_sprites_8bit_gameboy_4_tonos_y_wf(self):
        sp_gb = sprites8bit.plantilla_a_8bit(
            "kitzu_ilustrado", pose="flexionar_ambos", paleta_8bit="gameboy",
            alto_px=48, escala=4, contorno=True, dither=0.25,
        )
        self.assertGreaterEqual(sp_gb["colores_total"], 3, f"GameBoy perdió tonos: {sp_gb['paleta']}")
        self.assertIn("crispEdges", sp_gb["svg"])
        sp_wf = sprites8bit.plantilla_a_8bit(
            "kitzu_ilustrado", pose="saludar_mano", paleta_8bit="wf",
            alto_px=64, escala=4, contorno=True,
        )
        self.assertIn("#083C47", sp_wf["paleta"])
        self.assertNotIn("#000000", sp_wf["paleta"])

    def test_hoja_8bit_escala_comun_y_atlas(self):
        hoja = sprites8bit.generar_hoja_8bit(
            "kitzu_ilustrado", poses=["reposo", "saludar_mano", "correr_a", "saltar"],
            paleta_8bit="wf", alto_px=64, escala=2, columnas=2,
        )
        meta = hoja["meta"]
        self.assertTrue(meta["escala_comun"])
        self.assertEqual(meta["alineado"], "pies")
        self.assertEqual(len(meta["atlas"]), 4)
        self.assertIn("reposo", meta["atlas"])
        im = Image.open(io.BytesIO(hoja["hoja_png"])).convert("RGBA")
        self.assertEqual(im.size, (meta["celda_px"][0] * 2 * 2, meta["celda_px"][1] * 2 * 2))

    def test_estilo_posterizar_preserva_tinta(self):
        # Retrato claro con ojos oscuros: posterizar debe conservar píxeles oscuros (#083C47).
        svg = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="200" height="200" viewBox="0 0 200 200">'
            '<circle cx="100" cy="100" r="85" fill="#F0FFFF"/>'
            '<circle cx="72" cy="88" r="10" fill="#0B2229"/>'
            '<circle cx="128" cy="88" r="10" fill="#0B2229"/>'
            '<path d="M80 130 Q100 148 120 130" fill="none" stroke="#0B2229" stroke-width="6"/>'
            '</svg>'
        )
        r = creativo.estilo_svg(svg, "posterizar", {"tonos": 5, "paleta": "#083C47,#0B7279,#39D5D2,#7BE2E1,#FFFFFF"})
        arr = np.asarray(Image.open(io.BytesIO(r["png"])).convert("RGBA"))
        vis = arr[..., 3] >= 128
        lum = 0.299 * arr[..., 0] + 0.587 * arr[..., 1] + 0.114 * arr[..., 2]
        oscura = (lum < 85) & vis
        self.assertGreater(int(oscura.sum()), 300, "Posterizar borró los detalles oscuros")

    def test_cli_y_mcp_v13(self):
        p_esq = subprocess.run(
            ["py", str(ROOT / "cli.py"), "esquema"], cwd=ROOT,
            text=True, encoding="utf-8", capture_output=True, check=True,
        )
        esq = json.loads(p_esq.stdout)
        ver_tuple = tuple(int(x) for x in str(esq["version"]).split(".")[:2])
        self.assertGreaterEqual(ver_tuple, (1, 3))
        self.assertIn("plantilla", esq["comandos"])
        self.assertIn("sprites8bit", esq["comandos"])

        with tempfile.TemporaryDirectory() as td:
            out_pl = Path(td) / "k_pose"
            p1 = subprocess.run(
                ["py", str(ROOT / "cli.py"), "plantilla", "-n", "kitzu_ilustrado",
                 "--pose", "saludar_mano", "--alto", "400", "-o", str(out_pl), "--json"],
                cwd=ROOT, text=True, encoding="utf-8", capture_output=True, check=True,
            )
            r1 = json.loads(p1.stdout)
            self.assertTrue(r1["ok"])
            self.assertTrue(Path(r1["archivos"]["png"]).is_file())

            out_sp = Path(td) / "k_8b"
            p2 = subprocess.run(
                ["py", str(ROOT / "cli.py"), "sprites8bit", "-p", "kitzu_ilustrado",
                 "--pose", "puno_arriba", "--alto-px", "48", "--paleta-8bit", "gameboy",
                 "-o", str(out_sp), "--json"],
                cwd=ROOT, text=True, encoding="utf-8", capture_output=True, check=True,
            )
            r2 = json.loads(p2.stdout)
            self.assertTrue(r2["ok"])
            self.assertTrue(Path(r2["archivos"]["svg"]).is_file())

        import mcp_servidor
        nombres = [t["name"] for t in mcp_servidor.herramientas()]
        self.assertIn("plantilla_render", nombres)
        self.assertIn("sprites_8bit", nombres)
        m_res = mcp_servidor.tool_plantilla_render({"listar": True})
        self.assertTrue(m_res["ok"])


if __name__ == "__main__":
    unittest.main()
