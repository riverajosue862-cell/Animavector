"""Las dependencias declaradas (requirements*.txt) son las que el código usa, y bastan.

1. Todo paquete externo que se importa está declarado; lo que se importa al arrancar está en requirements.txt.
2. Lo instalado cumple las versiones declaradas.
3. Con SOLO lo de requirements.txt (lo demás bloqueado) funcionan vectorizar, pixel art, piezas, animar, 3D, 8 bits y DXF.
"""
from __future__ import annotations

import ast
import importlib.metadata as md
import re
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CARPETAS = ("vectorizador", "plantillas", "pruebas", "experimentos", "animaciones")
PAQUETE = {"cv2": "opencv-python", "PIL": "pillow", "skimage": "scikit-image", "potrace": "potracer", "yt_dlp": "yt-dlp"}

# únicos archivos que pueden importar algo de requirements-opcional.txt (dentro de la función que lo usa)
CON_EXTRAS = {f"vectorizador/{n}.py" for n in ("flag_neural", "intercalado", "sprites8bit", "video")}


def _norma(n: str) -> str:
    return re.sub(r"[-_.]+", "-", n).lower()


def declarados(archivo: str) -> dict:
    from packaging.requirements import Requirement
    out = {}
    for linea in (ROOT / archivo).read_text(encoding="utf-8").splitlines():
        linea = linea.split("#")[0].strip()
        if linea:
            r = Requirement(linea)
            out[_norma(r.name)] = r
    return out


def importados() -> dict[str, set[tuple[str, bool]]]:
    """paquete -> {(archivo, se importa al cargar el módulo)}"""
    archivos = [*ROOT.glob("*.py"), *(p for c in CARPETAS for p in (ROOT / c).rglob("*.py"))]
    locales = {p.stem for p in archivos} | {p.name for p in ROOT.iterdir() if p.is_dir()}
    out: dict[str, set] = {}
    for p in archivos:
        arbol = ast.parse(p.read_text(encoding="utf-8-sig"))
        for nodo in ast.walk(arbol):
            if isinstance(nodo, ast.Import):
                nombres = [a.name for a in nodo.names]
            elif isinstance(nodo, ast.ImportFrom) and not nodo.level:
                nombres = [nodo.module]
            else:
                continue
            for n in {x.split(".")[0] for x in nombres} - set(sys.stdlib_module_names) - locales:
                out.setdefault(_norma(PAQUETE.get(n, n)), set()).add((p.relative_to(ROOT).as_posix(), nodo in arbol.body))
    return out


# Se ejecuta aparte: bloquea todo paquete instalado que no venga de requirements.txt (ni de sus propias dependencias).
AISLADO = r'''
import importlib.metadata as md, io, sys
from pathlib import Path
sys.path[:0] = [ROOT, ROOT + "/pruebas"]
from packaging.requirements import Requirement
from probar_dependencias import _norma, declarados

permitidos, cola = set(), list(declarados("requirements.txt"))
while cola:
    n = _norma(cola.pop())
    if n in permitidos:
        continue
    permitidos.add(n)
    for r in map(Requirement, md.requires(n) or []):
        if r.marker is None or r.marker.evaluate({"extra": ""}):
            cola.append(r.name)
dueños = {m: {_norma(d) for d in ds} for m, ds in md.packages_distributions().items()}


class Filtro:
    """Lo no declarado parece no instalado (también para quien solo pregunta con find_spec)."""
    buscadores = list(sys.meta_path)

    def find_spec(self, nombre, ruta=None, destino=None):
        raiz = nombre.split(".")[0]
        if raiz in dueños and raiz not in sys.stdlib_module_names and not dueños[raiz] & permitidos:
            return None
        return next((s for b in self.buscadores if (s := b.find_spec(nombre, ruta, destino)) is not None), None)


sys.meta_path[:] = [Filtro()]
for m in ("torch", "ultralytics", "pixeloe"):
    try:
        __import__(m)
    except ModuleNotFoundError:
        continue
    raise SystemExit(f"el bloqueo no funciona: {m} se importó")

from PIL import Image, ImageDraw
import cli, mcp_servidor, servidor
from vectorizador import animacion, coreografia, medir, modelo3d, motor, piezas, pixelart, sprites8bit
im = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
ImageDraw.Draw(im).ellipse((8, 8, 56, 56), fill="#C05A2A")
b = io.BytesIO(); im.save(b, "PNG"); png = b.getvalue()
r = motor.vectorizar(png, {"modo": "capas"})
assert b"SECTION" in r.dxf() and r.pdf()[:4] == b"%PDF"
medir.evaluar(png, r.svg())
rig = piezas.vectorizar_piezas(png, {})
assert animacion.animar_rig(rig, {"preset": "flotar"}, {"fps": 4})["gif"]
for f in ("glb", "obj", "stl"):
    assert modelo3d.modelo_3d(rig, {"formato": f})["bytes"]
assert pixelart.vectorizar_pixel(png, {}).svg()
assert sprites8bit.plantilla_a_8bit("kitzu_ilustrado")["png"]
for i in ("pchip", "akima", "catmull"):
    coreografia.estados_por_cuadro(coreografia.MOVIMIENTOS["correr"].claves(), 6, 12, interpolacion=i)
import tempfile
from vectorizador import autoajuste, creativo
svg = autoajuste.correr(png, {"modo": "capas"})["svg"]
assert creativo.depixelar(png)
for estilo in ("paleta", "posterizar"):
    assert creativo.estilo_svg(svg, estilo)
with tempfile.TemporaryDirectory() as t:
    Path(t, "a.png").write_bytes(png)
    assert creativo.componer({"elementos": [{"fuente": str(Path(t, "a.png"))}]}, 200)
    hoja = Image.new("RGB", (1408, 768), "white")
    for x0, x1, y0, y1, _ in creativo._layout_sprites():
        ImageDraw.Draw(hoja).ellipse((x0 + 40, y0 + 40, x1 - 40, y1 - 40), fill="#083C47")
    b = io.BytesIO(); hoja.save(b, "PNG")
    assert creativo.hoja_poses(b.getvalue(), t)["cantidad"]
print("AISLADO OK")
'''


class PruebaDependencias(unittest.TestCase):
    def test_todo_lo_importado_esta_declarado(self):
        base, extra, vt = (declarados(f"requirements{s}.txt") for s in ("", "-opcional", "-vtracer"))
        transitivos = {"packaging"}            # lo usa solo esta prueba; llega con scikit-image
        for paquete, usos in importados().items():
            with self.subTest(paquete=paquete):
                self.assertIn(paquete, {*base, *extra, *vt, *transitivos}, f"sin declarar; lo usa {sorted(usos)[:3]}")
                al_arrancar = [f for f, arriba in usos if arriba and not f.startswith(("pruebas/", "experimentos/"))
                               and not f.endswith("vtracer_puente.py")]
                if al_arrancar:
                    self.assertIn(paquete, base, f"{al_arrancar} lo importa al cargar: debe estar en requirements.txt")

    def test_lo_opcional_solo_donde_debe(self):
        """Un extra importado en otra parte rompería una función básica a quien solo instaló requirements.txt."""
        usos = importados()
        for paquete in declarados("requirements-opcional.txt"):
            for archivo, _ in usos.get(paquete, ()):
                if archivo not in CON_EXTRAS and not archivo.startswith(("pruebas/", "experimentos/")):
                    self.fail(f"{archivo} importa {paquete}, que es opcional. Si debe ser así, agrégalo a CON_EXTRAS.")

    def test_no_sobran_declaraciones(self):
        usados = set(importados()) | {"mapbox-earcut", "yt-dlp"}      # trimesh lo carga solo; yt-dlp se llama con -m
        for archivo in ("requirements.txt", "requirements-opcional.txt", "requirements-vtracer.txt"):
            self.assertEqual(set(declarados(archivo)) - usados, set(), archivo)

    def test_versiones_instaladas(self):
        for archivo in ("requirements.txt", "requirements-opcional.txt"):
            for nombre, r in declarados(archivo).items():
                with self.subTest(paquete=nombre):
                    try:
                        v = md.version(nombre)
                    except md.PackageNotFoundError:
                        if archivo == "requirements.txt":
                            self.fail("no está instalado: py -m pip install -r requirements.txt")
                        continue
                    self.assertTrue(r.specifier.contains(v, prereleases=True), f"instalado {v}, declarado {r.specifier}")

    def test_basta_con_lo_declarado(self):
        p = subprocess.run([sys.executable, "-c", f"ROOT = {ROOT.as_posix()!r}\n{AISLADO}"], cwd=ROOT, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=180)
        self.assertIn("AISLADO OK", p.stdout, p.stderr[-1500:])


if __name__ == "__main__":
    unittest.main(verbosity=2)
