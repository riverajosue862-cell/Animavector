"""Red de seguridad de Kitzu: compara los 17 movimientos y las 4 secuencias con su huella registrada.

    py pruebas/probar_huellas.py                          comprueba
    py pruebas/probar_huellas.py --actualizar [nombre…]   acepta los cambios a propósito (enseña antes qué cambió)

La huella (`huellas_kitzu.json`) guarda, cuadro por cuadro, un resumen de la pose, del SVG, de los píxeles y del sprite
de 8 bits, más los archivos finales (GIF, APNG, hojas y JSON) y la posición de manos, pies, cabeza, pecho y cadera. Así la falla dice qué capa cambió, en qué cuadros y
cuántos píxeles se movió. Los píxeles dependen de las versiones de resvg y Pillow: con otras, esa capa se omite y se avisa.
"""
from __future__ import annotations

import hashlib
import importlib.metadata
import json
import math
import os
import re
import sys
import tempfile
import unittest
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from PIL import Image  # noqa: E402

from vectorizador import coreografia, raster  # noqa: E402
from vectorizador import piezas as pz  # noqa: E402

ARCHIVO = Path(__file__).with_name("huellas_kitzu.json")
VERSIONADOS = ROOT / "animaciones" / "kitzu"
PUNTOS = ("cabeza_top", "pecho", "cadera", "mano_izq", "mano_der", "pie_izq", "pie_der")
CAPAS = {"poses": "la pose", "svg": "el dibujo (SVG)", "png": "los píxeles", "sprite": "el sprite de 8 bits"}
PIXELES = ("png", "sprite")
ARCHIVOS = {"tiempos": "la velocidad o repetición de", "datos": "el contenido de", "archivos": "la imagen final"}
NOMBRES = [*coreografia.MOVIMIENTOS, *coreografia.SECUENCIAS]


def _h(datos: bytes | str) -> str:
    return hashlib.sha256(datos.encode("utf-8") if isinstance(datos, str) else datos).hexdigest()[:10]


def _limpio(v):
    """Números a 3 decimales y sin -0.0: el ruido de coma flotante no cuenta como cambio."""
    if isinstance(v, dict):
        return {k: _limpio(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_limpio(x) for x in v]
    return round(float(v), 3) + 0.0 if isinstance(v, float) else v


def _pixeles(im: Image.Image) -> str:
    return _h(repr(im.size).encode() + im.convert("RGBA").tobytes())


def versiones() -> dict:
    return {d: importlib.metadata.version(d) for d in ("resvg_py", "pillow")}


def _animado(ruta: Path) -> tuple[dict, list[str]]:
    """(tiempos y repetición, píxeles de cada cuadro) de un GIF o APNG, tal como lo verá quien lo abra."""
    with Image.open(ruta) as im:
        ms, px = [], []
        for i in range(im.n_frames):
            im.seek(i)
            px.append(_pixeles(im))
            ms.append(round(im.info.get("duration", 0)))
        return {"ms": ms, "loop": im.info.get("loop")}, px


def leer_clip(carp: Path, modelo) -> dict:
    """Huella de una carpeta de clip ya exportada (lo que de verdad recibe el usuario)."""
    leer = lambda r: json.loads((carp / r).read_text(encoding="utf-8"))  # noqa: E731
    atlas, anim, hoja8 = leer("atlas.json"), leer("anim.json"), leer("8bit/hoja.json")
    atlas.pop("referencia")         # depende de referencias/, que no va en git
    anim.pop("generado_por")
    kfs = anim.pop("keyframes")
    pixeles = lambda sub: [_pixeles(Image.open(p)) for p in sorted((carp / sub).glob("cuadro_*.png"))]  # noqa: E731
    tiempos, archivos = {}, {}
    for r in ("animacion.gif", "animacion.apng", "8bit/animacion.gif", "8bit/animacion.apng"):
        tiempos[r], px = _animado(carp / r)
        archivos[r] = _h("".join(px))
    for r in ("hoja.png", "8bit/hoja.png", "8bit/hoja_nativa.png"):
        archivos[r] = _pixeles(Image.open(carp / r))
    anclas = [pz.anclas_mundo(modelo, k["piezas"]) for k in kfs]
    return json.loads(json.dumps({
        "cuadros": atlas["cuadros"], "fps": atlas["fps"], "bucle": atlas["bucle"],
        "validacion": atlas["validacion"],
        "datos": {r: _h(json.dumps(_limpio(d), sort_keys=True))
                  for r, d in (("atlas.json", atlas), ("anim.json", anim), ("8bit/hoja.json", hoja8))},
        "tiempos": tiempos, "archivos": archivos,
        "poses": [_h(json.dumps(_limpio({"t": k["t"], "p": k["piezas"]}), sort_keys=True)) for k in kfs],
        "svg": [_h(p.read_text(encoding="utf-8")) for p in sorted((carp / "svg").glob("cuadro_*.svg"))],
        "png": pixeles("cuadros"), "sprite": pixeles("8bit/cuadros"),
        "puntos": {k: [[round(float(c), 1) + 0.0 for c in a[k]] if k in a else None for a in anclas] for k in PUNTOS},
    }))


def generar(nombre: str) -> dict:
    """Exporta el clip con el mismo código que `py cli.py movimiento` y devuelve su huella."""
    with tempfile.TemporaryDirectory(prefix="huella_") as t:
        coreografia.generar([nombre], salida=t)
        return leer_clip(Path(t) / nombre, coreografia.construir("kitzu")[0])


def _preparar():
    os.environ["ANIMAVECTOR_PROCESOS"] = "1"        # aquí ya se reparte por movimiento


def generar_varios(nombres: list[str]) -> dict[str, dict]:
    """Un movimiento por proceso; los largos primero para terminar antes."""
    orden = sorted(nombres, key=lambda n: -coreografia.spec_de_accion(n)["cuadros"])
    with ProcessPoolExecutor(raster.procesos(), initializer=_preparar) as pool:
        return dict(zip(orden, pool.map(generar, orden)))


def _rangos(idx: list[int]) -> str:
    """[1, 2, 3, 7] -> '1-3, 7'"""
    out: list[list[int]] = []
    for i in idx:
        if out and i == out[-1][1] + 1:
            out[-1][1] = i
        else:
            out.append([i, i])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in out)


def diferencias(vieja: dict, nueva: dict, con_pixeles: bool = True) -> list[str]:
    """Qué cambió, en palabras. Lista vacía = igual."""
    out = [f"{k}: {vieja.get(k)} -> {nueva.get(k)}" for k in ("cuadros", "fps", "bucle") if vieja.get(k) != nueva.get(k)]
    va, vb = vieja.get("validacion", {}), nueva["validacion"]
    out += [f"validación {k}: {va.get(k)} -> {vb.get(k)}" for k in sorted({*va, *vb}) if va.get(k) != vb.get(k)]
    for k in ("tiempos", "datos", *(["archivos"] if con_pixeles else [])):
        a, b = vieja.get(k, {}), nueva[k]
        out += [f"cambió {ARCHIVOS[k]} {r}" + (f": {a.get(r)} -> {b.get(r)}" if k == "tiempos" else "")
                for r in sorted({*a, *b}) if a.get(r) != b.get(r)]
    for capa, texto in CAPAS.items():
        if capa in PIXELES and not con_pixeles:
            continue
        a, b = vieja.get(capa, []), nueva[capa]
        idx = [i + 1 for i in range(max(len(a), len(b))) if a[i:i + 1] != b[i:i + 1]]
        if idx:
            out.append(f"cambió {texto} en {len(idx)} de {len(b)} cuadros ({_rangos(idx)})")
    peor = (0.0, "", 0)
    for k in PUNTOS:
        for i, (p, q) in enumerate(zip(vieja.get("puntos", {}).get(k, []), nueva["puntos"][k])):
            if p and q:
                peor = max(peor, (math.dist(p, q), k, i + 1))
    if peor[0] > 0:
        out.append(f"mayor desplazamiento: {peor[1]} se movió {peor[0]:.1f} px en el cuadro {peor[2]}")
    return out


def _cargar() -> dict:
    return json.loads(ARCHIVO.read_text(encoding="utf-8")) if ARCHIVO.exists() else {"movimientos": {}}


class PruebaHuellas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.registro = _cargar()
        cls.modelo = coreografia.construir("kitzu")[0]
        cls.rig = cls.modelo.rig_json()
        cls.huellas = generar_varios(NOMBRES)
        cls.mismas = cls.registro.get("versiones") == versiones()

    def test_catalogo_completo(self):
        self.assertEqual(sorted(self.registro["movimientos"]), sorted(NOMBRES),
                         "Cambió la lista de movimientos: usa --actualizar si es a propósito")

    def test_movimientos_iguales_a_su_huella(self):
        for n in NOMBRES:
            with self.subTest(movimiento=n):
                dif = diferencias(self.registro["movimientos"].get(n, {}), self.huellas[n], self.mismas)
                self.assertFalse(dif, f"\n{n}:\n  - " + "\n  - ".join(dif)
                                 + f"\nSi es a propósito: py pruebas/probar_huellas.py --actualizar {n}")

    def test_pixeles_comparables(self):
        if not self.mismas:
            self.skipTest(f"píxeles sin comparar: la huella es de {self.registro.get('versiones')} y aquí hay {versiones()}")

    def test_rig_igual(self):
        self.assertEqual(self.registro.get("rig"), _h(self.rig), "Cambió el rig de Kitzu")

    def test_clips_versionados_al_dia(self):
        """Los clips guardados en animaciones/kitzu son los que produce hoy el motor."""
        clips = [n for n in NOMBRES if (VERSIONADOS / n / "atlas.json").is_file()]
        self.assertEqual(len(clips), 6)
        self.assertEqual(json.loads((VERSIONADOS / "kitzu_rig.json").read_text(encoding="utf-8")), json.loads(self.rig))
        for n in clips:
            with self.subTest(clip=n):
                dif = diferencias(leer_clip(VERSIONADOS / n, self.modelo), self.huellas[n], self.mismas)
                self.assertFalse(dif, f"{n} guardado no es el que produce el motor:\n  - " + "\n  - ".join(dif))

    def test_dibujo_en_paralelo_igual(self):
        """Repartido en procesos (lo normal al usarlo) sale lo mismo y en el mismo orden que de uno en uno."""
        svgs = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20"><circle cx="{i + 4}" cy="9" r="{i % 4 + 2}"/></svg>'
                for i in range(12)]
        trabajos = [(s, 40, 40, "") for s in svgs]
        self.addCleanup(raster._cerrar)
        with mock.patch.object(raster, "_ROTO", False):
            with mock.patch.dict(os.environ, ANIMAVECTOR_PROCESOS="1"):
                uno = raster.rasterizar(trabajos)
            with mock.patch.dict(os.environ, ANIMAVECTOR_PROCESOS="2"):
                varios = raster.rasterizar(trabajos)
            self.assertFalse(raster._ROTO, "no llegó a usar varios procesos")
        self.assertEqual(len(set(uno)), 12)
        self.assertEqual(uno, varios)

    def test_detecta_cambios(self):
        """La red funciona: un cambio de medio grado o de un color se nota y se explica."""
        original = coreografia.MOVIMIENTOS["correr"].claves
        mov = coreografia.MOVIMIENTOS["correr"]
        try:
            mov.claves = lambda: [{**c, "inc": c.get("inc", 0.0) + 0.5} for c in original()]
            dif = diferencias(self.huellas["correr"], generar("correr"))
        finally:
            mov.claves = original
        self.assertTrue(any("cambió la pose" in d for d in dif), dif)
        self.assertTrue(any("mayor desplazamiento" in d for d in dif), dif)
        modelo, meta = coreografia.construir("kitzu")
        cabeza = modelo.por_id("cabeza")
        cabeza.variantes_svg = {k: re.sub(r"#[0-9a-fA-F]{6}", "#123456", v, count=1) for k, v in cabeza.variantes_svg.items()}
        with mock.patch.object(coreografia, "construir", return_value=(modelo, meta)):
            dif = diferencias(self.huellas["correr"], generar("correr"))
        self.assertTrue(any("cambió el dibujo" in d for d in dif), dif)
        self.assertFalse(any("cambió la pose" in d for d in dif), dif)
        gif = coreografia.gif
        with mock.patch.object(coreografia, "gif", lambda ims, ms, *a: gif(ims[::-1], ms * 3, *a)):
            dif = diferencias(self.huellas["correr"], generar("correr"))
        self.assertTrue(any("velocidad" in d and "animacion.gif" in d for d in dif), dif)
        self.assertTrue(any("imagen final animacion.gif" in d for d in dif), dif)


def actualizar(nombres: list[str]) -> int:
    malos = [n for n in nombres if n not in NOMBRES]
    if malos:
        print(f"No existen: {', '.join(malos)}. Disponibles: {', '.join(NOMBRES)}")
        return 2
    if nombres and not ARCHIVO.exists():
        print(f"No existe {ARCHIVO.name}: créalo completo con --actualizar (sin nombres).")
        return 2
    reg = _cargar()
    movs = reg["movimientos"]
    if nombres and reg.get("versiones") != versiones():
        print("Cambiaron las versiones de resvg o Pillow: actualiza todo (sin nombres) para no mezclar huellas.")
        return 2
    rig = _h(coreografia.construir("kitzu")[0].rig_json())
    if nombres and reg.get("rig") != rig:
        print("Cambió el rig, que afecta a todos los movimientos: actualiza todo (sin nombres).")
        return 2
    hechos = generar_varios(nombres or NOMBRES)
    for n in nombres or NOMBRES:
        nueva = hechos[n]
        dif = diferencias(movs[n], nueva) if n in movs else ["nueva"]
        print(f"{n}: " + ("sin cambios" if not dif else "\n  - " + "\n  - ".join(dif)))
        movs[n] = nueva
    datos = {"versiones": versiones(), "rig": rig, "movimientos": {n: movs[n] for n in NOMBRES if n in movs}}
    # un renglón por dato: el diff de git enseña qué movimiento y qué capa cambiaron sin miles de líneas
    lineas = ['{', f' "versiones": {json.dumps(datos["versiones"])},', f' "rig": "{rig}",', ' "movimientos": {']
    for i, (n, h) in enumerate(datos["movimientos"].items()):
        cuerpo = ",\n".join(f'   "{k}": {json.dumps(v, ensure_ascii=False, separators=(",", ":"))}' for k, v in h.items())
        lineas.append(f'  "{n}": {{\n{cuerpo}\n  }}' + ("," if i + 1 < len(datos["movimientos"]) else ""))
    texto = "\n".join([*lineas, " }", "}"]) + "\n"
    json.loads(texto)
    ARCHIVO.write_text(texto, encoding="utf-8")
    print(f"Guardado: {ARCHIVO}")
    return 0


if __name__ == "__main__":
    if "--actualizar" in sys.argv:
        sys.exit(actualizar([a for a in sys.argv[1:] if a != "--actualizar"]))
    unittest.main(verbosity=2)
