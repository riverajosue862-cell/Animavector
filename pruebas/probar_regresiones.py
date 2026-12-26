"""Regresiones: SVG animado con escala, piezas de plantilla, opciones de la CLI, personaje del JSON y MCP."""
from __future__ import annotations

import base64
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import Future
from pathlib import Path
from unittest import mock

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cli
import mcp_servidor
import vectorizador
from vectorizador import (animacion, autoajuste, coreografia, creativo, limites, motor, piezas, pixelart, plantillas,
                          sprites8bit, video)


def _png(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def _cuadro(w: int = 32, h: int = 32) -> bytes:
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(im).rectangle((w // 4, h // 4, 3 * w // 4 - 1, 3 * h // 4 - 1), fill="#C05A2A")
    return _png(im)


def _mcp(nombre: str, args: dict) -> tuple[dict, bool]:
    r = mcp_servidor.manejar({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                              "params": {"name": nombre, "arguments": args}})["result"]
    return json.loads(r["content"][0]["text"]), r["isError"]


class PruebaMotor(unittest.TestCase):
    def test_svg_animado_encuadra_el_lienzo_con_cualquier_escala(self):
        modelo = piezas.vectorizar_piezas(_cuadro(64, 40), {})
        for escala, nitido in ((0.5, False), (1, False), (2, False), (2, True)):
            with self.subTest(escala=escala, nitido=nitido):
                r = animacion.animar_rig(modelo, {"preset": "flotar"},
                                         {"fps": 2, "duracion": 1, "escala": escala, "nitido": nitido})
                raiz = r["svg_animado"].split(">", 1)[0]
                self.assertIn('viewBox="0 0 64 40"', raiz)
                self.assertIn(f'width="{int(64 * escala)}" height="{int(40 * escala)}"', raiz)

    def test_actualizar_pieza_de_plantilla_cambia_el_dibujo(self):
        modelo, _ = plantillas.construir_modelo("kitzu_ilustrado")
        im = Image.new("RGBA", (modelo.ancho, modelo.alto), (0, 0, 0, 0))
        ImageDraw.Draw(im).rectangle((250, 450, 390, 560), fill="#FF00AA")
        region = {"tipo": "caja", "x": 240, "y": 440, "ancho": 160, "alto": 130}
        for pid in ("torso", "brazo-izq", "mano-izq"):
            with self.subTest(pieza=pid):
                antes = modelo.por_id(pid)
                nuevo = piezas.actualizar_piezas(_png(im), modelo, [{"id": pid, "region": region}])
                p = nuevo.por_id(pid)
                self.assertEqual((p.svg_raw, p.svg_contorno, p.grupo_contorno), ("", "", ""))
                for dibujar in (lambda m: piezas.svg_frame(m, {}), lambda m: m.svg_pieza(pid), lambda m: m.svg()):
                    svg = dibujar(nuevo)
                    self.assertIn(f'fill="{p.colores[0]}"', svg)
                    # la mano derecha espeja el mismo dibujo: debe desaparecer una sola copia
                    self.assertEqual(svg.count(antes.svg_raw), dibujar(modelo).count(antes.svg_raw) - 1)
                self.assertTrue(antes.svg_raw)                    # el rig de entrada no se toca
                self.assertEqual(set(p.variantes_svg), set(antes.variantes_svg))
                self.assertEqual(any(pid in a and "variantes" in a for a in nuevo.avisos), bool(antes.variantes_svg))

    def test_modo_desconocido_se_rechaza(self):
        with self.assertRaisesRegex(ValueError, "Modo desconocido"):
            motor.vectorizar(_cuadro(), {"modo": "siluetas"})


class PruebaCli(unittest.TestCase):
    def _cli(self, *args: str) -> tuple[int, dict]:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            codigo = cli.main([*args, "--json"])
        return codigo, json.loads(out.getvalue())

    def test_traza_modo_y_preset(self):
        with tempfile.TemporaryDirectory() as t:
            ent = Path(t) / "e.png"
            ent.write_bytes(_cuadro())
            sal = str(Path(t) / "s.svg")
            codigo, r = self._cli("vectorizar", "-i", str(ent), "-o", sal, "--traza", "vtracer")
            self.assertEqual((codigo, r["opciones"]["motor"]), (0, "vtracer"))
            self.assertEqual(r["avisos"], [])
            for malo in (("--traza", "otro"), ("--modo", "otro"), ("--preset", "otro")):
                with self.subTest(malo=malo), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    cli.main(["vectorizar", "-i", str(ent), "-o", sal, *malo])

    def test_opcion_mal_escrita_avisa(self):
        with tempfile.TemporaryDirectory() as t:
            ent = Path(t) / "e.png"
            ent.write_bytes(_cuadro())
            casos = (("vectorizar", "s.svg", '{"colorez": 3}', "colorez"), ("pixel", "p.svg", '{"pxx": 1}', "pxx"),
                     ("piezas", "rig", '{"min_aera": 3}', "min_aera"))
            for cmd, sal, op, clave in casos:
                with self.subTest(cmd=cmd):
                    codigo, r = self._cli(cmd, "-i", str(ent), "-o", str(Path(t) / sal), "--opciones", op)
                    self.assertEqual(codigo, 0)
                    self.assertTrue(any(clave in a for a in r["avisos"]), r.get("avisos"))


class PruebaPersonajeDelJson(unittest.TestCase):
    CLAVES = {"nombre": "x", "claves": [{"t": 0.0}, {"t": 0.1, "cy": 5}]}

    def _generar(self, claves: dict | Path, **kw) -> str:
        with tempfile.TemporaryDirectory() as t, \
                mock.patch.object(coreografia, "exportar_clip", return_value={"nombre": "x"}):
            return Path(coreografia.generar(claves=claves, salida=t, **kw)["rig"]).name

    def test_personaje_inexistente_del_json_falla(self):
        with self.assertRaisesRegex(ValueError, "Personaje desconocido: 'tigresa'"):
            self._generar({**self.CLAVES, "personaje": "tigresa"})

    def test_precedencia_argumento_json_y_defecto(self):
        otro = coreografia.Personaje(id="otro", nombre="Otro", plantilla="kitzu_ilustrado", paleta="fuego")
        with mock.patch.dict(coreografia.PERSONAJES, {"otro": otro}):
            self.assertEqual(self._generar({**self.CLAVES, "personaje": "otro"}), "otro_rig.json")
            self.assertEqual(self._generar({**self.CLAVES, "personaje": "otro"}, personaje="kitzu"), "kitzu_rig.json")
        self.assertEqual(self._generar(self.CLAVES), "kitzu_rig.json")

    def test_anim_json_generado_se_puede_reusar_como_claves(self):
        ruta = ROOT / "animaciones" / "kitzu" / "mov_dip" / "anim.json"
        self.assertEqual(json.loads(ruta.read_text(encoding="utf-8"))["personaje"], "kitzu_ilustrado")
        self.assertEqual(self._generar(ruta), "kitzu_rig.json")

    def test_la_cli_no_impone_personaje(self):
        self.assertIsNone(cli.construir_parser().parse_args(["movimiento", "--accion", "correr"]).personaje)


class PruebaMcp(unittest.TestCase):
    def test_hoja_poses_sin_directorio_devuelve_los_png(self):
        im = Image.new("RGB", (1408, 768), (250, 250, 250))
        for x0, x1, y0, y1, _ in creativo._layout_sprites():
            cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
            ImageDraw.Draw(im).ellipse((cx - 18, cy - 25, cx + 18, cy + 25), fill=(8, 60, 71))
        r, error = _mcp("hoja_poses", {"imagen": "b64:" + base64.b64encode(_png(im)).decode("ascii")})
        self.assertFalse(error, r)
        self.assertEqual(set(r["pngs_base64"]), {p["archivo"] for p in r["poses"]})
        self.assertEqual(len(r["pngs_base64"]), 15)

    def test_pixel_art_estatico_respeta_el_archivo_pedido(self):
        img = "b64:" + base64.b64encode(_cuadro()).decode("ascii")
        with tempfile.TemporaryDirectory() as t:
            for nombre, firma in (("x.svg", b"<"), ("y.png", b"\x89PNG")):
                ruta = Path(t) / nombre
                r, error = _mcp("pixel_art", {"imagen": img, "salida": str(ruta), "opciones": {"px": 1}})
                self.assertFalse(error, r)
                self.assertEqual((r["modo"], r["archivo"]), ("estatico", str(ruta)))
                self.assertTrue(ruta.read_bytes().startswith(firma))
                self.assertFalse(ruta.with_suffix("").exists())
            r, error = _mcp("pixel_art", {"imagen": img, "salida": str(Path(t) / "carpeta"), "opciones": {"px": 1}})
            self.assertFalse(error, r)
            self.assertEqual(r["modo"], "estatico")
            self.assertEqual({Path(a).name for a in r["archivos"].values()}, {"pixel.svg", "pixel.png"})
            r, error = _mcp("pixel_art", {"imagen": img, "salida": str(Path(t) / "z.gif"), "opciones": {"px": 1}})
            self.assertEqual((error, r["modo"]), (False, "animado"))
            self.assertTrue((Path(t) / "z" / "animacion.gif").exists())

    def test_pixel_art_y_animar_sprites_cortan_la_rejilla_igual(self):
        img = "b64:" + base64.b64encode(_cuadro(64, 32)).decode("ascii")
        for nombre in ("pixel_art", "animar_sprites"):
            for args in ({"hoja": True, "filas": 1, "cols": 2}, {"filas": 1, "cols": 2},
                         {"hoja": True, "celda": "32x32"}, {"hoja": {"filas": 1, "cols": 2}}):
                with self.subTest(herramienta=nombre, args=args):
                    r, error = _mcp(nombre, {"imagen": img, "opciones": {"px": 1}, **args})
                    self.assertFalse(error, r)
                    self.assertEqual(r["entrada"]["frames_hoja"], 2)
            r, error = _mcp(nombre, {"imagen": img, "opciones": {"px": 1}, "hoja": False, "animar": True})
            self.assertEqual((error, r["entrada"]["hoja"]), (False, False))

    def test_rejilla_incompleta(self):
        img = "b64:" + base64.b64encode(_cuadro()).decode("ascii")
        for nombre in ("pixel_art", "animar_sprites"):
            r, error = _mcp(nombre, {"imagenes": [img, img], "cols": 4, "opciones": {"px": 1}})
            self.assertEqual((error, r.get("frames")), (False, 2), r)
            r, error = _mcp(nombre, {"imagen": img, "hoja": True, "celda": "32"})
            self.assertTrue(error)
            self.assertIn("ANCHOxALTO", r["error"])

    def test_pixel_art_muestra_el_error_real(self):
        with mock.patch.object(mcp_servidor.pixelart, "vectorizar_pixel", side_effect=ValueError("fallo real")):
            r, error = _mcp("pixel_art", {"imagen": "b64:" + base64.b64encode(_cuadro()).decode("ascii")})
        self.assertEqual((error, r["error"]), (True, "fallo real"))

    def test_utf8_por_tuberia_sin_variables_de_entorno(self):
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONUTF8", "PYTHONIOENCODING")}
        env["PYTHONUTF8"] = "0"                                   # como un equipo sin configurar (cp1252)
        pedidos = [{"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                   {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "añadir→", "arguments": {}}}]
        entrada = '{"id": 0, "method": "imágenes"}\n'.encode("cp1252")     # cliente que no manda UTF-8: responde y sigue
        entrada += "".join(json.dumps(p, ensure_ascii=False) + "\n" for p in pedidos).encode("utf-8")
        p = subprocess.run([sys.executable, str(ROOT / "mcp_servidor.py")], input=entrada, capture_output=True,
                           env=env, timeout=60)
        lineas = p.stdout.decode("utf-8").splitlines()
        self.assertEqual(len(lineas), 3, p.stderr.decode("utf-8", "replace")[-400:])
        self.assertIn("→", json.dumps(json.loads(lineas[1]), ensure_ascii=False))
        self.assertIn("añadir→", lineas[2])
        p = subprocess.run([sys.executable, str(ROOT / "cli.py"), "esquema"], capture_output=True, env=env, timeout=60)
        self.assertEqual(p.returncode, 0, p.stderr.decode("utf-8", "replace")[-400:])
        self.assertIn("región", p.stdout.decode("utf-8"))


class PruebaLimites(unittest.TestCase):
    """Fase 3: tiempo, tamaño, nombres de carpeta, versión y presets."""

    def test_vtracer_colgado_se_corta_y_el_siguiente_funciona(self):
        falso = "import os, sys, time\nopen(sys.argv[0] + '.pid', 'w').write(str(os.getpid()))\ntime.sleep(60)\n"
        with tempfile.TemporaryDirectory() as t:
            puente = Path(t) / "puente.py"
            puente.write_text(falso, encoding="utf-8")
            motor._cerrar_vtracer()
            try:
                with mock.patch.object(motor, "_PUENTE", puente), mock.patch.object(limites, "VTRACER_SEG", 3):
                    t0 = time.perf_counter()
                    with self.assertRaisesRegex(limites.TiempoAgotado, "tardó más de 3 s"):
                        motor._vtracer(_cuadro(), img_format="png")
                    self.assertLess(time.perf_counter() - t0, 20)
                pid = Path(str(puente) + ".pid").read_text()
                if os.name == "nt":        # `py -3.11` es un lanzador: también debe morir el Python real
                    lista = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True,
                                           errors="replace", timeout=30).stdout
                    self.assertNotIn("python", lista.lower())
            finally:
                motor._cerrar_vtracer()
        self.assertIn("<svg", motor._vtracer(_cuadro(), img_format="png", colormode="color"))

    def test_topes_de_animacion_e_imagen(self):
        modelo = piezas.vectorizar_piezas(_cuadro(64, 40), {})
        with self.assertRaisesRegex(limites.LimiteExcedido, "36000 cuadros"):
            animacion.animar_rig(modelo, {"preset": "flotar"}, {"fps": 60, "duracion": 600})
        with mock.patch.object(limites, "MAX_MPX_SALIDA", 1), self.assertRaisesRegex(limites.LimiteExcedido, "megapíxeles"):
            animacion.animar_rig(modelo, {"preset": "flotar"}, {"fps": 30, "duracion": 4, "escala": 4})
        with mock.patch.object(limites, "MAX_MPX_ENTRADA", 1):
            with self.assertRaisesRegex(limites.LimiteExcedido, "demasiado grande"):
                motor.cargar(_cuadro(1100, 1000))
            motor.cargar(_cuadro(1000, 1000))
        im = Image.new("RGB", (4, 4))
        buf = io.BytesIO()
        im.save(buf, "GIF", save_all=True, append_images=[Image.new("RGB", (4, 4), (i * 28, 0, 0)) for i in range(1, 9)])
        with mock.patch.object(limites, "MAX_CUADROS", 5), self.assertRaisesRegex(limites.LimiteExcedido, "9 cuadros"):
            pixelart.frames_desde_entrada(buf.getvalue())
        for hoja in ({"filas": 1000, "cols": 1000}, {"celda": [1, 1]}, {"filas": -1, "cols": 2}, {"celda": [0, 5]}):
            with self.subTest(hoja=hoja), self.assertRaises(ValueError):
                pixelart.frames_desde_entrada(_cuadro(64, 64), hoja)

    def test_hoja_con_muchas_celdas_vacias(self):
        im = Image.new("RGBA", (1024, 1024), (0, 0, 0, 0))
        for i in range(100):
            x, y = (i % 32) * 32, (i // 32) * 32
            im.paste((200, 60, 20, 255), (x + 4, y + 4, x + 28, y + 28))
        for hoja in ({"celda": [32, 32]}, {"filas": 32, "cols": 32}):
            with self.subTest(hoja=hoja):
                self.assertEqual(len(pixelart.frames_desde_entrada(_png(im), hoja)[0]), 100)
        with mock.patch.object(limites, "MAX_CUADROS", 50), self.assertRaises(limites.LimiteExcedido):
            pixelart.frames_desde_entrada(_png(im), {"celda": [32, 32]})

    def test_topes_en_8bit_video_y_fps(self):
        with mock.patch.object(limites, "MAX_MPX_SALIDA", 1), self.assertRaises(limites.LimiteExcedido):
            sprites8bit.plantilla_a_8bit("kitzu_ilustrado", alto_px=64, ancho_px=3000, escala=8)
        with tempfile.TemporaryDirectory() as t:
            v = Path(t) / "v.mp4"
            v.write_bytes(b"x")
            with self.assertRaises(limites.LimiteExcedido):
                video.extraer_cuadros(v, Path(t) / "c", max_cuadros=50000)
            with self.assertRaisesRegex(ValueError, "1 o más"):
                video.extraer_cuadros(v, Path(t) / "c", max_cuadros=-1)
            for fps in (0, -10, 500):
                with self.subTest(fps=fps), self.assertRaisesRegex(ValueError, "'fps' debe estar"):
                    coreografia.generar(claves={"fps": fps, "claves": [{"t": 0}, {"t": 0.2}]}, salida=Path(t) / "s")
            self.assertFalse((Path(t) / "s").exists())

    def test_prefijo_del_mcp_y_ruta_de_plantilla_no_escapan(self):
        img = "b64:" + base64.b64encode(_cuadro()).decode("ascii")
        with tempfile.TemporaryDirectory() as t:
            for malo in ("../../fuera/x", str(Path(t) / "x")):
                r, error = _mcp("piezas_rig", {"imagen": img, "directorio": str(Path(t) / "a" / "b"), "prefijo": malo})
                self.assertTrue(error)
                self.assertIn("inválido para una carpeta", r["error"])
            self.assertEqual(list(Path(t).iterdir()), [])
            with contextlib.redirect_stdout(io.StringIO()):
                cod = cli.main(["plantilla", "--nombre", str(ROOT / "plantillas" / "kitzu_ilustrado.py"), "-o", t, "--alto", "60"])
            self.assertEqual(cod, 0)
            self.assertEqual({p.name for p in Path(t).iterdir()}, {"kitzu_ilustrado.svg", "kitzu_ilustrado.png"})
            r = {"svg": "<svg/>", "png": b"", "ancho": 1, "alto": 1, "anclas": {}, "meta": {}, "modelo": mock.Mock(plantilla="z")}
            with mock.patch.object(cli.plantillas, "render_plantilla", return_value=r), contextlib.redirect_stdout(io.StringIO()):
                for v in ("zorro.v1.json", "zorro.v2.json"):
                    self.assertEqual(cli.main(["plantilla", "--nombre", v, "-o", t]), 0)
            self.assertTrue({"zorro.v1.svg", "zorro.v2.svg"} <= {p.name for p in Path(t).iterdir()})

    def test_autoajustar_conserva_el_motivo(self):
        vencida = Future()
        vencida.set_exception(motor._vtracer_vencido())
        pool = mock.MagicMock()
        pool.return_value.submit.return_value = vencida
        with mock.patch.object(autoajuste, "ProcessPoolExecutor", pool), self.assertRaises(limites.TiempoAgotado):
            autoajuste.autoajustar(_cuadro(), {"modo": "color"})

    def test_nombre_de_movimiento_no_sale_de_su_carpeta(self):
        claves = [{"t": 0, "rot": 0}, {"t": 0.2, "rot": 5}]
        with tempfile.TemporaryDirectory() as t:
            ajeno = Path(t) / "ajeno" / "cuadros"
            ajeno.mkdir(parents=True)
            (ajeno / "cuadro_0001.png").write_bytes(b"no tocar")
            salida = Path(t) / "salida"
            for malo in ("../ajeno", str(Path(t) / "ajeno"), "..", ".", "", "a/b", "a\\b", "C:x", "NUL", "con.txt", "x.", "a\n"
                         "b", "x" * 201):
                with self.subTest(malo=malo), self.assertRaisesRegex(ValueError, "inválido para una carpeta"):
                    coreografia.generar(claves={"nombre": malo, "claves": claves}, salida=salida, con_8bit=False)
            self.assertFalse(salida.exists())          # se rechaza antes de escribir
            self.assertEqual((ajeno / "cuadro_0001.png").read_bytes(), b"no tocar")
        for bueno in ("ruta_y_corte", "Atrapada alta 2", "quiebre-izq", "v1.2", "señal"):
            self.assertEqual(limites.nombre_seguro(bueno), bueno)

    def test_biblioteca_de_video_valida_nombre_y_categoria(self):
        with tempfile.TemporaryDirectory() as t:
            m = Path(t) / "raiz" / "manifiesto.json"
            m.parent.mkdir()
            m.write_text(json.dumps({"referencias": [{"nombre": "../../fuera", "video": "x.mp4"},
                                                     {"nombre": "bien", "categoria": "..", "video": "x.mp4"}]}), encoding="utf-8")
            r = video.biblioteca(m)
            self.assertFalse(r["ok"])
            self.assertTrue(all("inválido para una carpeta" in x["error"] for x in r["referencias"]), r)
            self.assertEqual([p.name for p in Path(t).iterdir()], ["raiz"])

    def test_una_sola_version_y_lista_de_presets(self):
        self.assertEqual(cli.esquema()["version"], vectorizador.__version__)
        r = mcp_servidor.manejar({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})["result"]
        self.assertEqual(r["serverInfo"]["version"], vectorizador.__version__)
        modelo, _ = plantillas.construir_modelo("kitzu_ilustrado")
        descripcion = next(h for h in mcp_servidor.herramientas() if h["name"] == "animar_rig")["description"]
        self.assertEqual(len(animacion.PRESETS), 11)
        for p in animacion.PRESETS:
            with self.subTest(preset=p):
                self.assertTrue(animacion.preset_keyframes(p, modelo))
                self.assertIn(p, descripcion)


if __name__ == "__main__":
    unittest.main(verbosity=2)
