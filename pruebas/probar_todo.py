"""Corre todas las pruebas (`probar_*.py`) en paralelo y resume el resultado.

    py pruebas/probar_todo.py                    todas
    py pruebas/probar_todo.py huellas servidor   solo las que contengan esas palabras
    py pruebas/probar_todo.py --lista            qué hay
    py pruebas/probar_todo.py --trabajos 2       cuántas a la vez (4 por defecto)

La salida completa de cada una queda en pruebas/salidas/<nombre>.log. Termina con código 1 si algo falló.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

AQUI = Path(__file__).resolve().parent
SALIDAS = AQUI / "salidas"
LIMITE = 600                                                    # segundos por suite
PRIMERO = ("probar_huellas", "probar_animacion_kitzu", "probar_servidor")   # las largas primero: termina antes


def _matar(p: subprocess.Popen) -> None:
    """Con sus hijos. Propio, sin importar el motor: el corredor debe funcionar aunque falten dependencias."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
    p.kill()


def suites() -> list[Path]:
    todas = [p for p in sorted(AQUI.glob("probar_*.py")) if p.stem != "probar_todo"]
    return sorted(todas, key=lambda p: PRIMERO.index(p.stem) if p.stem in PRIMERO else len(PRIMERO))


def correr(ruta: Path) -> dict:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    # varias suites a la vez: que no se peleen el procesador (las huellas dibujan 1008 cuadros y marcan el total)
    env.setdefault("ANIMAVECTOR_PROCESOS", "4" if ruta.stem == "probar_huellas" else "2")
    log = SALIDAS / f"{ruta.stem}.log"
    t0 = time.perf_counter()
    with log.open("wb") as f:
        p = subprocess.Popen([sys.executable, str(ruta)], cwd=AQUI.parent, env=env, stdin=subprocess.DEVNULL,
                             stdout=f, stderr=subprocess.STDOUT)
        try:
            codigo = p.wait(timeout=LIMITE)
        except subprocess.TimeoutExpired:
            _matar(p)
            p.wait()
            codigo = f"tardó más de {LIMITE} s"
    texto = log.read_text(encoding="utf-8", errors="replace")
    if codigo == 0 and not re.search(r"^OK\b", texto, re.M):
        codigo = "terminó sin el OK final: ¿ejecutó sus pruebas?"
    omitidas = sum(int(n) for n in re.findall(r"^(?:OK|FAILED) \(.*?skipped=(\d+)", texto, re.M))
    motivos = sorted(set(re.findall(r"\bskipped ['\"](.+)['\"]$", texto, re.M)))
    return {"nombre": ruta.stem, "codigo": codigo, "segundos": time.perf_counter() - t0, "log": log, "texto": texto,
            "omitidas": omitidas, "motivos": motivos}


def main() -> int:
    for flujo in (sys.stdout, sys.stderr):
        flujo.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Corre todas las pruebas de Animavector")
    ap.add_argument("filtro", nargs="*", help="palabras: corre las suites cuyo nombre contenga alguna")
    ap.add_argument("--lista", action="store_true", help="solo enseña las suites")
    ap.add_argument("--trabajos", type=int, default=min(4, max(1, (os.cpu_count() or 2) // 2)), help="suites a la vez")
    a = ap.parse_args()
    perdidos = [f for f in a.filtro if not any(f.lower() in s.stem for s in suites())]
    if perdidos:
        print(f"Ninguna suite coincide con: {', '.join(perdidos)}. Usa --lista.")
        return 2
    elegidas = [s for s in suites() if not a.filtro or any(f.lower() in s.stem for f in a.filtro)]
    if a.lista:
        print("\n".join(s.stem for s in elegidas))
        return 0
    SALIDAS.mkdir(exist_ok=True)
    t0, res = time.perf_counter(), []
    with ThreadPoolExecutor(max(1, a.trabajos)) as pool:
        for fut in as_completed([pool.submit(correr, s) for s in elegidas]):
            r = fut.result()
            res.append(r)
            print(f"{'ok   ' if r['codigo'] == 0 else 'FALLA'} {r['nombre']:<26} {r['segundos']:5.1f} s"
                  + (f"  ({r['omitidas']} omitidas{': ' if r['motivos'] else ''}{'; '.join(r['motivos'])})" if r["omitidas"] else ""), flush=True)
    malas = [r for r in res if r["codigo"] != 0]
    for r in malas:
        print(f"\n===== {r['nombre']} (código {r['codigo']}) — {r['log']}\n" + "\n".join(r["texto"].splitlines()[-40:]))
    print(f"\n{len(res) - len(malas)} de {len(res)} suites bien en {time.perf_counter() - t0:.0f} s"
          + (f". Fallaron: {', '.join(r['nombre'] for r in malas)}" if malas else ""))
    return 1 if malas else 0


if __name__ == "__main__":
    sys.exit(main())
