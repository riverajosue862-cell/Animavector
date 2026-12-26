"""Corre vtracer en un proceso aparte.

vtracer 0.6.15 revienta (segfault) en cualquier conversión bajo Python 3.14 en
Windows; en 3.11 funciona. Soporta:
  - Modo único: `vtracer_puente.py '<json_kw>'` (PNG por stdin, SVG por stdout).
  - Modo worker persistente (`--worker`): protocolo binario por stdin/stdout
    [4B len_json][json_utf8][4B len_png][png_bytes] -> [1B ok][4B len_out][utf8].
    Elimina la sobrecarga de iniciar Python 3.11 en cada vectorización.
"""
import json
import struct
import sys

import vtracer


def _leer_exacto(buf, n: int) -> bytes:
    out = bytearray()
    while len(out) < n:
        chunk = buf.read(n - len(out))
        if not chunk:
            return bytes(out)
        out.extend(chunk)
    return bytes(out)


def _worker():
    stdin = sys.stdin.buffer
    stdout = sys.stdout.buffer
    while True:
        hdr = _leer_exacto(stdin, 4)
        if len(hdr) < 4:
            break
        n_kw = struct.unpack("<I", hdr)[0]
        kw_raw = _leer_exacto(stdin, n_kw)
        hdr2 = _leer_exacto(stdin, 4)
        if len(hdr2) < 4:
            break
        n_png = struct.unpack("<I", hdr2)[0]
        png = _leer_exacto(stdin, n_png)
        try:
            kw = json.loads(kw_raw.decode("utf-8"))
            svg = vtracer.convert_raw_image_to_svg(png, **kw).encode("utf-8")
            stdout.write(b"\x01" + struct.pack("<I", len(svg)) + svg)
        except Exception as exc:
            err = f"{type(exc).__name__}: {exc}".encode("utf-8", "replace")
            stdout.write(b"\x00" + struct.pack("<I", len(err)) + err)
        stdout.flush()


if __name__ == "__main__":
    if len(sys.argv) >= 2 and sys.argv[1] == "--worker":
        _worker()
    else:
        kw = json.loads(sys.argv[1])
        png = sys.stdin.buffer.read()
        svg = vtracer.convert_raw_image_to_svg(png, **kw)
        sys.stdout.buffer.write(svg.encode("utf-8"))

