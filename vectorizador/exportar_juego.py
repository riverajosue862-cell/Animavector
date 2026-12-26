"""Una hoja de sprites lista para un motor de juegos: `.meta` de Unity, `.tres` de Godot 4 y JSON como el de Aseprite.

En todas las funciones, `celdas` son las de `pixelart.sprite_sheet` ({x, y, w, h}, desde arriba a la izquierda) y `etiquetas`
las animaciones con nombre: {"nombre", "desde", "hasta", "bucle"}, con cuadros contados desde 0 y `hasta` incluido.
"""
from __future__ import annotations

import hashlib
import json
from collections import Counter

PIVOTE_LIBRE = 9            # SpriteAlignment.Custom: Unity usa el pivote que se le da


def nombres_de_cuadros(nombre: str, etiquetas: list[dict], total: int) -> list[str]:
    """Uno distinto por cuadro: `zorro_correr_0` si está en una animación (la primera que lo tenga) o `zorro_0` si en ninguna."""
    nombres: list[str] = []
    usados: set[str] = set()
    for i in range(total):
        e = next((e for e in etiquetas if e["desde"] <= i <= e["hasta"]), None)
        base = n = f"{nombre}_{e['nombre']}_{i - e['desde']}" if e else f"{nombre}_{i}"
        k = 2
        while n in usados:
            n, k = f"{base}_{k}", k + 1
        usados.add(n)
        nombres.append(n)
    return nombres


def _huella(texto: str) -> str:
    return hashlib.md5(f"animavector:{texto}".encode()).hexdigest()


def _id_interno(texto: str) -> int:
    """Entero positivo de 63 bits. Sale del nombre: al exportar de nuevo, Unity conserva las referencias a cada sprite."""
    return int(_huella(texto)[:16], 16) >> 1 or 1


def _n(v: float) -> str:
    return f"{round(v, 6):g}"


def unity(nombre: str, tamano: tuple[int, int], celdas: list[dict], nombres: list[str], pivote: tuple[float, float], ppu: float = 100) -> str:
    """`.meta` de la hoja, ya cortada. `pivote` va de 0 a 1 desde abajo a la izquierda, como en Unity. Lo que no se escribe, Unity lo completa."""
    ancho, alto = tamano
    px, py = _n(pivote[0]), _n(pivote[1])
    ids = [_id_interno(f"{nombre}/{n}") for n in nombres]
    r = ["fileFormatVersion: 2", f"guid: {_huella(nombre)}", "TextureImporter:", "  internalIDToNameTable:"]
    for n, i in zip(nombres, ids):
        r += ["  - first:", f"      213: {i}", f"    second: {json.dumps(n, ensure_ascii=False)}"]
    r += ["  externalObjects: {}", "  serializedVersion: 12",
          "  mipmaps:", "    enableMipMap: 0", "    sRGBTexture: 1",
          "  textureSettings:", "    serializedVersion: 2", "    filterMode: 0", "    aniso: 1", "    wrapU: 1", "    wrapV: 1", "    wrapW: 1",
          "  nPOTScale: 0", "  spriteMode: 2", "  spriteExtrude: 1", "  spriteMeshType: 0",
          f"  alignment: {PIVOTE_LIBRE}", f"  spritePivot: {{x: {px}, y: {py}}}", f"  spritePixelsToUnits: {_n(ppu)}",
          "  spriteGenerateFallbackPhysicsShape: 1", "  alphaUsage: 1", "  alphaIsTransparency: 1", "  textureType: 8", "  textureShape: 1",
          f"  maxTextureSize: {_lado_unity(max(ancho, alto))}",
          "  platformSettings:", "  - serializedVersion: 3", "    buildTarget: DefaultTexturePlatform",
          f"    maxTextureSize: {_lado_unity(max(ancho, alto))}", "    textureFormat: -1", "    textureCompression: 0", "    overridden: 0",
          "  spriteSheet:", "    serializedVersion: 2", "    sprites:"]
    for n, i, c in zip(nombres, ids, celdas):
        r += ["    - serializedVersion: 2", f"      name: {json.dumps(n, ensure_ascii=False)}",
              "      rect:", "        serializedVersion: 2", f"        x: {c['x']}", f"        y: {alto - c['y'] - c['h']}",
              f"        width: {c['w']}", f"        height: {c['h']}",
              f"      alignment: {PIVOTE_LIBRE}", f"      pivot: {{x: {px}, y: {py}}}", "      border: {x: 0, y: 0, z: 0, w: 0}",
              "      outline: []", "      physicsShape: []", "      tessellationDetail: 0", "      bones: []",
              f"      spriteID: {_huella(f'{nombre}/{n}/sprite')}", f"      internalID: {i}", "      vertices: []", "      indices: ",
              "      edges: []", "      weights: []"]
    r += ["    outline: []", "    physicsShape: []", "    bones: []", "    spriteID: ", "    internalID: 0", "    vertices: []", "    indices: ",
          "    edges: []", "    weights: []", "    nameFileIdTable:"]
    r += [f"      {json.dumps(n, ensure_ascii=False)}: {i}" for n, i in zip(nombres, ids)]
    r += ["  userData: ", "  assetBundleName: ", "  assetBundleVariant: ", ""]
    return "\n".join(r)


def _lado_unity(lado: int) -> int:
    """El tope de textura más chico que no obliga a Unity a encoger la hoja."""
    return next((t for t in (2048, 4096, 8192) if lado <= t), 16384)


def godot(imagen: str, celdas: list[dict], ms: list[int], etiquetas: list[dict]) -> str:
    """SpriteFrames para AnimatedSprite2D. Busca `imagen` en su misma carpeta. Sin etiquetas, todo va en la animación `default`."""
    animaciones = etiquetas or [{"nombre": "default", "desde": 0, "hasta": len(celdas) - 1, "bucle": True}]
    r = [f'[gd_resource type="SpriteFrames" load_steps={len(celdas) + 2} format=3]', "",
         f'[ext_resource type="Texture2D" path={json.dumps(imagen, ensure_ascii=False)} id="hoja"]', ""]
    for i, c in enumerate(celdas):
        r += [f'[sub_resource type="AtlasTexture" id="cuadro_{i}"]', 'atlas = ExtResource("hoja")',
              f"region = Rect2({c['x']}, {c['y']}, {c['w']}, {c['h']})", ""]
    partes = []
    for a in animaciones:
        suyos = range(a["desde"], a["hasta"] + 1)
        # Godot mide en cuadros por segundo y deja alargar cada cuadro: la duración más común vale 1
        base = Counter(ms[i] for i in suyos).most_common(1)[0][0]
        cuadros = ", ".join(f'{{\n"duration": {_decimal(ms[i] / base)},\n"texture": SubResource("cuadro_{i}")\n}}' for i in suyos)
        partes.append(f'{{\n"frames": [{cuadros}],\n"loop": {"true" if a.get("bucle", True) else "false"},\n'
                      f'"name": &{json.dumps(a["nombre"], ensure_ascii=False)},\n"speed": {_decimal(1000 / base)}\n}}')
    r += ["[resource]", f"animations = [{', '.join(partes)}]", ""]
    return "\n".join(r)


def _decimal(v: float) -> str:
    return repr(round(float(v), 4))


def hoja_json(imagen: str, tamano: tuple[int, int], celdas: list[dict], nombres: list[str], ms: list[int], etiquetas: list[dict]) -> str:
    """Con la forma del JSON que exporta Aseprite (cuadros en lista), que leen Phaser, PixiJS y muchos otros."""
    cuadros = [{"filename": n, "frame": {k: c[k] for k in "xywh"}, "rotated": False, "trimmed": False,
                "spriteSourceSize": {"x": 0, "y": 0, "w": c["w"], "h": c["h"]}, "sourceSize": {"w": c["w"], "h": c["h"]}, "duration": d}
               for n, c, d in zip(nombres, celdas, ms)]
    marcas = [{"name": e["nombre"], "from": e["desde"], "to": e["hasta"], "direction": "forward",
               **({} if e.get("bucle", True) else {"repeat": "1"})} for e in etiquetas]
    return json.dumps({"frames": cuadros, "meta": {"app": "Animavector", "version": "1.0", "image": imagen, "format": "RGBA8888",
                                                   "size": {"w": tamano[0], "h": tamano[1]}, "scale": "1", "frameTags": marcas}},
                      ensure_ascii=False, indent=1)
