"""Servidor MCP (stdio, JSON-RPC 2.0) del Animavector — sin dependencias extra.

Expone el vectorizador local (SVG suave, pixel art, piezas cut-out para rig, animación y modelo 3D)
a cualquier agente compatible con MCP. Uso desde un cliente MCP:

    {"command": "py", "args": ["C:/ruta/a/Animavector/mcp_servidor.py"]}

Herramientas: esquema, vectorizar, pixel_art, piezas_rig, animar_sprites, animar_rig, modelo_3d.
Las imágenes de entrada pueden ser ruta local, base64 o data URL.
"""
from __future__ import annotations

import base64
import io
import json
import sys
from dataclasses import asdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ))
from vectorizador import (__version__ as VERSION, animacion, creativo, limites, modelo3d, motor, piezas,  # noqa: E402
                          pixelart, plantillas, sprites8bit, video as video_mod)



# ------------------------------------------------------------------ entrada/salida
def _bytes_imagen(valor: str) -> bytes:
    s = str(valor or "").strip()
    if not s:
        raise ValueError("Imagen vacía.")
    if s.startswith("data:") and "," in s[:100]:
        return base64.b64decode(s.split(",", 1)[1])
    if s.startswith("b64:"):
        return base64.b64decode(s[4:])
    p = Path(s)
    if p.exists() and p.is_file():
        return p.read_bytes()
    try:
        return base64.b64decode(s, validate=True)
    except Exception:
        raise ValueError("No pude leer la imagen: pasa una ruta existente, base64 o data URL.") from None


def _escribir(ruta: Path, datos: bytes | str) -> str:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(datos, str):
        ruta.write_text(datos, encoding="utf-8")
    else:
        ruta.write_bytes(datos)
    return str(ruta)


def _dir(ruta: str | None) -> Path | None:
    if not ruta:
        return None
    d = Path(ruta)
    if d.suffix.lower() in (".gif", ".apng", ".png", ".svg", ".zip", ".json", ".glb", ".obj", ".stl"):
        d = d.with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    return d


def _hoja_de(args: dict) -> dict | None:
    """Corte de la hoja de sprites: `hoja` (true o {filas,cols,celda,margen}) o filas+cols / celda sueltos."""
    h = args.get("hoja")
    if isinstance(h, dict):
        return h
    if not h and (h is not None or not ((args.get("filas") and args.get("cols")) or args.get("celda"))):
        return None
    hoja = {"filas": args.get("filas") or 0, "cols": args.get("cols") or 0, "margen": args.get("margen") or 0}
    if args.get("celda"):
        celda = args["celda"]
        if isinstance(celda, str):
            celda = [int(v) for v in celda.lower().split("x")]
        if len(celda) != 2:
            raise ValueError(f"'celda' debe ser ANCHOxALTO (p. ej. 32x32); llegó {args['celda']!r}.")
        hoja["celda"] = list(celda)
    return hoja


def _modelo_de(args: dict) -> tuple[piezas.ModeloRig, bool]:
    """(modelo, generado_al_vuelo). Acepta rig (objeto/ruta), rig_id del servidor HTTP o imagen+piezas."""
    rig = args.get("rig")
    if rig:
        if isinstance(rig, str):
            s = rig.strip()
            if s[:1] == "{":
                rig = json.loads(s)
            elif Path(s).exists():
                rig = json.loads(Path(s).read_text(encoding="utf-8-sig"))
            else:
                raise ValueError("'rig' no es JSON ni una ruta existente.")
        return piezas.ModeloRig.desde_dict(rig), False
    if args.get("rig_id"):
        import urllib.request
        url = args.get("servidor") or "http://127.0.0.1:8770"
        with urllib.request.urlopen(f"{url.rstrip('/')}/api/exportar?id={args['rig_id']}&formato=json", timeout=60) as r:
            return piezas.ModeloRig.desde_json(r.read().decode("utf-8")), False
    if not args.get("imagen"):
        raise ValueError("Indica 'rig' (objeto o ruta rig.json), 'rig_id' o 'imagen' (+ 'piezas' opcional).")
    datos = _bytes_imagen(args["imagen"])
    defs = args.get("piezas")
    if isinstance(defs, str) and Path(defs).exists():
        defs = json.loads(Path(defs).read_text(encoding="utf-8-sig"))
    return piezas.vectorizar_piezas(datos, args.get("opciones_piezas") or args.get("opciones") or {}, defs), True


# ------------------------------------------------------------------ herramientas
def tool_esquema(args: dict) -> dict:
    import cli
    return cli.esquema()


def tool_vectorizar(args: dict) -> dict:
    datos = _bytes_imagen(args.get("imagen", ""))
    r = motor.vectorizar(datos, args.get("opciones") or {})
    fmt = (args.get("formato") or "svg").lower()
    res = {"ok": True, "formato": fmt, "stats": r.stats()}
    if args.get("salida"):
        datos_out, _ = r.exportar(fmt)
        res["archivo"] = _escribir(Path(args["salida"]), datos_out)
    if fmt == "svg" and args.get("devolver_svg", True):
        res["svg"] = r.svg()
    return res


def tool_pixel(args: dict) -> dict:
    imagenes = args.get("imagenes")
    if isinstance(imagenes, str):
        imagenes = [imagenes]
    if not imagenes and args.get("imagen"):
        imagenes = [args["imagen"]]
    if not imagenes:
        raise ValueError("Indica 'imagen' o 'imagenes'.")
    datos = [_bytes_imagen(x) for x in imagenes]
    op = args.get("opciones") or {}
    salida = args.get("salida")
    hoja = _hoja_de(args)
    frames, durs, info = pixelart.frames_desde_entrada(datos, hoja)
    sufijo = Path(salida).suffix.lower() if salida else ""
    if len(frames) == 1 and not hoja and not args.get("animar") and sufijo not in (".gif", ".apng"):
        r = pixelart.vectorizar_pixel(datos[0], op)
        res = {"ok": True, "modo": "estatico", "stats": r.stats()}
        if args.get("devolver_svg", True) and not args.get("sin_svg"):
            res["svg"] = r.svg()
        if sufijo in (".svg", ".png"):
            res["archivo"] = _escribir(Path(salida), r.png_rejilla() if sufijo == ".png" else r.svg())
        elif salida:
            d = _dir(salida)
            res["archivos"] = {"svg": _escribir(d / "pixel.svg", r.svg()),
                               "png": _escribir(d / "pixel.png", r.png_rejilla())}
        return res
    a = pixelart.animar_sprites(frames, op, fps=float(args.get("fps") or 8.0), duraciones=durs,
                                alinear=str(args.get("alinear") or "centro"), columnas_hoja=args.get("columnas_hoja") or None)
    d = _dir(salida) if salida else None
    res = {"ok": True, "modo": "animado", "ancho": a["ancho"], "alto": a["alto"], "px": a["px"],
           "escala": a["escala"], "fps": a["fps"], "frames": a["frames"], "paleta": a["paleta"],
           "duraciones_ms": a["duraciones_ms"], "sheet_meta": a["sheet_meta"], "entrada": info}
    if d:
        res["archivos"] = {
            "hoja": _escribir(d / "hoja.png", a["sheet_png"]),
            "gif": _escribir(d / "animacion.gif", a["gif"]),
            "apng": _escribir(d / "animacion.apng", a["apng"]),
            "svg": _escribir(d / "animacion.svg", a["svg_animado"]),
            "json": _escribir(d / "animacion.json", json.dumps({k: res[k] for k in ("ancho", "alto", "px", "escala", "fps", "frames", "paleta", "duraciones_ms", "sheet_meta")}, ensure_ascii=False, indent=2)),
        }
    if args.get("devolver_svg", True) and not args.get("sin_svg"):
        res["svg_animado"] = a["svg_animado"]
    return res


def tool_piezas(args: dict) -> dict:
    prefijo = limites.nombre_seguro(args.get("prefijo") or "rig", "prefijo")
    datos = _bytes_imagen(args.get("imagen", ""))
    defs = args.get("piezas")
    if isinstance(defs, str) and Path(defs).exists():
        defs = json.loads(Path(defs).read_text(encoding="utf-8-sig"))
    m = piezas.vectorizar_piezas(datos, args.get("opciones") or {}, defs)
    meta = m._meta()
    res = {"ok": True, "stats": m.stats(), "lienzo": meta["lienzo"], "raices": meta["raices"],
           "piezas": meta["piezas"], "avisos": m.avisos}
    if args.get("directorio"):
        d = Path(args["directorio"])
        d.mkdir(parents=True, exist_ok=True)
        res["archivos"] = {ruta: _escribir(d / ruta, datos_f) for ruta, datos_f in m.archivos(prefijo).items()}
    if args.get("incluir_rig", True) or args.get("directorio"):
        res["rig"] = m.rig()
    return res


def tool_animar_sprites(args: dict) -> dict:
    imagenes = args.get("imagenes")
    if isinstance(imagenes, str):
        imagenes = [imagenes]
    if not imagenes and args.get("imagen"):
        imagenes = [args["imagen"]]
    if not imagenes:
        raise ValueError("Indica 'imagen' o 'imagenes' (rutas, base64 o data URL).")
    datos = [_bytes_imagen(x) for x in imagenes]
    frames, durs, info = pixelart.frames_desde_entrada(datos, _hoja_de(args))
    a = pixelart.animar_sprites(frames, args.get("opciones") or {}, fps=float(args.get("fps") or 8.0),
                                duraciones=durs, alinear=str(args.get("alinear") or "centro"),
                                columnas_hoja=args.get("columnas_hoja") or None)
    res = {"ok": True, "ancho": a["ancho"], "alto": a["alto"], "px": a["px"], "escala": a["escala"],
           "fps": a["fps"], "frames": a["frames"], "paleta": a["paleta"], "duraciones_ms": a["duraciones_ms"],
           "sheet_meta": a["sheet_meta"], "entrada": info, "svg_animado": a["svg_animado"]}
    if args.get("directorio"):
        d = _dir(args["directorio"])
        res["archivos"] = {
            "hoja": _escribir(d / "hoja.png", a["sheet_png"]),
            "gif": _escribir(d / "animacion.gif", a["gif"]),
            "apng": _escribir(d / "animacion.apng", a["apng"]),
            "svg": _escribir(d / "animacion.svg", a["svg_animado"]),
        }
    return res


def tool_animar_rig(args: dict) -> dict:
    modelo, generado = _modelo_de(args)
    anim = args.get("animacion") or ({"preset": args.get("preset") or "respirar"})
    if args.get("duracion") or args.get("amplitud") is not None:
        if isinstance(anim, dict):
            anim = dict(anim)
            if args.get("duracion") and "duracion" not in anim:
                anim["duracion"] = args["duracion"]
            if args.get("amplitud") is not None and "amplitud" not in anim:
                anim["amplitud"] = args["amplitud"]
    r = animacion.animar_rig(modelo, anim, args.get("opciones") or {})
    res = {"ok": True, "ancho": r["ancho"], "alto": r["alto"], "lienzo_w": r["lienzo_w"], "lienzo_h": r["lienzo_h"],
           "cuadros": r["cuadros"], "fps": r["fps"], "duracion": r["duracion"],
           "duraciones_ms": r["duraciones_ms"], "preset": r["preset"], "poses": r["poses"],
           "sheet_meta": r["sheet_meta"]}
    if generado and args.get("incluir_rig"):
        res["rig"] = modelo.rig()
    if args.get("directorio"):
        d = _dir(args["directorio"])
        archivos = {
            "gif": _escribir(d / "animacion.gif", r["gif"]),
            "apng": _escribir(d / "animacion.apng", r["apng"]),
            "hoja": _escribir(d / "hoja.png", r["sheet_png"]),
            "json": _escribir(d / "animacion.json", json.dumps({"poses": r["poses"], "fps": r["fps"], "cuadros": r["cuadros"], "sheet_meta": r["sheet_meta"]}, ensure_ascii=False, indent=2)),
        }
        if r.get("svg_animado"):
            archivos["svg"] = _escribir(d / "animacion.svg", r["svg_animado"])
        res["archivos"] = archivos
    return res


def tool_modelo_3d(args: dict) -> dict:
    modelo, _ = _modelo_de(args)
    op = dict(args.get("opciones") or {})
    if args.get("formato"):
        op["formato"] = args["formato"]
    if args.get("profundidad") is not None:
        op["profundidad"] = args["profundidad"]
    r = modelo3d.modelo_3d(modelo, op)
    res = {"ok": True, "formato": r["formato"], "mime": r["mime"], "stats": r["stats"]}
    if args.get("salida"):
        res["archivo"] = _escribir(Path(args["salida"]), r["bytes"])
    elif args.get("devolver_base64"):
        res["base64"] = base64.b64encode(r["bytes"]).decode("ascii")
    return res


def tool_posar(args: dict) -> dict:
    modelo, generado = _modelo_de(args)
    r = animacion.posar_rig(modelo, args.get("pose") or {}, int(args.get("alto") or 2000))
    res = {"ok": True, "ancho": r["ancho"], "alto": r["alto"], "pose": r["pose"],
           "svg": r["svg"], "png_base64": base64.b64encode(r["png"]).decode("ascii")}
    if generado and args.get("incluir_rig"):
        res["rig"] = modelo.rig()
    if args.get("directorio"):
        d = Path(args["directorio"])
        res["archivos"] = {"svg": _escribir(d / "figura.svg", r["svg"]),
                           "png": _escribir(d / "figura.png", r["png"])}
    return res


def tool_actualizar_rig(args: dict) -> dict:
    modelo, _ = _modelo_de(args)
    datos = _bytes_imagen(args.get("imagen", ""))
    definidas = args.get("piezas") or args.get("editar") or []
    if isinstance(definidas, str) and Path(definidas).exists():
        definidas = json.loads(Path(definidas).read_text(encoding="utf-8-sig"))
    opciones = args.get("opciones") or args.get("opciones_piezas") or {}
    if isinstance(definidas, dict):
        opciones = {**(definidas.get("opciones") or {}), **opciones}
        definidas = definidas.get("piezas") or definidas.get("editar") or []
    actualizado = piezas.actualizar_piezas(datos, modelo, definidas, opciones)
    res = {"ok": True, "actualizadas": [str(d.get("id") or d.get("nombre")) for d in definidas],
           "stats": actualizado.stats(), "avisos": actualizado.avisos, "rig": actualizado.rig()}
    if args.get("directorio"):
        d = Path(args["directorio"])
        res["archivos"] = {ruta: _escribir(d / ruta, contenido)
                           for ruta, contenido in actualizado.archivos("rig").items()}
    return res


def tool_depixelar(args: dict) -> dict:
    r = creativo.depixelar(_bytes_imagen(args.get("imagen", "")), args.get("opciones") or {})
    res = {"ok": True, "svg": r["svg"], "ancho": r["ancho"], "alto": r["alto"], "px": r["px"],
           "rejilla": r["rejilla"], "paleta": r["paleta"], "metodo": r["metodo"],
           "png_base64": base64.b64encode(r["png"]).decode("ascii")}
    if args.get("salida"):
        res["archivos"] = {"svg": _escribir(Path(args["salida"]), r["svg"]),
                           "png": _escribir(Path(args["salida"]).with_suffix(".png"), r["png"])}
    return res


def tool_hoja_poses(args: dict) -> dict:
    import tempfile
    if args.get("directorio"):
        destino = Path(args["directorio"])
        r = creativo.hoja_poses(_bytes_imagen(args.get("imagen", "")), destino, args.get("opciones") or {})
        return {"ok": True, **r}
    with tempfile.TemporaryDirectory(prefix="v12_") as temp:
        r = creativo.hoja_poses(_bytes_imagen(args.get("imagen", "")), Path(temp), args.get("opciones") or {})
        sprites = {p.name: base64.b64encode(p.read_bytes()).decode("ascii") for p in Path(temp).glob("*.png")}
        return {"ok": True, "poses": r["poses"], "cantidad": r["cantidad"], "pngs_base64": sprites}


def tool_componer(args: dict) -> dict:
    r = creativo.componer(args.get("escena") or {}, int(args.get("alto") or 2000))
    res = {"ok": True, "svg": r["svg"], "png_base64": base64.b64encode(r["png"]).decode("ascii"),
           "ancho": r["ancho"], "alto": r["alto"], "elementos": r["elementos"]}
    if args.get("salida"):
        base = Path(args["salida"])
        if base.suffix.lower() in (".svg", ".png"):
            base = base.with_suffix("")
        res["archivos"] = {"svg": _escribir(base.with_suffix(".svg"), r["svg"]),
                           "png": _escribir(base.with_suffix(".png"), r["png"])}
    return res


def tool_estilo(args: dict) -> dict:
    svg = str(args.get("svg") or "")
    if not svg.lstrip().startswith("<svg"):
        p = Path(svg)
        if p.exists():
            svg = p.read_text(encoding="utf-8-sig")
        else:
            raise ValueError("Indica SVG en 'svg' o una ruta existente.")
    r = creativo.estilo_svg(svg, str(args.get("estilo") or "posterizar"), args.get("opciones") or {})
    res = {"ok": True, "svg": r["svg"], "png_base64": base64.b64encode(r["png"]).decode("ascii"),
           "ancho": r["ancho"], "alto": r["alto"], "paleta": r.get("paleta")}
    if args.get("salida"):
        res["archivos"] = {"svg": _escribir(Path(args["salida"]), r["svg"]),
                           "png": _escribir(Path(args["salida"]).with_suffix(".png"), r["png"])}
    return res


def tool_plantilla_render(args: dict) -> dict:
    if args.get("listar"):
        return {"ok": True, "plantillas": plantillas.listar_plantillas()}
    nombre = args.get("plantilla") or args.get("nombre") or "kitzu_ilustrado"
    r = plantillas.render_plantilla(
        nombre, paleta=args.get("paleta"), pose=args.get("pose"),
        expresion=args.get("expresion"), accesorios=args.get("accesorios"),
        alto=int(args.get("alto") or 1200), fondo=str(args.get("fondo") or ""),
    )
    res = {
        "ok": True, "plantilla": r["modelo"].plantilla,
        "ancho": r["ancho"], "alto": r["alto"], "anclas": r["anclas"],
        "png_base64": base64.b64encode(r["png"]).decode("ascii"),
    }
    if args.get("devolver_svg", True):
        res["svg"] = r["svg"]
    if args.get("salida"):
        base = Path(args["salida"])
        if base.suffix.lower() in (".svg", ".png"):
            base = base.with_suffix("")
        res["archivos"] = {
            "svg": _escribir(base.with_suffix(".svg"), r["svg"]),
            "png": _escribir(base.with_suffix(".png"), r["png"]),
        }
    return res


def tool_sprites_8bit(args: dict) -> dict:
    nombre = args.get("plantilla") or args.get("nombre") or "kitzu_ilustrado"
    if args.get("hoja") or args.get("preset"):
        hoja = sprites8bit.generar_hoja_8bit(
            nombre, poses=args.get("poses"), preset_anim=args.get("preset"),
            paleta_plantilla=args.get("paleta_plantilla"),
            paleta_8bit=args.get("paleta_8bit") or sprites8bit.paleta_de_plantilla(nombre),
            alto_px=int(args.get("alto_px") or 64),
            ancho_px=(int(args["ancho_px"]) if args.get("ancho_px") else None),
            escala=int(args.get("escala") or 6),
            contorno=bool(args.get("contorno", True)),
            dither=float(args.get("dither") or 0.0),
            fps=int(args.get("fps") or 8),
            columnas=int(args.get("columnas") or 0),
            metodo=str(args.get("metodo") or "box"),
            numero_jersey=str(args.get("numero") or ""),
        )
        res = {"ok": True, "modo": "hoja", "meta": hoja["meta"],
               "hoja_base64": base64.b64encode(hoja["hoja_png"]).decode("ascii")}
        if args.get("directorio"):
            dest = _dir(args["directorio"])
            res["archivos"] = {
                "hoja_png": _escribir(dest / "hoja.png", hoja["hoja_png"]),
                "hoja_nativa_png": _escribir(dest / "hoja_nativa.png", hoja["hoja_nativa_png"]),
                "hoja_json": _escribir(dest / "hoja.json", hoja["hoja_json"]),
                "gif": _escribir(dest / "animacion.gif", hoja["gif"]),
                "apng": _escribir(dest / "animacion.apng", hoja["apng"]),
            }
        return res
    sp = sprites8bit.plantilla_a_8bit(
        nombre, pose=args.get("pose"), expresion=args.get("expresion"),
        paleta_plantilla=args.get("paleta_plantilla"),
        accesorios=args.get("accesorios"),
        alto_px=int(args.get("alto_px") or 64),
        ancho_px=(int(args["ancho_px"]) if args.get("ancho_px") else None),
        paleta_8bit=args.get("paleta_8bit") or sprites8bit.paleta_de_plantilla(nombre),
        escala=int(args.get("escala") or 8),
        contorno=bool(args.get("contorno", True)),
        dither=float(args.get("dither") or 0.0),
        metodo=str(args.get("metodo") or "box"),
        numero_jersey=str(args.get("numero") or ""),
    )
    res = {"ok": True, "modo": "sprite", "ancho_px": sp["ancho_px"], "alto_px": sp["alto_px"],
           "paleta": sp["paleta"], "colores_total": sp["colores_total"],
           "png_base64": base64.b64encode(sp["png"]).decode("ascii"), "svg": sp["svg"]}
    if args.get("salida"):
        base = Path(args["salida"])
        if base.suffix.lower() in (".png", ".svg"):
            base = base.with_suffix("")
        res["archivos"] = {
            "png": _escribir(base.with_suffix(".png"), sp["png"]),
            "png_nativo": _escribir(base.with_name(base.name + "_nativo.png"), sp["png_nativo"]),
            "svg": _escribir(base.with_suffix(".svg"), sp["svg"]),
        }
    return res


# ------------------------------------------------------------------ referencias de video
def tool_video(args: dict) -> dict:
    accion = args.get("accion") or ("biblioteca" if args.get("manifiesto") and not args.get("video") else "referencia")
    if accion == "info":
        if not args.get("video"):
            raise ValueError("Indica video")
        return {"ok": True, "comando": "video info", **video_mod.info(args["video"])}
    if accion == "descargar":
        if not args.get("url"):
            raise ValueError("Indica url")
        r = video_mod.descargar(args["url"], args.get("salida"), int(args.get("alto") or 720))
        return {"ok": True, "comando": "video descargar", **r}
    if accion == "tomas":
        if not args.get("video"):
            raise ValueError("Indica video")
        r = video_mod.detectar_tomas(args["video"], float(args.get("umbral_escena") or 0.30),
                                     float(args.get("min_duracion") or 0.6))
        return {"ok": True, "comando": "video tomas", **r}
    if accion == "referencia":
        if not args.get("video"):
            raise ValueError("Indica video")
        if not args.get("salida"):
            raise ValueError("Indica salida (carpeta de la referencia)")
        base = asdict(video_mod.OpcionesVideo())
        base.update(args.get("opciones") or {})
        for k in list(base):
            if k in args and args[k] is not None:
                base[k] = args[k]
        r = video_mod.referencia(args["video"], args["salida"], inicio=float(args.get("inicio") or 0.0),
                                 fin=(float(args["fin"]) if args.get("fin") is not None else None),
                                 opciones=base, notas=str(args.get("notas") or ""),
                                 tags=args.get("tags") or [], forzar=bool(args.get("forzar")))
        return {"ok": True, "comando": "video referencia", **r}
    if accion == "biblioteca":
        man = args.get("manifiesto") or str(RAIZ / "referencias" / "manifiesto.json")
        r = video_mod.biblioteca(man, args.get("salida"), solo=args.get("solo"),
                                 forzar=bool(args.get("forzar")))
        return {"ok": r["ok"], "comando": "video biblioteca", **r}
    raise ValueError(f"Acción desconocida: {accion}")


# ------------------------------------------------------------------ catálogo MCP
def _schema(props: dict, req: list[str]) -> dict:
    return {"type": "object", "properties": props, "required": req, "additionalProperties": True}


def herramientas() -> list[dict]:
    img = {"type": "string", "description": "Ruta local, base64 o data URL de la imagen (PNG/JPG/WebP/BMP/GIF)."}
    piezas_arg = {"type": "array", "items": {"type": "object"},
                  "description": "Lista de piezas: {id,nombre,padre,z,pivote:[x,y],region:{tipo:caja|poligono|elipse|punto|mascara|todo|componente,...},color,tolerancia,n_colores}."}
    rig_arg = {"oneOf": [{"type": "object"}, {"type": "string"}], "description": "rig.json como objeto o ruta al archivo."}
    return [
        {"name": "esquema", "description": "Devuelve el esquema JSON de comandos, opciones, formatos y definición de piezas.",
         "inputSchema": _schema({}, [])},
        {"name": "vectorizar", "description": "Vectoriza una imagen a SVG suave (o PDF/DXF/EPS) con el motor potrace/vtracer. Opciones: modo silueta|capas|color, colores, paleta, escala, etc.",
         "inputSchema": _schema({"imagen": img, "opciones": {"type": "object"}, "formato": {"type": "string", "enum": ["svg", "pdf", "dxf", "eps"]}, "salida": {"type": "string"}, "devolver_svg": {"type": "boolean"}}, ["imagen"])},
        {"name": "pixel_art", "description": "Modo pixel art: rejilla exacta, contornos rectilíneos sin curvas ni antialias y paleta exacta; o animación de sprites (GIF/APNG/hoja/SVG animado) desde varias imágenes, un GIF o una hoja de sprites.",
         "inputSchema": _schema({"imagen": img, "imagenes": {"type": "array", "items": {"type": "string"}}, "hoja": {"oneOf": [{"type": "boolean"}, {"type": "object", "properties": {"filas": {"type": "integer"}, "cols": {"type": "integer"}, "celda": {"type": "array", "items": {"type": "integer"}}, "margen": {"type": "integer"}}}]}, "filas": {"type": "integer"}, "cols": {"type": "integer"}, "celda": {"type": "string", "description": "WxH"}, "margen": {"type": "integer"}, "opciones": {"type": "object", "description": "{px,escala,colores,paleta,tolerancia,quitar_fondo,alfa_umbral}"}, "fps": {"type": "number"}, "alinear": {"type": "string", "enum": ["centro", "pies"]}, "columnas_hoja": {"type": "integer"}, "salida": {"type": "string", "description": "Opcional. Imagen estática: archivo .svg/.png, o carpeta (pixel.svg y pixel.png). Animación: carpeta para hoja/GIF/APNG/SVG."}, "animar": {"type": "boolean"}}, [])},
        {"name": "piezas_rig", "description": "Separa una imagen en piezas cut-out animables (cabeza, brazo, cuerpo...). Automático por componentes/colores o con lista de piezas definidas (región caja/polígono/elipse/punto/máscara/todo/componente, padre, z, pivote). Devuelve rig.json (geometría vectorial incluida), jerarquía y pivotes; opcionalmente escribe SVG, capas y preview.",
         "inputSchema": _schema({"imagen": img, "piezas": piezas_arg, "opciones": {"type": "object", "description": "OpcionesPiezas: modo auto|colores, min_area, min_px, max_piezas, pivote centro|centroide|inferior, resto, repartir, escala, suavizado..."}, "directorio": {"type": "string"}, "prefijo": {"type": "string"}, "incluir_rig": {"type": "boolean"}}, ["imagen"])},
        {"name": "animar_sprites", "description": "Anima sprites pixel art desde varias imágenes, un GIF, o una hoja de sprites (rejilla fija o automática). Devuelve y opcionalmente guarda hoja PNG, GIF, APNG y SVG animado.",
         "inputSchema": _schema({"imagenes": {"type": "array", "items": {"type": "string"}}, "imagen": img, "hoja": {"oneOf": [{"type": "boolean"}, {"type": "object"}]}, "filas": {"type": "integer"}, "cols": {"type": "integer"}, "celda": {"type": "string"}, "margen": {"type": "integer"}, "opciones": {"type": "object"}, "fps": {"type": "number"}, "alinear": {"type": "string", "enum": ["centro", "pies"]}, "columnas_hoja": {"type": "integer"}, "directorio": {"type": "string"}}, [])},
        {"name": "animar_rig", "description": "Anima un rig cut-out con keyframes ({t, piezas:{id:{rot,dx,dy,sx,sy,escala}}}) o un preset (" + ", ".join(animacion.PRESETS) + "). Acepta rig existente (rig o rig_id) o imagen+piezas. Devuelve y opcionalmente guarda GIF, APNG, hoja, SVG animado y poses.",
         "inputSchema": _schema({"rig": rig_arg, "rig_id": {"type": "string", "description": "id de /api/piezas del servidor local (opcional)"}, "imagen": img, "piezas": piezas_arg, "opciones_piezas": {"type": "object"}, "animacion": {"type": "object", "description": "{duracion,fps,preset|keyframes}"}, "preset": {"type": "string"}, "duracion": {"type": "number"}, "amplitud": {"type": "number"}, "opciones": {"type": "object", "description": "OpcionesAnim: fps, duracion, escala, fondo, interpolacion, bucle, columnas_hoja, nitido"}, "directorio": {"type": "string"}}, [])},
        {"name": "modelo_3d", "description": "Genera un modelo 3D liviano por extrusión de las piezas del rig (sin fotogrametría): GLB con una malla por color, materiales PBR, origen en el pivote de cada pieza y jerarquía padre→hijo; u OBJ/STL ensamblado.",
         "inputSchema": _schema({"rig": rig_arg, "rig_id": {"type": "string"}, "imagen": img, "piezas": piezas_arg, "opciones_piezas": {"type": "object"}, "formato": {"type": "string", "enum": ["glb", "obj", "stl"]}, "profundidad": {"type": "number", "description": "Fracción del lado mayor del lienzo (0.12 por defecto)"}, "opciones": {"type": "object"}, "salida": {"type": "string"}, "devolver_base64": {"type": "boolean"}}, [])},
        {"name": "posar", "description": "Aplica una pose/keyframe a un rig y devuelve SVG y PNG transparentes.",
         "inputSchema": _schema({"rig": rig_arg, "rig_id": {"type": "string"}, "imagen": img, "piezas": piezas_arg, "opciones_piezas": {"type": "object"}, "pose": {"type": "object"}, "alto": {"type": "integer"}, "directorio": {"type": "string"}, "incluir_rig": {"type": "boolean"}}, [])},
        {"name": "actualizar_rig", "description": "Revectoriza solo las piezas seleccionadas a partir de regiones de la imagen fuente; conserva las capas SVG, jerarquía y geometría del resto del rig. Acepta rig o rig_id.",
         "inputSchema": _schema({"rig": rig_arg, "rig_id": {"type": "string"}, "imagen": img, "piezas": piezas_arg, "opciones": {"type": "object"}, "directorio": {"type": "string"}}, ["imagen", "piezas"])},
        {"name": "depixelar", "description": "Ajusta JPEG pixel art a una paleta plana y vectoriza las siluetas con curvas suaves.",
         "inputSchema": _schema({"imagen": img, "opciones": {"type": "object", "description": "{px,colores,paleta,tolerancia,alto}"}, "salida": {"type": "string"}}, ["imagen"])},
        {"name": "hoja_poses", "description": "Corta la hoja mixta Gemini 5x3, elimina fondo/títulos y devuelve PNG transparentes.",
         "inputSchema": _schema({"imagen": img, "opciones": {"type": "object"}, "directorio": {"type": "string"}}, ["imagen"])},
        {"name": "componer", "description": "Combina SVG, PNG, rig+pose y accesorios planos en una imagen transparente. En cada elemento x/y indican la esquina superior izquierda; con anclar=true colocan el punto data-ancla del accesorio.",
         "inputSchema": _schema({"escena": {"type": "object", "description": "{elementos:[{fuente,x,y,escala,espejo,z}]}"}, "alto": {"type": "integer"}, "salida": {"type": "string"}}, ["escena"])},
        {"name": "estilo", "description": "Aplica posterizar, icono, grabado o recoloreo de paleta a un SVG.",
         "inputSchema": _schema({"svg": {"type": "string"}, "estilo": {"type": "string", "enum": ["posterizar", "icono", "grabado", "paleta"]}, "opciones": {"type": "object"}, "salida": {"type": "string"}}, ["svg", "estilo"])},
        {"name": "plantilla_render", "description": "Renderiza o lista plantillas vectoriales ilustradas (rig sin costuras, IK, expresiones, skins y accesorios auto-anclados).",
         "inputSchema": _schema({"listar": {"type": "boolean"}, "plantilla": {"type": "string"}, "paleta": {"type": "string"}, "pose": {"oneOf": [{"type": "string"}, {"type": "object"}]}, "expresion": {"oneOf": [{"type": "string"}, {"type": "object"}]}, "accesorios": {"type": "array", "items": {"type": "object"}}, "alto": {"type": "integer"}, "fondo": {"type": "string"}, "salida": {"type": "string"}, "devolver_svg": {"type": "boolean"}}, [])},
        {"name": "sprites_8bit", "description": "Convierte una plantilla/pose/animación en sprite u hoja de sprites 8 bits con escala común, contorno 1 px, overlay de número 3x5 y atlas JSON.",
         "inputSchema": _schema({"plantilla": {"type": "string"}, "hoja": {"type": "boolean"}, "poses": {"type": "array", "items": {"type": "string"}}, "preset": {"type": "string"}, "pose": {"oneOf": [{"type": "string"}, {"type": "object"}]}, "expresion": {"type": "string"}, "paleta_plantilla": {"type": "string"}, "paleta_8bit": {"type": "string"}, "alto_px": {"type": "integer"}, "ancho_px": {"type": "integer"}, "escala": {"type": "integer"}, "dither": {"type": "number"}, "fps": {"type": "integer"}, "columnas": {"type": "integer"}, "metodo": {"type": "string", "enum": ["box", "pixeloe"]}, "numero": {"type": "string"}, "contorno": {"type": "boolean"}, "salida": {"type": "string"}, "directorio": {"type": "string"}}, [])},
        {"name": "video", "description": "Referencias de video para sprites y animación: info (ffprobe), descargar (yt-dlp), tomas (cortes de escena), referencia (clip → cuadros PNG, recorte YOLO de atletas a lienzo cuadrado, SVG plano modo capas, hoja de contacto, GIF y atlas JSON) y biblioteca (manifiesto JSON → varias referencias con índice LEEME.md).",
         "inputSchema": _schema({"accion": {"type": "string", "enum": ["info", "descargar", "tomas", "referencia", "biblioteca"]}, "video": {"type": "string"}, "url": {"type": "string"}, "inicio": {"type": "number"}, "fin": {"type": "number"}, "opciones": {"type": "object", "description": "OpcionesVideo: fps, alto, umbral_escena, min_duracion, recortar, personas, margen, lado, confianza, colores, aplanar, detalle_min, vectorizar (todos|clave|ninguno), clave, max_cuadros"}, "notas": {"type": "string"}, "tags": {"type": "array", "items": {"type": "string"}}, "manifiesto": {"type": "string"}, "solo": {"type": "string"}, "forzar": {"type": "boolean"}, "salida": {"type": "string"}}, [])},
    ]


_FUNCIONES = {
    "esquema": tool_esquema,
    "vectorizar": tool_vectorizar,
    "pixel_art": tool_pixel,
    "piezas_rig": tool_piezas,
    "animar_sprites": tool_animar_sprites,
    "animar_rig": tool_animar_rig,
    "modelo_3d": tool_modelo_3d,
    "posar": tool_posar,
    "actualizar_rig": tool_actualizar_rig,
    "depixelar": tool_depixelar,
    "hoja_poses": tool_hoja_poses,
    "componer": tool_componer,
    "estilo": tool_estilo,
    "plantilla_render": tool_plantilla_render,
    "sprites_8bit": tool_sprites_8bit,
    "video": tool_video,
}


# ------------------------------------------------------------------ bucle JSON-RPC
def _responder(obj: dict):
    sys.stdout.write(json.dumps(obj, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def manejar(msg: dict) -> dict | None:
    metodo = msg.get("method")
    rid = msg.get("id")
    params = msg.get("params") or {}
    if metodo == "initialize":
        return {"jsonrpc": "2.0", "id": rid, "result": {
            "protocolVersion": params.get("protocolVersion") or "2025-06-18",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "vectorizador-local", "version": VERSION},
            "instructions": "Animavector local (sin internet, sin IA de pago): SVG suave, pixel art, piezas cut-out para rig, animación y modelo 3D. Empieza con 'esquema' si necesitas los formatos.",
        }}
    if metodo in ("notifications/initialized", "notifications/cancelled"):
        return None
    if metodo == "ping":
        return {"jsonrpc": "2.0", "id": rid, "result": {}}
    if metodo == "tools/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"tools": herramientas()}}
    if metodo == "tools/call":
        nombre = params.get("name")
        args = params.get("arguments") or {}
        fn = _FUNCIONES.get(nombre)
        if not fn:
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps({"ok": False, "error": f"Herramienta desconocida: {nombre}"}, ensure_ascii=False)}], "isError": True}}
        try:
            res = fn(args)
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps(res, ensure_ascii=False)}], "isError": False}}
        except Exception as e:
            return {"jsonrpc": "2.0", "id": rid, "result": {
                "content": [{"type": "text", "text": json.dumps({"ok": False, "error": str(e), "tipo": type(e).__name__}, ensure_ascii=False)}], "isError": True}}
    if metodo == "resources/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"resources": []}}
    if metodo == "prompts/list":
        return {"jsonrpc": "2.0", "id": rid, "result": {"prompts": []}}
    if rid is None:
        return None
    return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"Método no encontrado: {metodo}"}}


def main():
    # En Windows las tuberías usan cp1252; JSON-RPC exige UTF-8. Un byte inválido no debe tumbar el servidor.
    sys.stdin.reconfigure(encoding="utf-8", errors="replace")
    sys.stdout.reconfigure(encoding="utf-8")
    for linea in sys.stdin:
        linea = linea.strip()
        if not linea:
            continue
        try:
            msg = json.loads(linea)
        except Exception:
            _responder({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "JSON inválido"}})
            continue
        if isinstance(msg, list):
            respuestas = [r for r in (manejar(m) for m in msg) if r]
            if respuestas:
                _responder(respuestas)
            continue
        try:
            r = manejar(msg)
        except Exception as e:  # pragma: no cover
            r = {"jsonrpc": "2.0", "id": msg.get("id"), "error": {"code": -32603, "message": str(e)}}
        if r is not None:
            _responder(r)


if __name__ == "__main__":
    main()
