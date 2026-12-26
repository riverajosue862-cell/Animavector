"""Interfaz local para las poses de flag."""
import json
from pathlib import Path
from vectorizador import flag_neural as fn

RAIZ = Path(__file__).resolve().parent
CONFIG = RAIZ / "config" / "whitefoxies_flag.json"


def ejecutar(a):
    cfg = fn.leer_config(a.config or CONFIG)
    if a.accion == "biblioteca":
        return {"ok":True,"comando":"flag biblioteca","poses":fn.biblioteca(cfg)}
    if a.accion == "entrenar":
        if not a.salida:
            raise ValueError("Indica --salida para guardar los pesos y las metricas")
        return {"ok":True,"comando":"flag entrenar", **fn.entrenar(cfg,a.salida,a.cantidad,a.epocas)}
    if a.accion == "replicar":
        if not a.objetivo or not a.pesos or not a.salida:
            raise ValueError("Replicar requiere --objetivo, --pesos y --salida")
        ajuste = fn.ajustar(cfg,a.objetivo,a.pesos,a.pasos,a.salida,a.referencia,a.balon_libre)
        out = Path(a.salida)
        return {"ok":True,"comando":"flag replicar","ajuste":ajuste,
                "render":fn.generar(cfg,"replica",out/"exportado",out/"pose.json")}
    if a.accion == "ajustar":
        if not a.objetivo or not a.pesos:
            raise ValueError("Ajustar requiere --objetivo y --pesos")
        return {"ok":True,"comando":"flag ajustar", **fn.ajustar(cfg,a.objetivo,a.pesos,a.pasos,a.salida,a.referencia,a.balon_libre)}
    if not a.salida:
        raise ValueError("Generar requiere --salida")
    if not a.pose and a.secuencia not in cfg["secuencias"]:
        raise ValueError("Secuencia desconocida. Disponibles: " + ", ".join(cfg["secuencias"]))
    return {"ok":True,"comando":"flag generar", **fn.generar(cfg,a.secuencia,a.salida,a.pose)}
