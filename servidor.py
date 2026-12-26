"""Animavector — servidor local de la ventana (solo 127.0.0.1, sin IA; a internet solo sale /api/paleta).

    py servidor.py                 abre http://127.0.0.1:8770 en el navegador
    py servidor.py --sin-navegador (para launch.json / pruebas)
    py servidor.py --puerto 8771

Solo atiende a su propia ventana y a programas del equipo: rechaza (403) lo que pida otra página web. Hace 2 trabajos
a la vez con 8 en espera (después, 503) y aplica los topes de vectorizador/limites.py.

API (JSON; las imágenes viajan en base64 sin prefijo data:):
  GET  /api/info                         presets, opciones por defecto, formatos (vector, pixel, piezas, animación, 3D)
  POST /api/vectorizar   {nombre, imagen, opciones, borrar?, recortar?}   -> resultado + métricas
  POST /api/autoajustar  {igual}                                          -> resultado del ganador + variantes
  POST /api/pixel        {nombre, imagen|imagenes[], hoja?, opciones, animar?} -> pixel art (estático o animado)
  POST /api/animar       {nombre, imagenes[]|imagen, gif|hoja?, opciones, fps, alinear, columnas_hoja} -> sprites animados
  POST /api/piezas       {nombre, imagen, opciones, piezas?:[{id,nombre,padre,z,pivote,region,color}]} -> rig cut-out
  POST /api/rig/animar   {rig?|rig_id?|imagen?+piezas?, animacion:{preset|keyframes}, opciones} -> animación del rig
  POST /api/modelo3d     {rig?|rig_id?, opciones:{formato:glb|obj|stl, profundidad, ...}} -> modelo 3D
  POST /api/rig/actualizar {rig|rig_id, imagen, piezas:[{id,region,...}], opciones?} -> rig actualizado (solo esas capas)
  GET  /api/exportar?id=..&formato=..[&capa=..][&cuadro=n][&ver=1]         -> archivo (ver=1 = sin descarga)
  GET  /api/hoja?id=..                                                     -> PNG de comparación
  POST /api/zip          {ids:[..], formatos:[..]}                         -> ZIP con todo (cabecera X-Faltantes: ids caducados)
  GET  /api/personajes                                                     -> personajes (con su revisión) y movimientos
  GET  /api/personaje/dibujo?id=..                                         -> SVG del personaje en reposo (PNG si es de sprites)
  POST /api/personaje/animar {personaje, movimiento, escala?, alto_px?, interpolacion?} -> clip con GIF, hoja, 8 bits y ZIP
  POST /api/pixelar      {imagen, colores?, paleta?, quitar_fondo?}        -> versiones en pixel art para elegir
  POST /api/sprite/exportar {nombre, ancho, alto, cuadros, pixeles, duraciones, etiquetas, pivote, escala, ppu} -> hoja, GIF, Unity, Godot y ZIP
  GET  /api/paleta?lospec=..                                               -> paleta pública de lospec.com
  GET  /api/avance?id=..                                                   -> {estado, texto, hecho, total} de un trabajo

Avance y cancelar: un POST con la cabecera `X-Trabajo: <id propio>` se puede consultar en /api/avance mientras corre. Para
cancelarlo basta con cerrar la conexión: el trabajo se corta en su siguiente paso.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import re
import select
import socket
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.request
import uuid
import webbrowser
import zipfile
import zlib
from collections import OrderedDict
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlparse, urlsplit

from PIL import Image

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
from vectorizador import (__version__, animacion, autoajuste, avance, coreografia, creativo, exportar_juego, limites, medir,  # noqa: E402
                          modelo3d, motor, personajes, personajes_sprites, piezas, pixelar, pixelart, sprites8bit)

WEB = RAIZ / "web"
ESTATICOS = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8",
             ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}
MAX_CUERPO = 80 * 1024 * 1024
MAX_GUARDADOS = 60
TIPOS = {"svg": "image/svg+xml", "pdf": "application/pdf", "dxf": "application/dxf",
         "eps": "application/postscript", "png": "image/png", "zip": "application/zip",
         "gif": "image/gif", "apng": "image/apng", "sheet": "image/png", "json": "application/json; charset=utf-8",
         "meta": "text/plain; charset=utf-8", "tres": "text/plain; charset=utf-8",
         "glb": "model/gltf-binary", "obj": "text/plain; charset=utf-8", "stl": "model/stl"}

_guardados: "OrderedDict[str, dict]" = OrderedDict()
_candado = threading.Lock()
_candado_personajes = threading.Lock()
MAX_TRABAJOS = 2                   # potrace es pesado: máximo 2 trabajos a la vez
MAX_ESPERA = 8                     # pedidos en fila; los demás reciben 503 en vez de acumular memoria
_turnos = threading.Semaphore(MAX_TRABAJOS)
_cupo = threading.BoundedSemaphore(MAX_TRABAJOS + MAX_ESPERA)
_exportes = threading.Semaphore(2)  # descargas y vistas: fila propia para no esperar a un trabajo largo
_hilo = threading.local()          # .conexion: socket del pedido que atiende este hilo · .avance: su entrada en _avances
_avances: dict[str, dict] = {}     # trabajos en curso que se pueden consultar en /api/avance
EQUIPO_LOCAL = {"127.0.0.1", "localhost", "::1"}


class Caducado(KeyError):
    """El id ya no está en memoria."""


class Prohibido(PermissionError):
    """Pedido hecho por otra página web."""


class Ocupado(RuntimeError):
    """Demasiados pedidos en fila."""


def _se_fue() -> bool:
    """¿El cliente de este hilo cerró la conexión? (recargó la página o canceló)."""
    con = getattr(_hilo, "conexion", None)
    if con is None:
        return False
    try:
        return bool(select.select([con], [], [], 0)[0]) and con.recv(1, socket.MSG_PEEK) == b""
    except (OSError, ValueError):
        return True


def _informar(texto: str | None, hecho: int = 0, total: int = 0, estado: str = "trabajando") -> None:
    """Oyente de `avance`: apunta en qué va el pedido de este hilo y lo corta si el cliente ya se fue."""
    if _se_fue():
        raise avance.Cancelado("El cliente canceló el trabajo.")
    a = getattr(_hilo, "avance", None)
    if a is not None:
        a.update(estado=estado, hecho=hecho, total=total, **({"texto": texto} if texto is not None else {}))


class _Turno:
    """Turno de trabajo pesado. Si el cliente se va mientras espera, suelta su lugar en vez de trabajar para nadie."""

    def __enter__(self):
        _informar("En la fila: hay otros trabajos en curso", estado="espera")
        while not _turnos.acquire(timeout=1):
            if _se_fue():
                raise ConnectionAbortedError("El cliente se fue mientras esperaba.")
        if _se_fue():
            _turnos.release()
            raise ConnectionAbortedError("El cliente se fue mientras esperaba.")
        a = getattr(_hilo, "avance", None)
        if a is not None:
            a.update(estado="trabajando", texto="")

    def __exit__(self, *_):
        _turnos.release()


def _guardar(item: dict) -> str:
    rid = uuid.uuid4().hex[:12]
    with _candado:
        _guardados[rid] = item
        while len(_guardados) > MAX_GUARDADOS:
            _guardados.popitem(last=False)
    return rid


def _obtener(rid: str) -> dict:
    with _candado:
        if rid not in _guardados:
            raise Caducado("Ese resultado ya no está en memoria; vuelve a vectorizar.")
        return _guardados[rid]


def _nombre_base(nombre: str) -> str:
    base = Path(nombre or "imagen").stem
    limpio = "".join(ch if ch.isalnum() or ch in "-_ " else "_" for ch in base).strip()
    return limpio or "imagen"


def _datos_de(pedido: dict) -> tuple[bytes, bytes]:
    """(original, preparada). La preparada es la que se traza y se mide."""
    b64 = pedido.get("imagen") or ""
    if "," in b64[:100]:
        b64 = b64.split(",", 1)[1]
    original = base64.b64decode(b64)
    if not original:
        raise ValueError("No llegó ninguna imagen.")
    try:
        motor.cargar(original)
    except limites.LimiteExcedido:
        raise
    except Exception:
        raise ValueError("No pude abrir esa imagen (usa PNG, JPG, WebP, BMP o GIF).") from None
    return original, motor.preparar_imagen(original, pedido.get("borrar") or (), pedido.get("recortar"))


def _respuesta(rid: str, item: dict, extra: dict | None = None) -> dict:
    r = item["resultado"]
    return {"id": rid, "nombre": item["nombre"], "svg": item["svg"], "stats": r.stats(),
            "metricas": item["metricas"], "opciones": asdict(r.opciones), **(extra or {})}


def vectorizar(pedido: dict) -> dict:
    with _Turno():
        original, datos = _datos_de(pedido)
        r = motor.vectorizar(datos, pedido.get("opciones") or {})
        avance.marcar("Midiendo el resultado")
        svg = r.svg()
        metricas = medir.evaluar(datos, svg)
    item = {"tipo": "vector", "nombre": _nombre_base(pedido.get("nombre")), "datos": datos, "resultado": r,
            "svg": svg, "metricas": metricas}
    return _respuesta(_guardar(item), item)


def autoajustar(pedido: dict) -> dict:
    base = {k: v for k, v in (pedido.get("opciones") or {}).items() if v is not None and v != ""}
    with _Turno():
        _, datos = _datos_de(pedido)
        aj = autoajuste.autoajustar(datos, base)
        ganador = aj["resultados"][aj["ganador"]]
        r = motor.vectorizar(datos, ganador["opciones"])
    item = {"tipo": "vector", "nombre": _nombre_base(pedido.get("nombre")), "datos": datos, "resultado": r,
            "svg": r.svg(), "metricas": ganador["metricas"]}
    variantes = [{"nombre": n, "ajustado": aj["ajustado"][n], "segundos": aj["resultados"][n]["segundos"],
                  **{k: aj["resultados"][n]["metricas"][k]
                     for k in ("puntaje", "de_medio", "borde_f", "iou_silueta", "nodos", "astillas")},
                  "opciones": aj["resultados"][n]["opciones"]} for n in aj["orden"]]
    return _respuesta(_guardar(item), item, {"ganador": aj["ganador"], "variantes": variantes})


# ------------------------------------------------------------------ pixel, piezas, rig, 3D
def _b64_imagen(pedido: dict, campo: str = "imagen") -> bytes:
    b64 = pedido.get(campo) or ""
    if not isinstance(b64, str):
        raise ValueError(f"'{campo}' debe ser texto base64.")
    if "," in b64[:100]:
        b64 = b64.split(",", 1)[1]
    datos = base64.b64decode(b64) if b64 else b""
    if not datos:
        raise ValueError("No llegó ninguna imagen.")
    return datos


def _imagenes_de(pedido: dict) -> list[bytes]:
    lista = []
    for x in pedido.get("imagenes") or []:
        if not isinstance(x, str) or not x:
            continue
        if "," in x[:100]:
            x = x.split(",", 1)[1]
        lista.append(base64.b64decode(x))
    if not lista and pedido.get("imagen"):
        lista.append(_b64_imagen(pedido))
    if not lista:
        raise ValueError("No llegaron imágenes (usa 'imagen' o 'imagenes').")
    return lista


def pixel_api(pedido: dict, forzar_anim: bool = False) -> dict:
    datos_lista = _imagenes_de(pedido)
    hoja = pedido.get("hoja")
    nombre = _nombre_base(pedido.get("nombre") or "sprite")
    op = pixelart.OpcionesPixel.desde_dict(pedido.get("opciones") or {})
    fps = float(pedido.get("fps") or 8.0)
    r = a = None
    with _Turno():                  # abrir los cuadros también ocupa memoria: va dentro del turno
        frames, durs, info = pixelart.frames_desde_entrada(datos_lista, hoja)
        if hoja or len(datos_lista) > 1 or forzar_anim or len(frames) > 1:
            a = pixelart.animar_sprites(frames, op, fps=fps, duraciones=pedido.get("duraciones") or durs,
                                        alinear=str(pedido.get("alinear") or "centro"),
                                        columnas_hoja=pedido.get("columnas_hoja") or None)
        else:
            r = pixelart.vectorizar_pixel(datos_lista[0], op)
    if r is not None:
        limites.revisar_salida(r.ancho * r.escala, r.alto * r.escala)   # la vista y la descarga PNG usan esa escala
        item = {"tipo": "pixel", "nombre": nombre, "resultado": r}
        rid = _guardar(item)
        return {"id": rid, "nombre": nombre, "tipo": "pixel", "modo": "estatico", "svg": r.svg(),
                "stats": r.stats(), "opciones": asdict(r.opciones),
                "vista": f"/api/exportar?id={rid}&formato=png&ver=1"}
    item = {"tipo": "pixel", "nombre": nombre, "resultado": None, "anim": a}
    rid = _guardar(item)
    return {"id": rid, "nombre": nombre, "tipo": "pixel", "modo": "animado",
            "ancho": a["ancho"], "alto": a["alto"], "px": a["px"], "escala": a["escala"], "fps": a["fps"],
            "duraciones_ms": a["duraciones_ms"], "paleta": a["paleta"], "frames": a["frames"],
            "sheet_meta": a["sheet_meta"], "entrada": info, "svg": a["svg_animado"],
            "stats": {"ancho": a["ancho"], "alto": a["alto"], "px": a["px"], "escala": a["escala"],
                      "colores": len(a["paleta"]), "paleta": a["paleta"], "frames": a["frames"]},
            "vista": f"/api/exportar?id={rid}&formato=gif&ver=1",
            "vista_hoja": f"/api/exportar?id={rid}&formato=sheet&ver=1"}


def piezas_api(pedido: dict) -> dict:
    datos = _b64_imagen(pedido)
    defs = pedido.get("piezas") if pedido.get("piezas") is not None else pedido.get("definidas")
    with _Turno():
        m = piezas.vectorizar_piezas(datos, pedido.get("opciones") or {}, defs)
    nombre = _nombre_base(pedido.get("nombre") or "rig")
    item = {"tipo": "piezas", "nombre": nombre, "modelo": m}
    rid = _guardar(item)
    rig = m.rig()
    ligeras = [{k: v for k, v in p.items() if k != "capas"} for p in rig["piezas"]]
    return {"id": rid, "nombre": nombre, "tipo": "piezas", "stats": m.stats(),
            "lienzo": rig["lienzo"], "piezas": ligeras, "raices": rig["raices"], "rig": rig,
            "avisos": m.avisos, "vista": f"/api/exportar?id={rid}&formato=png&ver=1"}


def _rig_de(pedido: dict) -> piezas.ModeloRig:
    if pedido.get("rig"):
        rig = pedido["rig"]
        if isinstance(rig, str):
            rig = json.loads(rig)
        return piezas.ModeloRig.desde_dict(rig)
    if pedido.get("rig_id"):
        item = _obtener(pedido["rig_id"])
        if item.get("tipo") != "piezas":
            raise ValueError("rig_id no corresponde a un rig de piezas.")
        return item["modelo"]
    if pedido.get("imagen"):
        datos = _b64_imagen(pedido)
        defs = pedido.get("piezas") if pedido.get("piezas") is not None else pedido.get("definidas")
        op = pedido.get("opciones_piezas") or pedido.get("opciones") or {}
        return piezas.vectorizar_piezas(datos, op, defs)
    raise ValueError("Falta 'rig' (JSON), 'rig_id' o 'imagen' (+ 'piezas').")


def _rig_animar(pedido: dict):
    modelo = _rig_de(pedido)
    anim = pedido.get("animacion") or pedido.get("anim") or {"preset": "respirar"}
    return modelo, animacion.animar_rig(modelo, anim, pedido.get("opciones") or {})


def rig_animar_api(pedido: dict) -> dict:
    with _Turno():
        modelo, a = _rig_animar(pedido)
    nombre = _nombre_base(pedido.get("nombre") or "animacion")
    item = {"tipo": "rig_anim", "nombre": nombre, "anim": a}
    rid = _guardar(item)
    return {"id": rid, "nombre": nombre, "tipo": "rig_anim",
            "ancho": a["ancho"], "alto": a["alto"], "lienzo_w": a["lienzo_w"], "lienzo_h": a["lienzo_h"],
            "cuadros": a["cuadros"], "fps": a["fps"], "duracion": a["duracion"],
            "duraciones_ms": a["duraciones_ms"], "preset": a["preset"], "poses": a["poses"],
            "segundos": a["segundos"], "sheet_meta": a["sheet_meta"],
            "tiene_svg_animado": bool(a.get("svg_animado")),
            "vista": f"/api/exportar?id={rid}&formato=gif&ver=1",
            "vista_hoja": f"/api/exportar?id={rid}&formato=sheet&ver=1"}


def modelo3d_api(pedido: dict) -> dict:
    with _Turno():
        modelo = _rig_de(pedido)
        r = modelo3d.modelo_3d(modelo, pedido.get("opciones") or {})
    nombre = _nombre_base(pedido.get("nombre") or "modelo")
    item = {"tipo": "modelo3d", "nombre": nombre, "bytes": r["bytes"], "formato": r["formato"],
            "mime": r["mime"]}
    rid = _guardar(item)
    return {"id": rid, "nombre": nombre, "tipo": "modelo3d", "formato": r["formato"], "stats": r["stats"],
            "vista": f"/api/exportar?id={rid}&formato={r['formato']}"}


def posar_api(pedido: dict) -> dict:
    with _Turno():
        modelo = _rig_de(pedido)
        r = animacion.posar_rig(modelo, pedido.get("pose") or {}, int(pedido.get("alto") or 2000))
    return {"tipo": "pose", "ancho": r["ancho"], "alto": r["alto"], "pose": r["pose"], "svg": r["svg"],
            "png_base64": base64.b64encode(r["png"]).decode("ascii")}


def actualizar_rig_api(pedido: dict) -> dict:
    with _Turno():
        modelo = _rig_de(pedido)
        definidas = pedido.get("piezas") or pedido.get("editar") or []
        opciones = pedido.get("opciones_piezas") or pedido.get("opciones") or {}
        if isinstance(definidas, dict):
            opciones = {**(definidas.get("opciones") or {}), **opciones}
            definidas = definidas.get("piezas") or definidas.get("editar") or []
        actualizado = piezas.actualizar_piezas(_b64_imagen(pedido), modelo, definidas, opciones)
    nombre = _nombre_base(pedido.get("nombre") or "rig_actualizado")
    item = {"tipo": "piezas", "nombre": nombre, "modelo": actualizado,
            "stats": actualizado.stats(), "avisos": actualizado.avisos}
    rid = _guardar(item)
    meta = actualizado._meta()
    ligeras = [{k: v for k, v in p.items() if k != "capas"} for p in actualizado.rig()["piezas"]]
    return {"id": rid, "tipo": "piezas", "nombre": nombre,
            "actualizadas": [str(d.get("id") or d.get("nombre")) for d in definidas],
            "stats": actualizado.stats(), "lienzo": meta["lienzo"], "piezas": ligeras,
            "raices": meta["raices"], "rig": actualizado.rig(), "avisos": actualizado.avisos}


def depixelar_api(pedido: dict) -> dict:
    with _Turno():
        r = creativo.depixelar(_b64_imagen(pedido), pedido.get("opciones") or {})
    return {"tipo": "depixelar", "svg": r["svg"], "png_base64": base64.b64encode(r["png"]).decode("ascii"),
            "ancho": r["ancho"], "alto": r["alto"], "px": r["px"], "rejilla": r["rejilla"], "paleta": r["paleta"]}


def hoja_poses_api(pedido: dict) -> dict:
    with _Turno(), tempfile.TemporaryDirectory(prefix="v12_") as temp:
        r = creativo.hoja_poses(_b64_imagen(pedido), Path(temp), pedido.get("opciones") or {})
        sprites = {p.name: base64.b64encode(p.read_bytes()).decode("ascii") for p in Path(temp).glob("*.png")}
    return {"tipo": "hoja-poses", "poses": r["poses"], "cantidad": r["cantidad"], "pngs_base64": sprites}


def componer_api(pedido: dict) -> dict:
    with _Turno():
        r = creativo.componer(pedido.get("escena") or {}, int(pedido.get("alto") or 2000))
    return {"tipo": "composicion", "svg": r["svg"], "png_base64": base64.b64encode(r["png"]).decode("ascii"),
            "ancho": r["ancho"], "alto": r["alto"], "elementos": r["elementos"]}


def estilo_api(pedido: dict) -> dict:
    with _Turno():
        r = creativo.estilo_svg(str(pedido.get("svg") or ""), str(pedido.get("estilo") or "posterizar"),
                                pedido.get("opciones") or {})
    return {"tipo": "estilo", "estilo": r["estilo"], "svg": r["svg"],
            "png_base64": base64.b64encode(r["png"]).decode("ascii"), "ancho": r["ancho"], "alto": r["alto"],
            "paleta": r.get("paleta")}


# ------------------------------------------------------------------ personajes
def _personaje(id_: object) -> personajes.Personaje:
    """Solo ids del registro: por HTTP no se aceptan rutas, porque abrir una plantilla ejecuta su código."""
    pj = coreografia.PERSONAJES.get(str(id_ or ""))
    if pj is None:
        raise ValueError(f"Personaje desconocido: {str(id_)[:60]!r}. Disponibles: {', '.join(coreografia.PERSONAJES)}")
    return pj


def personajes_api() -> dict:
    """Relee plantillas/: un personaje nuevo o corregido aparece al actualizar la lista, sin reiniciar."""
    with _candado_personajes:
        coreografia.releer_personajes()
    lista, con_error = [], dict(coreografia.PERSONAJES_CON_ERROR)
    for pj in list(coreografia.PERSONAJES.values()):
        try:
            r = personajes.revisar_plantilla(pj.plantilla)
            lista.append({"id": pj.id, "nombre": pj.nombre, "plantilla": pj.plantilla, "numero": pj.numero,
                          "tiene_espalda": bool(coreografia.construir(pj)[1]["tiene_espalda"]),
                          "faltas": r["faltas"], "avisos": r["avisos"]})
        except (Exception, SystemExit) as e:          # una plantilla rota no esconde a las demás
            con_error[pj.plantilla] = f"{type(e).__name__}: {e}"
    de_sprites, rotos = personajes_sprites.disponibles(coreografia.PERSONAJES)
    lista += [personajes_sprites.ficha_publica(pj) for pj in de_sprites.values()]
    con_error.update(rotos)
    movimientos = []
    for m in coreografia.listar():
        sp = coreografia.spec_de_accion(m["nombre"])
        movimientos.append({"nombre": m["nombre"], "titulo": m["titulo"], "categoria": m["categoria"],
                            "cuadros": sp["cuadros"], "duracion": round(sp["cuadros"] / sp["fps"], 2),
                            "bucle": sp["bucle"], "gira": coreografia.gira(m["nombre"])})
    return {"personajes": lista, "con_error": con_error, "movimientos": movimientos,
            "interpolaciones": [i for i in coreografia.INTERPOLACIONES if i != "neural"]}


def dibujo_personaje(id_: str) -> tuple[bytes, str]:
    de_sprites = personajes_sprites.buscar(id_)
    if de_sprites:
        return personajes_sprites.dibujo(de_sprites), TIPOS["png"]
    modelo, meta = coreografia.construir(_personaje(id_))
    sp = coreografia.spec_de_accion("reposo")
    poses = coreografia.hornear(modelo, meta, sp["claves"], 1, sp["fps"])[1]
    return piezas.svg_frame(modelo, poses[0], fondo="").encode("utf-8"), TIPOS["svg"]


def _entre(pedido: dict, campo: str, defecto: float, minimo: float, maximo: float) -> float:
    v = pedido.get(campo)
    try:
        n = float(defecto if v is None else v)
    except (TypeError, ValueError):
        n = float("nan")
    if not minimo <= n <= maximo:
        raise ValueError(f"'{campo}' debe estar entre {minimo:g} y {maximo:g}.")
    return n


def _zip_carpeta(carpeta: Path, raiz: str) -> bytes:
    avance.marcar("Armando el ZIP")
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p in sorted(carpeta.rglob("*")):
            if p.is_file():              # PNG y GIF ya vienen comprimidos
                z.write(p, p.relative_to(raiz).as_posix(), zipfile.ZIP_STORED if p.suffix in (".png", ".gif", ".apng")
                        else zipfile.ZIP_DEFLATED)
    return buf.getvalue()


def _animar_sprites(pj: personajes_sprites.PersonajeSprites, accion: str) -> dict:
    """Clip de un personaje de sprites: los cuadros originales, sin opciones que los cambien."""
    with _Turno(), tempfile.TemporaryDirectory(prefix="animavector_") as temp:
        carpeta = Path(temp) / pj.id
        clip = personajes_sprites.exportar(pj, accion, carpeta)
        archivos = {k: (carpeta / accion / ruta).read_bytes() for k, ruta in {
            "gif": "animacion.gif", "apng": "animacion.apng", "sheet": "hoja.png", "json": "anim.json",
            "nativa8": "hoja_nativa.png"}.items()}
        archivos["zip"] = _zip_carpeta(carpeta, temp)
    nombre = _nombre_base(f"{pj.id}_{accion}")
    rid = _guardar({"tipo": "movimiento", "nombre": nombre, "archivos": archivos})
    return {**clip, "id": rid, "nombre": nombre, "tipo": "sprites", "personaje": pj.id, "movimiento": accion,
            "vista": f"/api/exportar?id={rid}&formato=gif&ver=1",
            "vista_hoja": f"/api/exportar?id={rid}&formato=sheet&ver=1",
            "hoja_8bit": {"url": f"/api/exportar?id={rid}&formato=nativa8&ver=1", "columnas": clip["cuadros"],
                          "ancho": pj.movimientos[accion]["celda"][0]}}


def personaje_animar_api(pedido: dict) -> dict:
    de_sprites = personajes_sprites.buscar(pedido.get("personaje"))
    if de_sprites:
        return _animar_sprites(de_sprites, str(pedido.get("movimiento") or ""))
    pj = _personaje(pedido.get("personaje") or "kitzu")
    accion = coreografia.resolver(str(pedido.get("movimiento") or ""))
    escala = _entre(pedido, "escala", 0.5, 0.25, 2)
    alto_px = int(_entre(pedido, "alto_px", 64, 16, 256))
    interpolacion = pedido.get("interpolacion") or None
    if interpolacion not in (None, *coreografia.INTERPOLACIONES):
        raise ValueError(f"Interpolación desconocida. Usa {', '.join(coreografia.INTERPOLACIONES)}.")
    with _Turno(), tempfile.TemporaryDirectory(prefix="animavector_") as temp:
        carpeta = Path(temp) / pj.id
        r = coreografia.generar([accion], salida=carpeta, personaje=pj.id, escala=escala, alto_px=alto_px,
                                interpolacion=interpolacion)
        clip = r["movimientos"][0]
        c = carpeta / accion
        archivos = {k: (c / ruta).read_bytes() for k, ruta in {
            "gif": "animacion.gif", "apng": "animacion.apng", "sheet": "hoja.png", "json": "anim.json",
            "gif8": "8bit/animacion.gif", "sheet8": "8bit/hoja.png", "nativa8": "8bit/hoja_nativa.png"}.items()}
        archivos["zip"] = _zip_carpeta(carpeta, temp)
    nombre = _nombre_base(f"{pj.id}_{accion}")
    rid = _guardar({"tipo": "movimiento", "nombre": nombre, "archivos": archivos})
    return {"id": rid, "nombre": nombre, "tipo": "movimiento", "personaje": pj.id, "movimiento": accion,
            "titulo": clip["titulo"], "cuadros": clip["cuadros"], "fps": clip["fps"], "duracion": clip["duracion"],
            "bucle": clip["bucle"], "segundos": clip["segundos"], "validacion": clip["validacion"],
            "vista": f"/api/exportar?id={rid}&formato=gif&ver=1",
            "vista_8bit": f"/api/exportar?id={rid}&formato=gif8&ver=1",
            "vista_hoja": f"/api/exportar?id={rid}&formato=sheet&ver=1",
            "hoja_8bit": {"url": f"/api/exportar?id={rid}&formato=nativa8&ver=1", "columnas": 8}}


# ------------------------------------------------------------------ editor Píxel
MAX_LADO_SPRITE = 1024


def pixelar_api(pedido: dict) -> dict:
    datos = _b64_imagen(pedido)
    with _Turno():
        r = pixelar.candidatos(datos, colores=int(_entre(pedido, "colores", 16, 2, 64)), paleta=pedido.get("paleta") or None,
                               quitar_fondo=pedido.get("quitar_fondo") is True)
    return {"candidatos": [{**{k: v for k, v in c.items() if k != "png"},
                            "png_base64": base64.b64encode(c["png"]).decode("ascii")} for c in r]}


def _cuadros_crudos(pedido: dict) -> tuple[list[Image.Image], int, int]:
    """`pixeles` = base64 de los RGBA de todos los cuadros seguidos, comprimidos con deflate (zlib): sin pérdida ni PNG intermedio."""
    w, h = (int(_entre(pedido, k, 0, 1, MAX_LADO_SPRITE)) for k in ("ancho", "alto"))
    n = int(_entre(pedido, "cuadros", 1, 1, limites.MAX_CUADROS))
    limites.revisar_salida(w, h, n)
    total = w * h * 4 * n
    d = zlib.decompressobj()
    try:
        crudo = d.decompress(base64.b64decode(str(pedido.get("pixeles") or "")), total + 1)
    except (zlib.error, ValueError):
        crudo = b""
    if len(crudo) != total:
        raise ValueError("Los píxeles que llegaron no corresponden al tamaño y al número de cuadros.")
    paso = w * h * 4
    return [Image.frombytes("RGBA", (w, h), crudo[i * paso:(i + 1) * paso]) for i in range(n)], w, h


def _etiquetas(pedido: dict, cuadros: int) -> list[dict]:
    r, vistos = [], set()
    for e in pedido.get("etiquetas") or []:
        nombre = _nombre_base(str(e.get("nombre") or "animacion"))
        desde, hasta = sorted((int(_entre(e, "desde", 0, 0, cuadros - 1)), int(_entre(e, "hasta", 0, 0, cuadros - 1))))
        if nombre in vistos:
            raise ValueError(f"Hay dos animaciones llamadas '{nombre}': cámbiale el nombre a una.")
        vistos.add(nombre)
        r.append({"nombre": nombre, "desde": desde, "hasta": hasta, "bucle": e.get("bucle") is not False})
    return r


def sprite_exportar_api(pedido: dict) -> dict:
    nombre = _nombre_base(pedido.get("nombre") or "sprite")
    escala = int(_entre(pedido, "escala", 1, 1, 32))
    with _Turno():
        cuadros, w, h = _cuadros_crudos(pedido)
        n = len(cuadros)
        ms = [int(m) if isinstance(m, (int, float)) and 10 <= m <= 60000 else 100 for m in pedido.get("duraciones") or []]
        ms = (ms + [100] * n)[:n]
        etiquetas = _etiquetas(pedido, n)
        piv = pedido.get("pivote") or {}
        pivote = (_entre(piv, "x", w / 2, -w, 2 * w) / w, 1 - _entre(piv, "y", h / 2, -h, 2 * h) / h)
        limites.revisar_salida(w * escala, h * escala, n)
        if escala > 1:
            cuadros = [c.resize((w * escala, h * escala), Image.NEAREST) for c in cuadros]
        avance.marcar("Armando la hoja")
        hoja, meta = pixelart.sprite_sheet(cuadros, int(_entre(pedido, "columnas", 0, 0, n)) or None)
        nombres = exportar_juego.nombres_de_cuadros(nombre, etiquetas, n)
        buf = io.BytesIO()
        hoja.save(buf, "PNG")
        img, celdas = f"{nombre}.png", meta["celdas"]
        archivos = {
            "sheet": buf.getvalue(), "gif": pixelart.png_gif(cuadros, ms), "apng": pixelart.png_apng(cuadros, ms),
            "meta": exportar_juego.unity(nombre, hoja.size, celdas, nombres, pivote,
                                              _entre(pedido, "ppu", 100, 1, 10000)).encode("utf-8"),
            "tres": exportar_juego.godot(img, celdas, ms, etiquetas).encode("utf-8"),
            "json": exportar_juego.hoja_json(img, hoja.size, celdas, nombres, ms, etiquetas).encode("utf-8")}
        avance.marcar("Armando el ZIP")
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            for ruta, k in ((img, "sheet"), (f"{img}.meta", "meta"), (f"{nombre}.tres", "tres"), (f"{nombre}.json", "json"),
                            (f"{nombre}.gif", "gif"), (f"{nombre}.apng", "apng")):
                z.writestr(ruta, archivos[k])
            for i, c in enumerate(cuadros):
                b = io.BytesIO()
                c.save(b, "PNG")
                z.writestr(f"cuadros/{nombre}_{i:02d}.png", b.getvalue())
        archivos["zip"] = buf.getvalue()
    rid = _guardar({"tipo": "sprite", "nombre": nombre, "archivos": archivos})
    return {"id": rid, "nombre": nombre, "tipo": "sprite", "cuadros": n, "ancho": w * escala, "alto": h * escala,
            "hoja": {"ancho": hoja.width, "alto": hoja.height, "columnas": meta["columnas"], "filas": meta["filas"]}}


def paleta_lospec(slug: str) -> dict:
    """Paleta pública de lospec.com. Es lo único de la ventana que sale a internet, y solo cuando se pide."""
    slug = re.sub(r"[^a-z0-9]+", "-", slug.strip().lower().removeprefix("https://").removeprefix("lospec.com/palette-list/")).strip("-")
    if not slug or len(slug) > 100:
        raise ValueError("Escribe el nombre de la paleta como aparece en lospec.com.")
    pedido = urllib.request.Request(f"https://lospec.com/palette-list/{slug}.json", headers={"User-Agent": "Animavector", "Accept": "application/json"})
    try:
        with urllib.request.urlopen(pedido, timeout=10) as r:
            d = json.loads(r.read(200_000))
        colores = [f"#{c.lower()}" for c in d["colors"] if re.fullmatch(r"[0-9a-fA-F]{6}", c)]
    except urllib.error.HTTPError as e:
        raise ValueError(f"Lospec no tiene una paleta llamada «{slug}»." if e.code == 404 else f"Lospec respondió con un error ({e.code}).") from None
    except (OSError, ValueError, KeyError, TypeError):
        raise ValueError("No pude leer la paleta de Lospec: revisa la conexión a internet.") from None
    if not colores:
        raise ValueError(f"Lospec no tiene una paleta llamada «{slug}».")
    return {"nombre": str(d.get("name") or slug), "autor": str(d.get("author") or ""), "colores": colores}


_MOVIMIENTO = {"gif": ("gif", ".gif"), "apng": ("apng", ".apng"), "sheet": ("png", "_hoja.png"), "png": ("png", "_hoja.png"),
               "json": ("json", "_anim.json"), "gif8": ("gif", "_8bit.gif"), "sheet8": ("png", "_8bit_hoja.png"), "nativa8": ("png", "_8bit_nativa.png"),
               "zip": ("zip", ".zip")}
_SPRITE = {"sheet": ".png", "meta": ".png.meta", "tres": ".tres", "json": ".json", "gif": ".gif", "apng": ".apng", "zip": ".zip"}
_PIXEL_META = ("ancho", "alto", "px", "escala", "fps", "duraciones_ms", "paleta", "frames", "sheet_meta")


def _zip_anim(a: dict, nombre: str) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("animacion.gif", a["gif"])
        z.writestr("animacion.apng", a["apng"])
        z.writestr("hoja.png", a["sheet_png"])
        if a.get("svg_animado"):
            z.writestr("animacion.svg", a["svg_animado"].encode("utf-8"))
        for i, p in enumerate(a.get("frames_png") or []):
            z.writestr(f"frames/cuadro_{i:02d}.png", p)
        z.writestr("animacion.json", json.dumps({
            "fps": a.get("fps"), "duracion": a.get("duracion"), "cuadros": a.get("cuadros"),
            "duraciones_ms": a.get("duraciones_ms"), "sheet_meta": a.get("sheet_meta"),
            **({"poses": a["poses"]} if "poses" in a else {})}, ensure_ascii=False, indent=2))
    return buf.getvalue()


def _archivo(item: dict, fmt: str, capa: str | None = None, indice: int | None = None) -> tuple[bytes, str, str]:
    tipo = item.get("tipo", "vector")
    fmt = (fmt or "svg").lower()
    nombre = item["nombre"]
    if tipo == "vector":
        datos, mime = item["resultado"].exportar(fmt)
        return datos, mime, f"{nombre}.{fmt}"
    if tipo == "pixel":
        r, a = item.get("resultado"), item.get("anim")
        if fmt in ("svg", "svg_animado"):
            if a and (fmt == "svg_animado" or a.get("svg_animado")):
                return a["svg_animado"].encode("utf-8"), TIPOS["svg"], f"{nombre}_animado.svg"
            if r:
                return r.svg().encode("utf-8"), TIPOS["svg"], f"{nombre}_pixel.svg"
        if fmt == "png":
            if a:
                return a["sheet_png"], TIPOS["png"], f"{nombre}_hoja.png"
            return r.png_rejilla(), TIPOS["png"], f"{nombre}_pixel.png"
        if fmt == "json":
            meta = {"stats": r.stats()} if r else {k: a[k] for k in _PIXEL_META}
            return json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"), TIPOS["json"], f"{nombre}.json"
        if a:
            if fmt == "gif":
                return a["gif"], TIPOS["gif"], f"{nombre}.gif"
            if fmt == "apng":
                return a["apng"], TIPOS["apng"], f"{nombre}.apng"
            if fmt == "sheet":
                return a["sheet_png"], TIPOS["png"], f"{nombre}_hoja.png"
            if fmt == "zip":
                return _zip_anim(a, nombre), TIPOS["zip"], f"{nombre}_sprites.zip"
    elif tipo == "piezas":
        m = item["modelo"]
        if fmt in ("svg", "svg_rig"):
            if capa:
                return m.svg_pieza(capa).encode("utf-8"), TIPOS["svg"], f"{capa}.svg"
            return m.svg().encode("utf-8"), TIPOS["svg"], f"{nombre}_rig.svg"
        if fmt in ("json", "rig"):
            return m.rig_json().encode("utf-8"), TIPOS["json"], "rig.json"
        if fmt == "png":
            return m.preview_png(), TIPOS["png"], f"{nombre}_rig.png"
        if fmt == "zip":
            return m.zip(nombre), TIPOS["zip"], f"{nombre}_rig.zip"
    elif tipo == "rig_anim":
        a = item["anim"]
        if fmt == "gif":
            return a["gif"], TIPOS["gif"], f"{nombre}.gif"
        if fmt == "apng":
            return a["apng"], TIPOS["apng"], f"{nombre}.apng"
        if fmt == "sheet":
            return a["sheet_png"], TIPOS["png"], f"{nombre}_hoja.png"
        if fmt == "svg":
            svg = a.get("svg_animado") or a["svg_frames"][0]
            return svg.encode("utf-8"), TIPOS["svg"], f"{nombre}.svg"
        if fmt == "json":
            meta = {"fps": a["fps"], "duracion": a["duracion"], "cuadros": a["cuadros"],
                    "poses": a["poses"], "sheet_meta": a["sheet_meta"]}
            return json.dumps(meta, ensure_ascii=False, indent=2).encode("utf-8"), TIPOS["json"], f"{nombre}_anim.json"
        if fmt == "zip":
            return _zip_anim(a, nombre), TIPOS["zip"], f"{nombre}_cuadros.zip"
        if fmt in ("frame", "cuadro", "png"):
            i = int(indice or 0)
            cuadros = a.get("frames_png") or []
            if not (0 <= i < len(cuadros)):
                raise ValueError(f"Cuadro {i} fuera de rango (hay {len(cuadros)}).")
            return cuadros[i], TIPOS["png"], f"{nombre}_cuadro_{i:02d}.png"
    elif tipo == "movimiento":
        if fmt in _MOVIMIENTO:
            mime, final = _MOVIMIENTO[fmt]
            return item["archivos"]["sheet" if fmt == "png" else fmt], TIPOS[mime], f"{nombre}{final}"
    elif tipo == "sprite":
        if fmt in _SPRITE:
            return item["archivos"][fmt], TIPOS[fmt], f"{nombre}{_SPRITE[fmt]}"
    elif tipo == "modelo3d":
        if fmt == "png":
            raise ValueError("Un modelo 3D no tiene vista PNG; usa formato glb, obj o stl.")
        if fmt == item["formato"] or (item["formato"] == "glb" and fmt == "gltf"):
            ext = item["formato"]
            return item["bytes"], item["mime"], f"{nombre}.{ext}"
    raise ValueError(f"Formato {fmt!r} no disponible para este resultado ({tipo}).")


def _hoja_de(item: dict) -> bytes:
    if "hoja" not in item:
        buf = io.BytesIO()
        medir.evaluar(item["datos"], item["svg"], buf)
        item["hoja"] = buf.getvalue()
    return item["hoja"]


def hoja(rid: str) -> bytes:
    return _hoja_de(_obtener(rid))


def empaquetar(ids: list[str], formatos: list[str]) -> tuple[bytes, list[str]]:
    """(zip, ids que ya no están en memoria). Solo falla si no queda ninguno."""
    vivos, faltantes = [], []
    for rid in ids:
        try:
            vivos.append(_obtener(rid))
        except KeyError:
            faltantes.append(rid)
    if faltantes and not vivos:
        raise Caducado("Ninguno de esos resultados sigue en memoria; vuelve a vectorizar.")
    buf = io.BytesIO()
    usados: dict[str, int] = {}
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for item in avance.recorrer(vivos, "Armando el ZIP"):
            nombre = item["nombre"]
            usados[nombre] = usados.get(nombre, 0) + 1
            if usados[nombre] > 1:
                nombre = f"{nombre}_{usados[nombre]}"
            tipo = item.get("tipo", "vector")
            if tipo == "piezas":
                for ruta, datos in item["modelo"].archivos(nombre).items():
                    z.writestr(f"{nombre}/{ruta}", datos)
                continue
            for fmt in formatos:
                try:
                    if tipo == "vector" and fmt == "png":
                        z.writestr(f"{nombre}/{nombre}_comparacion.png", _hoja_de(item))
                        continue
                    datos, _, nom = _archivo(item, fmt)
                    ext = Path(nom).suffix.lstrip(".") or fmt
                    base = nombre if tipo == "vector" else f"{nombre}_{fmt}"
                    z.writestr(f"{nombre}/{base}.{ext}", datos)
                except ValueError:
                    continue
            if tipo == "vector":
                informe = {"metricas": item["metricas"], "stats": item["resultado"].stats(),
                           "opciones": asdict(item["resultado"].opciones)}
                z.writestr(f"{nombre}/informe.json", json.dumps(informe, ensure_ascii=False, indent=2))
    return buf.getvalue(), faltantes


class Manejador(BaseHTTPRequestHandler):
    server_version = f"Animavector/{__version__}"
    timeout = 60                   # una conexión que deja de enviar o recibir no retiene su hilo para siempre

    def log_request(self, code="-", size="-"):
        if not getattr(self, "path", "").startswith("/api/avance"):     # sin path si el pedido vino roto; se pregunta cada medio segundo: taparía lo demás
            super().log_request(code, size)

    def log_message(self, fmt, *args):
        sys.stderr.write("[%s] %s\n" % (time.strftime("%H:%M:%S"), fmt % args))

    def _enviar(self, codigo: int, cuerpo: bytes, tipo: str, descarga: str | None = None,
                extra: dict[str, str] | None = None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        if descarga:
            self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(descarga)}")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(cuerpo)

    def _json(self, codigo: int, obj):
        self._enviar(codigo, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def _error(self, e: Exception):
        if isinstance(e, (ConnectionError, TimeoutError, avance.Cancelado)):      # el navegador se fue: no hay a quién responder
            self.close_connection = True
            return
        codigo = next((c for tipo, c in ((Caducado, 404), (Prohibido, 403), (Ocupado, 503), (KeyError, 400),
                                         (ValueError, 400), (limites.TiempoAgotado, 504)) if isinstance(e, tipo)), 500)
        if codigo == 500:
            traceback.print_exc()
        msg = (e.args[0] if isinstance(e, Caducado) else f"Falta un dato o no existe: {e}" if isinstance(e, KeyError)
               else "No alcanzó la memoria: usa una imagen o una escala más chica." if isinstance(e, MemoryError) else str(e))
        try:
            self._json(codigo, {"error": msg})
        except OSError:
            self.close_connection = True

    def _solo_local(self, ruta: str):
        """Rechaza lo que pida otra página web abierta en el navegador (CSRF y DNS rebinding).

        Los programas (curl, urllib, el MCP) no envían Origin ni Sec-Fetch-Site y pasan sin cambios.
        """
        host = (self.headers.get("Host") or "").strip().lower()
        try:
            local = urlsplit(f"//{host}").hostname in EQUIPO_LOCAL
        except ValueError:
            local = False
        origen = (self.headers.get("Origin") or "").strip().lower()
        sitio = (self.headers.get("Sec-Fetch-Site") or "").strip().lower()
        if (not local or (origen and origen != f"http://{host}")
                or (ruta.startswith("/api/") and sitio in ("cross-site", "same-site"))):
            raise Prohibido("Pedido rechazado: Animavector solo acepta pedidos de su propia ventana y de programas de este equipo.")

    def _descartar(self, largo: int):
        """Lee y tira el cuerpo: si se responde sin leerlo, el navegador ve un corte y no el mensaje de error."""
        falta = min(largo, 512 * 1024 * 1024)
        while falta > 0:
            trozo = self.rfile.read(min(falta, 1 << 20))
            if not trozo:
                break
            falta -= len(trozo)

    def _estatico(self, ruta: str) -> bool:
        """Archivos de web/ (y solo de ahí). Devuelve False si no existe."""
        rel = unquote(ruta).lstrip("/") or "index.html"
        if any(c in rel for c in "\\:\0"):      # `\\equipo\x` haría que Windows saliera a la red con solo resolver la ruta
            return False
        p = (WEB / rel).resolve()
        if p.suffix not in ESTATICOS or not p.is_relative_to(WEB.resolve()) or not p.is_file():
            return False
        self._enviar(200, p.read_bytes(), ESTATICOS[p.suffix])
        return True

    def do_GET(self):
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        try:
            self._solo_local(u.path)
            if not u.path.startswith("/api/") and self._estatico(u.path):
                pass
            elif u.path == "/api/avance":
                a = _avances.get(q.get("id", ""))
                self._json(200, {**a, "segundos": round(time.monotonic() - a["inicio"], 1)} if a else {"estado": "desconocido"})
            elif u.path == "/api/personajes":
                self._json(200, personajes_api())
            elif u.path == "/api/personaje/dibujo":
                self._enviar(200, *dibujo_personaje(q.get("id", "")))
            elif u.path == "/api/info":
                self._json(200, {
                    "version": __version__,
                    "limites": {"cuadros": limites.MAX_CUADROS, "mpx_entrada": limites.MAX_MPX_ENTRADA,
                                "mpx_salida": limites.MAX_MPX_SALIDA, "mb_envio": MAX_CUERPO // (1024 * 1024)},
                    "presets": motor.PRESETS, "defecto": asdict(motor.Opciones()),
                    "formatos": ["svg", "pdf", "dxf", "eps"],
                    "pixel": {"defecto": asdict(pixelart.OpcionesPixel()),
                              "formatos": ["svg", "png", "gif", "apng", "sheet", "json", "zip"],
                              "paletas": sprites8bit.PALETAS_8BIT},
                    "piezas": {"defecto": asdict(piezas.OpcionesPiezas()),
                               "formatos": ["svg", "json", "png", "zip"],
                               "regiones": ["caja", "poligono", "elipse", "punto", "mascara", "todo", "componente"]},
                    "animacion": {"defecto": asdict(animacion.OpcionesAnim()),
                                  "presets": list(animacion.PRESETS),
                                  "formatos": ["gif", "apng", "sheet", "svg", "json", "zip"]},
                    "modelo3d": {"defecto": asdict(modelo3d.Opciones3D()), "formatos": ["glb", "obj", "stl"]},
                    "v12": {"version": __version__, "estilos": ["posterizar", "icono", "grabado", "paleta"],
                            "accesorios": ["megafono", "gorra", "mascara", "podio", "balon", "cinta", "sillon", "confeti"]},
                })
            elif u.path == "/api/paleta":
                self._json(200, paleta_lospec(q.get("lospec", "")))
            elif u.path == "/api/exportar":
                item = _obtener(q.get("id", ""))
                fmt = q.get("formato", "svg").lower()
                indice = None
                if fmt in ("frame", "cuadro"):
                    fmt = "frame"
                    indice = int(q.get("cuadro") or q.get("indice") or 0)
                with _exportes:
                    datos, tipo, nombre = _archivo(item, fmt, capa=q.get("capa") or None, indice=indice)
                self._enviar(200, datos, tipo, None if q.get("ver") else nombre)
            elif u.path == "/api/hoja":
                rid = q.get("id", "")
                descarga = f"{_obtener(rid)['nombre']}_comparacion.png" if q.get("descargar") else None
                with _exportes:
                    datos = hoja(rid)
                self._enviar(200, datos, "image/png", descarga)
            elif u.path == "/favicon.ico":
                self._enviar(204, b"", "image/x-icon")
            else:
                self._json(404, {"error": "No existe"})
        except Exception as e:
            self._error(e)

    def do_POST(self):
        u = urlparse(self.path)
        con_cupo = False
        _hilo.conexion, _hilo.avance = self.connection, None
        trabajo = self.headers.get("X-Trabajo") or ""
        try:
            largo = int(self.headers.get("Content-Length") or 0)
            if largo < 0:
                raise ValueError("Content-Length inválido.")
            try:
                self._solo_local(u.path)
                if largo > MAX_CUERPO:
                    raise ValueError(f"El envío es demasiado grande (máx. {MAX_CUERPO // (1024 * 1024)} MB).")
                con_cupo = _cupo.acquire(blocking=False)
                if not con_cupo:
                    raise Ocupado("Hay demasiados trabajos en fila: espera a que termine alguno y vuelve a intentar.")
            except (ValueError, Prohibido, Ocupado):
                self._descartar(largo)
                raise
            pedido = json.loads(self.rfile.read(largo) or b"{}")
            if not isinstance(pedido, dict):
                raise ValueError("El pedido debe ser un objeto JSON.")
            if re.fullmatch(r"[\w-]{8,64}", trabajo):
                _hilo.avance = _avances[trabajo] = {"estado": "espera", "texto": "", "hecho": 0, "total": 0,
                                                    "inicio": time.monotonic()}
            with avance.escuchar(_informar):
                self._atender(u.path, pedido)
        except Exception as e:
            self._error(e)
        finally:
            if _hilo.avance is not None and _avances.get(trabajo) is _hilo.avance:
                del _avances[trabajo]
            if con_cupo:
                _cupo.release()

    def _atender(self, ruta: str, pedido: dict):
        if ruta == "/api/vectorizar":
            self._json(200, vectorizar(pedido))
        elif ruta == "/api/autoajustar":
            self._json(200, autoajustar(pedido))
        elif ruta in ("/api/pixel", "/api/animar"):
            self._json(200, pixel_api(pedido, forzar_anim=(ruta == "/api/animar")))
        elif ruta == "/api/piezas":
            self._json(200, piezas_api(pedido))
        elif ruta == "/api/rig/animar":
            self._json(200, rig_animar_api(pedido))
        elif ruta == "/api/modelo3d":
            self._json(200, modelo3d_api(pedido))
        elif ruta == "/api/posar":
            self._json(200, posar_api(pedido))
        elif ruta == "/api/rig/actualizar":
            self._json(200, actualizar_rig_api(pedido))
        elif ruta == "/api/depixelar":
            self._json(200, depixelar_api(pedido))
        elif ruta == "/api/hoja-poses":
            self._json(200, hoja_poses_api(pedido))
        elif ruta == "/api/componer":
            self._json(200, componer_api(pedido))
        elif ruta == "/api/estilo":
            self._json(200, estilo_api(pedido))
        elif ruta == "/api/personaje/animar":
            self._json(200, personaje_animar_api(pedido))
        elif ruta == "/api/pixelar":
            self._json(200, pixelar_api(pedido))
        elif ruta == "/api/sprite/exportar":
            self._json(200, sprite_exportar_api(pedido))
        elif ruta == "/api/zip":
            formatos = [f for f in (pedido.get("formatos") or ["svg"]) if f in TIPOS]
            with _exportes:
                datos, faltantes = empaquetar(pedido.get("ids") or [], formatos)
            self._enviar(200, datos, TIPOS["zip"], "vectores.zip",
                         {"X-Faltantes": ",".join(quote(str(f)) for f in faltantes)} if faltantes else None)
        else:
            self._json(404, {"error": "No existe"})


def _ya_corre(puerto: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{puerto}/api/info", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


class Servidor(ThreadingHTTPServer):
    """La ventana pide 40 archivos al abrir: con la cola de fábrica (5), Windows rechaza algunos si el servidor está ocupado."""
    request_queue_size = 128


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--puerto", type=int, default=8770)
    ap.add_argument("--sin-navegador", action="store_true")
    a = ap.parse_args()
    url = f"http://127.0.0.1:{a.puerto}/"
    if _ya_corre(a.puerto):
        print(f"El Animavector ya está abierto en {url}")
        if not a.sin_navegador:
            webbrowser.open(url)
        return
    try:
        srv = Servidor(("127.0.0.1", a.puerto), Manejador)
    except OSError as e:
        sys.exit(f"No pude usar el puerto {a.puerto} ({e}). Prueba: py servidor.py --puerto 8771")
    srv.daemon_threads = True
    print(f"Animavector listo en {url}  (cierra esta ventana para apagarlo)")
    if not a.sin_navegador:
        threading.Timer(0.6, webbrowser.open, args=(url,)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
