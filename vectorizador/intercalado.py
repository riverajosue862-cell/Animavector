"""Intercalado neuronal (in-betweening) de claves por canal, entrenado en CPU.

Cada canal de una animación (un ángulo, la caída de cadera, el x de un pie…) es una curva 1D con claves
dispersas. Una red pequeña aprende, de movimiento real (poses YOLO de las referencias) y de los movimientos
horneados de la biblioteca, cómo se mueve un canal entre dos claves dado su contexto (claves vecinas y
espaciado). La red no reemplaza a PCHIP: predice una corrección sobre PCHIP con tres garantías de forma:

    v(u) = pchip(u) + s · 4u(1-u) · g(b) · red(contexto, u)        u in [0, 1] dentro del tramo

  - 4u(1-u): pasa exactamente por las claves (u = 0 y u = 1).
  - g(b) = |b| / (|b| + 0.05): un tramo plano (dos claves iguales, p. ej. un pie plantado) queda plano.
  - s: escala del contexto (la red trabaja en unidades normalizadas; sirve para grados o píxeles).

Dos arquitecturas: `mlp` (ventana de 4 claves) y `gru` (GRU bidireccional sobre toda la secuencia de claves +
decodificador MLP). La inferencia de la MLP es numpy puro; la GRU usa torch solo al construir el interpolador.
Modelos en `modelos/intercalado_v1/<arquitectura>.pt` (+ `metricas.json`). Experimento y reporte:
`experimentos/neural/experimento.py` -> `docs/experimento_neural.md`.
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from scipy.interpolate import PchipInterpolator

RAIZ = Path(__file__).resolve().parents[1]
DIR_MODELOS = RAIZ / "modelos" / "intercalado_v1"
N_CTX = 5            # rasgos por tramo: a, b, c, log(h-1/h), log(h+1/h)
EPS = 1e-6
_CACHE: dict[str, object] = {}


# ====================================================================== rasgos
def rasgos_tramos(ts, ys) -> tuple[np.ndarray, np.ndarray]:
    """Por tramo j entre claves j y j+1: rasgos normalizados (a, b, c, r0, r1) y escala s.
    a, b, c = (v[j-1]-v[j], v[j+1]-v[j], v[j+2]-v[j]) / s con los vecinos de los extremos replicados."""
    ts, ys = np.asarray(ts, float), np.asarray(ys, float)
    n = len(ts)
    h = np.diff(ts)
    j = np.arange(n - 1)
    vm1, v0, v1, v2 = ys[np.maximum(j - 1, 0)], ys[j], ys[j + 1], ys[np.minimum(j + 2, n - 1)]
    hm1 = np.where(j > 0, h[np.maximum(j - 1, 0)], h)
    hp1 = np.where(j < n - 2, h[np.minimum(j + 1, n - 2)], h)
    s = np.maximum.reduce([np.abs(v1 - v0), 0.5 * np.abs(v0 - vm1) * h / np.maximum(hm1, EPS),
                           0.5 * np.abs(v2 - v1) * h / np.maximum(hp1, EPS), np.full_like(v0, EPS)])
    f = np.stack([(vm1 - v0) / s, (v1 - v0) / s, (v2 - v0) / s,
                  np.log(np.maximum(hm1, EPS) / np.maximum(h, EPS)), np.log(np.maximum(hp1, EPS) / np.maximum(h, EPS))], 1)
    return np.clip(f, -8, 8).astype(np.float32), s


def _compuerta(b: np.ndarray, u: np.ndarray) -> np.ndarray:
    return 4.0 * u * (1.0 - u) * np.abs(b) / (np.abs(b) + 0.05)


# ====================================================================== redes (torch, solo para entrenar / GRU)
def crear_red(arquitectura: str = "mlp", oculto: int = 64):
    import torch
    from torch import nn

    class MLP(nn.Module):
        def __init__(self):
            super().__init__()
            self.net = nn.Sequential(nn.Linear(N_CTX + 2, oculto), nn.SiLU(), nn.Linear(oculto, oculto), nn.SiLU(),
                                     nn.Linear(oculto, 1))

        def forward(self, ctx, u, p):          # ctx (B, 5), u (B,), p (B,) pchip normalizado
            return self.net(torch.cat([ctx, u[:, None], p[:, None]], 1))[:, 0]

    class GRU(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(N_CTX, 32, batch_first=True, bidirectional=True)
            self.dec = nn.Sequential(nn.Linear(64 + N_CTX + 2, oculto), nn.SiLU(), nn.Linear(oculto, 1))

        def contexto(self, ctx_seq):          # (1, T, 5) -> (T, 64)
            return self.gru(ctx_seq)[0][0]

        def forward(self, hid, ctx, u, p):    # hid (B, 64) del tramo de cada muestra
            return self.dec(torch.cat([hid, ctx, u[:, None], p[:, None]], 1))[:, 0]

    return MLP() if arquitectura == "mlp" else GRU()


def cargar(arquitectura: str = "mlp", ruta: str | Path | None = None):
    clave = f"{arquitectura}:{ruta}"
    if clave not in _CACHE:
        import torch
        p = Path(ruta) if ruta else DIR_MODELOS / f"{arquitectura}.pt"
        if not p.is_file():
            raise FileNotFoundError(f"No hay modelo de intercalado en {p}. Entrénalo con "
                                    "`py experimentos/neural/experimento.py --entrenar`.")
        red = crear_red(arquitectura)
        red.load_state_dict(torch.load(p, map_location="cpu", weights_only=True))
        red.eval()
        _CACHE[clave] = red
    return _CACHE[clave]


# ====================================================================== interpolador para coreografia
class Intercalador:
    """Callable t -> valor, como `PchipInterpolator`, con la corrección de la red por tramo."""

    def __init__(self, ts, ys, arquitectura: str = "mlp", ruta=None):
        import torch
        self.ts, self.ys = np.asarray(ts, float), np.asarray(ys, float)
        self.pchip = PchipInterpolator(self.ts, self.ys)
        self.ctx, self.s = rasgos_tramos(self.ts, self.ys)
        self.red = cargar(arquitectura, ruta)
        self.arq = arquitectura
        self.hid = None
        if arquitectura == "gru":
            with torch.no_grad():
                self.hid = self.red.contexto(torch.from_numpy(self.ctx)[None]).numpy()

    def __call__(self, t):
        import torch
        ts = self.ts
        t = float(np.clip(t, ts[0], ts[-1]))
        j = int(np.clip(np.searchsorted(ts, t, side="right") - 1, 0, len(ts) - 2))
        h = ts[j + 1] - ts[j]
        u = 0.0 if h <= 0 else (t - ts[j]) / h
        base = float(self.pchip(t))
        if u <= 0.0 or u >= 1.0:
            return base
        s, ctx = float(self.s[j]), self.ctx[j]
        p = (base - self.ys[j]) / s
        with torch.no_grad():
            c, uu, pp = torch.from_numpy(ctx[None]), torch.tensor([u], dtype=torch.float32), torch.tensor([p], dtype=torch.float32)
            r = (self.red(c, uu, pp) if self.arq == "mlp" else
                 self.red(torch.from_numpy(self.hid[j][None]), c, uu, pp))
        return base + s * float(_compuerta(np.array([ctx[1]]), np.array([u]))[0]) * float(r[0])


def interpolador(ts, ys, modelo: str | None = None) -> Intercalador:
    """`modelo`: None/"mlp" | "gru" | ruta a un .pt (la arquitectura sale del nombre del archivo)."""
    if modelo and Path(modelo).suffix == ".pt":
        return Intercalador(ts, ys, "gru" if "gru" in Path(modelo).stem else "mlp", modelo)
    return Intercalador(ts, ys, modelo or _mejor())


def _mejor() -> str:
    try:
        return json.loads((DIR_MODELOS / "metricas.json").read_text(encoding="utf-8")).get("mejor_red", "mlp")
    except (OSError, ValueError):
        return "mlp"


# ====================================================================== datos de entrenamiento
def muestrear_claves(n: int, espaciado: tuple[int, int], rng: np.random.Generator) -> np.ndarray:
    """Índices de claves sobre una curva densa de n muestras: primera y última, huecos aleatorios."""
    idx = [0]
    while idx[-1] < n - 1:
        idx.append(min(n - 1, idx[-1] + int(rng.integers(espaciado[0], espaciado[1] + 1))))
    return np.asarray(idx)


def muestras_curva(t: np.ndarray, v: np.ndarray, idx: np.ndarray) -> dict:
    """Con claves en `idx`, todas las muestras intermedias: rasgos del tramo, u, pchip normalizado y verdad."""
    tk, vk = t[idx], v[idx]
    ctx, s = rasgos_tramos(tk, vk)
    pch = PchipInterpolator(tk, vk)
    filas = {"seg": [], "u": [], "p": [], "y": []}
    for j in range(len(idx) - 1):
        a, b = idx[j], idx[j + 1]
        if b - a < 2:
            continue
        k = np.arange(a + 1, b)
        u = (t[k] - tk[j]) / (tk[j + 1] - tk[j])
        filas["seg"].append(np.full(len(k), j))
        filas["u"].append(u)
        filas["p"].append((pch(t[k]) - vk[j]) / s[j])
        filas["y"].append((v[k] - vk[j]) / s[j])
    if not filas["u"]:
        return {}
    out = {k: np.concatenate(vv).astype(np.float32 if k != "seg" else np.int64) for k, vv in filas.items()}
    out["ctx"], out["s"] = ctx, s.astype(np.float32)
    return out


def entrenar(curvas: list[tuple[np.ndarray, np.ndarray, tuple[int, int]]], arquitectura: str = "mlp",
             epocas: int = 30, semilla: int = 7, lr: float = 2e-3, registro=print) -> tuple[object, list[float]]:
    """Entrena con claves re-muestreadas en cada época (aumento: inversión temporal y de signo).
    `curvas`: [(t, v, (hueco_min, hueco_max))]. Pérdida: Huber sobre el error normalizado por s."""
    import torch
    torch.manual_seed(semilla)
    rng = np.random.default_rng(semilla)
    red = crear_red(arquitectura)
    opt = torch.optim.AdamW(red.parameters(), lr=lr, weight_decay=1e-4)
    perdidas = []
    for ep in range(epocas):
        tot, cnt = 0.0, 0
        orden = rng.permutation(len(curvas))
        lote_ctx, lote_hid, lote_u, lote_p, lote_y, lote_b = [], [], [], [], [], []
        for i in orden:
            t, v, esp = curvas[i]
            if rng.random() < 0.5:                      # inversión temporal
                t, v = t[-1] - t[::-1], v[::-1]
            if rng.random() < 0.5:                      # espejo de signo
                v = -v
            idx = muestrear_claves(len(t), esp, rng)
            m = muestras_curva(t, v, idx)
            if not m:
                continue
            ctx = torch.from_numpy(m["ctx"])
            if arquitectura == "gru":
                lote_hid.append(red.contexto(ctx[None])[torch.from_numpy(m["seg"])])
            lote_ctx.append(ctx[torch.from_numpy(m["seg"])])
            lote_u.append(torch.from_numpy(m["u"]))
            lote_p.append(torch.from_numpy(m["p"]))
            lote_y.append(torch.from_numpy(m["y"]))
            lote_b.append(ctx[torch.from_numpy(m["seg"]), 1])
            if sum(len(x) for x in lote_u) >= 4096 or i == orden[-1]:
                c, u, p, y, b = (torch.cat(lote_ctx), torch.cat(lote_u), torch.cat(lote_p), torch.cat(lote_y),
                                 torch.cat(lote_b))
                r = red(c, u, p) if arquitectura == "mlp" else red(torch.cat(lote_hid), c, u, p)
                comp = 4 * u * (1 - u) * b.abs() / (b.abs() + 0.05)
                # Con claves planas (b = 0, p. ej. un pie plantado) la compuerta es 0: la red no puede corregir
                # nada y el error normalizado (dividido por s ~ EPS) es enorme sin gradiente. Se enmascara para
                # que la pérdida reportada mida solo lo que la red decide.
                mask = comp > 1e-4
                if mask.any():
                    pred = p + comp * r
                    loss = torch.nn.functional.smooth_l1_loss(pred[mask], y[mask], beta=0.05)
                    opt.zero_grad()
                    loss.backward()
                    torch.nn.utils.clip_grad_norm_(red.parameters(), 1.0)
                    opt.step()
                    tot += float(loss.detach()) * int(mask.sum())
                    cnt += int(mask.sum())
                lote_ctx, lote_hid, lote_u, lote_p, lote_y, lote_b = [], [], [], [], [], []
        perdidas.append(tot / max(1, cnt))
        if registro and (ep % 5 == 0 or ep == epocas - 1):
            registro(f"  {arquitectura} época {ep + 1}/{epocas}: pérdida {perdidas[-1]:.5f}")
    red.eval()
    return red, perdidas


def reconstruir(t: np.ndarray, v: np.ndarray, idx: np.ndarray, metodo: str, red=None) -> np.ndarray:
    """Curva densa a partir de las claves `idx` con un método clásico o con una red ya cargada."""
    tk, vk = t[idx], v[idx]
    if metodo == "lineal":
        return np.interp(t, tk, vk)
    if metodo == "suave":
        j = np.clip(np.searchsorted(tk, t, side="right") - 1, 0, len(tk) - 2)
        u = np.clip((t - tk[j]) / np.maximum(tk[j + 1] - tk[j], EPS), 0, 1)
        return vk[j] + (vk[j + 1] - vk[j]) * u * u * (3 - 2 * u)
    if metodo == "pchip":
        return PchipInterpolator(tk, vk)(t)
    if metodo == "catmull":
        from scipy.interpolate import CubicHermiteSpline
        m = np.zeros_like(vk)
        m[1:-1] = (vk[2:] - vk[:-2]) / np.maximum(tk[2:] - tk[:-2], EPS)
        m[0] = (vk[1] - vk[0]) / max(tk[1] - tk[0], EPS)
        m[-1] = (vk[-1] - vk[-2]) / max(tk[-1] - tk[-2], EPS)
        return CubicHermiteSpline(tk, vk, m)(t)
    if metodo == "akima":
        from scipy.interpolate import Akima1DInterpolator
        return Akima1DInterpolator(tk, vk, method="makima")(t) if len(tk) >= 3 else PchipInterpolator(tk, vk)(t)
    if metodo in ("mlp", "gru"):
        import torch
        out = PchipInterpolator(tk, vk)(t).astype(float)
        m = muestras_curva(t, v, idx)
        if not m:
            return out
        with torch.no_grad():
            ctx = torch.from_numpy(m["ctx"])
            seg = torch.from_numpy(m["seg"])
            u, p = torch.from_numpy(m["u"]), torch.from_numpy(m["p"])
            r = red(ctx[seg], u, p) if metodo == "mlp" else red(red.contexto(ctx[None])[seg], ctx[seg], u, p)
            comp = _compuerta(m["ctx"][m["seg"], 1], m["u"])
        pred = m["p"] + comp * r.numpy()
        # Volver a unidades: muestras intermedias en el mismo orden que muestras_curva las generó.
        k_all = np.concatenate([np.arange(idx[j] + 1, idx[j + 1]) for j in range(len(idx) - 1) if idx[j + 1] - idx[j] >= 2])
        out[k_all] = vk[m["seg"]] + pred * m["s"][m["seg"]]
        return out
    raise ValueError(metodo)


def jerk(v: np.ndarray, dt: float) -> float:
    """Media de |tercera derivada| (unidades/s^3): cuánto 'tiembla' la aceleración."""
    if len(v) < 4:
        return 0.0
    return float(np.mean(np.abs(np.diff(v, 3)))) / dt ** 3


def sobreimpulso(v_rec: np.ndarray, idx: np.ndarray, v_claves: np.ndarray) -> float:
    """Cuánto se sale la curva del rango de sus dos claves vecinas (unidades), en promedio por tramo."""
    out = []
    for j in range(len(idx) - 1):
        a, b = idx[j], idx[j + 1]
        lo, hi = min(v_claves[j], v_claves[j + 1]), max(v_claves[j], v_claves[j + 1])
        seg = v_rec[a:b + 1]
        out.append(max(0.0, float(seg.max() - hi), float(lo - seg.min())))
    return float(np.mean(out)) if out else 0.0


def angulo(dx, dy) -> np.ndarray:
    return np.degrees(np.arctan2(dy, dx))


def desenrollar_grados(a: np.ndarray) -> np.ndarray:
    return np.degrees(np.unwrap(np.radians(a)))


__all__ = ["interpolador", "Intercalador", "entrenar", "reconstruir", "rasgos_tramos", "muestras_curva",
           "muestrear_claves", "jerk", "sobreimpulso", "angulo", "desenrollar_grados"]
