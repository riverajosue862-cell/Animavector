from __future__ import annotations

import unittest
import sys
import io
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vectorizador import animacion, creativo, motor, piezas


class PruebaRigV12(unittest.TestCase):
    @staticmethod
    def _png_parche():
        img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rectangle((4, 4, 27, 27), fill=(255, 255, 255, 255))
        d.rectangle((12, 12, 19, 19), fill=(0, 114, 121, 255))
        buf = io.BytesIO()
        img.save(buf, "PNG")
        return buf.getvalue()

    def test_relleno_bajo_tapa_la_grieta_despues_de_mover_la_pieza_superior(self):
        defs = [
            {"id": "torso", "z": 0, "region": {"tipo": "caja", "caja": [4, 4, 28, 28]}},
            {"id": "parche", "z": 10, "region": {"tipo": "caja", "caja": [12, 12, 20, 20]}},
        ]
        modelo = piezas.vectorizar_piezas(
            self._png_parche(),
            {"relleno_bajo": 4, "resto": False, "min_px": 1, "detalle_min": 0, "suavizado": 0.8},
            defs,
        )
        svg = piezas.svg_frame(modelo, {"parche": {"dx": 4}})
        rgba = np.asarray(Image.open(io.BytesIO(animacion._render_svg_png(svg, 32, 32))).convert("RGBA"))

        self.assertGreater(rgba[16, 14, 3], 0)

    def test_articulacion_y_variante_se_exportan_y_se_eligen_en_la_pose(self):
        modelo = piezas.ModeloRig.desde_dict({
            "lienzo": {"ancho": 16, "alto": 16},
            "piezas": [{
                "id": "mano", "pivote": [5, 5], "bbox": [2, 2, 7, 7],
                "articulacion": {"radio": 2, "color": "#0B7279"},
                "capas": [{"color": "#FFFFFF", "d": "M2 2 L8 2 L8 8 L2 8 Z"}],
                "variantes": {"puno": [{"color": "#39D5D2", "d": "M3 3 L7 3 L7 7 L3 7 Z"}]},
            }],
        })

        svg = piezas.svg_frame(modelo, {"mano": {"variante": "puno"}})

        self.assertIn("<circle", svg)
        self.assertIn('r="2"', svg)
        self.assertIn('fill="#39D5D2"', svg)
        self.assertNotIn('fill="#FFFFFF"', svg)

    def test_revectorizar_una_pieza_conserva_las_capas_y_el_pivote_del_resto_del_rig(self):
        import copy
        img = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rectangle((8, 8, 28, 40), fill="#0B7279")
        d.rectangle((23, 12, 40, 19), fill="#083C47")
        buf = io.BytesIO()
        img.save(buf, "PNG")
        fuente = buf.getvalue()
        definicion = [
            {"id": "torso", "z": 0, "region": {"tipo": "caja", "caja": [8, 8, 29, 41]}},
            {"id": "brazo", "z": 10, "pivote": [24, 15],
             "region": {"tipo": "caja", "caja": [22, 11, 41, 20]}},
        ]
        original = piezas.vectorizar_piezas(fuente, {"min_px": 1, "resto": False}, definicion)
        rig_antes = copy.deepcopy(original.rig())
        cambiado = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
        d = ImageDraw.Draw(cambiado)
        d.rectangle((8, 8, 28, 40), fill="#0B7279")
        d.rectangle((23, 12, 40, 19), fill="#39D5D2")
        nuevo = io.BytesIO()
        cambiado.save(nuevo, "PNG")

        resultado = piezas.actualizar_piezas(nuevo.getvalue(), original, [
            {"id": "brazo", "region": {"tipo": "caja", "caja": [22, 11, 41, 20]}}
        ], {"min_px": 1})

        rig_despues = resultado.rig()
        antes = {p["id"]: p for p in rig_antes["piezas"]}
        despues = {p["id"]: p for p in rig_despues["piezas"]}
        self.assertEqual(despues["torso"]["capas"], antes["torso"]["capas"])
        self.assertEqual(despues["torso"]["pivote"], antes["torso"]["pivote"])
        self.assertEqual(despues["brazo"]["pivote"], antes["brazo"]["pivote"])
        self.assertNotIn("#083C47", {c["color"].upper() for c in despues["brazo"]["capas"]})
        self.assertNotEqual(despues["brazo"]["capas"], antes["brazo"]["capas"])

    def test_revectorizar_rechaza_regiones_de_otro_tamano_y_piezas_ausentes(self):
        fuente = self._png_parche()
        modelo = piezas.vectorizar_piezas(fuente, {"min_px": 1}, [
            {"id": "cuerpo", "region": {"tipo": "todo"}}
        ])
        with self.assertRaisesRegex(ValueError, "No existe"):
            piezas.actualizar_piezas(fuente, modelo, [{"id": "mano", "region": {"tipo": "todo"}}])
        otra = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
        buf = io.BytesIO()
        otra.save(buf, "PNG")
        with self.assertRaisesRegex(ValueError, "requiere"):
            piezas.actualizar_piezas(buf.getvalue(), modelo, [
                {"id": "cuerpo", "region": {"tipo": "todo"}}
            ])

    def test_variante_se_conserva_en_keyframe_y_cambia_de_forma_discreta(self):
        modelo = piezas.ModeloRig.desde_dict({
            "lienzo": {"ancho": 16, "alto": 16},
            "piezas": [{"id": "mano", "pivote": [5, 5], "variantes": {
                "puno": [{"color": "#083C47", "d": "M1 1 L6 1 L6 6 L1 6 Z"}],
                "senala": [{"color": "#39D5D2", "d": "M2 2 L7 2 L7 7 L2 7 Z"}]}}],
        })
        anim = {"keyframes": [
            {"t": 0, "piezas": {"mano": {"variante": "puno"}}},
            {"t": 1, "piezas": {"mano": {"variante": "senala"}}},
        ]}
        pose = animacion.pose_en(.75, animacion._tracks_por_pieza(
            animacion.normalizar_animacion(anim, modelo)["keyframes"], modelo))
        self.assertEqual(pose["mano"]["variante"], "senala")
        self.assertIn('fill="#39D5D2"', piezas.svg_frame(modelo, pose))

    def test_posar_exporta_svg_png_alto_solicitado_y_transparente(self):
        modelo = piezas.ModeloRig.desde_dict({
            "lienzo": {"ancho": 16, "alto": 16},
            "piezas": [{"id": "cuerpo", "pivote": [8, 8], "capas": [
                {"color": "#0B7279", "d": "M3 3 L13 3 L13 13 L3 13 Z"}]}],
        })
        r = animacion.posar_rig(modelo, {"piezas": {"cuerpo": {"rot": 5}}}, 128)
        rgba = np.asarray(Image.open(io.BytesIO(r["png"])).convert("RGBA"))
        self.assertEqual((r["ancho"], r["alto"]), (128, 128))
        self.assertEqual(rgba[0, 0, 3], 0)
        self.assertIn("<svg", r["svg"])


class PruebaDepixelarV12(unittest.TestCase):
    def test_depixelar_conserva_paleta_del_muestreo_y_genera_curvas(self):
        im = Image.new("RGB", (80, 80), "white")
        d = ImageDraw.Draw(im)
        d.rectangle((16, 12, 64, 68), fill=(11, 114, 121))
        d.rectangle((28, 22, 52, 56), fill=(57, 213, 210))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=92)
        r = creativo.depixelar(buf.getvalue(), {"px": 4, "colores": 3, "tolerancia": 30, "alto": 160})
        self.assertEqual(r["alto"], 160)
        self.assertIn("<path", r["svg"])
        self.assertTrue(any(cmd in r["svg"] for cmd in ("C", "Q")))
        self.assertEqual(Image.open(io.BytesIO(r["png"])).size, (160, 160))
        self.assertTrue(all(c.upper() != creativo.CREMA for c in r["paleta"]))

    def test_depixelar_con_alfa_no_elimina_colores_del_sujeto_que_tocan_borde(self):
        im = Image.new("RGBA", (20, 20), (255, 255, 255, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((0, 2, 15, 17), fill=(255, 255, 255, 255))
        d.rectangle((4, 5, 9, 12), fill=(8, 60, 71, 255))
        buf = io.BytesIO()
        im.save(buf, "PNG")
        r = creativo.depixelar(buf.getvalue(), {"px": 1, "alto": 80, "colores": 2,
                                                "paleta": "#083C47,#FFFFFF", "quitar_fondo": True})
        alpha = np.asarray(Image.open(io.BytesIO(r["png"])).convert("RGBA"))[..., 3]
        self.assertGreater(int((alpha > 0).sum()), 2500)

    def test_tigresa_idle_cumple_iou_y_no_deja_escalones_cortos_rectos(self):
        from vectorizador import geometria as geo, pixelart
        fuente = Path(__file__).resolve().parent / "fuentes_wf" / "tigresa_original.jpg"
        if not fuente.is_file():
            self.skipTest("Falta la hoja local tigresa_original.jpg (se mantiene fuera de Git).")
        recortada = Image.open(fuente).convert("RGB").crop((55, 60, 490, 462))
        buf = io.BytesIO()
        recortada.save(buf, "PNG")
        datos = buf.getvalue()
        opciones = {"px": 4, "colores": 5,
                    "paleta": "#083C47,#0B7279,#39D5D2,#7BE2E1,#FFFFFF",
                    "alto": 2000, "escala_traza": 2}
        salida = creativo.depixelar(datos, opciones)
        alpha_salida = np.asarray(Image.open(io.BytesIO(salida["png"])).convert("RGBA"))[..., 3] >= 128
        pixel = pixelart.vectorizar_pixel(datos, {"px": 4, "colores": 5,
                                                  "paleta": opciones["paleta"], "tolerancia": 22,
                                                  "tolerancia_fondo": 20, "quitar_fondo": True})
        referencia = pixel.etiquetas >= 0
        referencia = np.asarray(Image.fromarray(referencia.astype(np.uint8) * 255).resize(
            (alpha_salida.shape[1], alpha_salida.shape[0]), Image.Resampling.NEAREST)) >= 128
        interseccion = int(np.logical_and(alpha_salida, referencia).sum())
        union = int(np.logical_or(alpha_salida, referencia).sum())
        self.assertGreaterEqual(interseccion / max(1, union), 0.97)

        total = cortos = 0
        for elemento in __import__("xml.etree.ElementTree", fromlist=["ElementTree"]).fromstring(salida["svg"]).iter():
            d = elemento.attrib.get("d")
            if not d:
                continue
            for inicio, cubicas in geo.parsear_d(d):
                punto = inicio
                for cubica in cubicas:
                    fin = cubica[2]
                    total += 1
                    if (geo.es_recta(punto, cubica, 1e-3)
                            and (abs(punto[0] - fin[0]) < 1e-3 or abs(punto[1] - fin[1]) < 1e-3)
                            and np.hypot(fin[0] - punto[0], fin[1] - punto[1]) < 3):
                        cortos += 1
                    punto = fin
        self.assertLess(cortos / max(1, total), 0.05)

    def test_hoja_poses_saca_quince_recortes_transparentes(self):
        im = Image.new("RGB", (1408, 768), (250, 250, 250))
        # Un personaje de alto contraste en cada celda del layout mixto.
        for x0, x1, y0, y1, _ in creativo._layout_sprites():
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            ImageDraw.Draw(im).ellipse((cx - 18, cy - 25, cx + 18, cy + 25), fill=(8, 60, 71))
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=90)
        import tempfile
        with tempfile.TemporaryDirectory(prefix="v12test") as temp:
            r = creativo.hoja_poses(buf.getvalue(), temp)
            self.assertEqual(r["cantidad"], 15)
            for pose in r["poses"]:
                alpha = np.asarray(Image.open(Path(temp) / pose["archivo"]).convert("RGBA"))[..., 3]
                self.assertTrue(np.any(alpha == 0))
                self.assertTrue(np.any(alpha == 255))

    def test_hoja_poses_conserva_pelaje_blanco_encerrado_por_contorno_diagonal(self):
        im = Image.new("RGB", (1408, 768), (250, 250, 250))
        x0, x1, y0, y1, _ = creativo._layout_sprites()[0]
        # Rombo blanco cerrado por una línea oscura de 1 px: el interior es figura.
        d = ImageDraw.Draw(im)
        cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
        d.polygon([(cx, cy - 25), (cx + 25, cy), (cx, cy + 25), (cx - 25, cy)], fill="#083C47")
        d.polygon([(cx, cy - 19), (cx + 19, cy), (cx, cy + 19), (cx - 19, cy)], fill="#FFFFFF")
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=100)
        import tempfile
        with tempfile.TemporaryDirectory(prefix="v12white") as temp:
            creativo.hoja_poses(buf.getvalue(), temp)
            rgba = np.asarray(Image.open(Path(temp) / "00_reposo.png").convert("RGBA"))
            self.assertEqual(int(rgba[rgba.shape[0] // 2, rgba.shape[1] // 2, 3]), 255)


class PruebaEscenaYEstilosV12(unittest.TestCase):
    def test_accesorios_tienen_paleta_y_composicion_recorta_transparencia(self):
        for tipo in ("megafono", "gorra", "mascara", "podio", "balon", "cinta", "sillon", "confeti"):
            svg = creativo.accesorio_svg(tipo)
            self.assertIn("<svg", svg)
            self.assertIn("data-ancla-x=", svg)
            self.assertIn("data-ancla-y=", svg)
            self.assertNotIn(creativo.CREMA, svg)
        r = creativo.componer({"elementos": [
            {"fuente": {"accesorio": "gorra"}, "x": 10, "y": 20, "escala": .5, "espejo": True, "z": 1},
            {"fuente": {"accesorio": "megafono"}, "x": 0, "y": 0, "escala": .3, "z": 2},
        ]}, 160)
        rgba = np.asarray(Image.open(io.BytesIO(r["png"])).convert("RGBA"))
        self.assertEqual(rgba.shape[0], 160)
        self.assertEqual(r["elementos"], 2)
        self.assertTrue(np.any(rgba[..., 3] == 0))
        self.assertIn("viewBox", r["svg"])
        anclado = creativo.componer({"elementos": [
            {"fuente": {"accesorio": "gorra"}, "x": 80, "y": 64,
             "anclar": True, "escala": .5, "z": 1},
        ]}, 160)
        self.assertIn("<svg", anclado["svg"])
        recortado = creativo.componer({"elementos": [
            {"fuente": '<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 20 20"><rect x="1" y="1" width="6" height="18" fill="#0B7279"/><rect x="13" y="1" width="6" height="18" fill="#39D5D2"/></svg>',
             "x": 0, "y": 0, "recorte": [0, 0, 10, 20]},
        ]}, 80)
        alpha_crop = np.asarray(Image.open(io.BytesIO(recortado["png"])).convert("RGBA"))[..., 3]
        self.assertGreater(int((alpha_crop > 0).sum()), 0)
        self.assertEqual(int((np.asarray(Image.open(io.BytesIO(recortado["png"])).convert("RGBA"))[..., 1] == 213).sum()), 0)
        with self.assertRaisesRegex(ValueError, "ancla_fuente"):
            creativo.componer({"elementos": [
                {"fuente": '<svg xmlns="http://www.w3.org/2000/svg" width="10" height="10" viewBox="0 0 10 10"><circle cx="5" cy="5" r="4"/></svg>',
                 "x": 1, "y": 1, "anclar": True},
            ]}, 32)

    def test_estilos_devuelven_vector_y_rechazan_color_de_papel(self):
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" width="32" height="32" viewBox="0 0 32 32">'
               '<rect x="4" y="4" width="24" height="24" fill="#FFFFFF"/>'
               '<circle cx="16" cy="16" r="7" fill="#083C47"/></svg>')
        for modo in ("posterizar", "icono", "grabado"):
            r = creativo.estilo_svg(svg, modo, {"colores": 2, "tonos": 3})
            self.assertIn("<path", r["svg"])
            self.assertNotIn(creativo.CREMA, r["svg"])
        with self.assertRaises(ValueError):
            creativo.estilo_svg(svg, "paleta", {"paleta": [creativo.CREMA]})


class PruebaBibliotecaKitzuV12(unittest.TestCase):
    def test_nueve_poses_no_tienen_huecos_en_articulaciones_dilatadas_dos_px(self):
        import cv2
        raiz = Path(__file__).resolve().parents[1]
        rig = piezas.ModeloRig.desde_json((raiz / "rigs" / "kitzu_frente" / "rig.json").read_text(encoding="utf-8"))
        poses = sorted((raiz / "poses").glob("*.json"))
        self.assertEqual(len(poses), 9)
        for archivo in poses:
            with self.subTest(pose=archivo.stem):
                pose = json.loads(archivo.read_text(encoding="utf-8"))
                salida = animacion.posar_rig(rig, pose, 320)
                alpha = np.asarray(Image.open(io.BytesIO(salida["png"])).convert("RGBA"))[..., 3] >= 128
                vb = [float(v) for v in __import__("re").search(r'viewBox="([^"]+)"', salida["svg"]).group(1).split()]
                vx, vy, vw, vh = vb
                factor = salida["alto"] / vh
                mats = piezas._matrices_mundo(rig, salida["pose"])
                juntas = np.zeros(alpha.shape, np.uint8)
                for parte in rig.piezas:
                    radio = float((parte.articulacion or {}).get("radio", 0))
                    if not radio:
                        continue
                    a, b, c, d, e, f = mats[parte.id]
                    px, py = parte.pivote
                    x = int(round((a * px + c * py + e - vx) * factor))
                    y = int(round((b * px + d * py + f - vy) * factor))
                    cv2.circle(juntas, (x, y), 2, 1, -1)
                huecos = (juntas > 0) & ~alpha
                self.assertEqual(int(huecos.sum()), 0,
                                 f"{archivo.stem}: {int(huecos.sum())} px transparentes en juntas dilatadas 2 px")


if __name__ == "__main__":
    unittest.main()
