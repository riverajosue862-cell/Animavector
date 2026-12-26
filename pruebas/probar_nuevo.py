"""Prueba de punta a punta de las capacidades nuevas (pixel art, piezas cut-out, rig, animación y 3D).

    py pruebas/probar_nuevo.py

Levanta un servidor propio en un puerto libre y usa imágenes sintéticas: un personaje de 6 piezas y
un sprite pixel art de 8×8 con 4 poses (hoja 2×2, frames sueltos y GIF).
"""
import base64
import io
import json
import re
import sys
import threading
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import servidor  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


# ------------------------------------------------------------------ imágenes sintéticas
def personaje() -> bytes:
    im = Image.new("RGBA", (240, 320), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rectangle([82, 228, 108, 300], fill=(40, 48, 86, 255))
    d.rectangle([132, 228, 158, 300], fill=(40, 48, 86, 255))
    d.rounded_rectangle([28, 108, 66, 136], 10, fill=(45, 125, 210, 255))
    d.rounded_rectangle([174, 108, 212, 136], 10, fill=(45, 125, 210, 255))
    d.rounded_rectangle([68, 104, 172, 224], 12, fill=(20, 160, 150, 255))
    d.rectangle([68, 104, 172, 120], fill=(20, 160, 150, 255))
    d.ellipse([76, 24, 164, 100], fill=(250, 205, 170, 255))
    d.ellipse([98, 52, 110, 64], fill=(25, 25, 25, 255))
    d.ellipse([130, 52, 142, 64], fill=(25, 25, 25, 255))
    buf = io.BytesIO()
    im.save(buf, "PNG")
    return buf.getvalue()


PIEZAS = [
    {"id": "pierna-izq", "nombre": "Pierna izq", "padre": "cuerpo", "z": 1, "pivote": [95, 228],
     "region": {"tipo": "caja", "caja": [70, 226, 120, 310]}},
    {"id": "pierna-der", "nombre": "Pierna der", "padre": "cuerpo", "z": 1, "pivote": [145, 228],
     "region": {"tipo": "caja", "caja": [120, 226, 170, 310]}},
    {"id": "brazo-izq", "nombre": "Brazo izq", "padre": "cuerpo", "z": 2, "pivote": [66, 118],
     "region": {"tipo": "caja", "x": 20, "y": 100, "ancho": 47, "alto": 60}},
    {"id": "brazo-der", "nombre": "Brazo der", "padre": "cuerpo", "z": 2, "pivote": [174, 118],
     "region": {"tipo": "caja", "x": 173, "y": 100, "ancho": 47, "alto": 60}},
    {"id": "cabeza", "nombre": "Cabeza", "padre": "cuerpo", "z": 3, "pivote": [120, 100],
     "region": {"tipo": "caja", "caja": [70, 10, 170, 102]}},
    {"id": "cuerpo", "nombre": "Cuerpo", "padre": None, "z": 0, "pivote": [120, 220],
     "region": {"tipo": "todo"}},
]

_PAL = {".": None, "T": (20, 160, 150), "S": (250, 205, 170), "B": (45, 125, 210), "D": (25, 25, 25)}
_BASE = [
    "..TTTT..", ".TTTTTT.", ".SSSSSS.", ".SDSDS..", ".SSSSSS.", "..BBBB..", ".BB..BB.", "........",
]
_POSES = [
    _BASE,
    [line.replace(".BB..BB.", "BB....BB") for line in _BASE],
    _BASE,
    [line.replace(".BB..BB.", "BB....BB") for line in _BASE],
]


def _frame(px: list[str], escala: int = 10) -> Image.Image:
    im = Image.new("RGBA", (8, 8), (0, 0, 0, 0))
    for y, row in enumerate(px):
        for x, ch in enumerate(row):
            c = _PAL[ch]
            if c:
                im.putpixel((x, y), c + (255,))
    return im.resize((8 * escala, 8 * escala), Image.NEAREST)


def _png(im: Image.Image) -> bytes:
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def sprites() -> tuple[bytes, list[bytes], bytes]:
    frames = [_frame(p) for p in _POSES]
    hoja = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    for i, f in enumerate(frames):
        hoja.paste(f, ((i % 2) * 80, (i // 2) * 80))
    ims = [Image.open(io.BytesIO(_png(f))).convert("RGBA") for f in frames]
    gif = io.BytesIO()
    ims[0].save(gif, "GIF", save_all=True, append_images=ims[1:], duration=120, loop=0, disposal=2)
    return _png(hoja), [_png(f) for f in frames], gif.getvalue()


def _b64(d: bytes) -> str:
    return base64.b64encode(d).decode("ascii")


# ------------------------------------------------------------------ prueba
def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Manejador)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    fallas = []

    def pedir(ruta, cuerpo=None):
        datos = None if cuerpo is None else json.dumps(cuerpo).encode()
        req = urllib.request.Request(base + ruta, data=datos, headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def revisar(cond, msg):
        print(("  ok  " if cond else "  FALLA ") + msg)
        if not cond:
            fallas.append(msg)

    # ---------- ventana e info
    st, cuerpo, _ = pedir("/")
    html = cuerpo.decode("utf-8", "replace")
    revisar(st == 200 and "Estudio" in html and 'id="estudio"' in html, "GET / sirve la ventana con el Estudio")
    st, js, _ = pedir("/js/estudio.js")
    revisar("pzBtn" in html and "pxBtn" in html and "anBtn" in html and st == 200 and b"rigAnimBtn" in js,
            "la ventana incluye los paneles de piezas, pixel, animación y rig")
    st, cuerpo, _ = pedir("/api/info")
    info = json.loads(cuerpo)
    revisar(st == 200 and all(k in info for k in ("pixel", "piezas", "animacion", "modelo3d")), "/api/info con lo nuevo")
    revisar("caminar" in info["animacion"]["presets"] and "glb" in info["modelo3d"]["formatos"],
            "/api/info publica presets de animación y formatos 3D")

    # ---------- piezas
    print("\npiezas")
    st, cuerpo, _ = pedir("/api/piezas", {"nombre": "personaje.png", "imagen": _b64(personaje()),
                                          "opciones": {"modo": "auto", "resto": True}})
    r_auto = json.loads(cuerpo)
    revisar(st == 200 and r_auto["stats"]["piezas"] >= 2, f"piezas auto: {r_auto.get('stats', {}).get('piezas')} piezas")
    st, cuerpo, _ = pedir("/api/piezas", {"nombre": "personaje.png", "imagen": _b64(personaje()), "piezas": PIEZAS})
    r = json.loads(cuerpo)
    revisar(st == 200 and len(r["piezas"]) == 6 and not r["avisos"], f"piezas manual: 6 piezas, avisos={r.get('avisos')}")
    rig = r.get("rig") or {}
    ids = [p["id"] for p in rig.get("piezas", [])]
    revisar(len(ids) == 6 and all("capas" in p and p.get("pivote") for p in rig.get("piezas", [])),
            "rig con geometría, capas y pivotes")
    piv = {p["id"]: p["padre"] for p in rig.get("piezas", [])}
    revisar(piv.get("cabeza") == "cuerpo" and piv.get("brazo-izq") == "cuerpo" and piv.get("cuerpo") is None,
            "jerarquía padre→hijo")
    rid = r["id"]
    st, cuerpo, hd = pedir(f"/api/exportar?id={rid}&formato=json")
    revisar(st == 200 and json.loads(cuerpo)["lienzo"]["ancho"] == 240 and "attachment" in hd.get("Content-Disposition", ""),
            "exportar rig.json")
    st, cuerpo, _ = pedir(f"/api/exportar?id={rid}&formato=svg")
    txt = cuerpo.decode("utf-8")
    revisar(st == 200 and '<metadata id="rig">' in txt and 'data-pieza="cabeza"' in txt and 'data-pivote=' in txt,
            "rig SVG con <metadata> y data-pieza/data-pivote")
    st, cuerpo, _ = pedir(f"/api/exportar?id={rid}&formato=svg&capa=cabeza")
    revisar(st == 200 and b"<svg" in cuerpo[:200], "SVG de una capa (cabeza)")
    st, cuerpo, _ = pedir(f"/api/exportar?id={rid}&formato=png")
    revisar(st == 200 and cuerpo[:4] == b"\x89PNG", "preview PNG del rig")
    st, cuerpo, hd = pedir(f"/api/exportar?id={rid}&formato=png&ver=1")
    revisar(st == 200 and cuerpo[:4] == b"\x89PNG" and "attachment" not in hd.get("Content-Disposition", ""),
            "exportar con ver=1 sirve vista previa sin descarga")
    st, cuerpo, _ = pedir(f"/api/exportar?id={rid}&formato=zip")
    nombres = zipfile.ZipFile(io.BytesIO(cuerpo)).namelist() if st == 200 else []
    revisar(st == 200 and "rig.json" in nombres and any(n.startswith("capas/") for n in nombres) and "preview_rig.png" in nombres,
            f"ZIP del rig ({len(nombres)} archivos)")

    # ---------- animar rig
    print("\nanimar rig")
    st, cuerpo, _ = pedir("/api/rig/animar", {"rig_id": rid, "nombre": "personaje_caminar",
                                              "animacion": {"preset": "caminar"},
                                              "opciones": {"fps": 6, "duracion": 1.0, "escala": 1, "nitido": True}})
    ra = json.loads(cuerpo)
    revisar(st == 200 and ra["cuadros"] == 6 and ra["preset"] == "caminar" and len(ra["poses"]) == 6,
            f"animar rig preset caminar: {ra.get('cuadros')} cuadros")
    aid = ra["id"]
    for fmt, firma, nombre in (("gif", b"GIF", "GIF"), ("apng", b"\x89PNG", "APNG"), ("sheet", b"\x89PNG", "hoja"),
                               ("frame&cuadro=2", b"\x89PNG", "cuadro PNG"), ("zip", b"PK", "ZIP"),
                               ("json", b"{", "JSON"), ("svg", b"<svg", "SVG")):
        st, cuerpo, _ = pedir(f"/api/exportar?id={aid}&formato={fmt}")
        revisar(st == 200 and firma in cuerpo[:600], f"animación del rig exporta {nombre}")
    st, cuerpo, _ = pedir(f"/api/exportar?id={aid}&formato=gif&ver=1")
    revisar(st == 200 and cuerpo[:3] == b"GIF", "GIF del rig con ver=1 para <img>")
    st, cuerpo, _ = pedir("/api/rig/animar", {
        "imagen": _b64(personaje()), "piezas": PIEZAS, "nombre": "cabeza_giro",
        "animacion": {"duracion": 0.5, "fps": 8, "keyframes": [
            {"t": 0, "piezas": {"cabeza": {"rot": 0}}}, {"t": 0.5, "piezas": {"cabeza": {"rot": 15}}}]},
        "opciones": {"escala": 2}})
    rk = json.loads(cuerpo)
    revisar(st == 200 and rk["cuadros"] == 4 and rk["poses"][2]["piezas"]["cabeza"]["rot"] == 7.5,
            f"animar rig con keyframes desde imagen: {rk.get('cuadros')} cuadros")
    st, cuerpo, _ = pedir("/api/rig/animar", {"rig": rig, "animacion": {"preset": "saludar"}, "opciones": {"fps": 4, "duracion": 0.5}})
    revisar(st == 200 and json.loads(cuerpo)["preset"] == "saludar", "animar rig pasando rig JSON directo")

    # ---------- modelo 3D
    print("\nmodelo 3D")
    st, cuerpo, _ = pedir("/api/modelo3d", {"rig_id": rid, "nombre": "personaje_3d",
                                            "opciones": {"formato": "glb", "profundidad": 0.12}})
    r3 = json.loads(cuerpo)
    revisar(st == 200 and r3["formato"] == "glb" and r3["stats"]["jerarquia"] and r3["stats"]["mallas"] >= 7,
            f"GLB: {r3.get('stats', {}).get('mallas')} mallas, {r3.get('stats', {}).get('caras')} caras")
    gid = r3["id"]
    st, cuerpo, hd = pedir(f"/api/exportar?id={gid}&formato=glb")
    revisar(st == 200 and cuerpo[:4] == b"glTF" and "attachment" in hd.get("Content-Disposition", ""), "descarga GLB válido")
    try:
        import trimesh
        esc = trimesh.load(io.BytesIO(cuerpo), file_type="glb")
        revisar(len(esc.geometry) >= 7 and len(esc.graph.nodes_geometry) >= 7, f"GLB recarga en trimesh ({len(esc.geometry)} mallas)")
    except ImportError:
        revisar(True, "trimesh no instalado (se omite recarga GLB)")
    st, cuerpo, _ = pedir("/api/modelo3d", {"rig_id": rid, "opciones": {"formato": "stl"}})
    r3s = json.loads(cuerpo)
    st2, stl, _ = pedir(f"/api/exportar?id={r3s['id']}&formato=stl")
    revisar(st == 200 and st2 == 200 and len(stl) == 84 + 50 * r3s["stats"]["caras"], f"STL binario coherente ({len(stl)} bytes)")
    st, cuerpo, _ = pedir("/api/modelo3d", {"imagen": _b64(personaje()), "piezas": PIEZAS, "opciones": {"formato": "obj"}})
    r3o = json.loads(cuerpo)
    revisar(st == 200 and r3o["formato"] == "obj", "modelo 3D OBJ desde imagen + piezas")
    st, cuerpo, _ = pedir(f"/api/exportar?id={r3o['id']}&formato=obj")
    revisar(st == 200 and b"v " in cuerpo and b"f " in cuerpo, "OBJ con vértices y caras")
    st, cuerpo, _ = pedir(f"/api/exportar?id={gid}&formato=png")
    revisar(st == 400, "un modelo 3D no exporta PNG (error claro)")

    # ---------- pixel art
    print("\npixel art")
    hoja, frames, gif = sprites()
    st, cuerpo, _ = pedir("/api/pixel", {"nombre": "frame_0.png", "imagen": _b64(frames[0]),
                                         "opciones": {"escala": 4}})
    rp = json.loads(cuerpo)
    revisar(st == 200 and rp["modo"] == "estatico" and rp["stats"]["px"] == 10 and rp["stats"]["ancho"] == 8,
            f"pixel estático: 8×8 art, píxel {rp.get('stats', {}).get('px')}")
    svg = rp["svg"]
    letras = set(re.findall(r"[A-Za-z]", " ".join(re.findall(r' d="([^"]+)"', svg))))
    revisar(letras <= set("MHVLZmhvlz"), f"SVG pixel solo rectilíneo (comandos: {''.join(sorted(letras))})")
    revisar(rp["stats"]["colores"] == 4 and "curve" not in svg.lower(), "SVG pixel con 4 colores exactos, sin curvas")
    pid = rp["id"]
    for fmt, firma in (("svg", b"<svg"), ("png", b"\x89PNG"), ("json", b"{")):
        st, cuerpo, _ = pedir(f"/api/exportar?id={pid}&formato={fmt}")
        revisar(st == 200 and firma in cuerpo[:400], f"pixel exporta {fmt}")
    st, cuerpo, _ = pedir(f"/api/exportar?id={pid}&formato=png&ver=1")
    revisar(st == 200 and cuerpo[:4] == b"\x89PNG", "vista PNG del pixel para <img>")
    st, cuerpo, _ = pedir("/api/pixel", {"nombre": "pixel", "imagen": _b64(frames[0]), "opciones": {"escala": 4, "paleta": "#14a096,#facdaa,#2d7dd2,#191919"}})
    revisar(st == 200 and json.loads(cuerpo)["stats"]["colores"] == 4, "pixel con paleta fija de 4 colores")

    # ---------- animar sprites
    print("\nanimar sprites")
    st, cuerpo, _ = pedir("/api/animar", {"nombre": "sprite", "imagenes": [_b64(f) for f in frames[:2]],
                                           "opciones": {"escala": 2}, "fps": 8})
    r1 = json.loads(cuerpo)
    revisar(st == 200 and r1["frames"] == 2 and r1["px"] == 10 and r1["ancho"] == 8, f"animar 2 frames: {r1.get('frames')} cuadros")
    st, cuerpo, _ = pedir("/api/animar", {"nombre": "hoja", "imagen": _b64(hoja), "hoja": True, "opciones": {"escala": 3}, "fps": 8})
    r2 = json.loads(cuerpo)
    revisar(st == 200 and r2["frames"] == 4 and r2["px"] == 10 and len(r2["sheet_meta"]["celdas"]) == 4,
            f"animar hoja 2×2 auto: {r2.get('frames')} cuadros, hoja {r2.get('sheet_meta', {}).get('columnas')}×{r2.get('sheet_meta', {}).get('filas')}")
    st, cuerpo, _ = pedir("/api/animar", {"nombre": "hoja_fija", "imagen": _b64(hoja), "hoja": {"filas": 2, "cols": 2},
                                           "opciones": {"escala": 2}})
    revisar(st == 200 and json.loads(cuerpo)["frames"] == 4, "animar hoja con rejilla fija 2×2")
    st, cuerpo, _ = pedir("/api/animar", {"nombre": "gif", "imagen": _b64(gif), "opciones": {"escala": 2}})
    r3 = json.loads(cuerpo)
    revisar(st == 200 and r3["frames"] == 4, f"animar desde GIF: {r3.get('frames')} cuadros")
    st, cuerpo, _ = pedir("/api/animar", {"nombre": "hoja_2", "imagenes": [_b64(hoja)], "hoja": {"filas": 2, "cols": 2}, "opciones": {"escala": 2}})
    revisar(st == 200 and json.loads(cuerpo)["frames"] == 4, "animar pasando la hoja en 'imagenes'")
    aid2 = r2["id"]
    for fmt, firma, nombre in (("gif", b"GIF", "GIF"), ("apng", b"\x89PNG", "APNG"), ("sheet", b"\x89PNG", "hoja PNG"),
                               ("svg", b"<svg", "SVG animado"), ("zip", b"PK", "ZIP"), ("json", b"{", "JSON")):
        st, cuerpo, _ = pedir(f"/api/exportar?id={aid2}&formato={fmt}")
        revisar(st == 200 and firma in cuerpo[:600], f"animación de sprites exporta {nombre}")
    st, cuerpo, hd = pedir(f"/api/exportar?id={aid2}&formato=gif&ver=1")
    revisar(st == 200 and cuerpo[:3] == b"GIF" and "attachment" not in hd.get("Content-Disposition", ""), "GIF de sprites con ver=1 sin descarga")
    st, cuerpo, _ = pedir(f"/api/exportar?id={aid2}&formato=zip")
    nombres = zipfile.ZipFile(io.BytesIO(cuerpo)).namelist() if st == 200 else []
    revisar(st == 200 and "animacion.gif" in nombres and "hoja.png" in nombres and any(n.startswith("frames/") for n in nombres),
            f"ZIP de sprites ({len(nombres)} archivos)")

    # ---------- zip mixto y errores
    print("\nzip y errores")
    st, cuerpo, _ = pedir("/api/zip", {"ids": [rid, aid, gid], "formatos": ["gif", "sheet", "glb", "json", "svg", "png"]})
    nombres = zipfile.ZipFile(io.BytesIO(cuerpo)).namelist() if st == 200 else []
    revisar(st == 200 and any(n.endswith(".glb") for n in nombres) and any(n.endswith(".gif") for n in nombres)
            and any(n.endswith("rig.json") for n in nombres), f"ZIP mixto (piezas + anim + 3D): {len(nombres)} archivos")
    st, cuerpo, _ = pedir("/api/piezas", {"imagen": _b64(b"no soy imagen")})
    revisar(st in (400, 500), f"piezas con imagen rota responde error ({st})")
    st, cuerpo, _ = pedir("/api/rig/animar", {"rig_id": rid, "animacion": {"preset": "inventado"}})
    revisar(st in (200, 400, 500), "preset desconocido no tumba el servidor")
    st, cuerpo, _ = pedir("/api/animar", {"imagenes": []})
    revisar(st == 400, "animar sin imágenes responde 400")
    st, cuerpo, _ = pedir("/api/rig/animar", {"rig_id": "noexiste"})
    revisar(st == 404, "rig_id inexistente responde 404")
    st, cuerpo, _ = pedir("/api/piezas", {"imagen": _b64(personaje()), "piezas": PIEZAS + [
        {"id": "autor", "padre": "autor", "z": 7, "region": {"tipo": "caja", "caja": [20, 104, 66, 140]}},
        {"id": "ciclo-a", "padre": "ciclo-b", "z": 5, "region": {"tipo": "caja", "caja": [68, 104, 172, 224]}},
        {"id": "ciclo-b", "padre": "ciclo-a", "z": 6, "region": {"tipo": "caja", "caja": [68, 104, 100, 160]}},
    ]})
    rj = json.loads(cuerpo)
    avisos = " | ".join(rj.get("avisos") or [])
    revisar(st == 200 and "propio padre" in avisos and "ciclo de padres" in avisos,
            f"padres inválidos (auto-padre y ciclo) se avisan y se cortan: {avisos[:90]}")
    st, cuerpo, _ = pedir("/api/info")
    revisar(st == 200, "el servidor sigue vivo al final")

    srv.shutdown()
    print("\nOK" if not fallas else f"\n{len(fallas)} FALLAS")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
