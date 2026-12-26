from __future__ import annotations

import base64
import io
import json
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import cli
import mcp_servidor
import servidor
from vectorizador import piezas


def _imagen(color_brazo: str) -> bytes:
    im = Image.new("RGBA", (48, 48), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle((8, 8, 28, 40), fill="#0B7279")
    d.rectangle((23, 12, 40, 19), fill=color_brazo)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


class PruebasIntegracionActualizacionRig(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = _imagen("#083C47")
        cls.editada = _imagen("#39D5D2")
        cls.definicion = [
            {"id": "torso", "z": 0, "region": {"tipo": "caja", "caja": [8, 8, 29, 41]}},
            {"id": "brazo", "z": 10, "pivote": [24, 15],
             "region": {"tipo": "caja", "caja": [22, 11, 41, 20]}},
        ]
        cls.rig = piezas.vectorizar_piezas(cls.original, {"min_px": 1, "resto": False}, cls.definicion).rig()
        cls.editar = [{"id": "brazo", "region": {"tipo": "caja", "caja": [22, 11, 41, 20]}}]
        cls.temp = tempfile.TemporaryDirectory(prefix="v12api_")
        cls.base = Path(cls.temp.name)
        (cls.base / "rig.json").write_text(json.dumps(cls.rig), encoding="utf-8")
        (cls.base / "imagen.png").write_bytes(cls.editada)
        (cls.base / "piezas.json").write_text(json.dumps(cls.editar), encoding="utf-8")

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def assert_cambio_solo_brazo(self, rig):
        antes = {p["id"]: p for p in self.rig["piezas"]}
        despues = {p["id"]: p for p in rig["piezas"]}
        self.assertEqual(despues["torso"]["capas"], antes["torso"]["capas"])
        self.assertNotIn("#083C47", {c["color"].upper() for c in despues["brazo"]["capas"]})

    def test_cli_actualiza_solo_la_capa_seleccionada(self):
        salida = self.base / "cli_out"
        run = subprocess.run([
            "py", str(ROOT / "cli.py"), "actualizar-rig", "--rig", str(self.base / "rig.json"),
            "--imagen", str(self.base / "imagen.png"), "--piezas", str(self.base / "piezas.json"),
            "--opciones", '{"min_px":1}', "-o", str(salida), "--json",
        ], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", check=False)
        self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        r = json.loads(run.stdout)
        self.assertTrue(r["ok"])
        self.assertEqual(r["actualizadas"], ["brazo"])
        self.assert_cambio_solo_brazo(json.loads((salida / "rig.json").read_text(encoding="utf-8")))

    def test_mcp_publica_la_herramienta_y_conserva_las_demas_capas(self):
        listado = mcp_servidor.manejar({"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        self.assertIn("actualizar_rig", {t["name"] for t in listado["result"]["tools"]})
        respuesta = mcp_servidor.manejar({
            "jsonrpc": "2.0", "id": 2, "method": "tools/call",
            "params": {"name": "actualizar_rig", "arguments": {
                "rig": self.rig, "imagen": "b64:" + base64.b64encode(self.editada).decode("ascii"),
                "piezas": self.editar, "opciones": {"min_px": 1},
            }},
        })
        self.assertFalse(respuesta["result"]["isError"])
        data = json.loads(respuesta["result"]["content"][0]["text"])
        self.assert_cambio_solo_brazo(data["rig"])

    def test_endpoint_http_actualiza_el_rig_y_lo_deja_exportable(self):
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Manejador)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            pedido = {"rig": self.rig, "imagen": base64.b64encode(self.editada).decode("ascii"),
                      "piezas": self.editar, "opciones": {"min_px": 1}}
            req = urllib.request.Request(
                f"http://127.0.0.1:{httpd.server_port}/api/rig/actualizar",
                data=json.dumps(pedido).encode("utf-8"), headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=15) as response:
                data = json.loads(response.read().decode("utf-8"))
            self.assert_cambio_solo_brazo(data["rig"])
            with urllib.request.urlopen(
                f"http://127.0.0.1:{httpd.server_port}/api/exportar?id={data['id']}&formato=json", timeout=15
            ) as response:
                exported = json.loads(response.read().decode("utf-8"))
            self.assert_cambio_solo_brazo(exported)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
