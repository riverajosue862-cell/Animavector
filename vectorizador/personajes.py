"""Personajes: qué necesita saber el motor de coreografías sobre el cuerpo de cada uno.

Una plantilla (`plantillas/<nombre>.py` o `.json`) se vuelve personaje al declarar su ficha:

    FICHA = {"id": "robot", "nombre": "Robot"}

Todo lo demás es opcional: las medidas salen del rig (pivotes, anclas y cajas) y `medidas` corrige las que hagan falta.
Los movimientos de la biblioteca están escritos en el lienzo de Kitzu (640x960). `adaptar` los traduce, cuadro por
cuadro, al cuerpo de cada personaje: los pies caen a su propio ancho y las manos llegan a SU pecho, cara o cadera.
Con medidas iguales a las de Kitzu no hace nada, así que sus animaciones no cambian.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, fields
from pathlib import Path

import numpy as np

from . import animacion, limites, piezas, plantillas

LADOS = ("izq", "der")
# Piezas sin las que no se puede animar -> padre que deben tener.
PIEZAS = {"torso": None, "cabeza": "torso",
          **{f"{p}-{lado}": (padre if padre == "torso" else f"{padre}-{lado}") for lado in LADOS
             for p, padre in (("brazo", "torso"), ("antebrazo", "brazo"), ("mano", "antebrazo"),
                              ("muslo", "torso"), ("pierna", "muslo"))}}
OPCIONALES = {"colas": "sin cola", "ojos": "la cara no cambiará de mirada", "boca": "la cara no cambiará de boca"}
# Lo que usa la biblioteca y con qué se sustituye si el personaje no lo tiene.
EXPRESIONES = {"alegre": (), "feliz": ("alegre",), "seria": ("alegre",), "determinada": ("seria", "alegre"),
               "grito": ("feliz", "alegre"), "sorpresa": ("feliz", "alegre"), "parpadeo": ("alegre",)}
MANOS = ("abierta", "puno", "agarra", "senala")


@dataclass(frozen=True)
class Personaje:
    """Geometría y estilo de un rig frontal. Los valores por defecto son las medidas en que están escritos los
    movimientos (Kitzu), en px del lienzo de la plantilla."""
    id: str
    nombre: str
    plantilla: str
    paleta: str | None = None
    numero: str = ""
    paleta_8bit: str = "plantilla"
    filtro_calidos: bool = False                 # 8 bits: quita halos cálidos (solo si el personaje es de colores fríos)
    lienzo: tuple[int, int] = (800, 1080)        # lienzo ampliado: margen para saltos, brazos arriba y desplazamientos
    off: tuple[int, int] = (80, 120)             # dónde cae el lienzo de la plantilla dentro del ampliado
    eje_x: float = 320.0
    suelo: float = 902                           # suela del pie en el lienzo de la plantilla
    efector: dict = field(default_factory=lambda: {"izq": (266.0, 892.0), "der": (374.0, 892.0)})
    cadera_pierna: dict = field(default_factory=lambda: {"izq": (274.0, 592.0), "der": (366.0, 592.0)})
    alcance: float = 299.0                       # muslo + pierna
    cola_pivote_y: float = 624.0                 # la cola central cuelga de y=624 ...
    cola_largo: float = 222.0                    # ... hasta y=846
    cola_abajo_max: float = 896.0                # lo más bajo que puede llegar una cola (el suelo está en 902)
    sx_min: float = 0.38                         # perfil mínimo al girar 90 grados
    # hombro, codo y muñeca (pivotes de brazo, antebrazo y mano)
    brazo: dict = field(default_factory=lambda: {"izq": ((236.0, 396.0), (208.0, 496.0), (180.0, 588.0)),
                                                 "der": ((404.0, 396.0), (432.0, 496.0), (460.0, 588.0))})
    alturas: tuple = (178.0, 316.0, 396.0, 494.0, 568.0)     # coronilla, boca, hombro, pecho, cadera
    barbilla: float = 360.0                      # una mano más alta que esto pasa por delante de la cabeza
    cabeza_ancho: float = 170.0                  # medio ancho de la cabeza
    torso_ancho: float = 85.0                    # medio ancho del torso (lo que tapa de espalda)


CANON = Personaje("canon", "Medidas de la biblioteca de movimientos", "")
MEDIDAS = tuple(f.name for f in fields(Personaje) if f.name not in ("id", "nombre", "plantilla", "paleta", "numero",
                                                                   "paleta_8bit", "filtro_calidos"))
CLAVES_FICHA = {"id", "nombre", "paleta", "numero", "paleta_8bit", "filtro_calidos", "medidas", "colores"}


# ====================================================================== medidas desde el rig
def _pt(p) -> tuple[float, float]:
    return float(p[0]), float(p[1])


def _largo(*puntos) -> float:
    return sum(math.dist(a, b) for a, b in zip(puntos, puntos[1:]))


def problemas_de_piezas(modelo: piezas.ModeloRig) -> list[str]:
    padres = {p.id: p.padre for p in modelo.piezas}
    faltan = [pid for pid in PIEZAS if pid not in padres]
    out = [f"faltan piezas: {', '.join(faltan)}"] if faltan else []
    out += [f"{pid} debe colgar de {padre} (cuelga de {padres[pid] or 'nada'})"
            for pid, padre in PIEZAS.items() if pid in padres and padre and padres[pid] != padre]
    for pid, padre in (("ojos", "cabeza"), ("boca", "cabeza")):
        if pid in padres and padres[pid] != padre:
            out.append(f"{pid} debe colgar de {padre} (cuelga de {padres[pid] or 'nada'})")
    if padres.get("colas"):
        out.append(f"colas debe ser raíz, sin padre (cuelga de {padres['colas']})")
    return out


def completar_anclas(modelo: piezas.ModeloRig) -> None:
    """Pone las anclas de manos y pies que falten: el centro de la mano y la suela del pie."""
    for lado in LADOS:
        pierna = modelo.por_id(f"pierna-{lado}")
        if f"pie_{lado}" not in pierna.anclas:
            x, y, w, h = pierna.bbox
            pierna.anclas[f"pie_{lado}"] = [float(pierna.pivote[0]), float(y + h)]
        mano = modelo.por_id(f"mano-{lado}")
        if f"mano_{lado}" not in mano.anclas:
            mano.anclas[f"mano_{lado}"] = [float(v) for v in mano.centroide]


def _medida_valida(clave: str, v) -> bool:
    num = lambda x: isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)  # noqa: E731
    lista = lambda x, n: isinstance(x, (list, tuple)) and len(x) == n  # noqa: E731
    punto = lambda x: lista(x, 2) and all(map(num, x))  # noqa: E731
    if clave in ("efector", "cadera_pierna", "brazo"):
        return (isinstance(v, dict) and set(v) <= set(LADOS)
                and all(punto(x) if clave != "brazo" else lista(x, 3) and all(map(punto, x)) for x in v.values()))
    if clave == "alturas":
        return lista(v, 5) and all(map(num, v))
    if clave in ("lienzo", "off"):
        return punto(v) and all(float(x).is_integer() for x in v) and (clave == "off" or min(v) > 0)
    return num(v) and (v > 0 or clave == "eje_x")


def medir(modelo: piezas.ModeloRig, meta: dict, dadas: dict | None = None) -> dict:
    """Todas las medidas de `Personaje`, sacadas del rig; `dadas` manda sobre lo calculado."""
    malas = problemas_de_piezas(modelo)
    if malas:
        raise ValueError(f"El rig {modelo.plantilla or ''} no sirve como personaje: {'; '.join(malas)}.")
    completar_anclas(modelo)
    p = {x.id: x for x in modelo.piezas}
    anclas = {k: _pt(v) for x in modelo.piezas for k, v in x.anclas.items()}
    m = dict(dadas or {})
    desconocidas = set(m) - set(MEDIDAS)
    if desconocidas:
        raise ValueError(f"Medidas desconocidas en la ficha: {', '.join(sorted(desconocidas))}. "
                         f"Usa: {', '.join(MEDIDAS)}")
    mal = [c for c, v in m.items() if not _medida_valida(c, v)]
    if mal:
        raise ValueError("Medidas con forma o tipo incorrecto en la ficha: " + "; ".join(
            f"{c}={m[c]!r} (ejemplo: {getattr(CANON, c)!r})" for c in mal))

    def pon(clave, valor):
        m.setdefault(clave, valor)
        return m[clave]

    def por_lado(clave, f):
        d = {lado: f(lado) for lado in LADOS}
        d.update(m.get(clave) or {})
        m[clave] = d
        return d

    eje = pon("eje_x", float(p["torso"].pivote[0]))
    suelo = pon("suelo", max(anclas["pie_izq"][1], anclas["pie_der"][1]))
    caderas = por_lado("cadera_pierna", lambda lado: _pt(p[f"muslo-{lado}"].pivote))
    rodillas = {lado: _pt(p[f"pierna-{lado}"].pivote) for lado in LADOS}
    ky = (suelo - caderas["izq"][1]) / (CANON.suelo - CANON.cadera_pierna["izq"][1])
    cadenas = meta.get("cadenas_ik") or {}

    def tobillo(lado):
        fijo = (cadenas.get(f"pierna_{lado}") or {}).get("efector_punto")
        return _pt(fijo) if fijo else (anclas[f"pie_{lado}"][0], suelo - 10.0 * ky)

    efector = por_lado("efector", tobillo)
    pon("alcance", min(_largo(caderas[lado], rodillas[lado], efector[lado]) for lado in LADOS) - 1.0)
    brazo = por_lado("brazo", lambda lado: tuple(_pt(p[f"{x}-{lado}"].pivote) for x in ("brazo", "antebrazo", "mano")))
    if "colas" in p:
        c = p["colas"]
        pon("cola_pivote_y", float(c.pivote[1]))
        pon("cola_largo", max(1.0, float(c.bbox[1] + c.bbox[3] - c.pivote[1])))
    pon("cola_abajo_max", suelo - 6.0 * ky)

    hombro_y = (brazo["izq"][0][1] + brazo["der"][0][1]) / 2
    medio_hombro = abs(brazo["der"][0][0] - brazo["izq"][0][0]) / 2
    cx, cy, cw, ch = p["cabeza"].bbox
    cadera_y = anclas.get("cadera", (0, caderas["izq"][1]))[1]
    crudas = [anclas.get("cabeza_top", (0, cy))[1], anclas.get("boca", (0, cy + 0.8 * ch))[1], hombro_y,
              anclas.get("pecho", (0, (hombro_y + cadera_y) / 2))[1], cadera_y]
    if "alturas" not in m:           # deben ir de arriba abajo aunque la cabeza sea enorme y tape los hombros
        for i in range(1, len(crudas)):
            crudas[i] = max(crudas[i], crudas[i - 1] + 1.0)
        m["alturas"] = tuple(crudas)
    pon("barbilla", min(float(cy + ch) + 8.0 * ky, hombro_y))
    pon("cabeza_ancho", cw / 2 * 1.18)
    pon("torso_ancho", medio_hombro)

    if "lienzo" not in m or "off" not in m:      # margen para el brazo extendido, los saltos y los pasos
        lejos = max(max(eje - x.bbox[0], x.bbox[0] + x.bbox[2] - eje) for x in modelo.piezas)    # de espalda se voltea
        largo_brazo = max(_largo(*brazo[lado]) for lado in LADOS) * 1.35
        kx = _escala_pasos(efector, m["alcance"])
        lado_x = max(modelo.ancho * 0.625, medio_hombro + largo_brazo + 110 * kx, lejos + 110 * kx)
        arriba = min(cy, hombro_y - largo_brazo) - 115 * ky
        off = (int(math.ceil(lado_x - eje)), int(math.ceil(max(modelo.alto / 8, -arriba))))
        pon("off", off)
        pie = 0.0                                # al cruzar las piernas el pie gira y su punta baja más que la suela
        for lado in LADOS:
            x, y, w, h = p[f"pierna-{lado}"].bbox
            tx, ty = efector[lado]
            pie = max(pie, ty + 1.6 * math.hypot(max(tx - x, x + w - tx), y + h - ty))
        pon("lienzo", (2 * int(math.ceil(lado_x)), int(math.ceil(m["off"][1] + max(modelo.alto, suelo + 58 * ky, pie)))))
    m["off"], m["lienzo"] = tuple(m["off"]), tuple(m["lienzo"])
    m["alturas"] = tuple(float(v) for v in m["alturas"])
    return m


PASO_MAX = 1.7        # paso más ancho que aguanta la biblioteca (mov_s) sin hundir la cadera, por largo de pierna


def _escala_pasos(efector: dict, alcance: float) -> float:
    """Tamaño de los pasos: entre lo que piden el ancho de pies y el largo de pierna. Con uno solo, unas piernas cortas
    y separadas acabarían en split y unas largas y juntas darían pasitos. Con piernas muy cortas manda el tope."""
    ancho = (efector["der"][0] - efector["izq"][0]) / (CANON.efector["der"][0] - CANON.efector["izq"][0])
    largo = alcance / CANON.alcance
    return min(math.sqrt(max(ancho, 0.0) * largo), PASO_MAX * largo)


def apoyo(pj: Personaje) -> float:
    """Un pie levantado menos que esto (px) cuenta como plantado."""
    return pj.alcance / CANON.alcance


# ====================================================================== registro
def desde_plantilla(nombre_o_ruta: str | Path) -> Personaje:
    """Personaje de una plantilla con FICHA (nombre en `plantillas/` o ruta .py/.json)."""
    modelo, meta = plantillas.construir_modelo(nombre_o_ruta, paleta=(plantillas.ficha(nombre_o_ruta) or {}).get("paleta"))
    f = meta.get("ficha")
    if not f:
        raise ValueError(f"La plantilla {nombre_o_ruta} no declara FICHA: no es un personaje animable.")
    sobra = set(f) - CLAVES_FICHA
    if sobra or not f.get("id"):
        raise ValueError(f"FICHA de {nombre_o_ruta}: " + (f"claves desconocidas {sorted(sobra)}" if sobra else "falta 'id'")
                         + f". Usa: {', '.join(sorted(CLAVES_FICHA))}")
    limites.nombre_seguro(f["id"], "id del personaje")           # nombra archivos y la carpeta de salida
    colores = f.get("colores") or {}
    malos = [f"{k}={v}" for k, v in colores.items()
             if k not in ("bandera", "brillo", "tinta") or (v not in modelo.paleta and not str(v).startswith("#"))]
    if malos:
        raise ValueError(f"FICHA de {nombre_o_ruta}: colores incorrectos ({', '.join(malos)}). Usa bandera, brillo o tinta "
                         "con un hex o el nombre de un color de la paleta.")
    ruta = Path(nombre_o_ruta)
    return Personaje(id=str(f["id"]), nombre=str(f.get("nombre") or f["id"]),
                     plantilla=str(ruta) if ruta.is_file() else str(nombre_o_ruta), paleta=f.get("paleta"),
                     numero=str(f.get("numero") or ""), paleta_8bit=f.get("paleta_8bit") or "plantilla",
                     filtro_calidos=bool(f.get("filtro_calidos")),
                     **medir(modelo, meta, f.get("medidas")))


def _repetidas(id_: str, plantilla: str) -> list[str]:
    """Otras plantillas que declaran el mismo id. "kitzu" siempre es de kitzu_ilustrado, aunque haya copias."""
    if id_ == "kitzu" and plantilla == "kitzu_ilustrado":
        return []
    return [n for n in (Path(i["archivo"]).stem for i in plantillas.listar_plantillas() if i.get("personaje") == id_)
            if n != plantilla]


def disponibles() -> tuple[dict[str, Personaje], dict[str, str]]:
    """({id: Personaje}, {plantilla: error}). Una plantilla rota no impide usar las demás; si dos comparten id, ninguna
    lo gana: elegir una en silencio cambiaría el personaje que se anima."""
    buenos, errores = {}, {}
    for info in plantillas.listar_plantillas():
        if not info.get("personaje") and not info.get("error"):
            continue                         # plantilla sin ficha: sirve para dibujar, no para animar
        nombre = Path(info["archivo"]).stem
        try:
            if info.get("error"):
                raise ValueError(info["error"])
            pj = desde_plantilla(nombre)
            otras = _repetidas(pj.id, nombre)
            if otras:
                raise ValueError(f"id repetido: {pj.id!r} también es de {', '.join(otras)}; cambia uno")
            buenos[pj.id] = pj
        except (Exception, SystemExit) as e:  # noqa: BLE001 - el código de la plantilla puede fallar de cualquier forma
            errores[nombre] = f"{type(e).__name__}: {e}"
    return buenos, errores


# ====================================================================== adaptar los movimientos al cuerpo
def es_canon(pj: Personaje) -> bool:
    return all(getattr(pj, c) == getattr(CANON, c) for c in ("eje_x", "suelo", "efector", "cadera_pierna", "alcance",
                                                             "brazo", "alturas"))


def _suave(x: float, a: float, b: float) -> float:
    u = min(1.0, max(0.0, (x - a) / (b - a)))
    return u * u * (3 - 2 * u)


def _altura(y: float, pj: Personaje) -> float:
    """Altura del cuerpo canónico -> la misma parte del cuerpo de `pj` (lineal por tramos y fuera de ellos)."""
    a, b = CANON.alturas, pj.alturas
    if y <= a[0]:
        return b[0] + (y - a[0]) * (b[2] - b[0]) / (a[2] - a[0])
    if y >= a[-1]:
        return b[-1] + (y - a[-1]) * (pj.suelo - b[-1]) / (CANON.suelo - a[-1])
    return float(np.interp(y, a, b))


def _adaptar_brazo(lado: str, r1: float, r2: float, pj: Personaje) -> tuple[float, float]:
    """Ángulos canónicos de brazo y antebrazo -> los de `pj` que ponen la mano en el mismo sitio de SU cuerpo.
    Brazo doblado: manda el lugar (pecho, cara, cadera). Brazo extendido: mandan la dirección y cuánto se estira."""
    h, c, m = CANON.brazo[lado]
    h2, c2, m2 = pj.brazo[lado]
    l1, l2 = math.dist(h, c), math.dist(c, m)
    ang = lambda p, q: math.atan2(q[1] - p[1], q[0] - p[0])  # noqa: E731
    a1 = ang(h, c) + math.radians(r1)
    a2 = ang(c, m) + math.radians(r1 + r2)
    dx = l1 * math.cos(a1) + l2 * math.cos(a2)
    dy = l1 * math.sin(a1) + l2 * math.sin(a2)
    k = _largo(h2, c2, m2) / (l1 + l2)
    ancho = (pj.brazo["der"][0][0] - pj.brazo["izq"][0][0]) / (CANON.brazo["der"][0][0] - CANON.brazo["izq"][0][0])
    lugar = (pj.eje_x + (h[0] + dx - CANON.eje_x) * ancho, _altura(h[1] + dy, pj))
    estirado = (h2[0] + dx * k, h2[1] + dy * k)
    w = _suave(math.hypot(dx, dy) / (l1 + l2), 0.80, 0.97)
    obj = (lugar[0] + (estirado[0] - lugar[0]) * w, lugar[1] + (estirado[1] - lugar[1]) * w)
    codo = math.remainder(a2 - a1, 2 * math.pi)
    n1, n2 = animacion.resolver_ik_2huesos(h2, c2, m2, obj, doblar_izquierda=codo < 0)
    # el mismo giro +-360 que traía la clave: al reproducir anim.json el brazo no da la vuelta larga
    cerca = lambda v, ref: v - 360.0 * round((v - ref) / 360.0)  # noqa: E731
    base1 = math.degrees(ang(h, c) - ang(h2, c2))
    base2 = math.degrees(ang(c, m) - ang(c2, m2)) - base1
    return cerca(n1, r1 + base1), cerca(n2, r2 + base2)


def adaptar(s: dict, pj: Personaje) -> dict:
    """Estado de un cuadro en medidas de la biblioteca -> medidas de `pj`."""
    if es_canon(pj):
        return s
    kx, ky = _escala_pasos(pj.efector, pj.alcance), pj.alcance / CANON.alcance
    s = dict(s)
    # Los pies y el eje llevan la misma escala: un pie quieto en la biblioteca sigue quieto aquí.
    s["cx"] *= kx
    for lado in LADOS:
        x = lado[0]
        s[f"pix_{x}"] = pj.eje_x + (s[f"pix_{x}"] - CANON.eje_x) * kx
        s[f"alt_{x}"] *= ky
        s[f"b{x}"], s[f"ab{x}"] = _adaptar_brazo(lado, s[f"b{x}"], s[f"ab{x}"], pj)
    s["cy"] *= ky
    return s


# ====================================================================== revisión
def revisar_plantilla(nombre_o_ruta: str | Path) -> dict:
    """`revisar` para un id de personaje, una plantilla o una ruta; una plantilla que no abre también se informa."""
    nombre = str(nombre_o_ruta)
    for info in plantillas.listar_plantillas():
        if info.get("personaje") == nombre:
            nombre = Path(info["archivo"]).stem
            break
    ruta = plantillas._resolver_ruta_plantilla(nombre)          # si no existe, que lo diga así
    try:
        modelo, meta = plantillas.construir_modelo(nombre)
    except (Exception, SystemExit) as e:  # noqa: BLE001 - código de la plantilla
        return {"plantilla": nombre, "faltas": [f"la plantilla no se puede abrir: {type(e).__name__}: {e}"], "avisos": []}
    r = {"plantilla": nombre, **revisar(modelo, meta)}
    if not r["faltas"]:
        try:
            pj = desde_plantilla(nombre)
            propia = ruta.resolve().parent == plantillas.DIR_PLANTILLAS.resolve()
            otras = _repetidas(pj.id, ruta.stem) if propia else []
            if otras:
                r["faltas"].append(f"el id {pj.id!r} también es de {', '.join(otras)}: cambia uno")
            from . import coreografia                    # aquí: coreografia importa este módulo
            rig, m = coreografia.construir(pj)
            sp = coreografia.spec_de_accion("mov_s")     # el de pasos más anchos
            infos = coreografia.hornear(rig, m, sp["claves"], sp["cuadros"], sp["fps"])[2]
            baja = max(i["cuadro_cadera_extra"] for i in infos)
            if baja > 0.2 * pj.alcance:
                r["avisos"].append(f"piernas muy cortas para lo separadas que están: en los pasos anchos el cuerpo se hunde "
                                   f"{baja:.0f} px (alarga las piernas o acerca caderas y pies)")
            r.update(id=pj.id, nombre=pj.nombre, medidas={c: getattr(pj, c) for c in MEDIDAS})
        except Exception as e:  # noqa: BLE001 - código de la plantilla
            r["faltas"].append(str(e))
    return r


def revisar(modelo: piezas.ModeloRig, meta: dict) -> dict:
    """Lo que le falta a un rig para ser un personaje completo: {"faltas": [impiden animarlo], "avisos": [...]}."""
    faltas, avisos = problemas_de_piezas(modelo), []
    p = {x.id: x for x in modelo.piezas}
    f = meta.get("ficha") or {}
    if not f:
        faltas.append("la plantilla no declara FICHA (mínimo {'id': ..., 'nombre': ...})")
    if faltas:
        return {"faltas": faltas, "avisos": avisos}
    avisos += [f"no tiene la pieza {pid}: {que}" for pid, que in OPCIONALES.items() if pid not in p]
    dibujada = meta.get("vista_espalda") or {}
    sin = [x for x in ("torso", "cabeza") if x not in dibujada and "espalda" not in {*p[x].variantes_svg, *p[x].variantes}]
    if sin:
        avisos.append(f"sin vista de espalda en {' y '.join(sin)}: no podrá hacer los movimientos con giro")
    ex = meta.get("expresiones") or {}
    faltan = [e for e in EXPRESIONES if e not in ex]
    if faltan and ("ojos" in p or "boca" in p):
        avisos.append(f"expresiones que se sustituirán por otra: {', '.join(faltan)}")
    for nombre in EXPRESIONES:
        for pid in ("ojos", "boca"):
            v = ((ex.get(nombre) or {}).get(pid) or {}).get("variante")
            if v and pid in p and v not in {*p[pid].variantes_svg, *p[pid].variantes}:
                faltas.append(f"la expresión {nombre} usa {pid}/{v}, que no está dibujado")
    for lado in LADOS:
        mano = p[f"mano-{lado}"]
        faltan = [v for v in MANOS if v not in {*mano.variantes_svg, *mano.variantes}]
        if faltan:
            avisos.append(f"mano-{lado} no dibuja: {', '.join(faltan)} (se usa la mano normal)")
        for pid, ancla in ((f"mano-{lado}", f"mano_{lado}"), (f"pierna-{lado}", f"pie_{lado}")):
            if ancla not in p[pid].anclas:
                avisos.append(f"{pid} sin ancla {ancla}: se calcula del dibujo")
    if f.get("numero") and not any("pecho" in x.anclas for x in modelo.piezas):
        avisos.append("tiene número pero no ancla 'pecho': no saldrá en los sprites de 8 bits")
    try:
        m = medir(modelo, meta, f.get("medidas"))
    except ValueError as e:
        return {"faltas": [*faltas, str(e)], "avisos": avisos}
    eje = m["eje_x"]
    pares = {"hombros": [m["brazo"][x][0] for x in LADOS], "codos": [m["brazo"][x][1] for x in LADOS],
             "muñecas": [m["brazo"][x][2] for x in LADOS], "caderas": [m["cadera_pierna"][x] for x in LADOS],
             "pies": [m["efector"][x] for x in LADOS]}
    for nombre, (i, d) in pares.items():
        if i[0] >= d[0]:
            faltas.append(f"{nombre}: el izquierdo debe estar a la izquierda de la pantalla")
        elif abs(i[0] + d[0] - 2 * eje) > 4 or abs(i[1] - d[1]) > 4:
            avisos.append(f"{nombre} no simétricos respecto al eje x={eje:g}: al girar de espalda pueden brincar")
    if any(b <= a for a, b in zip(m["alturas"], m["alturas"][1:])):
        faltas.append("medidas.alturas debe ir de arriba abajo: coronilla, boca, hombro, pecho, cadera")
    for lado in LADOS:
        if min(_largo(*m["brazo"][lado][:2]), _largo(*m["brazo"][lado][1:])) < 1:
            faltas.append(f"brazo-{lado}: hombro, codo y muñeca no pueden estar en el mismo punto")
        de_pie = math.dist(m["cadera_pierna"][lado], m["efector"][lado])
        if de_pie > m["alcance"] + 1.5:
            faltas.append(f"pierna-{lado}: no alcanza el suelo ni de pie ({de_pie:.0f} px y mide {m['alcance']:.0f})")
    return {"faltas": faltas, "avisos": avisos}
