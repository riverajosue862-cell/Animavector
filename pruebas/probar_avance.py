"""Avance, cancelación y personajes por HTTP (lo que usa la ventana).

    py pruebas/probar_avance.py
"""
import base64
import io
import json
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import servidor  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
from vectorizador import autoajuste, avance, coreografia, motor, piezas, plantillas, raster  # noqa: E402


def logo() -> bytes:
    im = Image.new("RGB", (300, 220), "white")
    d = ImageDraw.Draw(im)
    d.ellipse([20, 20, 180, 180], fill="#39d5d2")
    d.rectangle([120, 60, 280, 160], fill="#0a0e11")
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


def cortar_tras(n: int):
    """Oyente que cancela en la marca número n."""
    marcas = []

    def oyente(*m):
        marcas.append(m)
        if len(marcas) > n:
            raise avance.Cancelado()
    return oyente


class Motor(unittest.TestCase):
    def test_sin_oyente_no_hace_nada(self):
        avance.marcar("x", 1, 2)
        self.assertEqual(list(avance.recorrer("abc")), ["a", "b", "c"])

    def test_cancelar_no_se_confunde_con_un_fallo_del_motor(self):
        """El motor atrapa RuntimeError/OSError para reintentar sin procesos: cancelar no puede caer ahí."""
        self.assertFalse(issubclass(avance.Cancelado, (RuntimeError, OSError)))
        cuadros = [('<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9"/>', 9, 9, "")] * 12
        with avance.escuchar(cortar_tras(3)), self.assertRaises(avance.Cancelado):
            raster.rasterizar(cuadros)
        self.assertFalse(raster._ROTO)
        self.assertEqual(len(raster.rasterizar(cuadros)), 12)       # el grupo sigue sirviendo

    def test_las_piezas_no_se_tragan_la_cancelacion(self):
        for n in range(2):
            with avance.escuchar(cortar_tras(n)), self.assertRaises(avance.Cancelado):
                piezas.vectorizar_piezas(logo(), {})

    def test_autoajustar_se_corta_a_media_variante(self):
        t0 = time.perf_counter()
        with avance.escuchar(cortar_tras(1)), self.assertRaises(avance.Cancelado):
            autoajuste.autoajustar(logo(), {"modo": "capas"})
        self.assertLess(time.perf_counter() - t0, 5)

    @unittest.skipUnless(os.name == "nt", "cuenta procesos con PowerShell")
    def test_cancelar_el_autoajuste_no_deja_vtracer_huerfanos(self):
        def puentes():
            r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -like "
                                "'*vtracer_puente*' -and $_.Name -like 'py*' } | ForEach-Object { $_.ProcessId }"],
                               capture_output=True, text=True, timeout=60)
            return set(r.stdout.split())
        motor._cerrar_vtracer()
        ruido = io.BytesIO()
        Image.effect_noise((1100, 1100), 90).convert("RGB").save(ruido, "PNG")
        antes, vistos = puentes(), set()

        def cortar(*_):
            vistos.update(puentes() - antes)
            if vistos:
                raise avance.Cancelado()
        with avance.escuchar(cortar), self.assertRaises(avance.Cancelado):
            autoajuste.autoajustar(ruido.getvalue(), {"modo": "color"})
        self.assertTrue(vistos)
        self.assertEqual(puentes() & vistos, set())


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Manejador)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.puerto = cls.srv.server_address[1]

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def pedir(self, ruta, cuerpo=None, trabajo=""):
        req = urllib.request.Request(f"http://127.0.0.1:{self.puerto}{ruta}", None if cuerpo is None else json.dumps(cuerpo).encode(),
                                     {"X-Trabajo": trabajo} if trabajo else {})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def json(self, *a, **k):
        st, cuerpo, _ = self.pedir(*a, **k)
        return st, json.loads(cuerpo)

    def test_estaticos(self):
        for ruta, tipo in (("/", "text/html"), ("/index.html", "text/html"), ("/estilos.css", "text/css"),
                           ("/js/app.js", "text/javascript"), ("/icono.svg", "image/svg")):
            st, _, cab = self.pedir(ruta)
            self.assertEqual((st, cab["Content-Type"].startswith(tipo)), (200, True), ruta)
        for ruta in ("/../servidor.py", "/%2e%2e/servidor.py", "/js/../../ESTADO.md", "/..%5cservidor.py", "/js", "/js/nada.js",
                     "/C:/Windows/win.ini", "/%00", "/%00.js", "/%2e%2e/pruebas/a.svg"):
            self.assertEqual(self.pedir(ruta)[0], 404, ruta)

    def test_una_ruta_de_red_no_toca_el_disco(self):
        """Resolver `\\\\equipo\\x` hace que Windows se conecte a ese equipo: hay que rechazarla antes."""
        with mock.patch.object(Path, "resolve", side_effect=AssertionError("tocó la ruta")):
            for ruta in ("/%5C%5C127.0.0.77%5Cx%5Ca.js", "/%2F%5C127.0.0.77%5Cx%5Ca.js", "/C:/x.js"):
                self.assertEqual(self.pedir(ruta)[0], 404, ruta)
        self.assertEqual(self.pedir("//127.0.0.77/x/a.js")[0], 404)

    def test_un_pedido_roto_recibe_respuesta(self):
        with socket.create_connection(("127.0.0.1", self.puerto), timeout=5) as s:
            s.sendall(b"GARBAGE\r\n\r\n")
            self.assertIn(b"400", s.recv(4096))

    def test_avance_de_un_movimiento(self):
        vistos, fin = [], threading.Event()

        def mirar():
            while not fin.is_set():
                vistos.append(self.json("/api/avance?id=trabajo-1")[1])
                time.sleep(0.02)
        h = threading.Thread(target=mirar)
        h.start()
        st, r = self.json("/api/personaje/animar", {"personaje": "robot", "movimiento": "correr"}, trabajo="trabajo-1")
        fin.set()
        h.join()
        self.assertEqual(st, 200, r)
        self.assertTrue([v for v in vistos if v["estado"] == "trabajando" and v["texto"]])
        self.assertTrue([v for v in vistos if v.get("total") == r["cuadros"]])
        self.assertEqual(self.json("/api/avance?id=trabajo-1")[1], {"estado": "desconocido"})

    def test_cerrar_la_conexion_corta_el_trabajo(self):
        paso, terminado = threading.Event(), []

        def lento(datos, op):
            for _ in avance.recorrer(range(600), "Lento"):
                paso.set()
                time.sleep(0.02)
            terminado.append(1)
        cuerpo = json.dumps({"imagen": base64.b64encode(logo()).decode()}).encode()
        with mock.patch.object(servidor.motor, "vectorizar", lento):
            with socket.create_connection(("127.0.0.1", self.puerto)) as s:
                s.sendall(b"POST /api/vectorizar HTTP/1.1\r\nHost: 127.0.0.1\r\nX-Trabajo: trabajo-2\r\nContent-Length: "
                          + str(len(cuerpo)).encode() + b"\r\n\r\n" + cuerpo)
                self.assertTrue(paso.wait(10))
                self.assertEqual(self.json("/api/avance?id=trabajo-2")[1]["texto"], "Lento")
            limite = time.time() + 5
            while (servidor._turnos._value < servidor.MAX_TRABAJOS or servidor._avances) and time.time() < limite:
                time.sleep(0.02)
        self.assertEqual((servidor._turnos._value, terminado, servidor._avances), (servidor.MAX_TRABAJOS, [], {}))

    def test_personajes(self):
        st, r = self.json("/api/personajes")
        self.assertEqual(st, 200)
        self.assertLessEqual({"kitzu", "robot"}, {p["id"] for p in r["personajes"]})
        self.assertTrue(all(p["tiene_espalda"] and not p["faltas"] for p in r["personajes"] if p["id"] in ("kitzu", "robot")))
        self.assertEqual(len(r["movimientos"]), len(coreografia.listar()))
        giran = {m["nombre"] for m in r["movimientos"] if m["gira"]}
        self.assertIn("mov_spin", giran)
        self.assertNotIn("correr", giran)
        st, svg, cab = self.pedir("/api/personaje/dibujo?id=robot")
        self.assertEqual((st, svg[:4], cab["Content-Type"]), (200, b"<svg", "image/svg+xml"))

    def test_clip_completo(self):
        st, r = self.json("/api/personaje/animar", {"personaje": "robot", "movimiento": "correr", "escala": 0.25, "alto_px": 32})
        self.assertEqual(st, 200, r)
        nombres = []
        for fmt, firma in (("gif", b"GIF8"), ("gif8", b"GIF8"), ("apng", b"\x89PNG"), ("sheet", b"\x89PNG"), ("sheet8", b"\x89PNG"),
                           ("json", b"{"), ("zip", b"PK")):
            st, datos, cab = self.pedir(f"/api/exportar?id={r['id']}&formato={fmt}")
            self.assertEqual((st, datos[:len(firma)]), (200, firma), fmt)
            self.assertIn("robot_correr", cab["Content-Disposition"])
            if fmt == "zip":
                nombres = zipfile.ZipFile(io.BytesIO(datos)).namelist()
        self.assertIn("robot/robot_rig.json", nombres)
        self.assertEqual(sum(n.startswith("robot/correr/cuadros/") for n in nombres), r["cuadros"])
        self.assertIn("robot/correr/8bit/hoja.png", nombres)

    def test_por_http_no_se_abren_plantillas_por_ruta(self):
        """Abrir una plantilla ejecuta su código: solo valen los ids del registro."""
        with tempfile.TemporaryDirectory() as d:
            testigo, mala = Path(d) / "ejecutada", Path(d) / "mala.py"
            mala.write_text(f"open({str(testigo)!r}, 'w').close()\nFICHA = {{'id': 'x'}}\n", encoding="utf-8")
            st, r = self.json("/api/personaje/animar", {"personaje": str(mala), "movimiento": "correr"})
            st2, _, _ = self.pedir("/api/personaje/dibujo?id=" + urllib.request.pathname2url(str(mala)))
            self.assertEqual((st, st2, testigo.exists()), (400, 400, False), r)

    def test_datos_malos(self):
        self.assertEqual(self.json("/api/personaje/animar", {})[0], 400)
        for malo in ({"movimiento": "volar"}, {"escala": 9}, {"escala": "NaN"}, {"alto_px": 9999}, {"alto_px": "x"}, {"escala": [1]},
                     {"interpolacion": "magia"}, {"interpolacion": ["pchip"]}, {"personaje": ["kitzu"]}):
            st, r = self.json("/api/personaje/animar", {"movimiento": "correr", **malo})
            self.assertEqual(st, 400, (malo, r))

    def test_releer_encuentra_un_personaje_nuevo(self):
        with tempfile.TemporaryDirectory() as d:
            for p in plantillas.DIR_PLANTILLAS.glob("*.py"):
                (Path(d) / p.name).write_bytes(p.read_bytes())
            texto = (Path(d) / "robot_ejemplo.py").read_text(encoding="utf-8")
            self.assertIn('"id": "robot"', texto)
            (Path(d) / "otro.py").write_text(texto.replace('"id": "robot"', '"id": "otro"'), encoding="utf-8")
            (Path(d) / "tonto.py").write_text(texto.replace('"id": "robot"', '"id": "tonto"') + '\nEXPRESIONES["feliz"] = "x"\n', encoding="utf-8")
            (Path(d) / "roto.py").write_text("FICHA = {'id': 'roto'}\nesto no es python", encoding="utf-8")
            with mock.patch.object(plantillas, "DIR_PLANTILLAS", Path(d)):
                r = self.json("/api/personajes")[1]
            self.assertIn("otro", {p["id"] for p in r["personajes"]})
            self.assertIn("kitzu", {p["id"] for p in r["personajes"]})
            self.assertLessEqual({"roto", "tonto"}, set(r["con_error"]))
        self.assertNotIn("otro", {p["id"] for p in self.json("/api/personajes")[1]["personajes"]})


if __name__ == "__main__":
    unittest.main(verbosity=2)
