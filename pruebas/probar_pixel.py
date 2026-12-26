"""El editor Píxel por dentro: efectos, imagen a pixel art y exportación para juegos.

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


def pedido(cuadros, **mas) -> dict:
    alto, ancho = cuadros[0].shape[:2]
    return {"nombre": "Zorro", "ancho": ancho, "alto": alto, "cuadros": len(cuadros),
            "pixeles": base64.b64encode(zlib.compress(b"".join(c.tobytes() for c in cuadros))).decode(), **mas}


class Efectos(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "falta node")
    def test_en_javascript(self):
        for archivo in ("efectos_pixel.mjs", "editor_pixel.mjs"):
            with self.subTest(archivo):
                r = subprocess.run(["node", str(RAIZ / "pruebas" / archivo)], capture_output=True, text=True, encoding="utf-8", timeout=120)
                self.assertEqual(r.returncode, 0, r.stderr[-1500:])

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


class Exportar(unittest.TestCase):
    def setUp(self):
        self.a = sprite(16)
        self.cuadros = [np.roll(self.a, i, axis=1) for i in range(5)]

    def exportar(self, **mas):
        r = servidor.sprite_exportar_api(pedido(self.cuadros, **mas))
        z = zipfile.ZipFile(io.BytesIO(servidor._archivo(servidor._obtener(r["id"]), "zip")[0]))
        return r, z

    def test_todo_junto(self):
        r, z = self.exportar(duraciones=[100, 100, 200, 100, 100], pivote={"x": 8, "y": 16},
                             etiquetas=[{"nombre": "correr", "desde": 0, "hasta": 2}, {"nombre": "caer", "desde": 3, "hasta": 4, "bucle": False}])
        self.assertLessEqual({"Zorro.png", "Zorro.png.meta", "Zorro.tres", "Zorro.json", "Zorro.gif", "Zorro.apng", "cuadros/Zorro_04.png"}, set(z.namelist()))
        hoja = abrir(z.read("Zorro.png"))
        self.assertEqual(hoja.shape[:2], (32, 48))
        self.assertTrue((hoja[16:32, 0:16] == self.cuadros[3]).all())
        self.assertEqual(Image.open(io.BytesIO(z.read("Zorro.gif"))).n_frames, 5)
        meta = z.read("Zorro.png.meta").decode()
        self.assertEqual(re.findall(r"^      name: \"(.+)\"", meta, re.M), ["Zorro_correr_0", "Zorro_correr_1", "Zorro_correr_2", "Zorro_caer_0", "Zorro_caer_1"])
        self.assertIn("  alignment: 9\n  spritePivot: {x: 0.5, y: 0}", meta)              # abajo al centro
        self.assertEqual(re.findall(r"^        y: (\d+)", meta, re.M), ["16", "16", "16", "0", "0"])     # Unity mide desde abajo
        self.assertEqual(len(set(re.findall(r"internalID: (\d{3,})", meta))), 5)
        tres = z.read("Zorro.tres").decode()
        self.assertEqual(re.findall(r'"name": &"(\w+)"', tres), ["correr", "caer"])
        self.assertEqual(re.findall(r'"loop": (\w+)', tres), ["true", "false"])
        self.assertIn('"duration": 2.0', tres)
        self.assertIn('"speed": 10.0', tres)
        j = json.loads(z.read("Zorro.json"))
        self.assertEqual([t["name"] for t in j["meta"]["frameTags"]], ["correr", "caer"])
        self.assertEqual(j["frames"][3]["frame"], {"x": 0, "y": 16, "w": 16, "h": 16})

    def test_el_meta_conserva_los_ids(self):
        metas = [self.exportar()[1].read("Zorro.png.meta") for _ in range(2)]
        self.assertEqual(metas[0], metas[1])

    def test_escala_y_semitransparencia_exacta(self):
        self.cuadros[0] = self.cuadros[0].copy()
        self.cuadros[0][0, 0] = (201, 33, 7, 3)
        _, z = self.exportar(escala=3)
        c = abrir(z.read("cuadros/Zorro_00.png"))
        self.assertEqual(c.shape[:2], (48, 48))
        self.assertEqual(c[2, 2].tolist(), [201, 33, 7, 3])

    def test_apng_guarda_todos_los_cuadros(self):
        """Se lee como lo verá quien lo abra: cada cuadro igual al original y con su duración, con fondo opaco y sin fondo."""
        for fondo in ((20, 60, 90, 255), (0, 0, 0, 0)):
            cuadros = []
            for k in (0, 1, 2, 1, 3, 3, 4, 0):          # vuelve a uno anterior y repite otro
                c = Image.new("RGBA", (60, 40), fondo)
                c.paste((255, 0, 0, 255), (5 + k * 8, 10, 15 + k * 8, 20))
                c.paste((0, 0, 255, 128), (40 - k * 5, 28, 46 - k * 5, 34))
                cuadros.append(c)
            leidos = []
            with Image.open(io.BytesIO(pixelart.png_apng(cuadros, [100] * len(cuadros)))) as im:
                for i in range(im.n_frames):
                    im.seek(i)
                    im.load()
                    leidos += [im.convert("RGBA")] * round(im.info["duration"] / 100)
            self.assertEqual(len(leidos), len(cuadros), fondo)
            for i, (a, b) in enumerate(zip(leidos, cuadros)):
                a, b = (np.asarray(q).astype(int) * (np.asarray(q)[..., 3:] > 0) for q in (a, b))
                self.assertTrue((a == b).all(), f"cuadro {i} con fondo {fondo}")

    def test_pedidos_malos(self):
        for mas in ({"cuadros": 6}, {"pixeles": "no"}, {"ancho": 0}, {"ancho": 99999},
                    {"etiquetas": [{"nombre": "a", "desde": 0, "hasta": 1}, {"nombre": "a", "desde": 2, "hasta": 3}]}):
            with self.subTest(mas), self.assertRaises(ValueError):
                servidor.sprite_exportar_api({**pedido(self.cuadros), **mas})
        with self.assertRaises(ValueError):
            servidor.paleta_lospec(" / ")


if __name__ == "__main__":
    unittest.main(verbosity=1)
