"""Animavector — CLI pensada para personas y agentes de IA.

    py cli.py vectorizar -i img.png -o salida.svg [--formato svg|pdf|dxf|eps] [--opciones '{"colores":6}'] [--json]
    py cli.py pixel      -i sprite.png -o sprite.svg [--px 10] [--escala 4] [--colores 8] [--json]
    py cli.py piezas     -i personaje.png -o rig/ [--piezas piezas.json] [--modo auto|colores] [--json]
    py cli.py animar     -i a.png b.png -o anim/ [--fps 8] [--hoja --filas 2 --cols 2] [--json]
    py cli.py animar-rig --rig rig/rig.json --preset caminar -o anim/   (o --imagen + --piezas)
    py cli.py modelo3d   --rig rig/rig.json --formato glb -o modelo.glb  (o --imagen + --piezas)
    py cli.py actualizar-rig --rig rig/rig.json --imagen fuente.png --piezas editar.json
    py cli.py posar       --rig rig/rig.json --pose poses/saludar.json -o figura.svg
    py cli.py video     referencia --video clip.mp4 --inicio 1.6 --fin 7.2 -o referencias/jump_ball --json
    py cli.py video     biblioteca --manifiesto referencias/manifiesto.json --json
    py cli.py movimiento --personaje kitzu --accion correr,saltar -o salida/mov --json   (vectorial + 8 bits)
    py cli.py personaje  [--revisar robot]                               lista los personajes o dice qué le falta a uno
    py cli.py movimiento --claves animaciones/ejemplos/ruta_y_corte.json -o salida/mov   (o --secuencia a,b,c)
    py cli.py esquema                                                    JSON con comandos, opciones y formatos

`--json` imprime al final un único objeto JSON (sin texto suelto) para consumo por IA.
Todas las rutas pueden ser relativas al directorio actual. Salida siempre en español.
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import sys
import zipfile
from dataclasses import fields
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
from vectorizador import __version__, animacion, creativo, modelo3d, motor, piezas, pixelart, plantillas, sprites8bit, video  # noqa: E402


# ------------------------------------------------------------------ utilidades
def _leer(ruta: str) -> bytes:
    p = Path(ruta)
    if not p.exists():
        raise ValueError(f"No existe el archivo: {ruta}")
    return p.read_bytes()


def _json_arg(valor: str | None, nombre: str = "opciones") -> dict | list | None:
    """Acepta JSON en línea, ruta a archivo .json, o 'base64:...' (útil con data URLs)."""
    if valor is None or valor == "":
        return None
    s = str(valor).strip()
    if s.startswith("base64:"):
        s = base64.b64decode(s[7:]).decode("utf-8")
    if s[:1] in "{[":
        return json.loads(s)
    p = Path(s)
    if p.exists():
        return json.loads(p.read_text(encoding="utf-8-sig"))
    raise ValueError(f"--{nombre}: no es JSON válido ni existe el archivo {s!r}")


def _b64(datos: bytes) -> str:
    return base64.b64encode(datos).decode("ascii")


def _b64_imagen(ruta_o_b64: str) -> bytes:
    s = str(ruta_o_b64 or "").strip()
    if s.startswith("b64:"):
        return base64.b64decode(s[4:])
    if s.startswith("data:") and "," in s[:100]:
        return base64.b64decode(s.split(",", 1)[1])
    return _leer(s)


def _escribir(ruta: Path, datos: bytes | str) -> str:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(datos, str):
        ruta.write_text(datos, encoding="utf-8")
    else:
        ruta.write_bytes(datos)
    return str(ruta)


def _escribir_dir(destino: str | None, defecto: str) -> Path:
    d = Path(destino or defecto)
    if d.suffix.lower() in (".gif", ".apng", ".png", ".svg", ".zip", ".json"):
        d = d.with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _opciones(parser: argparse.ArgumentParser, base: dict, extra: dict | None = None) -> dict:
    """Mezcla --opciones JSON con flags explícitos (los flags ganan)."""
    d = dict(base)
    for k, v in (extra or {}).items():
        if v is not None:
            d[k] = v
    return d


def _avisos_opciones(op: dict, clase) -> list[str]:
    """Las clases de opciones ignoran las claves que no conocen: aquí se avisa para no ocultar un error de dedo."""
    validas = [f.name for f in fields(clase)]
    return [f"opción desconocida {k!r}: se ignoró (válidas: {', '.join(validas)})" for k in op if k not in validas]


def _salir(resultado: dict, como_json: bool, texto: str = "") -> int:
    if como_json:
        print(json.dumps(resultado, ensure_ascii=False, indent=2))
    else:
        if texto:
            print(texto)
        for v in resultado.get("avisos") or []:
            print(f"  aviso: {v}", file=sys.stderr)
        for k in ("archivos", "salidas"):
            v = resultado.get(k)
            if isinstance(v, dict):
                for kk, vv in v.items():
                    print(f"  {kk}: {vv}")
            elif isinstance(v, list):
                for vv in v:
                    print(f"  {vv}")
    return 0


# ------------------------------------------------------------------ comandos
def cmd_vectorizar(a) -> dict:
    datos = _leer(a.entrada)
    op = dict(motor.PRESETS[a.preset]) if a.preset else {}
    op.update(_json_arg(a.opciones) or {})
    for k, v in (("colores", a.colores), ("escala", a.escala), ("modo", a.modo), ("motor", a.traza),
                 ("detalle_min", a.detalle_min), ("suavizado", a.suavizado)):
        if v is not None and v != "":
            op[k] = v
    r = motor.vectorizar(datos, op)
    salida = Path(a.salida) if a.salida else Path(a.entrada).with_name(Path(a.entrada).stem + ".svg")
    por_sufijo = salida.suffix.lower().lstrip(".")
    fmt = (a.formato or (por_sufijo if por_sufijo in ("svg", "pdf", "dxf", "eps") else "svg")).lower()
    if fmt not in ("svg", "pdf", "dxf", "eps"):
        fmt = "svg"
    if salida.suffix.lower().lstrip(".") not in ("svg", "pdf", "dxf", "eps"):
        salida = salida.with_suffix("." + fmt)
    datos_out, mime = r.exportar(fmt)
    _escribir(salida, datos_out)
    res = {"ok": True, "comando": "vectorizar", "formato": fmt, "archivo": str(salida),
           "stats": r.stats(), "opciones": {k: v for k, v in r.opciones.__dict__.items()},
           "svg": r.svg() if fmt == "svg" else None}
    avisos = _avisos_opciones(op, motor.Opciones)
    if a.traza and r.opciones.modo != "silueta":
        avisos.append(f"--traza solo se usa en modo silueta; el modo {r.opciones.modo} elige su propio trazador")
    res["avisos"] = avisos
    return res


def cmd_pixel(a) -> dict:
    datos = _leer(a.entrada)
    op = _json_arg(a.opciones) or {}
    if a.px is not None:
        op["px"] = a.px
    if a.escala is not None:
        op["escala"] = a.escala
    if a.colores is not None:
        op["colores"] = a.colores
    if a.paleta:
        op["paleta"] = a.paleta
    if a.tolerancia is not None:
        op["tolerancia"] = a.tolerancia
    if a.quitar_fondo:
        op["quitar_fondo"] = True
    r = pixelart.vectorizar_pixel(datos, op)
    salida = Path(a.salida) if a.salida else Path(a.entrada).with_name(Path(a.entrada).stem + "_pixel.svg")
    if salida.suffix.lower() == ".png":
        _escribir(salida, r.png_rejilla())
    else:
        _escribir(salida.with_suffix(".svg"), r.svg())
        salida = salida.with_suffix(".svg")
    return {"ok": True, "comando": "pixel", "archivo": str(salida), "stats": r.stats(),
            "avisos": _avisos_opciones(op, pixelart.OpcionesPixel), "svg": r.svg()}


def cmd_piezas(a) -> dict:
    datos = _leer(a.entrada)
    op = _json_arg(a.opciones) or {}
    for k, v in (("modo", a.modo), ("min_area", a.min_area), ("min_px", a.min_px), ("max_piezas", a.max_piezas),
                 ("colores", a.colores), ("paleta", a.paleta), ("pivote", a.pivote), ("cerrar_px", a.cerrar_px),
                 ("escala", a.escala), ("colores_pieza", a.colores_pieza)):
        if v is not None and v != "":
            op[k] = v
    if a.resto is False:
        op["resto"] = False
    if a.sin_quitar_fondo:
        op["quitar_fondo"] = False
    defs = _json_arg(a.piezas, "piezas")
    if isinstance(defs, dict):
        op.update(defs.get("opciones") or {})
        defs = defs.get("piezas") or defs.get("definidas") or []
    m = piezas.vectorizar_piezas(datos, op, defs)
    avisos = m.avisos + _avisos_opciones(op, piezas.OpcionesPiezas)
    prefijo = Path(a.entrada).stem
    if a.salida and a.salida.lower().endswith(".zip"):
        zpath = Path(a.salida)
        _escribir(zpath, m.zip(prefijo))
        return {"ok": True, "comando": "piezas", "stats": m.stats(), "piezas": m._meta()["piezas"],
                "archivo": str(zpath), "avisos": avisos,
                "rig": m.rig() if a.incluir_rig else None}
    destino = Path(a.salida) if a.salida else Path(f"{prefijo}_rig")
    archivos = {}
    for ruta, datos_f in m.archivos(prefijo).items():
        archivos[ruta] = _escribir(destino / ruta, datos_f)
    res = {"ok": True, "comando": "piezas", "stats": m.stats(), "piezas": m._meta()["piezas"],
           "raices": m.raices(), "avisos": avisos, "directorio": str(destino), "archivos": archivos}
    if a.incluir_rig:
        res["rig"] = m.rig()
    return res


def cmd_animar(a) -> dict:
    entradas = [_leer(x) for x in a.entrada]
    hoja = None
    if a.hoja or a.filas or a.cols or a.celda:
        hoja = {"filas": a.filas or 0, "cols": a.cols or 0, "margen": a.margen or 0}
        if a.celda:
            w, h = str(a.celda).lower().split("x")
            hoja["celda"] = [int(w), int(h)]
        if a.fps_hoja:
            hoja["fps"] = a.fps_hoja
    frames, durs, info = pixelart.frames_desde_entrada(entradas, hoja)
    op = _json_arg(a.opciones) or {}
    for k, v in (("px", a.px), ("escala", a.escala), ("colores", a.colores), ("paleta", a.paleta),
                 ("tolerancia", a.tolerancia)):
        if v is not None and v != "":
            op[k] = v
    if a.quitar_fondo:
        op["quitar_fondo"] = True
    res_anim = pixelart.animar_sprites(frames, op, fps=a.fps or 8.0, duraciones=durs,
                                       alinear=a.alinear, columnas_hoja=a.columnas or None)
    destino = _escribir_dir(a.salida, Path(a.entrada[0]).stem + "_anim")
    archivos = {}
    archivos["hoja.png"] = _escribir(destino / "hoja.png", res_anim["sheet_png"])
    archivos["animacion.gif"] = _escribir(destino / "animacion.gif", res_anim["gif"])
    archivos["animacion.apng"] = _escribir(destino / "animacion.apng", res_anim["apng"])
    archivos["animacion.svg"] = _escribir(destino / "animacion.svg", res_anim["svg_animado"])
    for i, (svg, png) in enumerate(zip(res_anim["frames_svg"], res_anim["frames_png"])):
        archivos[f"frames/cuadro_{i:02d}.svg"] = _escribir(destino / "frames" / f"cuadro_{i:02d}.svg", svg)
        archivos[f"frames/cuadro_{i:02d}.png"] = _escribir(destino / "frames" / f"cuadro_{i:02d}.png", png)
    meta = {"ancho": res_anim["ancho"], "alto": res_anim["alto"], "px": res_anim["px"],
            "escala": res_anim["escala"], "fps": res_anim["fps"], "duraciones_ms": res_anim["duraciones_ms"],
            "paleta": res_anim["paleta"], "frames": res_anim["frames"], "sheet_meta": res_anim["sheet_meta"],
            "entrada": info}
    archivos["animacion.json"] = _escribir(destino / "animacion.json", json.dumps(meta, ensure_ascii=False, indent=2))
    return {"ok": True, "comando": "animar", **meta,
            "avisos": _avisos_opciones(op, pixelart.OpcionesPixel), "directorio": str(destino), "archivos": archivos}


def _modelo_rig(a) -> piezas.ModeloRig:
    if a.rig:
        if Path(str(a.rig)).exists() and not str(a.rig).lstrip().startswith("{"):
            return piezas.ModeloRig.desde_json(Path(a.rig).read_text(encoding="utf-8-sig"))
        rig = _json_arg(a.rig, "rig")
        if isinstance(rig, dict) and "piezas" in rig and "lienzo" in rig:
            return piezas.ModeloRig.desde_dict(rig)
        raise ValueError("--rig no es un rig.json válido.")
    if not a.imagen:
        raise ValueError("Indica --rig rig.json o --imagen personaje.png (con --piezas opcional).")
    datos = _leer(a.imagen)
    op = _json_arg(getattr(a, "opciones_piezas", None)) or {}
    if getattr(a, "modo", None):
        op["modo"] = a.modo
    defs = _json_arg(getattr(a, "piezas_def", None) or getattr(a, "piezas", None), "piezas")
    if isinstance(defs, dict):
        op.update(defs.get("opciones") or {})
        defs = defs.get("piezas") or defs.get("definidas") or []
    return piezas.vectorizar_piezas(datos, op, defs)


def cmd_animar_rig(a) -> dict:
    modelo = _modelo_rig(a)
    anim = _json_arg(a.animacion, "animacion") if a.animacion else None
    if anim is None:
        anim = {"preset": a.preset or "respirar"}
        if a.duracion:
            anim["duracion"] = a.duracion
        if a.amplitud is not None:
            anim["amplitud"] = a.amplitud
    op = _json_arg(a.opciones) or {}
    for k, v in (("fps", a.fps), ("duracion", a.duracion if a.animacion else None), ("escala", a.escala),
                 ("fondo", a.fondo), ("interpolacion", a.interpolacion), ("columnas_hoja", a.columnas)):
        if v is not None and v != "":
            op[k] = v
    if a.nitido:
        op["nitido"] = True
    r = animacion.animar_rig(modelo, anim, op)
    destino = _escribir_dir(a.salida, Path(a.rig).stem + "_anim" if a.rig else "rig_anim")
    archivos = {}
    archivos["animacion.gif"] = _escribir(destino / "animacion.gif", r["gif"])
    archivos["animacion.apng"] = _escribir(destino / "animacion.apng", r["apng"])
    archivos["hoja.png"] = _escribir(destino / "hoja.png", r["sheet_png"])
    if r.get("svg_animado"):
        archivos["animacion.svg"] = _escribir(destino / "animacion.svg", r["svg_animado"])
    for i, (svg, png) in enumerate(zip(r["svg_frames"], r["frames_png"])):
        archivos[f"frames/cuadro_{i:02d}.svg"] = _escribir(destino / "frames" / f"cuadro_{i:02d}.svg", svg)
        archivos[f"frames/cuadro_{i:02d}.png"] = _escribir(destino / "frames" / f"cuadro_{i:02d}.png", png)
    meta = {"ancho": r["ancho"], "alto": r["alto"], "lienzo_w": r["lienzo_w"], "lienzo_h": r["lienzo_h"],
            "cuadros": r["cuadros"], "fps": r["fps"], "duracion": r["duracion"],
            "duraciones_ms": r["duraciones_ms"], "escala": r["escala"], "preset": r["preset"],
            "poses": r["poses"], "sheet_meta": r["sheet_meta"], "animacion": anim}
    archivos["animacion.json"] = _escribir(destino / "animacion.json", json.dumps(meta, ensure_ascii=False, indent=2))
    return {"ok": True, "comando": "animar-rig", **meta, "segundos": r["segundos"],
            "avisos": _avisos_opciones(op, animacion.OpcionesAnim),
            "directorio": str(destino), "archivos": archivos}


def cmd_modelo3d(a) -> dict:
    modelo = _modelo_rig(a)
    op = _json_arg(a.opciones) or {}
    fmt = (a.formato or "glb").lower()
    op["formato"] = fmt
    for k, v in (("profundidad", a.profundidad), ("escala", a.escala), ("simplificar", a.simplificar)):
        if v is not None:
            op[k] = v
    if a.sin_pivotes:
        op["pivotes"] = False
    if a.sin_colores:
        op["colores"] = False
    r = modelo3d.modelo_3d(modelo, op)
    salida = Path(a.salida) if a.salida else Path(f"modelo.{r['formato']}")
    _escribir(salida, r["bytes"])
    return {"ok": True, "comando": "modelo3d", "formato": r["formato"], "archivo": str(salida),
            "avisos": _avisos_opciones(op, modelo3d.Opciones3D), "stats": r["stats"]}


def cmd_posar(a) -> dict:
    modelo = _modelo_rig(a)
    pose_arg = a.pose
    if isinstance(pose_arg, str) and not pose_arg.lstrip().startswith(("{", "[")) and not Path(pose_arg).exists():
        pose_file = RAIZ / "poses" / (pose_arg + ("" if pose_arg.lower().endswith(".json") else ".json"))
        if pose_file.exists():
            pose_arg = str(pose_file)
    pose = _json_arg(pose_arg, "pose") or {}
    r = animacion.posar_rig(modelo, pose, a.alto)
    destino = Path(a.salida) if a.salida else Path("figura")
    if destino.suffix.lower() in (".svg", ".png"):
        base = destino.with_suffix("")
    else:
        base = destino
    svg_path = _escribir(base.with_suffix(".svg"), r["svg"])
    png_path = _escribir(base.with_suffix(".png"), r["png"])
    return {"ok": True, "comando": "posar", "ancho": r["ancho"], "alto": r["alto"],
            "piezas": r["piezas"], "pose": r["pose"], "archivos": {"svg": svg_path, "png": png_path},
            "svg": r["svg"] if a.devolver_svg else None}


def cmd_actualizar_rig(a) -> dict:
    modelo = _modelo_rig(a)
    definidas = _json_arg(a.piezas_editar, "piezas")
    opciones = _json_arg(a.opciones, "opciones") or {}
    if isinstance(definidas, dict):
        opciones = {**(definidas.get("opciones") or {}), **opciones}
        definidas = definidas.get("piezas") or definidas.get("editar") or []
    actualizado = piezas.actualizar_piezas(_leer(a.imagen), modelo, definidas, opciones)
    destino = _escribir_dir(a.salida, "rig_actualizado")
    archivos = {}
    for ruta, datos in actualizado.archivos("rig").items():
        archivos[ruta] = _escribir(destino / ruta, datos)
    return {"ok": True, "comando": "actualizar-rig", "actualizadas": [
                str(d.get("id") or d.get("nombre")) for d in definidas],
            "stats": actualizado.stats(),
            "avisos": actualizado.avisos + _avisos_opciones(opciones, piezas.OpcionesPiezas),
            "directorio": str(destino), "archivos": archivos, "rig": actualizado.rig()}


def cmd_depixelar(a) -> dict:
    opciones = _json_arg(a.opciones) or {}
    if a.alto is None:
        opciones.setdefault("alto", 2000)
    else:
        opciones["alto"] = a.alto
    r = creativo.depixelar(_leer(a.entrada), opciones)
    svg_path = Path(a.salida) if a.salida else Path(a.entrada).with_suffix(".svg")
    if svg_path.suffix.lower() != ".svg":
        svg_path = svg_path.with_suffix(".svg")
    png_path = Path(a.png) if a.png else svg_path.with_suffix(".png")
    return {"ok": True, "comando": "depixelar", "archivo_svg": _escribir(svg_path, r["svg"]),
            "archivo_png": _escribir(png_path, r["png"]), "ancho": r["ancho"], "alto": r["alto"],
            "px": r["px"], "rejilla": r["rejilla"], "paleta": r["paleta"], "metodo": r["metodo"]}


def cmd_hoja_poses(a) -> dict:
    salida = Path(a.salida) if a.salida else Path(Path(a.entrada).stem + "_poses")
    r = creativo.hoja_poses(_leer(a.entrada), salida, _json_arg(a.opciones) or {})
    return {"ok": True, "comando": "hoja-poses", **r}


def cmd_componer(a) -> dict:
    escena = _json_arg(a.escena, "escena")
    if not isinstance(escena, dict):
        raise ValueError("--escena debe ser un objeto JSON o ruta a un archivo JSON.")
    r = creativo.componer(escena, a.alto)
    base = Path(a.salida) if a.salida else Path("escena")
    if base.suffix.lower() in (".svg", ".png"):
        base = base.with_suffix("")
    return {"ok": True, "comando": "componer", "archivos": {
        "svg": _escribir(base.with_suffix(".svg"), r["svg"]),
        "png": _escribir(base.with_suffix(".png"), r["png"])},
        "ancho": r["ancho"], "alto": r["alto"], "elementos": r["elementos"]}


def cmd_estilo(a) -> dict:
    svg = Path(a.entrada).read_text(encoding="utf-8-sig")
    op = _json_arg(a.opciones) or {}
    if a.colores is not None:
        op["colores"] = a.colores
    if a.tonos is not None:
        op["tonos"] = a.tonos
    if a.paleta:
        op["paleta"] = a.paleta
    r = creativo.estilo_svg(svg, a.estilo, op)
    base = Path(a.salida) if a.salida else Path(a.entrada).with_name(Path(a.entrada).stem + "_" + a.estilo + ".svg")
    if base.suffix.lower() == ".png":
        base = base.with_suffix(".svg")
    return {"ok": True, "comando": "estilo", "estilo": r["estilo"],
            "archivos": {"svg": _escribir(base, r["svg"]), "png": _escribir(base.with_suffix(".png"), r["png"])},
            "ancho": r["ancho"], "alto": r["alto"], "paleta": r.get("paleta")}


def cmd_accesorio(a) -> dict:
    svg = creativo.accesorio_svg(a.tipo, a.color)
    base = Path(a.salida) if a.salida else Path(a.tipo + ".svg")
    if base.suffix.lower() == ".png":
        base = base.with_suffix(".svg")
    _, _, vb = creativo._svg_dim(svg)
    png = creativo._render_svg(svg, int(vb[2] * a.escala), int(vb[3] * a.escala))
    return {"ok": True, "comando": "accesorio", "tipo": a.tipo,
            "archivos": {"svg": _escribir(base, svg), "png": _escribir(base.with_suffix(".png"), png)}}


def cmd_plantilla(a) -> dict:
    if a.listar:
        return {"ok": True, "comando": "plantilla", "plantillas": plantillas.listar_plantillas()}
    if not a.nombre:
        raise ValueError("Indica --nombre <plantilla> o usa --listar.")
    pose = _json_arg(a.pose, "pose") if (a.pose and a.pose.strip()[:1] in "{[") else a.pose
    expresion = _json_arg(a.expresion, "expresion") if (a.expresion and a.expresion.strip()[:1] in "{[") else a.expresion
    paleta = _json_arg(a.paleta, "paleta") if (a.paleta and a.paleta.strip()[:1] == "{") else a.paleta
    accesorios = _json_arg(a.accesorios, "accesorios") if a.accesorios else None
    r = plantillas.render_plantilla(
        a.nombre, paleta=paleta, pose=pose, expresion=expresion,
        accesorios=accesorios, alto=a.alto, fondo=a.fondo or "",
    )
    archivos = {}
    if a.salida:
        dest = Path(a.salida)
        if dest.suffix.lower() in (".svg", ".png", ".json"):
            base = dest.with_suffix("")
        else:
            dest.mkdir(parents=True, exist_ok=True)
            n = Path(a.nombre)                       # --nombre también acepta la ruta de un .py o .json
            base = dest / (n.stem if n.suffix.lower() in (".py", ".json") else n.name)
        archivos["svg"] = _escribir(base.with_name(base.name + ".svg"), r["svg"])
        archivos["png"] = _escribir(base.with_name(base.name + ".png"), r["png"])
        if a.exportar_rig:
            archivos["rig_json"] = _escribir(base.with_name(base.name + "_rig.json"), r["modelo"].rig_json())
    res = {
        "ok": True, "comando": "plantilla", "plantilla": r["modelo"].plantilla,
        "ancho": r["ancho"], "alto": r["alto"], "anclas": r["anclas"],
        "poses_disponibles": sorted((r["meta"].get("poses") or {}).keys()),
        "expresiones_disponibles": sorted((r["meta"].get("expresiones") or {}).keys()),
        "paletas_disponibles": sorted((r["meta"].get("paletas") or {}).keys()),
        "archivos": archivos,
    }
    if a.devolver_svg:
        res["svg"] = r["svg"]
    return res


def cmd_sprites8bit(a) -> dict:
    paleta_p = _json_arg(a.paleta_plantilla, "paleta-plantilla") if (a.paleta_plantilla and a.paleta_plantilla.strip()[:1] == "{") else a.paleta_plantilla
    if a.hoja or a.preset:
        poses_l = [x.strip() for x in a.poses.split(",") if x.strip()] if a.poses else None
        hoja = sprites8bit.generar_hoja_8bit(
            a.plantilla, poses=poses_l, preset_anim=a.preset,
            paleta_plantilla=paleta_p, paleta_8bit=a.paleta_8bit or sprites8bit.paleta_de_plantilla(a.plantilla),
            alto_px=a.alto_px, ancho_px=a.ancho_px, escala=a.escala,
            contorno=not a.sin_contorno, dither=a.dither, fps=a.fps,
            columnas=a.columnas, metodo=a.metodo, numero_jersey=a.numero or "",
        )
        dest = _escribir_dir(a.salida, f"sprites8bit_{a.plantilla}")
        archivos = {
            "hoja_png": _escribir(dest / "hoja.png", hoja["hoja_png"]),
            "hoja_nativa_png": _escribir(dest / "hoja_nativa.png", hoja["hoja_nativa_png"]),
            "hoja_json": _escribir(dest / "hoja.json", hoja["hoja_json"]),
            "gif": _escribir(dest / "animacion.gif", hoja["gif"]),
            "apng": _escribir(dest / "animacion.apng", hoja["apng"]),
        }
        return {"ok": True, "comando": "sprites8bit", "modo": "hoja", "archivos": archivos, "meta": hoja["meta"]}

    pose = _json_arg(a.pose, "pose") if (a.pose and a.pose.strip()[:1] in "{[") else a.pose
    expresion = _json_arg(a.expresion, "expresion") if (a.expresion and a.expresion.strip()[:1] in "{[") else a.expresion
    accesorios = _json_arg(a.accesorios, "accesorios") if a.accesorios else None
    sp = sprites8bit.plantilla_a_8bit(
        a.plantilla, pose=pose, expresion=expresion, paleta_plantilla=paleta_p,
        accesorios=accesorios, alto_px=a.alto_px, ancho_px=a.ancho_px,
        paleta_8bit=a.paleta_8bit or sprites8bit.paleta_de_plantilla(a.plantilla), escala=a.escala, contorno=not a.sin_contorno,
        dither=a.dither, metodo=a.metodo, numero_jersey=a.numero or "",
    )
    archivos = {}
    if a.salida:
        base = Path(a.salida)
        if base.suffix.lower() in (".png", ".svg"):
            base = base.with_suffix("")
        archivos["png"] = _escribir(base.with_suffix(".png"), sp["png"])
        archivos["png_nativo"] = _escribir(base.with_name(base.name + "_nativo.png"), sp["png_nativo"])
        archivos["svg"] = _escribir(base.with_suffix(".svg"), sp["svg"])
    return {
        "ok": True, "comando": "sprites8bit", "modo": "sprite",
        "ancho_px": sp["ancho_px"], "alto_px": sp["alto_px"],
        "ancho": sp["ancho"], "alto": sp["alto"],
        "paleta": sp["paleta"], "colores_total": sp["colores_total"],
        "metodo": sp["metodo"], "archivos": archivos,
    }


def cmd_movimiento(a) -> dict:
    if a.modo:                       # modo anterior: rig frontal de flag
        a.accion = a.modo
        return __import__("movimiento_cli").ejecutar(a)
    from vectorizador import coreografia, personajes_sprites
    de_sprites = personajes_sprites.buscar(a.personaje)
    if de_sprites:                   # cuadros ya dibujados: no usa la biblioteca ni las opciones de dibujo
        if a.listar:
            return {"ok": True, "comando": "movimiento", "personaje": de_sprites.id,
                    "movimientos": personajes_sprites.ficha_publica(de_sprites)["movimientos"]}
        if a.claves or a.secuencia or not a.accion:
            raise ValueError(f"{de_sprites.nombre} es de sprites: usa --accion con {', '.join(de_sprites.movimientos)} o todas.")
        res = personajes_sprites.generar(de_sprites, list(de_sprites.movimientos) if a.accion.strip() == "todas"
                                         else [x.strip() for x in a.accion.split(",") if x.strip()], a.salida)
        res["salidas"] = [str(Path(res["salida"]) / m["nombre"]) for m in res["movimientos"]]
        return res
    if a.listar:
        return {"ok": True, "comando": "movimiento", "movimientos": coreografia.listar(), "alias": coreografia.ALIAS,
                "interpolaciones": list(coreografia.INTERPOLACIONES), "personajes": [*coreografia.PERSONAJES, *personajes_sprites.disponibles(coreografia.PERSONAJES)[0]]}
    claves = a.claves
    if a.secuencia:
        partes = [x.strip() for x in a.secuencia.split(",") if x.strip()]
        claves = {"nombre": a.nombre or "_".join(partes), "secuencia": partes}
    acciones = None
    if a.accion:
        acciones = ([m for m in coreografia.MOVIMIENTOS] + list(coreografia.SECUENCIAS) if a.accion.strip() == "todas"
                    else [x.strip() for x in a.accion.split(",") if x.strip()])
    res = coreografia.generar(acciones=acciones, claves=claves, salida=a.salida,
                              personaje=a.personaje, escala=a.escala, con_8bit=not a.sin_8bit,
                              interpolacion=a.interpolacion, alto_px=a.alto_px, paleta_8bit=a.paleta_8bit)
    res["salidas"] = [str(Path(res["salida"]) / m["nombre"]) for m in res["movimientos"]]
    return res


def cmd_personaje(a) -> dict:
    from vectorizador import coreografia, personajes, personajes_sprites
    de_sprites, rotos = personajes_sprites.disponibles(coreografia.PERSONAJES)
    if a.revisar in de_sprites:
        r = personajes_sprites.ficha_publica(de_sprites[a.revisar])
        if not a.json:
            print(f"  {r['nombre']}: listo. Movimientos: {', '.join(de_sprites[a.revisar].movimientos)}")
        return {"ok": True, "comando": "personaje", "listo": True, **r}
    if a.revisar:
        r = personajes.revisar_plantilla(a.revisar)
        if r["faltas"]:
            error = f"{r['plantilla']} no se puede animar todavía:\n  - " + "\n  - ".join(r["faltas"])
            if not a.json:
                raise ValueError(error)
            return {"ok": False, "comando": "personaje", "listo": False, "error": error, **r}
        if not a.json:
            print(f"  {r['nombre']}: listo para animar.")
        return {"ok": True, "comando": "personaje", "listo": True, **r}
    lista = [{"id": p.id, "nombre": p.nombre, "plantilla": p.plantilla, "numero": p.numero, "lienzo": p.lienzo}
             for p in coreografia.PERSONAJES.values()]
    lista += [{"id": p.id, "nombre": p.nombre, "plantilla": p.origen, "numero": p.numero, "lienzo": p.celda, "tipo": "sprites"}
              for p in de_sprites.values()]
    con_error = {**coreografia.PERSONAJES_CON_ERROR, **rotos}
    if not a.json:
        print("\n".join([*(f"  {p['id']:12} {p['nombre']}" for p in lista),
                         *(f"  ERROR en {n}: {e}" for n, e in con_error.items())]))
    return {"ok": True, "comando": "personaje", "personajes": lista, "con_error": con_error}


def esquema() -> dict:
    from dataclasses import asdict
    return {
        "version": __version__,
        "descripcion": "Animavector local: SVG suave, plantillas vectoriales ilustradas con rig sin costuras e IK, sprites 8 bits (GBA/GameBoy/PICO-8), poses cut-out, depixelizado, estilos y referencias de video (cuadros, recorte de atletas, SVG, hoja y GIF).",
        "comandos": {
            "vectorizar": {"entrada": "-i imagen", "salida": "-o archivo", "formatos": ["svg", "pdf", "dxf", "eps"],
                           "opciones": asdict(motor.Opciones()), "presets": list(motor.PRESETS.keys())},
            "pixel": {"entrada": "-i imagen pixel art", "salida": "-o .svg|.png", "opciones": asdict(pixelart.OpcionesPixel())},
            "piezas": {"entrada": "-i imagen", "salida": "-o dir|.zip", "opciones": asdict(piezas.OpcionesPiezas()),
                       "definicion_pieza": {
                           "id": "slug único", "nombre": "texto", "padre": "id del padre o null",
                           "z": "entero; mayor z reclama píxeles primero", "pivote": "[x, y] en px de la imagen",
                           "region": {"tipo": "caja|poligono|elipse|punto|mascara|todo|componente",
                                      "caja": "[x0,y0,x1,y1]", "x": "opcional", "y": "opcional", "ancho": "opcional", "alto": "opcional",
                                      "puntos": "[[x,y],...] para poligono", "cx": "opcional", "cy": "opcional", "rx": "opcional", "ry": "opcional",
                                      "indice": "para componente", "png": "base64 para mascara"},
                           "color": "#hex opcional para filtrar", "tolerancia": 40,
                           "articulacion": {"radio": "px; tapa de unión en el pivote", "color": "#hex"},
                           "variantes": {"nombre": "lista de capas SVG o región alternativa"},
                           "n_colores": "colores por pieza (opcional)"},
                       "salidas": ["<prefijo>_rig.svg", "rig.json", "preview_rig.png", "capas/<id>.svg"]},
            "animar": {"entrada": "-i img1 img2 ... (o -i hoja.png --hoja [--filas N --cols N] [--celda WxH])",
                       "salida": "-o dir", "opciones": asdict(pixelart.OpcionesPixel()),
                       "parametros": ["--fps", "--alinear centro|pies", "--columnas N"],
                       "salidas": ["hoja.png", "animacion.gif", "animacion.apng", "animacion.svg", "frames/cuadro_NN.svg", "frames/cuadro_NN.png", "animacion.json"]},
            "animar-rig": {"entrada": "--rig rig.json | --imagen img [--piezas defs.json]",
                           "animacion": {"preset": list(animacion.PRESETS),
                                         "keyframes": [{"t": 0.0, "piezas": {"brazo-izq": {"rot": -30, "dx": 0, "dy": 0, "sx": 1, "sy": 1, "escala": 1}}}]},
                           "opciones": asdict(animacion.OpcionesAnim()),
                           "salidas": ["animacion.gif", "animacion.apng", "hoja.png", "animacion.svg", "animacion.json", "frames/"]},
            "modelo3d": {"entrada": "--rig rig.json | --imagen img [--piezas defs.json]",
                         "opciones": asdict(modelo3d.Opciones3D()), "formatos": ["glb", "obj", "stl"]},
            "posar": {"entrada": "--rig rig.json --pose pose.json", "alto": "2000 por defecto", "salidas": ["figura.svg", "figura.png"]},
            "actualizar-rig": {"entrada": "--rig rig.json --imagen fuente.png --piezas JSON", "edicion": "Revectoriza solo las piezas listadas; conserva las demás capas SVG y la jerarquía.", "salidas": ["rig.json", "rig_rig.svg", "preview_rig.png", "capas/<id>.svg"]},
            "depixelar": {"entrada": "-i hoja.jpg", "salidas": ["figura.svg", "figura.png"], "opciones": ["px", "colores", "paleta", "tolerancia", "alto"]},
            "hoja-poses": {"entrada": "-i hoja.jpg (layout mixto 5x3)", "salida": "directorio con poses PNG transparentes"},
            "componer": {"entrada": "--escena escena.json", "fuentes": ["svg", "png", "{rig,pose}", "{accesorio}"],
                         "posicion": {"x": "destino horizontal en px", "y": "destino vertical en px", "anclar": "si true, x/y colocan el punto de ancla de la fuente", "ancla_fuente": "[x,y] opcional para SVG propio", "recorte": "[x0,y0,x1,y1] en coordenadas del SVG"},
                         "salidas": ["escena.svg", "escena.png"]},
            "accesorio": {"tipos": ["megafono", "gorra", "mascara", "podio", "balon", "cinta", "sillon", "confeti"], "paleta": creativo.PALETA_WF},
            "estilo": {"entrada": "-i figura.svg", "tipos": ["posterizar", "icono", "grabado", "paleta"]},
            "plantilla": {"entrada": "--listar | --nombre <plantilla> [--paleta] [--pose] [--expresion] [--accesorios JSON]",
                          "disponibles": [p.get("nombre") for p in plantillas.listar_plantillas()],
                          "salidas": ["<nombre>.svg", "<nombre>.png", "<nombre>_rig.json"]},
            "flag": {"entrada": "flag entrenar|ajustar|replicar|generar|biblioteca", "config": "config/whitefoxies_flag.json", "salidas": ["pose.json", "hoja.png", "animacion.gif"]},
            "sprites8bit": {"entrada": "--plantilla <nombre> [--hoja|--preset] [--alto-px 64] [--paleta-8bit wf|gameboy|pico8|nes|cga|plantilla]",
                            "paletas": sorted(sprites8bit.PALETAS_8BIT.keys()) + ["plantilla"],
                            "salidas": ["hoja.png", "hoja_nativa.png", "hoja.json", "animacion.gif", "animacion.apng"]},
            "video": {"entrada": "video info|descargar|tomas|referencia|biblioteca",
                      "opciones": asdict(video.OpcionesVideo()),
                      "salidas": ["cuadros/*.png", "svg/*.svg", "hoja.png", "animacion.gif", "atlas.json", "referencia.json", "LEEME.md"],
                      "manifiesto": "referencias/manifiesto.json: {videos:{id:{url,titulo}}, referencias:[{nombre,categoria,video,inicio,fin,tags,notas,opciones}]}",
                      "recorte": "YOLO11n (ultralytics, modelos/yolo11n.pt) encuadra las personas mas grandes en un lienzo cuadrado comun; sin el, usa cuadros completos"},
            "personaje": {"entrada": "[--revisar <id|plantilla|ruta.py>]",
                          "salida": "sin opciones, los personajes; con --revisar, 'faltas' (impiden animarlo), 'avisos' y 'medidas'",
                          "crear": "copia plantillas/robot_ejemplo.py: basta FICHA = {'id', 'nombre'}; las medidas salen del rig"},
            "movimiento": {"entrada": "--accion <nombre[,nombre]|todas> | --claves archivo.json | --secuencia a,b,c "
                                      "[--personaje kitzu|robot|…] [--interpolacion pchip] [--sin-8bit] [--alto-px 64] [--paleta-8bit wf]",
                           "biblioteca": "py cli.py movimiento --listar --json (esquives, correr, saltar, lanzar, atrapar, "
                                         "jump_ball, quitar_bandera, celebrar, reposo, caminar, trotar y jugadas)",
                           "claves_json": {"nombre": "mi_mov", "cuadros": "opcional", "fps": 12, "bucle": False,
                                           "claves": [{"t": 0.0, "cy": 20, "brazos": "cuna", "ex": "determinada"},
                                                      {"trote": {"t0": 0.2, "n": 2, "T": 0.25, "lleva": "der"}},
                                                      {"paso": {"lado": "izq", "t_a": 0.8, "t_b": 1.0, "x_ant": 266, "x_nuevo": 240}},
                                                      {"usar": "mov_spin", "desde": 1.2}],
                                           "secuencia": ["correr_balon", {"usar": "trotar", "repetir": 2}, "celebrar"]},
                           "salidas": ["<accion>/cuadros/*.png", "<accion>/svg/*.svg", "<accion>/hoja.png", "<accion>/animacion.gif",
                                       "<accion>/animacion.apng", "<accion>/atlas.json", "<accion>/anim.json",
                                       "<accion>/8bit/{cuadros,hoja.png,hoja_nativa.png,hoja.json,animacion.gif,animacion.apng}",
                                       "<personaje>_rig.json", "indice.json"],
                           "modo_anterior": "py cli.py movimiento generar|seguir|inspeccionar --config ... --salida ..."},
        },
        "servidor": {"url": "http://127.0.0.1:8770", "endpoints": ["/api/info", "/api/vectorizar", "/api/autoajustar",
                                                                   "/api/pixel", "/api/animar", "/api/piezas",
                                                                   "/api/rig/animar", "/api/modelo3d",
                                                                   "/api/posar", "/api/rig/actualizar", "/api/depixelar", "/api/hoja-poses", "/api/componer", "/api/estilo",
                                                                   "/api/exportar", "/api/hoja", "/api/zip"]},
        "mcp": {"comando": "py mcp_servidor.py", "transporte": "stdio (JSON-RPC 2.0)"},
    }


# ------------------------------------------------------------------ parser
def construir_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="vectorizador", description="Animavector local: SVG, pixel art, rig, animación y 3D.",
                                 epilog="Guía completa para IA: GUIA_IA.md (junto a este archivo). "
                                        "El contrato JSON de opciones y formatos se consulta con el subcomando `esquema`.")
    ap.add_argument("--json", dest="json", action="store_true", help="salida JSON (para IA)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    def add_json(p):
        p.add_argument("--json", dest="json", action="store_true", help="salida JSON")

    # vectorizar
    p = sub.add_parser("vectorizar", help="imagen -> SVG/PDF/DXF/EPS")
    p.add_argument("-i", "--entrada", required=True)
    p.add_argument("-o", "--salida")
    p.add_argument("--formato", choices=["svg", "pdf", "dxf", "eps"])
    p.add_argument("--preset", choices=list(motor.PRESETS))
    p.add_argument("--opciones", help="JSON o archivo con opciones del motor")
    p.add_argument("--colores", type=int)
    p.add_argument("--escala", type=int)
    p.add_argument("--modo", choices=motor.MODOS)
    p.add_argument("--traza", choices=["potrace", "vtracer"], help="trazador del modo silueta (opción `motor`)")
    p.add_argument("--detalle-min", type=int, dest="detalle_min")
    p.add_argument("--suavizado", type=float)
    add_json(p)
    p.set_defaults(func=cmd_vectorizar)

    # pixel
    p = sub.add_parser("pixel", help="pixel art -> SVG rectilíneo (escalable)")
    p.add_argument("-i", "--entrada", required=True)
    p.add_argument("-o", "--salida")
    p.add_argument("--px", type=int, help="tamaño del píxel art en px de la imagen (0 = detectar)")
    p.add_argument("--escala", type=int)
    p.add_argument("--colores", type=int)
    p.add_argument("--paleta")
    p.add_argument("--tolerancia", type=int)
    p.add_argument("--quitar-fondo", action="store_true")
    p.add_argument("--opciones")
    add_json(p)
    p.set_defaults(func=cmd_pixel)

    # piezas
    p = sub.add_parser("piezas", help="imagen -> piezas cut-out + rig.json + capas SVG")
    p.add_argument("-i", "--entrada", required=True)
    p.add_argument("-o", "--salida", help="directorio de salida o archivo .zip")
    p.add_argument("--piezas", help="JSON o archivo con lista de piezas definidas")
    p.add_argument("--opciones", help="JSON con OpcionesPiezas")
    p.add_argument("--modo", choices=["auto", "componentes", "colores"])
    p.add_argument("--min-area", type=float, dest="min_area")
    p.add_argument("--min-px", type=int, dest="min_px")
    p.add_argument("--max-piezas", type=int, dest="max_piezas")
    p.add_argument("--colores", type=int)
    p.add_argument("--colores-pieza", type=int, dest="colores_pieza")
    p.add_argument("--paleta")
    p.add_argument("--pivote", choices=["centro", "centroide", "inferior"])
    p.add_argument("--cerrar-px", type=int, dest="cerrar_px")
    p.add_argument("--escala", type=int)
    p.add_argument("--sin-resto", dest="resto", action="store_false", default=None)
    p.add_argument("--sin-quitar-fondo", action="store_true", dest="sin_quitar_fondo")
    p.add_argument("--incluir-rig", action="store_true", help="incluye rig.json completo en la respuesta")
    add_json(p)
    p.set_defaults(func=cmd_piezas)

    # animar (sprites)
    p = sub.add_parser("animar", help="frames/GIF/hoja -> sprites pixel animados (GIF, APNG, hoja, SVG)")
    p.add_argument("-i", "--entrada", nargs="+", required=True, help="una o varias imágenes/GIF (o una hoja)")
    p.add_argument("-o", "--salida", help="directorio de salida")
    p.add_argument("--hoja", action="store_true", help="tratar la imagen como hoja de sprites")
    p.add_argument("--filas", type=int)
    p.add_argument("--cols", type=int)
    p.add_argument("--celda", help="WxH en px")
    p.add_argument("--margen", type=int)
    p.add_argument("--fps-hoja", type=float, dest="fps_hoja")
    p.add_argument("--fps", type=float)
    p.add_argument("--px", type=int)
    p.add_argument("--escala", type=int)
    p.add_argument("--colores", type=int)
    p.add_argument("--paleta")
    p.add_argument("--tolerancia", type=int)
    p.add_argument("--quitar-fondo", action="store_true")
    p.add_argument("--alinear", choices=["centro", "pies"], default="centro")
    p.add_argument("--columnas", type=int, help="columnas de la hoja de salida")
    p.add_argument("--opciones")
    add_json(p)
    p.set_defaults(func=cmd_animar)

    # animar-rig
    p = sub.add_parser("animar-rig", help="rig de piezas + keyframes/preset -> animación")
    p.add_argument("--rig", help="rig.json o su JSON en línea")
    p.add_argument("--imagen", help="imagen para generar el rig al vuelo")
    p.add_argument("--piezas", dest="piezas_def", help="definición JSON de piezas (con --imagen)")
    p.add_argument("--opciones-piezas", dest="opciones_piezas", help="JSON OpcionesPiezas (con --imagen)")
    p.add_argument("--modo", choices=["auto", "componentes", "colores"])
    p.add_argument("--animacion", help="JSON o archivo {'duracion','fps','keyframes'|'preset'}")
    p.add_argument("--preset", help="|".join(animacion.PRESETS))
    p.add_argument("--amplitud", type=float)
    p.add_argument("--duracion", type=float)
    p.add_argument("--fps", type=float)
    p.add_argument("--escala", type=float)
    p.add_argument("--fondo", help="'' transparente o #rrggbb")
    p.add_argument("--interpolacion", choices=["suave", "lineal"])
    p.add_argument("--nitido", action="store_true")
    p.add_argument("--columnas", type=int)
    p.add_argument("--opciones", help="JSON con OpcionesAnim")
    p.add_argument("-o", "--salida", help="directorio de salida")
    add_json(p)
    p.set_defaults(func=cmd_animar_rig)

    # modelo3d
    p = sub.add_parser("modelo3d", help="rig de piezas -> modelo 3D liviano (GLB/OBJ/STL)")
    p.add_argument("--rig")
    p.add_argument("--imagen")
    p.add_argument("--piezas", dest="piezas_def")
    p.add_argument("--opciones-piezas", dest="opciones_piezas")
    p.add_argument("--modo", choices=["auto", "componentes", "colores"])
    p.add_argument("--formato", default="glb", choices=["glb", "obj", "stl"])
    p.add_argument("--profundidad", type=float, help="fracción del lado mayor (0.12 por defecto)")
    p.add_argument("--escala", type=float)
    p.add_argument("--simplificar", type=float)
    p.add_argument("--sin-pivotes", action="store_true")
    p.add_argument("--sin-colores", action="store_true")
    p.add_argument("--opciones")
    p.add_argument("-o", "--salida")
    add_json(p)
    p.set_defaults(func=cmd_modelo3d)

    # posar
    p = sub.add_parser("posar", help="rig + pose -> figura SVG y PNG transparente")
    p.add_argument("--rig", help="rig.json o JSON en línea")
    p.add_argument("--imagen", help="imagen para generar rig al vuelo")
    p.add_argument("--piezas", dest="piezas_def", help="definición JSON de piezas")
    p.add_argument("--opciones-piezas", dest="opciones_piezas")
    p.add_argument("--modo", choices=["auto", "componentes", "colores"])
    p.add_argument("--pose", required=True, help="JSON o archivo con pose/keyframes")
    p.add_argument("--alto", type=int, default=2000)
    p.add_argument("-o", "--salida", help="prefijo o archivo SVG/PNG")
    p.add_argument("--devolver-svg", action="store_true")
    add_json(p)
    p.set_defaults(func=cmd_posar)

    # actualizar rig: reemplaza geometría solo de piezas elegidas
    p = sub.add_parser("actualizar-rig", help="revectoriza piezas elegidas y conserva las demás capas SVG del rig")
    p.add_argument("--rig", required=True, help="rig.json existente")
    p.add_argument("--imagen", required=True, help="imagen fuente de las piezas actualizadas")
    p.add_argument("--piezas", dest="piezas_editar", required=True,
                   help="JSON/archivo con piezas seleccionadas y sus regiones nuevas")
    p.add_argument("--opciones", help="JSON OpcionesPiezas para esas piezas")
    p.add_argument("-o", "--salida", help="directorio del rig actualizado")
    add_json(p)
    p.set_defaults(func=cmd_actualizar_rig)

    # depixelar
    p = sub.add_parser("depixelar", help="hoja pixel art/JPEG -> SVG suave con paleta plana")
    p.add_argument("-i", "--entrada", required=True)
    p.add_argument("-o", "--salida", help="SVG de salida")
    p.add_argument("--png", help="PNG transparente de salida")
    p.add_argument("--alto", type=int)
    p.add_argument("--opciones", help="JSON con px, colores, paleta, tolerancia, etc.")
    add_json(p)
    p.set_defaults(func=cmd_depixelar)

    # hoja-poses
    p = sub.add_parser("hoja-poses", help="hoja mixta de 15 sprites -> PNG transparentes")
    p.add_argument("-i", "--entrada", required=True)
    p.add_argument("-o", "--salida", help="directorio para poses")
    p.add_argument("--opciones", help="JSON opcional, p.ej. fondo_umbral")
    add_json(p)
    p.set_defaults(func=cmd_hoja_poses)

    # componer
    p = sub.add_parser("componer", help="compone SVG/PNG/rigs/accesorios en una figura")
    p.add_argument("--escena", required=True, help="JSON o archivo de escena")
    p.add_argument("-o", "--salida", help="prefijo para SVG/PNG")
    p.add_argument("--alto", type=int, default=2000)
    add_json(p)
    p.set_defaults(func=cmd_componer)

    # estilo
    p = sub.add_parser("estilo", help="acabado vectorial: posterizar, icono, grabado o paleta")
    p.add_argument("-i", "--entrada", required=True, help="SVG fuente")
    p.add_argument("--estilo", choices=["posterizar", "icono", "grabado", "paleta"], required=True)
    p.add_argument("-o", "--salida", help="SVG resultante")
    p.add_argument("--colores", type=int)
    p.add_argument("--tonos", type=int)
    p.add_argument("--paleta")
    p.add_argument("--opciones", help="JSON de estilo")
    add_json(p)
    p.set_defaults(func=cmd_estilo)

    # accesorio
    p = sub.add_parser("accesorio", help="genera accesorio SVG y PNG de la paleta")
    p.add_argument("--tipo", choices=["megafono", "gorra", "mascara", "podio", "balon", "cinta", "sillon", "confeti"], required=True)
    p.add_argument("--color")
    p.add_argument("--escala", type=int, default=4)
    p.add_argument("-o", "--salida")
    add_json(p)
    p.set_defaults(func=cmd_accesorio)

    # plantilla (dibujos procedurales con rig sin costuras, expresiones, skins y anclas)
    p = sub.add_parser("plantilla", help="renderiza una plantilla vectorial ilustrada (pose, expresión, skin, accesorios anclados)")
    p.add_argument("--listar", action="store_true", help="lista las plantillas disponibles en plantillas/")
    p.add_argument("--nombre", "-n", help="nombre de la plantilla (ej. kitzu_ilustrado) o ruta .py/.json")
    p.add_argument("--paleta", help="nombre de skin o JSON")
    p.add_argument("--pose", help="nombre de pose, archivo JSON o JSON en línea (acepta 'ik')")
    p.add_argument("--expresion", help="nombre de expresión o JSON")
    p.add_argument("--accesorios", help="JSON lista de accesorios [{tipo, ancla?, escala?, rot?}]")
    p.add_argument("--alto", type=int, default=2000)
    p.add_argument("--fondo", default="")
    p.add_argument("--exportar-rig", action="store_true")
    p.add_argument("--devolver-svg", action="store_true")
    p.add_argument("-o", "--salida")
    add_json(p)
    p.set_defaults(func=cmd_plantilla)

    # sprites8bit (puente plantilla/rig -> sprites y hojas 8 bits nítidas)
    p = sub.add_parser("sprites8bit", help="genera sprites y hojas 8 bits (GBA/GameBoy/PICO-8) desde una plantilla")
    p.add_argument("--plantilla", "-p", default="kitzu_ilustrado")
    p.add_argument("--hoja", action="store_true", help="genera hoja de sprites con escala común y atlas JSON")
    p.add_argument("--poses", help="poses separadas por coma para la hoja")
    p.add_argument("--preset", help="preset de animación para la hoja (caminar, correr, saltar, saludar, celebrar...)")
    p.add_argument("--pose", help="pose individual (modo sprite)")
    p.add_argument("--expresion")
    p.add_argument("--accesorios")
    p.add_argument("--paleta-plantilla", dest="paleta_plantilla")
    p.add_argument("--paleta-8bit", dest="paleta_8bit", help="por defecto, la del personaje")
    p.add_argument("--alto-px", dest="alto_px", type=int, default=64)
    p.add_argument("--ancho-px", dest="ancho_px", type=int)
    p.add_argument("--escala", type=int, default=6)
    p.add_argument("--dither", type=float, default=0.0)
    p.add_argument("--fps", type=int, default=8)
    p.add_argument("--columnas", type=int, default=0)
    p.add_argument("--metodo", choices=["box", "pixeloe"], default="box")
    p.add_argument("--numero", help="número de jersey en fuente 3x5 legible (ej. 23)")
    p.add_argument("--sin-contorno", action="store_true")
    p.add_argument("-o", "--salida")
    add_json(p)
    p.set_defaults(func=cmd_sprites8bit)

    p = sub.add_parser("personaje", help="lista los personajes que se pueden animar o revisa qué le falta a uno")
    p.add_argument("--revisar", help="id, plantilla o ruta .py/.json")
    add_json(p)
    p.set_defaults(func=cmd_personaje)

    # Movimientos del personaje (biblioteca o JSON) -> vectorial + 8 bits; y el modo frontal anterior
    p = sub.add_parser("movimiento", help="genera cualquier movimiento del personaje (biblioteca o JSON de claves) "
                                          "en vectorial y sprites 8 bits; generar|seguir|inspeccionar = rig frontal de flag")
    p.add_argument("modo", nargs="?", choices=["generar", "seguir", "inspeccionar"],
                   help="modo anterior del rig frontal de flag (movimiento_cli.py); sin él se usa la biblioteca")
    p.add_argument("--accion", help="acción(es) separadas por coma: correr, saltar, lanzar, atrapar, quitar_bandera, "
                                    "esquivar, celebrar, mov_spin, touchdown… o 'todas' (ver --listar)")
    p.add_argument("--claves", help="JSON (archivo o en línea) con claves/macros o 'secuencia'")
    p.add_argument("--secuencia", help="acciones encadenadas, p. ej. correr_balon,atrapar,celebrar")
    p.add_argument("--nombre", help="nombre de la carpeta de salida para --secuencia")
    p.add_argument("--personaje", help="por defecto, el del JSON de --claves o kitzu")
    p.add_argument("--interpolacion", help="pchip (por defecto) | lineal | suave | catmull | akima | neural")
    p.add_argument("--escala", type=float, default=0.5, help="escala de los PNG vectoriales (el lienzo de Kitzu mide 800x1080)")
    p.add_argument("--8bit", dest="ocho_bits", action="store_true", help="también sprites 8 bits (por defecto)")
    p.add_argument("--sin-8bit", dest="sin_8bit", action="store_true")
    p.add_argument("--alto-px", dest="alto_px", type=int, default=64)
    p.add_argument("--paleta-8bit", dest="paleta_8bit", help="por defecto, la del personaje")
    p.add_argument("--listar", action="store_true", help="lista la biblioteca, secuencias y alias")
    p.add_argument("--config")
    p.add_argument("--referencia")
    p.add_argument("--cada", type=int, default=1)
    p.add_argument("-o", "--salida")
    add_json(p)
    p.set_defaults(func=cmd_movimiento)
    # Poses de flag desde el rig original
    p = sub.add_parser("flag", help="entrena y usa el ajuste neuronal de poses de flag")
    p.add_argument("accion", choices=["entrenar", "ajustar", "replicar", "generar", "biblioteca"])
    p.add_argument("--config")
    p.add_argument("--salida")
    p.add_argument("--objetivo")
    p.add_argument("--pesos")
    p.add_argument("--pose", help="JSON de pose exportado por flag ajustar")
    p.add_argument("--secuencia", default="centro")
    p.add_argument("--cantidad", type=int, default=1800)
    p.add_argument("--epocas", type=int, default=100)
    p.add_argument("--pasos", type=int, default=3)
    p.add_argument("--referencia", action="store_true", help="normaliza una pose de fabrica transparente")
    p.add_argument("--balon-libre", action="store_true", help="separa y ubica el balon cafe de la referencia")
    add_json(p)
    p.set_defaults(func=lambda a: __import__("flag_cli").ejecutar(a))

    # Referencias de video para sprites y animacion
    p = sub.add_parser("video", help="video -> referencias: cortes, cuadros, recorte YOLO, SVG, hoja y GIF")
    p.add_argument("accion", choices=["info", "descargar", "tomas", "referencia", "biblioteca"])
    p.add_argument("--video")
    p.add_argument("--url")
    p.add_argument("--inicio", type=float, default=None)
    p.add_argument("--fin", type=float)
    p.add_argument("--fps", type=float)
    p.add_argument("--alto", type=int)
    p.add_argument("--umbral-escena", dest="umbral_escena", type=float)
    p.add_argument("--min-duracion", dest="min_duracion", type=float)
    p.add_argument("--personas", type=int)
    p.add_argument("--margen", type=float)
    p.add_argument("--lado", type=int)
    p.add_argument("--confianza", type=float)
    p.add_argument("--colores", type=int)
    p.add_argument("--aplanar", type=int)
    p.add_argument("--detalle-min", dest="detalle_min", type=int)
    p.add_argument("--vectorizar", choices=["todos", "clave", "ninguno"])
    p.add_argument("--clave", type=int)
    p.add_argument("--max-cuadros", dest="max_cuadros", type=int)
    p.add_argument("--sin-recorte", dest="sin_recorte", action="store_true")
    p.add_argument("--notas")
    p.add_argument("--tags")
    p.add_argument("--manifiesto")
    p.add_argument("--solo")
    p.add_argument("--forzar", action="store_true")
    p.add_argument("-o", "--salida")
    add_json(p)
    p.set_defaults(func=lambda a: __import__("video_cli").ejecutar(a))

    # esquema
    p = sub.add_parser("esquema", help="JSON con comandos, opciones y formatos")
    add_json(p)
    p.set_defaults(func=lambda a: esquema())
    return ap


def main(argv: list[str] | None = None) -> int:
    for flujo in (sys.stdout, sys.stderr):       # en Windows una tubería usa cp1252 y se cae con «→»
        if hasattr(flujo, "reconfigure"):
            flujo.reconfigure(encoding="utf-8")
    ap = construir_parser()
    a = ap.parse_args(argv)
    como_json = bool(getattr(a, "json", False))
    try:
        res = a.func(a)
    except Exception as e:
        if como_json:
            print(json.dumps({"ok": False, "error": str(e), "tipo": type(e).__name__}, ensure_ascii=False))
        else:
            print(f"Error: {e}", file=sys.stderr)
        return 1
    if a.cmd == "esquema":
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    bien = res.get("ok") is not False
    texto = "" if como_json else f"{'OK' if bien else 'CON ERRORES'} {a.cmd}"
    return _salir(res, como_json, texto) or int(not bien)


if __name__ == "__main__":
    sys.exit(main())
