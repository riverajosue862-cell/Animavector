"""Modelo 3D liviano de un rig cut-out: extrusión 2.5D de las piezas vectoriales.

Salida principal GLB (glTF binario): una malla por capa de color, con material PBR del color,
origen de cada pieza en su pivote y jerarquía padre→hijo (lista para animar en cualquier motor
3D: Three.js, Blender, Unity, Godot...). También exporta OBJ y STL (malla única para impresión).

No usa fotogrametría: las piezas ya son vectores planos; extruirlas es exacto y barato.
"""
from __future__ import annotations

import io
from dataclasses import dataclass

import numpy as np

from . import geometria as g
from . import piezas as pz


@dataclass
class Opciones3D:
    profundidad: float = 0.12     # fracción del lado mayor del lienzo (grosor de extrusión)
    formato: str = "glb"          # glb | obj | stl
    pivotes: bool = True          # GLB: origen de cada pieza en su pivote + jerarquía de padres
    colores: bool = True          # GLB: materiales por color
    simplificar: float = 0.0      # tolerancia px para simplificar contornos (0 = automático)
    escala: float = 1.0           # 1 px de imagen = `escala` unidades 3D
    area_min: float = 0.5         # px²: polígonos más chicos se descartan

    @classmethod
    def desde_dict(cls, d: dict | None) -> "Opciones3D":
        o = cls()
        for k, v in (d or {}).items():
            if hasattr(o, k) and v is not None and v != "":
                tipo = type(getattr(o, k))
                if tipo is bool:
                    v = v if isinstance(v, bool) else str(v).lower() in ("1", "true", "si", "sí", "on")
                setattr(o, k, tipo(v))
        o.profundidad = max(0.005, min(2.0, o.profundidad))
        o.simplificar = max(0.0, min(20.0, o.simplificar))
        o.escala = max(0.001, min(1000.0, o.escala))
        o.formato = (o.formato or "glb").lower()
        if o.formato == "gltf":
            o.formato = "glb"
        return o


def _poligono_de_subtrazos(subtrazos, tol: float, area_min: float, escala: float):
    """Subtrazos (regla even-odd) -> geometría shapely en coords 3D (x, -y)·escala."""
    from shapely.geometry import Polygon
    res = None
    for p0, cubs in subtrazos:
        pts = g.aplanar(p0, cubs, tol)
        if len(pts) < 3:
            continue
        anillo = [(x * escala, -y * escala) for x, y in pts]
        try:
            pol = Polygon(anillo)
            if not pol.is_valid:
                pol = pol.buffer(0)
            if pol.is_empty:
                continue
            res = pol if res is None else res.symmetric_difference(pol)
        except Exception:
            continue
    if res is None or res.is_empty:
        return None
    if res.area < area_min * escala * escala:
        return None
    return res


def _mallas_de_pieza(pieza: pz.Pieza, profundidad: float, tol: float, area_min: float,
                     escala: float, local: bool, colores: bool) -> list:
    import trimesh
    from shapely.geometry import MultiPolygon, Polygon

    ox, oy = (pieza.pivote[0], pieza.pivote[1]) if local else (0.0, 0.0)
    mallas = []
    for capa in pieza.capas:
        if not capa.subtrazos:
            continue
        geo = _poligono_de_subtrazos(capa.subtrazos, tol, area_min, escala)
        if geo is None:
            continue
        try:
            geo = geo.simplify(max(tol, 0.01) * escala, preserve_topology=True)
            if isinstance(geo, Polygon):
                partes = [geo]
            elif isinstance(geo, MultiPolygon):
                partes = list(geo.geoms)
            else:
                partes = [x for x in getattr(geo, "geoms", []) if isinstance(x, Polygon)]
        except Exception:
            partes = [geo] if isinstance(geo, Polygon) else []
        for pol in partes:
            if pol.is_empty or pol.area < area_min * escala * escala:
                continue
            try:
                m = trimesh.creation.extrude_polygon(pol, height=profundidad)
            except Exception:
                try:
                    pol = pol.buffer(0)
                    m = trimesh.creation.extrude_polygon(pol, height=profundidad)
                except Exception:
                    continue
            # coords actuales: (x, -y)·escala ; mover al origen de la pieza
            if local:
                m.apply_translation([-ox * escala, oy * escala, 0.0])
            if colores:
                r = int(capa.color[1:3], 16)
                gg = int(capa.color[3:5], 16)
                b = int(capa.color[5:7], 16)
                try:
                    mat = trimesh.visual.material.PBRMaterial(
                        name=f"mat_{capa.color[1:]}", baseColorFactor=[r, gg, b, 255],
                        metallicFactor=0.0, roughnessFactor=0.8, doubleSided=True)
                    m.visual = trimesh.visual.TextureVisuals(material=mat)
                except Exception:
                    m.visual = trimesh.visual.ColorVisuals(
                        m, face_colors=np.tile([r, gg, b, 255], (len(m.faces), 1)))
            m.metadata["color"] = capa.color
            mallas.append(m)
    return mallas


def modelo_3d(modelo: pz.ModeloRig, opciones: Opciones3D | dict | None = None) -> dict:
    """ModeloRig -> {'bytes', 'formato', 'mime', 'stats'}."""
    try:
        import trimesh
    except Exception as e:  # pragma: no cover
        raise RuntimeError("Falta trimesh para exportar 3D (pip install trimesh mapbox-earcut shapely).") from e
    op = opciones if isinstance(opciones, Opciones3D) else Opciones3D.desde_dict(opciones)
    if not modelo.piezas:
        raise ValueError("El rig no tiene piezas.")
    W, H = modelo.ancho, modelo.alto
    escala = float(op.escala)
    profundidad = float(op.profundidad) * max(W, H) * escala
    tol = float(op.simplificar) if op.simplificar > 0 else 0.6
    local = bool(op.pivotes and op.formato == "glb")
    por_id = {p.id: p for p in modelo.piezas}

    escena = trimesh.Scene()
    armadas = []  # (pieza, mallas mundiales) para OBJ/STL o stats
    for p in modelo.orden_dibujo():
        mallas = _mallas_de_pieza(p, profundidad, tol, op.area_min, escala, local, op.colores)
        if not mallas:
            continue
        px, py = p.pivote
        if local:
            frame = f"pieza_{p.id}"
            if p.padre and p.padre in por_id:
                q = por_id[p.padre]
                T = trimesh.transformations.translation_matrix(
                    [(px - q.pivote[0]) * escala, -(py - q.pivote[1]) * escala, 0.0])
                padre = f"pieza_{p.padre}"
            else:
                T = trimesh.transformations.translation_matrix([px * escala, -py * escala, 0.0])
                padre = "world"
            escena.graph.update(frame_to=frame, frame_from=padre, matrix=T)
            for j, m in enumerate(mallas):
                nombre = f"{p.id}__{j}_{m.metadata.get('color', '#000')[1:]}"
                escena.add_geometry(m, node_name=nombre, geom_name=nombre, parent_node_name=frame,
                                    transform=np.eye(4))
            for m in mallas:
                mw = m.copy()
                mw.apply_translation([px * escala, -py * escala, 0.0])
                armadas.append(mw)
        else:
            for m in mallas:
                armadas.append(m)
        # en exportación plana (obj/stl) o GLB sin pivotes, mallas ya están en coordenadas mundo si local=False
        if not local:
            pass
    if not armadas:
        raise ValueError("No se pudo extruir ninguna pieza (¿contornos vacíos?).")

    total_v = int(sum(len(m.vertices) for m in armadas))
    total_f = int(sum(len(m.faces) for m in armadas))
    if op.formato == "glb":
        if local:
            datos = escena.export(file_type="glb")
        else:
            esc = trimesh.Scene()
            for i, m in enumerate(armadas):
                esc.add_geometry(m, node_name=f"malla_{i}", geom_name=f"malla_{i}")
            datos = esc.export(file_type="glb")
        mime = "model/gltf-binary"
    elif op.formato == "obj":
        fusion = trimesh.util.concatenate(armadas)
        datos = fusion.export(file_type="obj")
        if isinstance(datos, str):
            datos = datos.encode("utf-8")
        mime = "text/plain"
    elif op.formato == "stl":
        fusion = trimesh.util.concatenate(armadas)
        datos = fusion.export(file_type="stl")
        mime = "model/stl"
    else:
        raise ValueError(f"Formato 3D no soportado: {op.formato!r} (glb | obj | stl)")
    if isinstance(datos, str):
        datos = datos.encode("utf-8")
    ancho_u = W * escala
    alto_u = H * escala
    stats = {
        "formato": op.formato, "piezas": len({p.id for p in modelo.piezas}),
        "mallas": len(armadas), "vertices": total_v, "caras": total_f,
        "ancho": round(ancho_u, 2), "alto": round(alto_u, 2), "profundidad": round(profundidad, 2),
        "bytes": len(datos), "jerarquia": bool(local), "colores": bool(op.colores),
    }
    return {"bytes": bytes(datos), "formato": op.formato, "mime": mime, "stats": stats}
