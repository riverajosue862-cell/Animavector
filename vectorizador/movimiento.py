"""Animacion frontal por piezas y seguimiento de referencias visuales locales."""
from pathlib import Path
import json
import math

import cv2
import numpy as np
from PIL import Image, ImageDraw
from scipy.optimize import least_squares
from .flag_neural import giro, pixelar

W,H = 144,176
ESC = .15
BASE = np.array([[ESC,0,72-ESC*318.75],[0,ESC,166-ESC*1024],[0,0,1]],float)
NOMBRES = ("torso","cabeza","brazo_tras","brazo_del","pierna_tras","pierna_del","colas")


def leer(ruta):
    p=Path(ruta).resolve()
    cfg=json.loads(p.read_text(encoding="utf-8"))
    cfg["_dir"]=str(p.parent)
    return cfg


def ruta_cfg(cfg,p):
    p=Path(p)
    return p if p.is_absolute() else Path(cfg["_dir"])/p


def cargar(cfg):
    p=ruta_cfg(cfg,cfg["rig"])
    rig=json.loads((p/"rig.json").read_text(encoding="utf-8"))
    piezas={n:np.array(Image.open(p/"piezas"/(n+".png")).convert("RGBA")) for n in rig["orden"]}
    if rig.get("vista") != "frente":
        raise ValueError("La configuracion requiere un rig frontal")
    balon=Image.open(ruta_cfg(cfg,cfg["balon"]["archivo"])).convert("RGBA")
    balon=balon.crop(balon.getchannel("A").getbbox())
    balon=balon.resize((120,67),Image.Resampling.LANCZOS)
    return rig,piezas,np.array(balon)


def matrices(rig,pose):
    dx,dy=pose.get("raiz",[0,0])
    raiz=np.array([[1,0,dx],[0,1,dy],[0,0,1]],float)
    ang=pose.get("angulos",{})
    mundo={}
    def obtener(n):
        if n not in mundo:
            p=rig["piezas"][n]
            padre=p.get("padre")
            # Las piernas conservan su pivote de cadera al inclinar el torso.
            if n.startswith("pierna_"):
                padre=None
            m=obtener(padre) if padre else raiz
            mundo[n]=m @ giro(p["pivote"],float(ang.get(n,0)))
        return mundo[n]
    for n in rig["orden"]:
        obtener(n)
    return mundo


def ancla(rig,pose,defn):
    m=matrices(rig,pose)[defn["pieza"]]
    return (m @ np.array([*defn["punto"],1]))[:2]


def render(datos,cfg,pose):
    rig,piezas,balon=datos
    mats=matrices(rig,pose)
    factor=3
    esc=np.diag([factor,factor,1]) @ BASE
    lienzo=np.zeros((H*factor,W*factor,4),np.uint8)
    def pegar(im,m):
        nonlocal lienzo
        capa=cv2.warpAffine(im,(esc @ m)[:2],(W*factor,H*factor),flags=cv2.INTER_LINEAR)
        a=capa[...,3:4].astype(float)/255
        b=lienzo[...,3:4].astype(float)/255
        out=a+b*(1-a)
        rgb=(capa[...,:3]*a+lienzo[...,:3]*b*(1-a))/np.maximum(out,1e-8)
        lienzo=np.concatenate([np.clip(rgb,0,255).astype(np.uint8),(out*255).astype(np.uint8)],axis=2)
    orden=rig["orden"]
    for n in orden:
        if n.startswith("brazo_"):
            continue
        pegar(piezas[n],mats[n])
    for n in orden:
        if n.startswith("brazo_"):
            pegar(piezas[n],mats[n])
    if cfg.get("balon",{}).get("visible",True):
        b=cfg["balon"]
        cx,cy=b.get("centro",[318.75,665])
        rot=pose.get("balon_rot",0)
        ancho,alto=b.get("tamano",[120,67])
        lugar=np.array([[ancho/balon.shape[1],0,cx-ancho/2],
                        [0,alto/balon.shape[0],cy-alto/2],[0,0,1]],float)
        pegar(balon,mats["torso"] @ giro((cx,cy),rot) @ lugar)
    a=lienzo[...,3:4].astype(np.float32)/255
    pre=np.concatenate([lienzo[...,:3].astype(np.float32)*a,a],axis=2)
    sm=cv2.resize(pre,(W,H),interpolation=cv2.INTER_AREA)
    alpha=sm[...,3]
    rgb=sm[...,:3]/np.maximum(alpha[...,None],1e-8)
    im=np.concatenate([np.clip(rgb,0,255).astype(np.uint8),((alpha>.4)*255).astype(np.uint8)[...,None]],axis=2)
    return pixelar(im)


def interpolar(a,b,t):
    t=float(np.clip(t,0,1))
    t=t*t*(3-2*t)
    na=a.get("angulos",{}); nb=b.get("angulos",{})
    return {"raiz":((1-t)*np.array(a.get("raiz",[0,0]))+t*np.array(b.get("raiz",[0,0]))).tolist(),
            "angulos":{n:(1-t)*na.get(n,0)+t*nb.get(n,0) for n in NOMBRES},
            "balon_rot":(1-t)*a.get("balon_rot",0)+t*b.get("balon_rot",0)}


def muestrear(cfg):
    claves=cfg["claves"]
    tiempos=[k["ms"] for k in claves]
    if len(claves)<2 or tiempos != sorted(set(tiempos)):
        raise ValueError("Las claves necesitan tiempos crecientes")
    salida=[]
    for t in cfg["muestras_ms"]:
        j=max(0,min(len(claves)-2,int(np.searchsorted(tiempos,t,side="right")-1)))
        u=(t-tiempos[j])/(tiempos[j+1]-tiempos[j])
        salida.append(interpolar(claves[j],claves[j+1],u))
    return salida


def trazo(d, inicio, fin, curva, grosor, color):
    a=np.array(inicio,float); b=np.array(fin,float)
    c=(a+b)/2+np.array(curva,float)
    izq=[]; der=[]
    for t in np.linspace(0,1,24):
        p=(1-t)**2*a+2*(1-t)*t*c+t*t*b
        v=2*(1-t)*(c-a)+2*t*(b-c)
        normal=np.array([-v[1],v[0]])/max(1e-6,np.linalg.norm(v))
        ancho=grosor*math.sin(math.pi*t)**.8
        izq.append(tuple(p+normal*ancho)); der.append(tuple(p-normal*ancho))
    d.polygon(izq+der[::-1],fill=color)


def cineticas(pose,vel,cfg):
    im=Image.new("RGBA",(W,H))
    fx=cfg.get("efectos",{})
    if not fx.get("activos",True) or abs(vel)<fx.get("umbral",500):
        return im
    d=ImageDraw.Draw(im)
    signo=1 if vel>0 else -1
    cx,cy=(BASE @ np.array([318.75+pose["raiz"][0],665+pose["raiz"][1],1]))[:2]
    longitud=min(fx.get("largo",22),abs(vel)/180)
    for k,(y,offset) in enumerate([(cy-15,4),(cy-3,0),(cy+12,6)]):
        x=cx-signo*(38+offset)
        color=[(28,130,143,155),(57,213,210,190),(8,60,71,120)][k]
        trazo(d,(x,y),(x-signo*longitud,y+(-2 if k%2 else 2)),
              (0,(-2 if k%2 else 2)),1.1 if k==1 else .7,color)
    return im


def generar(cfg,salida):
    out=Path(salida)
    if (out/"atlas.json").exists():
        raise ValueError("La salida ya contiene una animacion")
    out.mkdir(parents=True,exist_ok=True)
    for n in ("base","efectos"):
        (out/n).mkdir(exist_ok=True)
    datos=cargar(cfg)
    poses=muestrear(cfg)
    tiempos=cfg["muestras_ms"]
    duraciones=cfg["duraciones_ms"]
    if len(poses)!=len(duraciones) or len(poses)!=len(tiempos):
        raise ValueError("Muestras y duraciones deben tener igual longitud")
    bases=[]; efectos=[]; previews=[]
    for i,p in enumerate(poses):
        if i:
            vel=(p["raiz"][0]-poses[i-1]["raiz"][0])*1000/max(1,tiempos[i]-tiempos[i-1])
        else:
            vel=0
        base=Image.fromarray(render(datos,cfg,p))
        fx=cineticas(p,vel,cfg)
        base.save(out/"base"/f"{i:02d}.png")
        fx.save(out/"efectos"/f"{i:02d}.png")
        bases.append(base); efectos.append(fx)
        bg=Image.new("RGBA",(W,H),(220,234,237,255))
        bg.alpha_composite(fx); bg.alpha_composite(base)
        previews.append(bg.convert("RGB").resize((W*3,H*3),Image.Resampling.NEAREST))
    sheet=Image.new("RGBA",(W*len(bases),H))
    fxsheet=Image.new("RGBA",sheet.size)
    for i,(b,e) in enumerate(zip(bases,efectos)):
        sheet.alpha_composite(b,(i*W,0)); fxsheet.alpha_composite(e,(i*W,0))
    sheet.save(out/"sprites.png"); fxsheet.save(out/"cineticas.png")
    previews[0].save(out/"amague.gif",save_all=True,append_images=previews[1:],
                     duration=duraciones,loop=0,disposal=2)
    vista=Image.new("RGB",(W*3*4,H*3*math.ceil(len(previews)/4)),(220,234,237))
    for i,im in enumerate(previews):
        vista.paste(im,((i%4)*W*3,(i//4)*H*3))
    vista.save(out/"contacto.jpg",quality=95)
    (out/"atlas.json").write_text(json.dumps({"ancho":W,"alto":H,"duraciones_ms":duraciones,
        "poses":poses,"capas":["base","efectos"]},indent=2),encoding="utf-8")
    return {"salida":str(out),"cuadros":len(poses)}


def leer_referencia(ruta, paso=1, max_cuadros=120):
    p=Path(ruta)
    if paso<1:
        raise ValueError("cada debe ser positivo")
    if p.is_dir():
        imgs=[np.array(Image.open(q).convert("RGB")) for q in sorted(p.glob("*.png"))[::paso][:max_cuadros]]
    elif p.suffix.lower() in (".gif",".webp",".apng"):
        im=Image.open(p)
        imgs=[]
        for i in range(0,getattr(im,"n_frames",1),paso):
            im.seek(i); imgs.append(np.array(im.convert("RGB")))
            if len(imgs)>=max_cuadros: break
    else:
        cap=cv2.VideoCapture(str(p))
        imgs=[]; i=0
        try:
            while len(imgs)<max_cuadros:
                ok,im=cap.read()
                if not ok: break
                if i%paso==0: imgs.append(cv2.cvtColor(im,cv2.COLOR_BGR2RGB))
                i+=1
        finally:
            cap.release()
    if len(imgs)<2 or any(im.shape != imgs[0].shape for im in imgs):
        raise ValueError("Se requieren al menos dos cuadros del mismo tamano")
    return imgs


def seguir(cfg,salida):
    ref=cfg.get("referencia")
    if not ref:
        raise ValueError("Configura referencia con ruta, puntos y factor_fuente_por_pixel")
    imgs=leer_referencia(ruta_cfg(cfg,ref["ruta"]),ref.get("cada",1),ref.get("max_cuadros",120))
    defs=cfg["anclas"]
    nombres=list(ref["puntos"])
    if len(nombres)<3 or any(n not in defs for n in nombres):
        raise ValueError("Se requieren al menos tres anclas conocidas")
    p0=np.array([ref["puntos"][n] for n in nombres],np.float32).reshape(-1,1,2)
    h,w=imgs[0].shape[:2]
    if not ((p0[:,:,0]>=0).all() and (p0[:,:,0]<w).all() and
            (p0[:,:,1]>=0).all() and (p0[:,:,1]<h).all()):
        raise ValueError("Los puntos deben estar dentro del primer cuadro")
    puntos=p0.copy()
    factor=float(ref["factor_fuente_por_pixel"])
    if factor<=0: raise ValueError("El factor debe ser positivo")
    rig,_,_=cargar(cfg)
    inicial=cfg["claves"][0]
    base=np.array([ancla(rig,inicial,defs[n]) for n in nombres])
    x=np.array([*inicial.get("raiz",[0,0]),*[inicial.get("angulos",{}).get(n,0) for n in NOMBRES]],float)
    lo=[-300,-150]+[rig["piezas"][n]["limites"][0] for n in NOMBRES]
    hi=[300,150]+[rig["piezas"][n]["limites"][1] for n in NOMBRES]
    out=Path(salida)
    if (out/"seguimiento.json").exists(): raise ValueError("La salida ya contiene seguimiento")
    out.mkdir(parents=True,exist_ok=True)
    claves=[{"ms":0,"raiz":x[:2].tolist(),"angulos":dict(zip(NOMBRES,x[2:].tolist()))}]
    errores=[]; prev=cv2.cvtColor(imgs[0],cv2.COLOR_RGB2GRAY)
    for i,im in enumerate(imgs[1:],1):
        gray=cv2.cvtColor(im,cv2.COLOR_RGB2GRAY)
        q,st,_=cv2.calcOpticalFlowPyrLK(prev,gray,puntos,None,winSize=(31,31),maxLevel=4,
            criteria=(cv2.TERM_CRITERIA_EPS|cv2.TERM_CRITERIA_COUNT,40,.01))
        if q is None: raise ValueError("Se perdieron las anclas de referencia")
        vuelta,st2,_=cv2.calcOpticalFlowPyrLK(gray,prev,q,None,winSize=(31,31),maxLevel=4)
        if vuelta is None or st2 is None:
            raise ValueError("Se perdio el seguimiento inverso en cuadro "+str(i))
        valid=(st.ravel()>0)&(st2.ravel()>0)&(np.linalg.norm(vuelta-puntos,axis=2).ravel()<2.5)
        if valid.sum()<3: raise ValueError("Seguimiento insuficiente en cuadro "+str(i))
        puntos=np.where(valid[:,None,None],q,puntos)
        objetivo=base+(puntos.reshape(-1,2)-p0.reshape(-1,2))*factor
        anterior=x.copy()
        def resid(v):
            pose={"raiz":v[:2],"angulos":dict(zip(NOMBRES,v[2:]))}
            calc=np.array([ancla(rig,pose,defs[n]) for n in nombres])
            return np.concatenate([(calc-objetivo)[valid].ravel(),(v-anterior)*.15])
        x=least_squares(resid,x,bounds=(lo,hi),loss="soft_l1").x
        pose={"ms":i*int(ref.get("ms_por_cuadro",100)),"raiz":x[:2].tolist(),
              "angulos":dict(zip(NOMBRES,x[2:].tolist()))}
        claves.append(pose)
        errores.append(float(np.sqrt(np.mean(resid(x)[:2*valid.sum()]**2))))
        prev=gray
    (out/"seguimiento.json").write_text(json.dumps({"claves":claves,"error_px_fuente":errores},indent=2),encoding="utf-8")
    exportable={k:v for k,v in cfg.items() if not k.startswith("_")}
    exportable["rig"]=str(ruta_cfg(cfg,cfg["rig"]).resolve())
    exportable["balon"]={**cfg["balon"],"archivo":str(ruta_cfg(cfg,cfg["balon"]["archivo"]).resolve())}
    exportable["referencia"]=None
    exportable["claves"]=claves
    exportable["muestras_ms"]=[k["ms"] for k in claves]
    exportable["duraciones_ms"]=[int(ref.get("ms_por_cuadro",100))]*len(claves)
    (out/"config_seguida.json").write_text(json.dumps(exportable,indent=2),encoding="utf-8")
    return {"salida":str(out),"cuadros":len(claves),"error_medio":float(np.mean(errores))}



def inspeccionar_referencia(ruta,salida,cada=1):
    imgs=leer_referencia(ruta,cada,24)
    out=Path(salida)
    if (out/"primer_cuadro.png").exists():
        raise ValueError("La salida ya contiene una referencia")
    out.mkdir(parents=True,exist_ok=True)
    h,w=imgs[0].shape[:2]
    im=Image.fromarray(imgs[0])
    d=ImageDraw.Draw(im,"RGBA")
    paso=max(10, int(max(w,h)/8/10)*10)
    for x in range(paso,w,paso):
        d.line([(x,0),(x,h)],fill=(30,160,190,150),width=2)
        d.text((x+3,4),str(x),fill=(0,50,75,255))
    for y in range(paso,h,paso):
        d.line([(0,y),(w,y)],fill=(30,160,190,150),width=2)
        d.text((4,y+3),str(y),fill=(0,50,75,255))
    im.save(out/"primer_cuadro.png")
    mini=[]
    for a in imgs:
        f=Image.fromarray(a)
        f.thumbnail((240,200),Image.Resampling.LANCZOS)
        mini.append(f)
    sheet=Image.new("RGB",(4*250,((len(mini)+3)//4)*220),(220,234,237))
    for i,f in enumerate(mini):
        sheet.paste(f,((i%4)*250,(i//4)*220))
    sheet.save(out/"contacto.jpg",quality=94)
    plantilla={"ruta":str(Path(ruta).resolve()),"cada":cada,"ms_por_cuadro":100,
               "factor_fuente_por_pixel":None,"puntos":{}}
    (out/"referencia_plantilla.json").write_text(json.dumps(plantilla,indent=2),encoding="utf-8")
    return {"salida":str(out),"cuadros":len(imgs),"ancho":w,"alto":h}
