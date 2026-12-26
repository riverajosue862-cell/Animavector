"""Interfaz para animacion frontal y referencias visuales."""
from pathlib import Path
from vectorizador import movimiento as m

def ejecutar(a):
    if not a.salida:
        raise ValueError("Indica --salida")
    if a.accion=="inspeccionar":
        if not a.referencia:
            raise ValueError("Inspeccionar requiere --referencia")
        return {"ok":True,**m.inspeccionar_referencia(a.referencia,a.salida,a.cada)}
    cfg=m.leer(a.config or Path(__file__).parent/"config/flag_frontal_amague.json")
    if a.accion=="seguir":
        return {"ok":True,**m.seguir(cfg,a.salida)}
    return {"ok":True,**m.generar(cfg,a.salida)}