from __future__ import annotations

import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
CLI = ROOT / "cli.py"
FUENTES = ROOT / "pruebas" / "fuentes_wf"
SALIDA = ROOT / "pruebas" / "salida_wf"
TEMP = Path("C:/vtmp/wf_v12")
RIG = ROOT / "rigs" / "kitzu_frente" / "rig.json"


def cli(*args: str) -> dict:
    p = subprocess.run(
        ["py", str(CLI), *map(str, args), "--json"], cwd=ROOT,
        text=True, encoding="utf-8", capture_output=True, check=False,
    )
    if p.returncode:
        raise RuntimeError(f"CLI fallo ({p.returncode}): {' '.join(map(str, args))}\n{p.stdout}\n{p.stderr}")
    try:
        resultado = json.loads(p.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"CLI no devolvio JSON valido: {p.stdout}\n{p.stderr}") from exc
    if not resultado.get("ok"):
        raise RuntimeError(f"CLI reporto error: {resultado}")
    print(f"OK {' '.join(map(str, args[:4]))}", flush=True)
    return resultado


def carpeta(id_figura: str) -> Path:
    p = SALIDA / id_figura
    p.mkdir(parents=True, exist_ok=True)
    return p


def depixelar(id_figura: str, fuente: Path, recorte=None) -> tuple[Path, Path]:
    dest = TEMP / id_figura if id_figura.startswith("_tmp_") else carpeta(id_figura)
    dest.mkdir(parents=True, exist_ok=True)
    opciones = {
        "alto": 2000, "colores": 16, "tolerancia": 20,
        "escala_traza": 2, "suavizado": 1.1,
    }
    if recorte is not None:
        opciones["recorte"] = recorte
    cli("depixelar", "-i", str(fuente), "-o", str(dest / "figura.svg"),
        "--png", str(dest / "figura.png"), "--opciones", json.dumps(opciones))
    return dest / "figura.svg", dest / "figura.png"


def posar(nombre: str) -> Path:
    TEMP.mkdir(parents=True, exist_ok=True)
    prefijo = TEMP / f"kitzu_{nombre}"
    cli("posar", "--rig", str(RIG), "--pose", str(ROOT / "poses" / f"{nombre}.json"),
        "--alto", "2000", "-o", str(prefijo))
    return prefijo.with_suffix(".png")


def componer(id_figura: str, elementos: list[dict]) -> None:
    dest = carpeta(id_figura)
    escena = TEMP / f"escena_{id_figura}.json"
    escena.write_text(json.dumps({"elementos": elementos}, ensure_ascii=False), encoding="utf-8")
    cli("componer", "--escena", str(escena), "--alto", "2000", "-o", str(dest / "figura"))


def acabado(id_figura: str, fuente_svg: Path) -> None:
    dest = carpeta(id_figura)
    cli("estilo", "-i", str(fuente_svg), "--estilo", "posterizar", "--tonos", "5",
        "--paleta", "#083C47,#0B7279,#39D5D2,#7BE2E1,#FFFFFF", "-o", str(dest / "figura.svg"))


def componer_equipo(id_figura: str, accion: str) -> None:
    chars = ("coach", "tigresa", "rafaga", "capi", "torito")
    elementos = []
    for i, personaje in enumerate(chars):
        archivo = FUENTES / personaje / f"{14 if accion == 'victoria' else 5:02d}_{'victoria' if accion == 'victoria' else 'corre-1'}.png"
        svg, png = depixelar(f"_tmp_{personaje}_{accion}", archivo)
        del svg
        elementos.append({
            "fuente": str(png), "x": i * 535, "y": (i % 2) * 16,
            "escala": 0.24, "espejo": i in (1, 3), "z": i,
        })
    componer(id_figura, elementos)


def hoja_contacto(ids: list[str]) -> None:
    cols, celda_w, celda_h, etiqueta_h = 3, 420, 460, 34
    filas = (len(ids) + cols - 1) // cols
    hoja = Image.new("RGB", (cols * celda_w, filas * (celda_h + etiqueta_h)), "white")
    d = ImageDraw.Draw(hoja)
    font = ImageFont.load_default()
    for i, id_figura in enumerate(ids):
        png = SALIDA / id_figura / "figura.png"
        im = Image.open(png).convert("RGBA")
        im.thumbnail((celda_w - 20, celda_h - 16), Image.Resampling.LANCZOS)
        fondo = Image.new("RGBA", im.size, "white")
        fondo.alpha_composite(im)
        x = (i % cols) * celda_w + (celda_w - im.width) // 2
        y = (i // cols) * (celda_h + etiqueta_h) + (celda_h - im.height) // 2
        hoja.paste(fondo.convert("RGB"), (x, y))
        d.text(((i % cols) * celda_w + 12, (i // cols) * (celda_h + etiqueta_h) + celda_h + 4),
               id_figura, fill="#083C47", font=font)
    hoja.save(SALIDA / "hoja.jpg", quality=90, optimize=True)


def validar(ids: list[str]) -> None:
    for id_figura in ids:
        svg = SALIDA / id_figura / "figura.svg"
        png = SALIDA / id_figura / "figura.png"
        if not svg.is_file() or not png.is_file():
            raise RuntimeError(f"Faltan archivos de {id_figura}.")
        im = Image.open(png).convert("RGBA")
        if im.height < 2000 or not (im.getchannel("A").getextrema()[0] == 0):
            raise RuntimeError(f"{id_figura}: PNG sin 2000 px de alto o sin transparencia.")
        if "F2EAD3" in svg.read_text(encoding="utf-8").upper():
            raise RuntimeError(f"{id_figura}: contiene el crema reservado para papel.")


def main() -> None:
    TEMP.mkdir(parents=True, exist_ok=True)
    SALIDA.mkdir(parents=True, exist_ok=True)
    ids = ["02", "03", "04b", "04c", "05", "06", "07", "08", "09", "12", "14"]

    depixelar("02", FUENTES / "coach" / "07_lanza.png", [0, 0, 190, 140])
    depixelar("03", FUENTES / "tigresa" / "14_victoria.png")

    rafaga_svg, _ = depixelar("_tmp_rafaga_retrato", FUENTES / "rafaga" / "00_reposo.png", [100, 0, 400, 280])
    acabado("04b", rafaga_svg)
    tigresa_svg, _ = depixelar("_tmp_tigresa_retrato", FUENTES / "tigresa" / "00_reposo.png", [110, 0, 390, 275])
    acabado("04c", tigresa_svg)

    componer_equipo("05", "corre")
    componer_equipo("08", "victoria")

    pose_megafono = posar("puno_arriba")
    componer("06", [
        {"fuente": str(pose_megafono), "x": 0, "y": 0, "escala": 1.0, "z": 0},
        {"fuente": {"accesorio": "megafono"}, "x": 500, "y": 330, "escala": 1.0, "rot": -18, "z": 2},
    ])

    pose_saludo = posar("saludar_mano")
    componer("07", [
        {"fuente": str(pose_saludo), "x": 0, "y": 0, "escala": 1.0, "z": 0},
        {"fuente": {"accesorio": "podio"}, "x": 210, "y": 1260, "escala": 3.1, "z": 3},
    ])

    pose_senalar = posar("senalar")
    componer("09", [
        {"fuente": str(pose_senalar), "x": 0, "y": 0, "escala": 1.0, "z": 0},
        {"fuente": {"accesorio": "gorra", "color": "#0B7279"}, "x": 575, "y": 350,
         "anclar": True, "escala": 0.9, "rot": -4, "z": 2},
    ])

    dest12 = carpeta("12")
    pose12 = TEMP / "kitzu_saludo_militar"
    cli("posar", "--rig", str(RIG), "--pose", str(ROOT / "poses" / "saludo_militar.json"),
        "--alto", "2000", "-o", str(pose12.with_suffix(".svg")))
    root12 = ET.parse(pose12.with_suffix(".svg")).getroot()
    vx, vy, vw, vh = (float(v) for v in root12.attrib["viewBox"].replace(",", " ").split())
    escena12 = TEMP / "escena_12.json"
    escena12.write_text(json.dumps({"elementos": [{
        "fuente": str(pose12.with_suffix(".svg")), "x": 0, "y": 0, "escala": 1, "z": 0,
        "recorte": [vx, vy, vx + vw, vy + min(vh, 1180)],
    }]}, ensure_ascii=False), encoding="utf-8")
    cli("componer", "--escena", str(escena12), "--alto", "2000", "-o", str(dest12 / "figura"))

    pose_flex = posar("flexionar_ambos")
    componer("14", [
        {"fuente": str(pose_flex), "x": 0, "y": 0, "escala": 1.0, "z": 0},
        {"fuente": {"accesorio": "mascara"}, "x": 430, "y": 170, "escala": 1.4, "z": 3},
    ])

    validar(ids)
    hoja_contacto(ids)
    print(json.dumps({"ok": True, "figuras": ids, "omitida": {"10": "opcional; la pose sentada no queda convincente con el rig frontal"},
                      "hoja": str(SALIDA / "hoja.jpg")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
