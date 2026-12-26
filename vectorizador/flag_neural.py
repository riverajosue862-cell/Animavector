"""Poses de flag desde el rig original de WhiteFoxies. Todo se ejecuta localmente."""
from pathlib import Path
import json
import hashlib
import math

import cv2
import numpy as np
from PIL import Image

NOMBRES = ("torso", "cabeza", "brazo_del", "brazo_tras", "pierna_del", "pierna_tras")
LIMITES = np.array([[-24, 15], [-20, 20], [-55, 150], [-75, 95], [-45, 60], [-60, 40]], dtype=np.float32)
LADO = 112
ESCALA = 96
MARGEN = 8
FONDO = np.array([220, 234, 237], dtype=np.float32)


def leer_config(ruta):
    ruta = Path(ruta).resolve()
    cfg = json.loads(ruta.read_text(encoding="utf-8"))
    base = Path(cfg["rig"]).expanduser()
    if not base.is_absolute():
        base = ruta.parent / base
    cfg["_base"] = str(base.resolve())
    return cfg


def giro(pivote, grados):
    x, y = pivote
    a = math.radians(grados)
    c, s = math.cos(a), math.sin(a)
    return np.array([[c, s, x-c*x-s*y], [-s, c, y+s*x-c*y], [0, 0, 1]], dtype=float)


def cargar(cfg):
    base = Path(cfg["_base"])
    rig = json.loads((base / "rig/rig.json").read_text(encoding="utf-8"))
    piezas = {n: np.array(Image.open(base / "rig/piezas" / (n+".png")).convert("RGBA"))
              for n in rig["orden"]}
    if any(a.shape != next(iter(piezas.values())).shape for a in piezas.values()):
        raise ValueError("Las piezas deben compartir el lienzo original")
    brazo = piezas["brazo_del"]
    rgb = brazo[..., :3].astype(float)
    yy, xx = np.indices(brazo.shape[:2])
    pol = np.array(cfg["mascara_balon"], np.int32)
    zona = np.zeros(brazo.shape[:2], np.uint8)
    cv2.fillPoly(zona, [pol], 1)
    cafe = ((rgb[...,0] > rgb[...,1]*1.22) & (rgb[...,0] > rgb[...,2]*1.25)
            & (brazo[...,3] > 40) & (zona > 0)).astype(np.uint8)
    if int(cafe.sum()) < 30:
        raise ValueError("No se encontro el balon en la zona configurada")
    mascara = cv2.dilate(cafe, np.ones((5,5), np.uint8))
    contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    mascara[:] = 0
    cv2.drawContours(mascara, [max(contornos, key=cv2.contourArea)], -1, 1, -1)
    mascara = (mascara & zona & (brazo[...,3] > 40)).astype(bool)
    balon = brazo.copy()
    balon[...,3] = np.where(mascara, balon[...,3], 0)
    brazo_sin = brazo.copy()
    brazo_sin[...,3][mascara] = 0
    ys, xs = np.nonzero(mascara)
    centro = (float(xs.mean()), float(ys.mean()))
    return rig, piezas, brazo_sin, balon, centro


def matrices(rig, angulos):
    mundo = {}
    def obtener(n):
        if n not in mundo:
            p = rig["piezas"][n]
            local = giro(p["pivote"], float(angulos.get(n, 0)))
            mundo[n] = obtener(p["padre"]) @ local if p["padre"] else local
        return mundo[n]
    for n in rig["orden"]:
        obtener(n)
    return mundo


def render(datos, angulos, balon_cfg=None, supersample=1):
    rig, piezas, brazo_sin, balon, centro = datos
    h, w = next(iter(piezas.values())).shape[:2]
    escala = ESCALA / max(w, h)
    base = np.array([[escala,0,MARGEN+(ESCALA-w*escala)/2],
                     [0,escala,MARGEN+(ESCALA-h*escala)/2],[0,0,1]])
    mundo = matrices(rig, angulos)
    factor = int(supersample)
    ampliacion = np.diag([factor,factor,1])
    lienzo = np.zeros((LADO*factor,LADO*factor,4), np.uint8)
    def pegar(im, mat):
        nonlocal lienzo
        capa = cv2.warpAffine(im, (ampliacion @ mat)[:2], (LADO*factor,LADO*factor), flags=cv2.INTER_NEAREST)
        m = capa[...,3] > 40
        lienzo[m] = capa[m]
    for n in rig["orden"]:
        pieza = brazo_sin if n == "brazo_del" and balon_cfg is not None else piezas[n]
        pegar(pieza, base @ mundo[n])
    if balon_cfg is not None and balon_cfg.get("visible", True):
        mat = np.eye(3) if balon_cfg.get("independiente") else mundo["brazo_del"]
        if "posicion" in balon_cfg:
            actual = mat @ np.array([*centro, 1])
            tx, ty = balon_cfg["posicion"]
            traslado = np.array([[1,0,tx-actual[0]],[0,1,ty-actual[1]],[0,0,1]])
            mat = traslado @ mat
        mat = giro(balon_cfg.get("posicion", (mat @ np.array([*centro,1]))[:2]), 
                   float(balon_cfg.get("rot", 0))) @ mat
        pegar(balon, base @ mat)
    if factor > 1:
        a = lienzo[...,3:4].astype(np.float32) / 255
        premul = np.concatenate([lienzo[...,:3].astype(np.float32)*a, a],axis=2)
        small = cv2.resize(premul,(LADO,LADO),interpolation=cv2.INTER_AREA)
        alpha = small[...,3]
        rgb = small[...,:3] / np.maximum(alpha[...,None],1e-6)
        lienzo = np.concatenate([np.clip(rgb,0,255).astype(np.uint8),
            ((alpha > .42)*255).astype(np.uint8)[...,None]],axis=2)
    return lienzo


_PAL_GBA = np.array([
    [255, 255, 255], [240, 253, 253], [214, 247, 247], [173, 238, 238],
    [123, 226, 225], [57, 213, 210], [25, 185, 186], [14, 148, 153], [11, 114, 121],
    [10, 85, 96], [8, 60, 71], [43, 50, 54], [139, 90, 43], [94, 58, 26], [232, 160, 160],
], np.int32)


def pixelar(im):
    # Paleta de marca y balon de la biblioteca GBA de WhiteFoxies (solo sobre pixeles visibles).
    mask = im[..., 3] > 40
    out = np.zeros_like(im)
    if not mask.any():
        return out
    rgb = im[mask, :3].astype(np.int32)
    dist = ((rgb[:, None, :] - _PAL_GBA[None, :, :]) ** 2).sum(axis=2)
    frio = rgb[:, 0] - rgb[:, 2] <= 25
    dist[frio, 12:] = 10**9
    indices = dist.argmin(axis=1)
    out[mask, :3] = _PAL_GBA[indices]
    out[mask, 3] = 255
    return out


def rasgos(im):
    a = im[..., 3:4].astype(np.float32) / 255
    rgb = im[..., :3].astype(np.float32)*a + FONDO*(1-a)
    rgba = np.concatenate([rgb / 255, a], axis=2)
    return cv2.resize(rgba, (24,24), interpolation=cv2.INTER_AREA).transpose(2,0,1).reshape(-1)


def iou(a, b):
    x, y = a[...,3] > 40, b[...,3] > 40
    return float((x & y).sum() / max(1,(x | y).sum()))


def red():
    import torch.nn as nn
    return nn.Sequential(nn.Linear(4*24*24,192), nn.ReLU(),
                         nn.Linear(192,96), nn.ReLU(), nn.Linear(96,6), nn.Tanh())


def normalizar(a):
    return (a - LIMITES[:,0]) / (LIMITES[:,1]-LIMITES[:,0])*2 - 1


def denormalizar(a):
    return (a+1)*0.5*(LIMITES[:,1]-LIMITES[:,0])+LIMITES[:,0]


def dic_ang(a):
    return dict(zip(NOMBRES, (float(x) for x in a)))


def firma_rig(cfg):
    base = Path(cfg["_base"])
    h = hashlib.sha256()
    archivos = [base/"rig/rig.json"] + sorted((base/"rig/piezas").glob("*.png"))
    for p in archivos:
        h.update(p.name.encode("utf-8"))
        h.update(p.read_bytes())
    h.update(LIMITES.tobytes())
    h.update(str((LADO,ESCALA,MARGEN)).encode("ascii"))
    return h.hexdigest()


def entrenar(cfg, salida, cantidad=1800, epocas=100, semilla=17):
    import torch
    if cantidad < 100 or epocas < 1:
        raise ValueError("Se requieren al menos 100 muestras y 1 epoca")
    if (Path(salida)/"modelo.pt").exists():
        raise ValueError("Ya existe modelo.pt; usa otra carpeta de salida")
    torch.set_num_threads(2)
    torch.manual_seed(semilla)
    rng = np.random.default_rng(semilla)
    datos = cargar(cfg)
    ang = rng.uniform(LIMITES[:,0], LIMITES[:,1], (cantidad,6)).astype(np.float32)
    X = np.stack([rasgos(render(datos,dic_ang(a))) for a in ang]).astype(np.float32)
    y = normalizar(ang).astype(np.float32)
    idx = rng.permutation(cantidad)
    nt, nv = int(cantidad*.8), int(cantidad*.1)
    tr, va, te = idx[:nt], idx[nt:nt+nv], idx[nt+nv:]
    xt, yt = torch.from_numpy(X), torch.from_numpy(y)
    modelo = red()
    opt = torch.optim.AdamW(modelo.parameters(), lr=.001, weight_decay=.0001)
    mejor, estado, sin_mejora = float("inf"), None, 0
    for ep in range(epocas):
        modelo.train()
        for lote in np.array_split(rng.permutation(tr), max(1, math.ceil(len(tr)/64))):
            opt.zero_grad()
            loss = ((modelo(xt[lote])-yt[lote])**2).mean()
            loss.backward()
            opt.step()
        modelo.eval()
        with torch.no_grad():
            val = float(((modelo(xt[va])-yt[va])**2).mean())
        if val < mejor-1e-6:
            mejor = val
            estado = {k:v.detach().clone() for k,v in modelo.state_dict().items()}
            sin_mejora = 0
        else:
            sin_mejora += 1
        if sin_mejora >= 18:
            break
    modelo.load_state_dict(estado)
    modelo.eval()
    with torch.no_grad():
        pred = denormalizar(modelo(xt[te]).numpy())
    base = np.broadcast_to(ang[tr].mean(axis=0), ang[te].shape)
    ejemplos = te[:min(30,len(te))]
    ious = [iou(render(datos,dic_ang(ang[i])),render(datos,dic_ang(p)))
            for i,p in zip(ejemplos,pred[:len(ejemplos)])]
    informe = {"muestras":cantidad,"entrenamiento":len(tr),"validacion":len(va),"prueba":len(te),
               "epocas":ep+1,"mae_grados_red":float(np.abs(pred-ang[te]).mean()),
               "mae_grados_media":float(np.abs(base-ang[te]).mean()),
               "iou_silueta_prueba":float(np.mean(ious)),"alcance":"Transformaciones sinteticas del mismo rig"}
    salida = Path(salida)
    salida.mkdir(parents=True,exist_ok=True)
    torch.save(estado, salida/"modelo.pt")
    (salida/"manifesto.json").write_text(json.dumps({"firma_rig":firma_rig(cfg),
        "semilla":semilla,"arquitectura":"MLP 2304-192-96-6","limites":LIMITES.tolist()},indent=2),encoding="utf-8")
    (salida/"metricas.json").write_text(json.dumps(informe,indent=2),encoding="utf-8")
    return informe


def eje_balon(mask):
    y,x = np.nonzero(mask)
    if len(x) < 6:
        raise ValueError("No hay suficientes pixeles de balon")
    puntos = np.stack([x,y],axis=1).astype(float)
    centro = puntos.mean(axis=0)
    _, vec = np.linalg.eigh(np.cov((puntos-centro).T))
    v = vec[:,-1]
    return centro, math.degrees(math.atan2(-v[1],v[0]))


def localizar_balon(datos, im):
    rgb = im[...,:3].astype(float)
    mask = ((rgb[...,0] > rgb[...,1]*1.22) & (rgb[...,0] > rgb[...,2]*1.25)
            & (im[...,3] > 40)).astype(np.uint8)
    n, lab, stats, _ = cv2.connectedComponentsWithStats(mask)
    if n < 2:
        raise ValueError("La referencia no contiene un balon cafe detectable")
    k = 1 + int(np.argmax(stats[1:,cv2.CC_STAT_AREA]))
    destino, ang = eje_balon(lab == k)
    origen, ang0 = eje_balon(datos[3][...,3] > 40)
    h,w = next(iter(datos[1].values())).shape[:2]
    escala = ESCALA/max(w,h)
    offset = np.array([MARGEN+(ESCALA-w*escala)/2,MARGEN+(ESCALA-h*escala)/2])
    pos = (destino-offset)/escala
    rot = (ang-ang0+90)%180-90
    return {"independiente":True,"posicion":pos.tolist(),"rot":rot}


def normalizar_referencia(im, alto):
    caja = Image.fromarray(im).getchannel("A").getbbox()
    if not caja:
        raise ValueError("La referencia es transparente")
    rec = np.array(Image.fromarray(im).crop(caja))
    escala = ESCALA / float(alto)
    h,w = rec.shape[:2]
    mat = np.array([[escala,0,(LADO-w*escala)/2],
                    [0,escala,LADO-MARGEN-h*escala]])
    return cv2.warpAffine(rec,mat,(LADO,LADO),flags=cv2.INTER_NEAREST)


def biblioteca(cfg):
    base = Path(cfg["_base"])
    lista = json.loads((base/"cuadros/cuadros.json").read_text(encoding="utf-8"))
    return {Path(m["archivo"]).stem: str(base/"cuadros"/m["archivo"]) for m in lista}


def ajustar(cfg, objetivo, pesos, pasos=3, salida=None, referencia=False, balon_libre=False):
    import torch
    torch.set_num_threads(2)
    datos = cargar(cfg)
    im = np.array(Image.open(objetivo).convert("RGBA"))
    if referencia and im.shape[:2] != (LADO,LADO):
        im = normalizar_referencia(im,cfg.get("alto_referencia",184))
    if im.shape[:2] != (LADO,LADO):
        h,w = next(iter(datos[1].values())).shape[:2]
        if im.shape[:2] != (h,w):
            raise ValueError("El objetivo debe tener el lienzo canonico 112x112 o el tamano de la fuente")
        escala = ESCALA/max(w,h)
        mat = np.array([[escala,0,MARGEN+(ESCALA-w*escala)/2],
                        [0,escala,MARGEN+(ESCALA-h*escala)/2]])
        im = cv2.warpAffine(im,mat,(LADO,LADO),flags=cv2.INTER_NEAREST)
    manifiesto = Path(pesos).parent/"manifesto.json"
    if manifiesto.exists():
        firma = json.loads(manifiesto.read_text(encoding="utf-8"))["firma_rig"]
        if firma != firma_rig(cfg):
            raise ValueError("El rig cambio desde el entrenamiento. Entrena un modelo nuevo.")
    modelo = red()
    modelo.load_state_dict(torch.load(pesos,map_location="cpu",weights_only=True))
    modelo.eval()
    with torch.no_grad():
        a = denormalizar(modelo(torch.from_numpy(rasgos(im)).unsqueeze(0)).numpy()[0])
    balon_cfg = localizar_balon(datos, im) if balon_libre else None
    objetivo_rasgos = rasgos(im)
    def error(v):
        return float(np.mean((rasgos(render(datos,dic_ang(v),balon_cfg))-objetivo_rasgos)**2))
    inicial = error(a)
    mejor = inicial
    if balon_libre:
        # La red fue entrenada con balon unido. Probar tambien extremos del brazo
        # permite recuperar poses con el brazo levantado.
        for brazo in (65,110,145,-50):
            b = a.copy()
            b[2] = brazo
            e = error(b)
            if e < mejor:
                a, mejor = b,e
    for paso in [12,6,3,1][:max(0,min(4,pasos))]:
        for j in range(6):
            for signo in (-1,1):
                b = a.copy()
                b[j] = np.clip(b[j]+signo*paso,*LIMITES[j])
                e = error(b)
                if e < mejor:
                    a, mejor = b,e
    resultado = {"angulos":dic_ang(a),"error_red":inicial,"error_ajustado":mejor,
                 "iou":iou(im,render(datos,dic_ang(a),balon_cfg))}
    if balon_cfg:
        resultado["balon"] = balon_cfg
    if salida:
        out = Path(salida)
        out.mkdir(parents=True,exist_ok=True)
        if (out/"pose.json").exists():
            raise ValueError("La salida ya contiene pose.json; usa otra carpeta")
        fit = pixelar(render(datos,dic_ang(a),balon_cfg,supersample=3))
        Image.fromarray(fit).save(out/"replica.png")
        Image.fromarray(im).save(out/"objetivo_normalizado.png")
        vista = Image.new("RGBA",(LADO*2,LADO),tuple(FONDO.astype(int))+(255,))
        vista.alpha_composite(Image.fromarray(im),(0,0))
        vista.alpha_composite(Image.fromarray(fit),(LADO,0))
        vista.resize((LADO*8,LADO*4),Image.Resampling.NEAREST).convert("RGB").save(out/"comparacion.jpg",quality=95)
        (out/"pose.json").write_text(json.dumps({"angulos":dic_ang(a), **({"balon":balon_cfg} if balon_cfg else {})},indent=2),encoding="utf-8")
        (out/"informe.json").write_text(json.dumps(resultado,indent=2),encoding="utf-8")
    return resultado


def generar(cfg, nombre, salida, pose=None):
    datos = cargar(cfg)
    if pose:
        p = json.loads(Path(pose).read_text(encoding="utf-8"))
        secuencia = {"ms":200,"cuadros":[p]}
        nombre = Path(pose).stem
    else:
        secuencia = cfg["secuencias"][nombre]
    salida = Path(salida)
    salida.mkdir(parents=True,exist_ok=True)
    if (salida/"atlas.json").exists():
        raise ValueError("La salida ya contiene una secuencia; usa otra carpeta")
    frames = []
    for i, f in enumerate(secuencia["cuadros"]):
        if "fuente" in f:
            fuentes = biblioteca(cfg)
            if f["fuente"] not in fuentes:
                raise ValueError("Pose de fabrica desconocida: " + f["fuente"])
            original = np.array(Image.open(fuentes[f["fuente"]]).convert("RGBA"))
            if f["fuente"].startswith("00_"):
                h,w = original.shape[:2]
                sc = ESCALA/max(w,h)
                mat = np.array([[sc,0,MARGEN+(ESCALA-w*sc)/2],
                                [0,sc,MARGEN+(ESCALA-h*sc)/2]])
                im = cv2.warpAffine(original,mat,(LADO,LADO),flags=cv2.INTER_NEAREST)
            else:
                im = normalizar_referencia(original,cfg.get("alto_referencia",184))
            im = pixelar(im)
        else:
            im = pixelar(render(datos,f["angulos"],f.get("balon"),supersample=3))
        Image.fromarray(im).save(salida/f"{i:02d}.png")
        frames.append(Image.fromarray(im))
    sheet = Image.new("RGBA",(LADO*len(frames),LADO))
    for i, im in enumerate(frames):
        sheet.alpha_composite(im,(i*LADO,0))
    sheet.save(salida/"hoja.png")
    vistas = []
    for im in frames:
        bg = Image.new("RGBA",im.size,tuple(FONDO.astype(int))+(255,))
        bg.alpha_composite(im)
        vistas.append(bg.convert("RGB").resize((LADO*4,LADO*4),Image.Resampling.NEAREST))
    vistas[0].save(salida/"animacion.gif",save_all=True,append_images=vistas[1:],
                   duration=secuencia.get("ms",200),loop=0)
    (salida/"atlas.json").write_text(json.dumps({"ancho":LADO,"alto":LADO,"secuencia":nombre,
        "cuadros":len(frames),"ms":secuencia.get("ms",200)},indent=2),encoding="utf-8")
    return {"salida":str(salida),"cuadros":len(frames)}
