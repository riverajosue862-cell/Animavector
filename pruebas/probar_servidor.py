"""Prueba de punta a punta del servidor (levanta uno propio en un puerto libre).

    py pruebas/probar_servidor.py [imagen.png ...]

Sin imágenes usa un logo sintético. Revisa: info, vectorizar, borrar zona, exportar en los 4
formatos (y que cada uno sea válido), hoja PNG, ZIP, autoajustar y los errores (imagen rota, id viejo).
"""
import base64
import io
import json
import socket
import sys
import threading
import time
import urllib.error
import urllib.request
import zipfile
from http.server import ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import servidor  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402


def sintetico() -> bytes:
    im = Image.new("RGB", (1600, 1200), "white")
    d = ImageDraw.Draw(im)
    d.ellipse([200, 200, 1000, 1000], fill="#39d5d2")
    d.rectangle([700, 400, 1400, 900], fill="#0a0e11")
    d.polygon([(400, 1100), (800, 300), (1200, 1100)], fill="#c8a24d")
    buf = io.BytesIO()
    im.resize((400, 300), Image.LANCZOS).save(buf, "PNG")
    return buf.getvalue()


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), servidor.Manejador)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{srv.server_address[1]}"
    fallas = []

    def pedir(ruta, cuerpo=None, **cab):
        datos = None if cuerpo is None else json.dumps(cuerpo).encode()
        req = urllib.request.Request(base + ruta, data=datos, headers={"Content-Type": "application/json",
                                                                      **{k.replace("_", "-"): v for k, v in cab.items()}})
        try:
            with urllib.request.urlopen(req, timeout=600) as r:
                return r.status, r.read(), r.headers
        except urllib.error.HTTPError as e:
            return e.code, e.read(), e.headers

    def revisar(cond, msg):
        print(("  ok  " if cond else "  FALLA ") + msg)
        if not cond:
            fallas.append(msg)

    st, cuerpo, _ = pedir("/")
    revisar(st == 200 and (b"Animavector" in cuerpo or b"Vectorizador" in cuerpo), "GET / sirve la ventana")
    st, cuerpo, _ = pedir("/api/info")
    info = json.loads(cuerpo)
    revisar(st == 200 and "logo_color" in info["presets"], "GET /api/info")

    imagenes = [(Path(p).name, Path(p).read_bytes()) for p in sys.argv[1:]] or [("sintetico.png", sintetico())]
    ids = []
    for nombre, datos in imagenes:
        print(f"\n{nombre}")
        b64 = base64.b64encode(datos).decode()
        st, cuerpo, _ = pedir("/api/vectorizar", {"nombre": nombre, "imagen": b64,
                                                  "opciones": info["presets"]["logo_color"]})
        r = json.loads(cuerpo)
        revisar(st == 200 and r["svg"].startswith("<svg"), f"vectorizar: puntaje {r.get('metricas', {}).get('puntaje')}, "
                f"{r.get('stats', {}).get('capas')} capas, {r.get('metricas', {}).get('nodos')} nodos")
        ids.append(r["id"])
        w, h = Image.open(io.BytesIO(datos)).size
        st, cuerpo, _ = pedir("/api/vectorizar", {"nombre": nombre, "imagen": b64, "opciones": {"modo": "silueta"},
                                                  "borrar": [[0, 0, w // 4, h // 4]], "recortar": [0, 0, w // 2, h]})
        r2 = json.loads(cuerpo)
        revisar(st == 200 and abs(r2["stats"]["ancho_px"] - w // 2) <= 1, "borrar + recortar (mitad de ancho)")

        for fmt, firma in (("svg", b"<svg"), ("pdf", b"%PDF"), ("dxf", b"SECTION"), ("eps", b"%!PS")):
            st, cuerpo, hd = pedir(f"/api/exportar?id={r['id']}&formato={fmt}")
            revisar(st == 200 and firma in cuerpo[:400] and "attachment" in hd.get("Content-Disposition", ""),
                    f"exportar {fmt} ({len(cuerpo) // 1024} KB)")
        st, cuerpo, _ = pedir(f"/api/hoja?id={r['id']}")
        revisar(st == 200 and cuerpo[:4] == b"\x89PNG", "hoja de comparación PNG")

    st, cuerpo, _ = pedir("/api/zip", {"ids": ids, "formatos": ["svg", "pdf", "dxf", "png"]})
    nombres = zipfile.ZipFile(io.BytesIO(cuerpo)).namelist() if st == 200 else []
    revisar(len(nombres) == 5 * len(ids), f"ZIP con {len(nombres)} archivos")
    st, cuerpo, hd = pedir("/api/zip", {"ids": [ids[0], "caducado"], "formatos": ["svg"]})
    nombres = zipfile.ZipFile(io.BytesIO(cuerpo)).namelist() if st == 200 else []
    revisar(len(nombres) == 2 and hd.get("X-Faltantes") == "caducado", "ZIP con un id caducado: trae los demás y dice cuál faltó")
    st, _, _ = pedir("/api/zip", {"ids": ["caducado"], "formatos": ["svg"]})
    revisar(st == 404, "ZIP sin ningún resultado vigente responde 404")

    print("\nautoajustar (tarda)…")
    st, cuerpo, _ = pedir("/api/autoajustar", {"nombre": imagenes[0][0], "imagen": base64.b64encode(imagenes[0][1]).decode(),
                                               "opciones": info["presets"]["logo_color"]})
    r = json.loads(cuerpo)
    revisar(st == 200 and len(r.get("variantes", [])) >= 6,
            f"autoajustar: ganó {r.get('ganador')} con {r.get('metricas', {}).get('puntaje')}")

    st, _, _ = pedir("/api/vectorizar", {"imagen": base64.b64encode(b"no soy imagen").decode()})
    revisar(st in (400, 500), f"imagen rota responde error ({st}) sin tumbar el servidor")
    st, _, _ = pedir("/api/exportar?id=noexiste&formato=svg")
    revisar(st == 404, "id viejo responde 404")

    print("\nseguridad y topes")
    revisar(info["version"] == servidor.__version__ == info["v12"]["version"], "una sola versión en /api/info")
    revisar(info["animacion"]["presets"] == list(servidor.animacion.PRESETS), "la ventana recibe los 11 presets")
    puerto = srv.server_address[1]
    ajenos = {"otra página (Origin)": {"Origin": "https://ejemplo.com"}, "origen nulo": {"Origin": "null"},
              "otro puerto local": {"Origin": "http://127.0.0.1:3000"}, "Host ajeno (DNS rebinding)": {"Host": f"malo.com:{puerto}"},
              "imagen incrustada en otra web": {"Sec_Fetch_Site": "cross-site"}}
    for que, cab in ajenos.items():
        a, _, _ = pedir("/api/info", **cab)
        b, _, _ = pedir("/api/zip", {"ids": ids, "formatos": ["svg"], "relleno": "x" * 3_000_000}, **cab)
        revisar((a, b) == (403, 403), f"rechaza {que} ({a}, {b})")
    propios = [{"Origin": base, "Sec_Fetch_Site": "same-origin"}, {"Sec_Fetch_Site": "none"},
               {"Host": f"localhost:{puerto}", "Origin": f"http://localhost:{puerto}"}]
    revisar(all(pedir("/api/info", **c)[0] == 200 for c in propios), "acepta su propia ventana (127.0.0.1 y localhost)")
    revisar(pedir("/", Sec_Fetch_Site="cross-site")[0] == 200, "un enlace a la ventana desde otra página sí abre")

    tope, servidor.MAX_CUERPO = servidor.MAX_CUERPO, 1024 * 1024
    st, cuerpo, _ = pedir("/api/vectorizar", {"imagen": "A" * 5_000_000})
    servidor.MAX_CUERPO = tope
    revisar(st == 400 and "demasiado grande" in json.loads(cuerpo)["error"], "un envío enorme recibe el mensaje, no un corte")
    tomados = 0
    while servidor._cupo.acquire(blocking=False):
        tomados += 1
    st, cuerpo, _ = pedir("/api/zip", {"ids": ids, "formatos": ["svg"]})
    for _ in range(tomados):
        servidor._cupo.release()
    revisar(tomados == servidor.MAX_TRABAJOS + servidor.MAX_ESPERA and st == 503, f"fila llena responde 503 ({tomados} lugares)")
    st, _, _ = pedir("/api/zip", {"ids": ids, "formatos": ["svg"]})
    revisar(st == 200, "al liberarse la fila vuelve a atender")
    for _ in range(servidor.MAX_TRABAJOS):          # como si hubiera dos trabajos largos en curso
        servidor._turnos.acquire()
    st, _, _ = pedir(f"/api/hoja?id={ids[0]}")
    st2, _, _ = pedir(f"/api/exportar?id={ids[0]}&formato=pdf")
    revisar((st, st2) == (200, 200), "con trabajos en curso, ver y descargar lo terminado no espera")
    cuerpo = json.dumps({"imagen": base64.b64encode(imagenes[0][1]).decode()}).encode()
    llamadas, real = [], servidor.motor.vectorizar
    servidor.motor.vectorizar = lambda *a, **k: llamadas.append(1) or real(*a, **k)
    for _ in range(servidor.MAX_TRABAJOS + servidor.MAX_ESPERA):
        with socket.create_connection(("127.0.0.1", puerto)) as s:
            s.sendall(f"POST /api/vectorizar HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Length: {len(cuerpo)}\r\n\r\n".encode() + cuerpo)
    libres, limite = 0, time.time() + 10
    while libres < servidor.MAX_TRABAJOS + servidor.MAX_ESPERA and time.time() < limite:
        time.sleep(0.2)
        libres = servidor._cupo._value
    for _ in range(servidor.MAX_TRABAJOS):
        servidor._turnos.release()
    time.sleep(0.5)
    servidor.motor.vectorizar = real
    revisar(libres == servidor.MAX_TRABAJOS + servidor.MAX_ESPERA and not llamadas,
            f"quien se va deja su lugar en la fila y no se trabaja para nadie ({libres} libres, {len(llamadas)} trabajos)")
    st, _, _ = pedir("/api/vectorizar", {"imagen": base64.b64encode(imagenes[0][1]).decode()})
    revisar(st == 200, "después de eso vuelve a vectorizar")
    st, _, _ = pedir("/api/zip", [1, 2])
    revisar(st == 400, "un JSON que no es objeto responde 400")
    rig = {"lienzo": {"ancho": 20, "alto": 20}, "piezas": [{"id": "a", "capas": [{"color": "#000", "d": "M1 1L9 1L9 9Z"}]}]}
    st, cuerpo, _ = pedir("/api/rig/animar", {"rig": rig, "animacion": {"preset": "flotar"}, "opciones": {"fps": 60, "duracion": 600}})
    revisar(st == 400 and "36000 cuadros" in json.loads(cuerpo)["error"], "animación desmedida responde 400 con el motivo")
    st, _, _ = pedir("/api/info")
    revisar(st == 200, "el servidor sigue vivo")

    srv.shutdown()
    print("\nOK" if not fallas else f"\n{len(fallas)} FALLAS")
    sys.exit(1 if fallas else 0)


if __name__ == "__main__":
    main()
