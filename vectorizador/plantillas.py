"""Motor de plantillas vectoriales dibujadas por código (ilustración + rig natural).

Permite que una IA mantenga personajes, props y escenas como scripts/plantillas
editables (Python o JSON) con:
  - Paletas nombradas (fácil cambio de skin, equipo o modo oscuro).
  - Primitivas ilustrativas orgánicas (curvas Catmull-Rom, cápsulas ahusadas,
    trazos tipo pincel de grosor variable, cel-shading, gradientes y reflejos).
  - Piezas jerárquicas completas (SIN huecos rectangulares al rotar articulaciones).
  - Variantes intercambiables (manos, ojos, bocas, expresiones).
  - Anclas semánticas (`cabeza_top`, `rostro`, `mano_izq`, `mano_der`, `suelo`, ...)
    que se transforman automáticamente en cualquier pose para encajar accesorios.
"""
from __future__ import annotations

import importlib.util
import json
import math
import re
from pathlib import Path
from typing import Any

from . import animacion, creativo, piezas

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
DIR_PLANTILLAS = RAIZ_PROYECTO / "plantillas"


# ====================================================================== color
def _rgb(hex_color: str) -> tuple[int, int, int]:
    s = str(hex_color).strip().lstrip("#")
    if len(s) == 3:
        s = "".join(ch * 2 for ch in s)
    if len(s) != 6:
        raise ValueError(f"Color hex inválido: {hex_color!r}")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def _hex(rgb: tuple[float, float, float]) -> str:
    r, g, b = (max(0, min(255, int(round(v)))) for v in rgb)
    return f"#{r:02X}{g:02X}{b:02X}"


def mezclar_hex(c1: str, c2: str, t: float) -> str:
    """Interpola linealmente entre dos colores hex (t=0 -> c1, t=1 -> c2)."""
    t = max(0.0, min(1.0, float(t)))
    r1, g1, b1 = _rgb(c1)
    r2, g2, b2 = _rgb(c2)
    return _hex((r1 + (r2 - r1) * t, g1 + (g2 - g1) * t, b1 + (b2 - b1) * t))


def oscurecer(color: str, factor: float = 0.22, hacia: str = "#083C47") -> str:
    """Oscurece un color hacia una tinta fría/armónica (evita sombras grises muertas)."""
    return mezclar_hex(color, hacia, factor)


def aclarar(color: str, factor: float = 0.28, hacia: str = "#FFFFFF") -> str:
    """Aclara un color hacia un tono luminoso."""
    return mezclar_hex(color, hacia, factor)


# ====================================================================== primitivas orgánicas
def _fmt(v: float) -> str:
    s = f"{v:.2f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def curva_catmull_rom(puntos: list[tuple[float, float]], cerrada: bool = True,
                      tension: float = 0.5) -> str:
    """Convierte puntos de control en un path SVG cúbico orgánico (Catmull-Rom -> Bézier)."""
    n = len(puntos)
    if n < 2:
        return ""
    if n == 2:
        return f"M{_fmt(puntos[0][0])} {_fmt(puntos[0][1])} L{_fmt(puntos[1][0])} {_fmt(puntos[1][1])}"
    pts = list(puntos)
    d = [f"M{_fmt(pts[0][0])} {_fmt(pts[0][1])}"]
    limite = n if cerrada else n - 1
    k = float(tension) / 3.0
    for i in range(limite):
        p0 = pts[(i - 1) % n] if cerrada else pts[max(0, i - 1)]
        p1 = pts[i]
        p2 = pts[(i + 1) % n] if cerrada else pts[min(n - 1, i + 1)]
        p3 = pts[(i + 2) % n] if cerrada else pts[min(n - 1, i + 2)]
        c1x = p1[0] + (p2[0] - p0[0]) * k
        c1y = p1[1] + (p2[1] - p0[1]) * k
        c2x = p2[0] - (p3[0] - p1[0]) * k
        c2y = p2[1] - (p3[1] - p1[1]) * k
        d.append(f"C{_fmt(c1x)} {_fmt(c1y)} {_fmt(c2x)} {_fmt(c2y)} {_fmt(p2[0])} {_fmt(p2[1])}")
    if cerrada:
        d.append("Z")
    return " ".join(d)


def capsula(p1: tuple[float, float], p2: tuple[float, float], r1: float, r2: float) -> str:
    """Forma orgánica ahusada entre dos puntos (ideal para brazos, muslos, antebrazos, colas)."""
    x1, y1 = float(p1[0]), float(p1[1])
    x2, y2 = float(p2[0]), float(p2[1])
    dx, dy = x2 - x1, y2 - y1
    dist = math.hypot(dx, dy)
    if dist < 1e-4:
        r = max(r1, r2)
        return (f"M{_fmt(x1 - r)} {_fmt(y1)} "
                f"A{_fmt(r)} {_fmt(r)} 0 1 0 {_fmt(x1 + r)} {_fmt(y1)} "
                f"A{_fmt(r)} {_fmt(r)} 0 1 0 {_fmt(x1 - r)} {_fmt(y1)} Z")
    ang = math.atan2(dy, dx)
    # Normal perpendicular a la línea central; tangente exacta para r1 != r2.
    sin_beta = max(-0.98, min(0.98, (r1 - r2) / dist))
    beta = math.asin(sin_beta)
    a_izq = ang + math.pi / 2 - beta
    a_der = ang - math.pi / 2 + beta
    p1l = (x1 + math.cos(a_izq) * r1, y1 + math.sin(a_izq) * r1)
    p1r = (x1 + math.cos(a_der) * r1, y1 + math.sin(a_der) * r1)
    p2l = (x2 + math.cos(a_izq) * r2, y2 + math.sin(a_izq) * r2)
    p2r = (x2 + math.cos(a_der) * r2, y2 + math.sin(a_der) * r2)
    return (
        f"M{_fmt(p1l[0])} {_fmt(p1l[1])} "
        f"L{_fmt(p2l[0])} {_fmt(p2l[1])} "
        f"A{_fmt(r2)} {_fmt(r2)} 0 1 0 {_fmt(p2r[0])} {_fmt(p2r[1])} "
        f"L{_fmt(p1r[0])} {_fmt(p1r[1])} "
        f"A{_fmt(r1)} {_fmt(r1)} 0 1 0 {_fmt(p1l[0])} {_fmt(p1l[1])} Z"
    )


def trazo_pincel(puntos: list[tuple[float, float]], grosores: list[float] | float,
                 color: str, cerrada: bool = False) -> str:
    """Trazo entintado de grosor variable (simula plumilla/pincel digital)."""
    n = len(puntos)
    if n < 2:
        return ""
    if isinstance(grosores, (int, float)):
        g_list = [float(grosores)] * n
    else:
        g_list = [float(v) for v in grosores]
        if len(g_list) < n:
            g_list = g_list + [g_list[-1]] * (n - len(g_list))
    izq, der = [], []
    for i in range(n):
        p_prev = puntos[(i - 1) % n] if cerrada else puntos[max(0, i - 1)]
        p_next = puntos[(i + 1) % n] if cerrada else puntos[min(n - 1, i + 1)]
        tx, ty = p_next[0] - p_prev[0], p_next[1] - p_prev[1]
        L = math.hypot(tx, ty) or 1.0
        nx, ny = -ty / L, tx / L
        w = max(0.2, g_list[i]) * 0.5
        izq.append((puntos[i][0] + nx * w, puntos[i][1] + ny * w))
        der.append((puntos[i][0] - nx * w, puntos[i][1] - ny * w))
    contorno = izq + list(reversed(der))
    return f'<path d="{curva_catmull_rom(contorno, cerrada=True, tension=0.4)}" fill="{color}"/>'


def forma_simetrica(mitad_izq: list[tuple[float, float]], cx: float,
                    cerrada: bool = True, tension: float = 0.5) -> str:
    """Genera un path simétrico respecto a x=cx a partir de los puntos de la mitad izquierda."""
    espejo = [(2 * cx - x, y) for x, y in reversed(mitad_izq)]
    # Evitar duplicar vértices exactamente sobre el eje central.
    if espejo and abs(espejo[0][0] - mitad_izq[-1][0]) < 0.2 and abs(espejo[0][1] - mitad_izq[-1][1]) < 0.2:
        espejo = espejo[1:]
    if espejo and abs(espejo[-1][0] - mitad_izq[0][0]) < 0.2 and abs(espejo[-1][1] - mitad_izq[0][1]) < 0.2:
        espejo = espejo[:-1]
    return curva_catmull_rom(list(mitad_izq) + espejo, cerrada=cerrada, tension=tension)


def gradiente_lineal(gid: str, paradas: list[tuple[float, str, float]] | list[tuple[float, str]],
                     x1: float = 0, y1: float = 0, x2: float = 0, y2: float = 1) -> str:
    """Crea un `<linearGradient>` compacto para `<defs>`."""
    stops = []
    for s in paradas:
        if len(s) == 3:
            off, col, op = s
            stops.append(f'<stop offset="{off:.2f}" stop-color="{col}" stop-opacity="{op:.2f}"/>')
        else:
            off, col = s
            stops.append(f'<stop offset="{off:.2f}" stop-color="{col}"/>')
    return (f'<linearGradient id="{gid}" x1="{x1:.2f}" y1="{y1:.2f}" x2="{x2:.2f}" y2="{y2:.2f}">'
            + "".join(stops) + "</linearGradient>")


def gradiente_radial(gid: str, paradas: list[tuple[float, str, float]] | list[tuple[float, str]],
                     cx: float = 0.5, cy: float = 0.35, r: float = 0.65) -> str:
    """Crea un `<radialGradient>` compacto para `<defs>`."""
    stops = []
    for s in paradas:
        if len(s) == 3:
            off, col, op = s
            stops.append(f'<stop offset="{off:.2f}" stop-color="{col}" stop-opacity="{op:.2f}"/>')
        else:
            off, col = s
            stops.append(f'<stop offset="{off:.2f}" stop-color="{col}"/>')
    return (f'<radialGradient id="{gid}" cx="{cx:.2f}" cy="{cy:.2f}" r="{r:.2f}">'
            + "".join(stops) + "</radialGradient>")


def cel_path(d: str, fill: str, stroke: str = "#083C47", stroke_width: float = 5.5,
             sombra_d: str = "", sombra_color: str = "", sombra_op: float = 0.35,
             luz_d: str = "", luz_color: str = "#FFFFFF", luz_op: float = 0.45,
             clip_id: str = "", stroke_linecap: str = "round",
             stroke_linejoin: str = "round") -> str:
    """Renderiza una forma con estilo ilustración cel-shading: relleno + sombra + luz + contorno."""
    out = [f'<path d="{d}" fill="{fill}"/>']
    if sombra_d or luz_d:
        capas_int = []
        if sombra_d:
            sc = sombra_color or oscurecer(fill, 0.32) if fill.startswith("#") else "#0B7279"
            capas_int.append(f'<path d="{sombra_d}" fill="{sc}" opacity="{sombra_op:.2f}"/>')
        if luz_d:
            capas_int.append(f'<path d="{luz_d}" fill="{luz_color}" opacity="{luz_op:.2f}"/>')
        if clip_id:
            out.append(f'<g clip-path="url(#{clip_id})">{"".join(capas_int)}</g>')
        else:
            out.extend(capas_int)
    if stroke and stroke_width > 0:
        out.append(f'<path d="{d}" fill="none" stroke="{stroke}" stroke-width="{_fmt(stroke_width)}" '
                   f'stroke-linecap="{stroke_linecap}" stroke-linejoin="{stroke_linejoin}"/>')
    return "".join(out)


def espejar_grupo_x(svg_inner: str, cx: float) -> str:
    """Envuelve un fragmento SVG en un espejo horizontal respecto al eje x=cx."""
    return f'<g transform="translate({_fmt(2 * cx)} 0) scale(-1 1)">{svg_inner}</g>'


# ====================================================================== carga y registro
def listar_plantillas() -> list[dict]:
    """Lista las plantillas disponibles en `plantillas/` (.py y .json)."""
    if not DIR_PLANTILLAS.is_dir():
        return []
    salida = []
    for ruta in sorted(DIR_PLANTILLAS.iterdir()):
        if ruta.name.startswith("_"):
            continue
        if ruta.suffix.lower() not in (".py", ".json"):
            continue
        try:
            info = _meta_plantilla(ruta)
            salida.append(info)
        except (Exception, SystemExit) as e:       # el código de una plantilla puede hacer cualquier cosa al cargarse
            salida.append({"nombre": ruta.stem, "archivo": str(ruta), "error": str(e)})
    return salida


def _meta_plantilla(ruta: Path) -> dict:
    if ruta.suffix.lower() == ".json":
        data = json.loads(ruta.read_text(encoding="utf-8-sig"))
        return {
            "nombre": data.get("nombre") or ruta.stem,
            "archivo": str(ruta),
            "tipo": "json",
            "descripcion": data.get("descripcion", ""),
            "poses": sorted((data.get("poses") or {}).keys()),
            "expresiones": sorted((data.get("expresiones") or {}).keys()),
            "paletas": sorted((data.get("paletas") or {}).keys()),
            "personaje": (data.get("ficha") or {}).get("id"),
        }
    mod = _importar_modulo(ruta)
    return {
        "nombre": getattr(mod, "NOMBRE", ruta.stem),
        "archivo": str(ruta),
        "tipo": "python",
        "descripcion": getattr(mod, "DESCRIPCION", ""),
        "poses": sorted((getattr(mod, "POSES", None) or {}).keys()),
        "expresiones": sorted((getattr(mod, "EXPRESIONES", None) or {}).keys()),
        "paletas": sorted((getattr(mod, "PALETAS", None) or {}).keys()),
        "lienzo": list(getattr(mod, "LIENZO", (640, 960))),
        "personaje": (getattr(mod, "FICHA", None) or {}).get("id"),
    }


def _importar_modulo(ruta: Path):
    spec = importlib.util.spec_from_file_location(f"vectorizador_plantilla_{ruta.stem}", str(ruta))
    if spec is None or spec.loader is None:
        raise ValueError(f"No se pudo cargar la plantilla: {ruta}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _resolver_ruta_plantilla(nombre_o_ruta: str | Path) -> Path:
    p = Path(nombre_o_ruta)
    if p.exists() and p.is_file():
        return p
    for ext in (".py", ".json"):
        cand = DIR_PLANTILLAS / f"{nombre_o_ruta}{ext}"
        if cand.exists():
            return cand
    disponibles = [item["nombre"] for item in listar_plantillas()]
    raise ValueError(
        f"Plantilla no encontrada: {nombre_o_ruta!r}. Disponibles: {', '.join(disponibles) or 'ninguna'}"
    )


def ficha(nombre_o_ruta: str | Path) -> dict | None:
    """La FICHA de personaje de una plantilla (ver `personajes.py`), o None si no la declara."""
    ruta = _resolver_ruta_plantilla(nombre_o_ruta)
    if ruta.suffix.lower() == ".json":
        return json.loads(ruta.read_text(encoding="utf-8-sig")).get("ficha")
    return getattr(_importar_modulo(ruta), "FICHA", None)


def ficha_de_modelo(modelo: piezas.ModeloRig, meta: dict) -> dict:
    """La ficha del modelo; un rig.json exportado no la lleva, así que se busca en la plantilla de la que salió."""
    if meta.get("ficha"):
        return meta["ficha"]
    try:
        return (ficha(modelo.plantilla) if modelo.plantilla else None) or {}
    except (ValueError, OSError):              # rig de una plantilla que ya no está
        return {}


def construir_modelo(nombre_o_ruta: str | Path, paleta: str | dict | None = None,
                     opciones: dict | None = None) -> tuple[piezas.ModeloRig, dict]:
    """Construye un `ModeloRig` completo desde una plantilla Python o JSON."""
    ruta = _resolver_ruta_plantilla(nombre_o_ruta)
    if ruta.suffix.lower() == ".json":
        data = json.loads(ruta.read_text(encoding="utf-8-sig"))
        pal = _resolver_paleta(paleta, data.get("paletas") or {}, data.get("paleta") or {})
        rig_dict = data.get("rig") or data
        modelo = piezas.ModeloRig.desde_dict(rig_dict)
        if pal:
            modelo.paleta = pal
        meta = {"poses": data.get("poses") or {}, "expresiones": data.get("expresiones") or {},
                "paletas": data.get("paletas") or {}, "cadenas_ik": data.get("cadenas_ik") or {},
                "anclas_accesorio": data.get("anclas_accesorio") or {}, "ficha": data.get("ficha"),
                "vista_espalda": data.get("vista_espalda") or {}}
        return modelo, meta

    mod = _importar_modulo(ruta)
    pal_presets = getattr(mod, "PALETAS", None) or {}
    pal_base = getattr(mod, "PALETA_BASE", None) or {}
    pal = _resolver_paleta(paleta, pal_presets, pal_base)
    if not hasattr(mod, "construir"):
        raise ValueError(f"La plantilla Python {ruta.name} debe definir construir(paleta, opciones).")
    modelo = mod.construir(pal, dict(opciones or {}))
    if not isinstance(modelo, piezas.ModeloRig):
        raise ValueError(f"construir() en {ruta.name} debe devolver un piezas.ModeloRig.")
    if not modelo.plantilla:
        modelo.plantilla = getattr(mod, "NOMBRE", ruta.stem)
    if not modelo.paleta and pal:
        modelo.paleta = dict(pal)
    meta = {
        "nombre": getattr(mod, "NOMBRE", ruta.stem),
        "descripcion": getattr(mod, "DESCRIPCION", ""),
        "poses": getattr(mod, "POSES", None) or {},
        "expresiones": getattr(mod, "EXPRESIONES", None) or {},
        "paletas": pal_presets,
        "cadenas_ik": getattr(mod, "CADENAS_IK", None) or {},
        "anclas_accesorio": getattr(mod, "ANCLAS_ACCESORIO", None) or {},
        "ficha": getattr(mod, "FICHA", None),
        "vista_espalda": mod.vista_espalda(modelo.paleta) if hasattr(mod, "vista_espalda") else {},
    }
    return modelo, meta


def _resolver_paleta(paleta: str | dict | None, presets: dict, base: dict) -> dict:
    out = dict(base or {})
    if paleta is None or paleta == "":
        return out
    if isinstance(paleta, dict):
        out.update(paleta)
        return out
    s = str(paleta).strip()
    if s.startswith("{"):
        out.update(json.loads(s))
        return out
    if s in presets:
        out.update(presets[s])
        return out
    raise ValueError(f"Paleta desconocida: {s!r}. Opciones: {', '.join(sorted(presets)) or 'base'}")


def combinar_pose(meta: dict, pose: str | dict | None = None,
                  expresion: str | dict | None = None) -> dict:
    """Combina pose nombrada/JSON + expresión facial nombrada/JSON en un solo dict de pose."""
    res: dict[str, Any] = {}
    poses_map = meta.get("poses") or {}
    expr_map = meta.get("expresiones") or {}

    def _mezclar(bloque: dict):
        src = bloque.get("piezas", bloque) if isinstance(bloque, dict) else {}
        if isinstance(bloque, dict) and bloque.get("ik"):
            res.setdefault("ik", {})
            res["ik"].update(bloque["ik"])
        for pid, vals in src.items():
            if not isinstance(vals, dict):
                continue
            dst = res.setdefault(str(pid), {})
            dst.update(vals)

    if pose:
        if isinstance(pose, str):
            s = pose.strip()
            if s.startswith("{"):
                _mezclar(json.loads(s))
            elif s in poses_map:
                _mezclar(poses_map[s])
            else:
                p = Path(s)
                if p.exists():
                    _mezclar(json.loads(p.read_text(encoding="utf-8-sig")))
                else:
                    raise ValueError(f"Pose desconocida: {s!r}. Disponibles: {', '.join(sorted(poses_map))}")
        elif isinstance(pose, dict):
            _mezclar(pose)

    if expresion:
        if isinstance(expresion, str):
            s = expresion.strip()
            if s.startswith("{"):
                _mezclar(json.loads(s))
            elif s in expr_map:
                _mezclar(expr_map[s])
            else:
                raise ValueError(f"Expresión desconocida: {s!r}. Disponibles: {', '.join(sorted(expr_map))}")
        elif isinstance(expresion, dict):
            _mezclar(expresion)

    return res


def render_plantilla(nombre_o_ruta: str | Path, paleta: str | dict | None = None,
                     pose: str | dict | None = None, expresion: str | dict | None = None,
                     accesorios: list[dict] | None = None, alto: int = 2000,
                     fondo: str = "", opciones: dict | None = None) -> dict:
    """Genera SVG/PNG transparente desde una plantilla con pose, expresión y accesorios auto-anclados."""
    modelo, meta = construir_modelo(nombre_o_ruta, paleta=paleta, opciones=opciones)
    pose_final = combinar_pose(meta, pose=pose, expresion=expresion)

    # Resolver IK declarativo si la pose lo incluye.
    ik_req = pose_final.pop("ik", None)
    if ik_req and isinstance(ik_req, dict):
        cadenas = meta.get("cadenas_ik") or {}
        pose_final = animacion.aplicar_ik_a_pose(modelo, pose_final, ik_req, cadenas=cadenas)

    r = animacion.posar_rig(modelo, pose_final, alto=alto)
    anclas = piezas.anclas_mundo(modelo, r["pose"])
    svg_out = r["svg"]
    png_out = r["png"]
    ancho_out, alto_out = r["ancho"], r["alto"]

    if accesorios:
        # Componer accesorios sobre el rig usando anclas transformadas automáticamente.
        elem_base = {"fuente": svg_out, "x": 0, "y": 0, "escala": 1.0, "z": 0}
        elems = [elem_base]
        # Extraer viewBox del SVG posado para alinear las coordenadas del mundo de las anclas.
        _, _, vb = creativo._svg_dim(svg_out)
        sx = ancho_out / vb[2]
        sy = alto_out / vb[3]
        anclas_cfg = meta.get("anclas_accesorio") or {}
        for i, acc in enumerate(accesorios):
            if not isinstance(acc, dict) or not acc.get("tipo"):
                continue
            tipo = str(acc["tipo"])
            ancla_nombre = acc.get("ancla") or anclas_cfg.get(tipo, {}).get("ancla")
            if ancla_nombre and ancla_nombre in anclas:
                ax, ay = anclas[ancla_nombre]
                px = (ax - vb[0]) * sx + float(acc.get("dx", 0)) * sx
                py = (ay - vb[1]) * sy + float(acc.get("dy", 0)) * sy
                usar_ancla = True
            else:
                px = float(acc.get("x", ancho_out * 0.5))
                py = float(acc.get("y", alto_out * 0.5))
                usar_ancla = bool(acc.get("anclar", False))
            esc_base = float(anclas_cfg.get(tipo, {}).get("escala", 1.0))
            esc = float(acc.get("escala", esc_base)) * (alto_out / max(1.0, modelo.alto))
            rot = float(acc.get("rot", anclas_cfg.get(tipo, {}).get("rot", 0.0)))
            z = float(acc.get("z", anclas_cfg.get(tipo, {}).get("z", 10 + i)))
            elems.append({
                "fuente": {"accesorio": tipo, "color": acc.get("color")},
                "x": px, "y": py, "escala": esc, "rot": rot,
                "espejo": bool(acc.get("espejo", False)),
                "anclar": usar_ancla, "z": z,
            })
        comp = creativo.componer({"elementos": elems}, alto=alto)
        svg_out, png_out = comp["svg"], comp["png"]
        ancho_out, alto_out = comp["ancho"], comp["alto"]

    if fondo:
        png_out = animacion._render_svg_png(svg_out, ancho_out, alto_out, fondo=fondo)

    return {
        "svg": svg_out,
        "png": png_out,
        "ancho": ancho_out,
        "alto": alto_out,
        "modelo": modelo,
        "meta": meta,
        "pose": r["pose"],
        "anclas": anclas,
    }
