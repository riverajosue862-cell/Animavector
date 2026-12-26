# Guía para IA — Animavector local (v1.9)

Programa local (sin IA, sin tokens, sin internet). Convierte imágenes a
vectores, pixel art, piezas cut-out para rig, animaciones y un modelo 3D liviano por extrusión.
Tres formas de usarlo desde un agente:

| Vía | Cuándo | Entrada |
|---|---|---|
| **CLI** `py cli.py <comando> ... --json` | Flujos de una sola vez, scripts, archivos en disco | Rutas o base64 |
| **MCP** `py mcp_servidor.py` (stdio, JSON-RPC 2.0) | Agente conectado a OpenCode/Claude con herramientas | Ruta, base64, data URL o `rig_id` |
| **HTTP** `http://127.0.0.1:8770` (lo abre `Animavector.bat`) | Programas, o el mismo estudio de la ventana | JSON con imágenes en base64 |

Reglas para agentes:
- **Opciones siempre por `--opciones '{"campo": valor}'`** (o `--opciones archivo.json`) en CLI, `opciones` en MCP/HTTP.
  `py cli.py esquema` devuelve el JSON completo de comandos, valores por defecto y formatos.
- `--json` imprime **un solo objeto JSON** al final (sin texto suelto). Si falla:
  `{"ok": false, "error": "...", "tipo": "ValueError"}` y código 1.
- Rutas con `C:/...` (Windows); nunca `python -c` con rutas: escribe un `.py` o usa la CLI.
- Idiomas/acentos: salida en español; en PowerShell usar `$env:PYTHONIOENCODING='utf-8'` si se captura texto.
- Antes de gastar créditos o servicios externos: no aplica aquí (todo es local y gratis). No usa fotogrametría.

---

## 1. Capacidades y cuándo usar cada una

| Comando / tool | Qué hace | Salida principal |
|---|---|---|
| `vectorizar` | Logo/escudo/dibujo → SVG suave (potrace/vtracer), PDF, DXF, EPS | SVG + métricas |
| `pixel` | Imagen pixel art → SVG **rectilíneo** (solo M/H/V/Z, sin curvas ni antialias) con paleta exacta | SVG/PNG |
| `animar` / `animar_sprites` | Frames sueltos, GIF o hoja de sprites → sprite animado pixel art | GIF, APNG, hoja PNG, SVG animado (SMIL), frames |
| `piezas` | Separar un personaje/objeto en piezas cut-out animables (auto o definidas) | `rig.json`, `<nombre>_rig.svg`, `capas/<id>.svg`, `preview_rig.png` |
| `actualizar-rig` | Redibujar con vectores solo las piezas seleccionadas y conservar las demás capas del rig | Rig SVG actualizado |
| `animar-rig` | Animar las piezas del rig con keyframes o un preset (la lista está en §9) | GIF, APNG, hoja, poses JSON, SVG animado |
| `posar` | Aplicar una pose JSON y exportar un cuadro transparente | SVG + PNG |
| `depixelar` | Ajustar sprites a paleta plana y suavizar sus contornos | SVG + PNG |
| `hoja-poses` | Separar la hoja mixta 5×3 en sprites transparentes | 15 PNG + poses.json |
| `componer` | Ordenar rigs, SVG/PNG y accesorios por z en una escena | SVG + PNG |
| `accesorio` / `estilo` | Crear accesorios planos con cel-shading y aplicar acabado de cartel (conserva contornos oscuros) | SVG + PNG |
| `plantilla` | Renderizar/listar plantillas vectoriales ilustradas (rig sin costuras, IK, expresiones, skins y accesorios auto-anclados) | SVG + PNG + `rig.json` |
| `sprites8bit` | Convertir cualquier plantilla/pose/animación a sprites u hojas 8 bits (escala común, contorno Tinta, número 3×5 legible, atlas JSON) | PNG, SVG `crispEdges`, hoja, GIF, APNG |
| `video` | Clip de video (flag football/tocho) → referencias para sprites: cortes, cuadros, recorte YOLO de atletas, SVG planos, hoja, GIF y atlas | `cuadros/*.png`, `svg/*.svg`, `hoja.png`, `animacion.gif`, `atlas.json` |
| `movimiento` | Biblioteca de 21 movimientos para Kitzu u otro personaje (esquives, carrera, salto, pase, recepción, bandera, jugadas) o claves JSON propias → animación vectorial + 8 bits | `cuadros/`, `svg/`, `hoja.png`, `animacion.gif`, `animacion.apng`, `atlas.json`, `anim.json`, `8bit/`, `kitzu_rig.json`, `indice.json` |
| `modelo3d` | Extruir el rig (2.5D) → modelo 3D liviano | GLB (con jerarquía padre→hijo y pivotes), OBJ, STL |
| `esquema` | JSON con todos los comandos, opciones por defecto y formatos | JSON |

**Cuándo NO usar `modelo3d`:** si se pide un modelo 3D fotorrealista de un objeto real desde fotos, eso es
fotogrametría (SfM+MVS). Aquí la entrada es una ilustración
plana (2D) y la salida es extrusión por piezas, exacta y barata. 

---

## 2. CLI (`cli.py`)

```
py cli.py [--json] <comando> [args] [--json]
```

`--json` puede ir antes o después del subcomando (en subcomandos que lo aceptan, también antes de sus
args). Todas las salidas `--json` incluyen `"ok": true` y las rutas/archivos escritos.

### 2.1 `vectorizar`
```powershell
py cli.py vectorizar -i logo.png -o logo.svg --preset logo_color --opciones '{"colores":4,"paleta":"#39D5D2,#FFFFFF,#0A0E11"}' --json
```
- `-o` por defecto `<nombre>.svg`; `--formato svg|pdf|dxf|eps` o por la extensión.
- `--opciones`: campos de `Opciones` de `vectorizador/motor.py` (`modo`, `motor`, `colores`, `paleta`,
  `aplanar`, `quitar_fondo`, `tolerancia_fondo`, `escala`, `detalle_min`, `suavizado`, `contorno`, `ancho_mm`…).
- Atajos: `--colores N`, `--escala N`, `--modo silueta|capas|color`, `--traza potrace|vtracer` (opción `motor`, solo
  en modo silueta), `--detalle-min N`, `--suavizado X`. Las opciones desconocidas se ignoran y salen en `avisos`.
- Presets: `logo_color`, `silueta_llavero`, `laser_bn`, `dibujo_linea`, `foto_poster`.

### 2.2 `pixel` (pixel art estático)
```powershell
py cli.py pixel -i sprite.png -o sprite.svg --px 10 --escala 4 --json
```
- `--px`: tamaño del píxel art en px de la imagen (0 = detectar la rejilla).
- `--paleta "#14a096,#facdaa,#2d7dd2,#191919"` fija los colores exactos (ignora `--colores`).
- `--colores N` cuantiza; `--tolerancia T` fusiona colores parecidos; `--quitar-fondo` hace transparente
  el color plano de los bordes; `--escala` = px de salida por píxel art (el `viewBox` queda en px art).
- Salida `.svg` (rectilíneo) o `.png` (vista nítida). Para **animar** sprites usar `animar`.

### 2.3 `animar` (sprites pixel art animados)
```powershell
py cli.py animar -i frame_0.png frame_1.png frame_2.png -o anim/ --fps 8 --escala 2 --json
py cli.py animar -i hoja.png --hoja --filas 2 --cols 2 -o anim/ --json
py cli.py animar -i hoja.png --hoja --celda 80x80 --margen 0 -o anim/ --json
py cli.py animar -i sprite.gif -o anim/ --json
```
- Entrada: varias imágenes/GIF en `-i`, o una hoja con `--hoja` (rejilla automática por defecto; fija con
  `--filas/--cols` o `--celda WxH`, `--margen px`, `--fps-hoja`).
- `--alinear centro|pies` para frames de tamaño distinto (los pies quedan a la misma altura).
- `--columnas N` columnas de la hoja de salida; `--opciones` con `OpcionesPixel`.
- Escribe en `-o`: `hoja.png`, `animacion.gif`, `animacion.apng`, `animacion.svg`, `animacion.json`,
  `frames/cuadro_NN.svg|png`. (Un solo cuadro estático: usar `pixel`.)

### 2.4 `piezas` (rig cut-out)
```powershell
py cli.py piezas -i personaje.png -o rig/ --modo auto --json
py cli.py piezas -i personaje.png -o rig/ --piezas piezas.json --json
py cli.py piezas -i personaje.png -o rig.zip --piezas piezas.json --incluir-rig --json
```
- `--modo auto|componentes|colores` (sin `--piezas`): separa por componentes conexas del sujeto o por
  regiones de color. Opciones: `min_area` (fracción del sujeto), `min_px`, `max_piezas`, `colores`,
  `paleta`, `umbral_fondo`, `quitar_fondo`, `cerrar_px`, `pivote centro|centroide|inferior`, `resto`,
  `repartir`, `colores_pieza`, `escalar_color`, `suavizado`, `detalle_min`, `aplanar`, `escala`.
  Atajos: `--min-area`, `--min-px`, `--max-piezas`, `--colores`, `--colores-pieza`, `--paleta`, `--pivote`,
  `--cerrar-px`, `--escala`, `--sin-resto`, `--sin-quitar-fondo`, `--incluir-rig`.
- `--piezas` (archivo o JSON en línea): lista de piezas definidas (ver §3). Con lista definida, `--modo` se ignora.
- Salidas: `rig.json` (autosuficiente, incluye los `d` vectoriales de cada capa), `<prefijo>_rig.svg`
  (con `<metadata id="rig">` y un `<g id="pieza-...">` por pieza con `data-padre`, `data-pivote`, `data-bbox`),
  `capas/<id>.svg` (una capa por pieza, alineada al lienzo), `preview_rig.png` (contornos, pivotes, nombres).
- Con `--json` sin `--incluir-rig` la respuesta trae `piezas` ligeras (sin `capas`), `raices`, `avisos` y `stats`.

### 2.5 `animar-rig` (animación del rig)
```powershell
py cli.py animar-rig --rig rig/rig.json --preset caminar -o anim_rig/ --fps 12 --duracion 1.0 --json
py cli.py animar-rig --rig rig/rig.json --animacion '{"duracion":0.5,"fps":8,"keyframes":[{"t":0,"piezas":{"cabeza":{"rot":0}}},{"t":0.5,"piezas":{"cabeza":{"rot":15}}}]}' -o anim_rig/ --json
py cli.py animar-rig --imagen personaje.png --piezas piezas.json --preset saludar -o anim_rig/ --json
```
- Rig: `--rig rig.json` (o su JSON en línea), o `--imagen img [--piezas defs.json] [--modo auto|componentes|colores] [--opciones-piezas JSON]`.
- Animación: `--preset respirar|caminar|saltar|…` (los 11 de §9) (o `--animacion JSON/archivo` con
  `keyframes` o `preset`, ver §4). `--amplitud` escala el preset.
- Opciones: `fps`, `duracion`, `escala`, `fondo` (`""` transparente o `#rrggbb`), `interpolacion suave|lineal`,
  `bucle`, `columnas_hoja`, `nitido` (render a resolución nativa y ampliar con vecino más cercano),
  `svg_animado`, `compositar`. Atajos: `--fps`, `--duracion`, `--escala`, `--fondo`, `--interpolacion`,
  `--nitido`, `--columnas`, `--opciones`.
- Salidas: `animacion.gif`, `animacion.apng`, `hoja.png`, `animacion.svg` (SMIL), `animacion.json` (incluye `poses`), `frames/`.

### 2.6 `modelo3d`
```powershell
py cli.py modelo3d --rig rig/rig.json --formato glb --profundidad 0.12 -o modelo.glb --json
py cli.py modelo3d --imagen personaje.png --piezas piezas.json --formato stl -o modelo.stl --json
```
- Rig: igual que `animar-rig` (`--rig`, o `--imagen` + `--piezas`/`--modo`/`--opciones-piezas`).
- Opciones: `formato glb|obj|stl`, `profundidad` (fracción del lado mayor del lienzo; 0.12 = 12 %),
  `pivotes` (GLB: origen de cada pieza en su pivote + jerarquía padre→hijo), `colores` (material PBR por color),
  `simplificar` (tolerancia px; 0 = auto), `escala` (1 px de imagen = `escala` unidades 3D), `area_min` (px²).
  Atajos: `--formato`, `--profundidad`, `--escala`, `--simplificar`, `--sin-pivotes`, `--sin-colores`.
- GLB: una malla por capa de color; OBJ y STL: malla ensamblada. `-o` define la extensión.

### 2.7 `esquema`
```powershell
py cli.py esquema
```
Imprime el JSON con: `version`, `comandos` (comando → `entrada`, `salida`, `formatos`, `opciones` por
defecto, `presets`, `definicion_pieza`, `salidas`), `servidor` (endpoints) y `mcp`.

### 2.8 `actualizar-rig` (redibujar solo algunas piezas)
```powershell
py cli.py actualizar-rig --rig rig/rig.json --imagen personaje.png --piezas editar.json -o rig_actualizado/ --json
```
`editar.json` es una lista de piezas ya existentes en el rig, cada una con `id` y una región de la imagen
fuente (`region`, `caja` o `poligono`). Opcionalmente puede incluir `pivote`, `z`, `padre`, `articulacion`,
`variantes`, `color`, `colores` o `n_colores`. La fuente debe conservar el tamaño del lienzo original.
Solo se rasteriza/vectoriza la lista elegida; se copian sin cambios los trazos SVG, pivotes y jerarquía de
las piezas restantes. La salida vuelve a ser un rig completo (`rig.json`, `rig_rig.svg`, `capas/` y preview),
así se edita cada miembro del rig como una ilustración compuesta de capas.

Ejemplo de `editar.json` para redibujar una mano:
```json
[{"id":"mano-der","region":{"tipo":"poligono","puntos":[[440,590],[505,590],[520,670],[455,670]]},"pivote":[478,623]}]
```
Pasa solo las regiones que cambiaste. Para una variante de mano (`abierta`, `puno` o `senala`), define
`variantes` con regiones alternativas o capas `{color,d}` en el rig y selecciónala en `pose`/keyframe.

### 2.9 `posar`, `depixelar`, `hoja-poses`, `componer`, `accesorio` y `estilo`
```powershell
py cli.py posar --rig rig/rig.json --pose poses/saludar_mano.json --alto 2000 -o salida/figura.svg --json
py cli.py depixelar -i tigresa.png -o salida/figura.svg --opciones '{"px":4,"alto":2000,"escala_traza":2}' --json
py cli.py hoja-poses -i hoja.jpg -o poses/ --json
py cli.py accesorio --tipo gorra -o gorra.svg --json
py cli.py componer --escena escena.json -o escena/figura --alto 2000 --json
py cli.py estilo -i figura.svg --estilo posterizar --tonos 5 -o poster.svg --json
```
- Las poses usan `{"piezas":{"id":{"rot":-30,"dx":0,"dy":0,"variante":"puno"}}}`; `posar` acepta
  archivo de pose, nombre en `poses/` o JSON en línea y produce SVG/PNG transparente.
- `depixelar` produce curvas con trazado local (rejilla de color, paleta exacta y VTracer), sin servicio externo.
  Opciones: `px`, `colores`, `paleta`, `tolerancia`, `alto`, `recorte` y `escala_traza`.
- `hoja-poses` usa el layout mixto 5×3 (incluye la figura grande arriba a la izquierda); elimina fondo/títulos
  y crea quince PNG y `poses.json`. No borra el pelaje blanco cerrado por el contorno.
- `componer` recibe `{"elementos":[{"fuente":"persona.svg","x":0,"y":0,"escala":1,"espejo":false,"z":0,"recorte":[0,0,400,600]}]}`.
  La fuente también puede ser `{"rig":...,"pose":...}` o `{"accesorio":"gorra"}`. `x,y` son la esquina
  superior izquierda; con `"anclar":true`, `x,y` colocan el punto `data-ancla-*` del accesorio. Para un SVG
  propio, usa `"ancla_fuente":[x,y]` junto con `anclar:true`. `recorte` opcional es `[x0,y0,x1,y1]` en
  las coordenadas del SVG fuente; se aplica antes de posicionar (útil para sacar un busto de un rig).
- Accesorios: `megafono`, `gorra`, `mascara`, `podio`, `balon`, `cinta`, `sillon`, `confeti`. Estilos:
  `posterizar`, `icono`, `grabado`, `paleta`. La paleta de campaña es tinta `#083C47`, teal `#0B7279`,
  cian `#39D5D2`, aqua `#7BE2E1`, blanco `#FFFFFF`; el crema de papel `#F2EAD3` se rechaza.

---

## 3. Definición de piezas (JSON)

Cada pieza es un objeto. Las piezas con mayor `z` **reclaman sus píxeles primero** (se dibujan encima).
Coordenadas en px de la imagen original, origen arriba-izquierda.

```json
[
  {"id": "pierna-izq", "nombre": "Pierna izq", "padre": "cuerpo", "z": 1, "pivote": [95, 228],
   "region": {"tipo": "caja", "caja": [70, 226, 120, 310]}},
  {"id": "brazo-izq", "nombre": "Brazo izq", "padre": "cuerpo", "z": 2, "pivote": [66, 118],
   "region": {"tipo": "caja", "x": 20, "y": 100, "ancho": 47, "alto": 60}},
  {"id": "cabeza", "nombre": "Cabeza", "padre": "cuerpo", "z": 3, "pivote": [120, 100],
   "region": {"tipo": "elipse", "cx": 120, "cy": 62, "rx": 46, "ry": 40}},
  {"id": "cuerpo", "nombre": "Cuerpo", "padre": null, "z": 0, "pivote": [120, 220],
   "region": {"tipo": "todo"}}
]
```

| Campo | Tipo | Notas |
|---|---|---|
| `id` | string | slug único; si falta se usa `nombre` o `pieza-N` |
| `nombre` | string | etiqueta legible |
| `padre` | string \| null | id de la pieza padre (jerarquía para animar y para el GLB). Auto-padre y ciclos se avisan y se cortan |
| `z` | int | orden de reclamo/dibujo; si falta se usa la posición en la lista |
| `pivote` | `[x, y]` | punto de rotación/giro en px de la imagen; si falta se calcula con `op.pivote` |
| `region` | objeto o lista | ver tabla de regiones; si falta se toma toda la imagen (`todo`) |
| `color` | `#hex` | opcional: filtra la región por ese color (con `tolerancia`, 40 por defecto) |
| `tolerancia` | int | distancia RGB máxima para `color` (0–255) |
| `n_colores` | int | colores con los que se vectoriza esa pieza (opcional; si no, `colores_pieza` o auto) |
| `articulacion` | `{"radio": px, "color": "#hex"}` | tapa circular centrada en el pivote para cubrir una unión al mover la pieza |
| `variantes` | objeto por nombre | rutas vectoriales alternas o regiones alternativas elegibles en una pose/keyframe |

`opciones.relleno_bajo` (px) extiende cada pieza por debajo de las que se dibujan encima y usa inpainting
para estimar el color oculto. Puede sobrescribirse por pieza. Así, al girar un brazo, el torso conserva
arte detrás del corte. En una imagen RGBA con algún alfa <128 solo se considera fondo la transparencia;
el color de una prenda blanca en el borde no se elimina por flood fill.

**Regiones** (`region.tipo`):

| tipo | Campos | Forma |
|---|---|---|
| `caja` | `caja:[x0,y0,x1,y1]` o `x,y,ancho,alto` | rectángulo |
| `poligono` | `puntos:[[x,y],...]` (≥3) | polígono |
| `elipse` | `cx,cy,rx,ry` (o `r`) | elipse/círculo |
| `punto` | `puntos:[[x,y],...]` o `x,y` + `radio` (8) | discos |
| `mascara` | `png` (base64 o data URL, mismo tamaño que la imagen) | máscara blanca = pieza |
| `todo` | — | toda la imagen |
| `componente` | `indice: n` | componente conexa n del sujeto (auto) |

Atajos aceptados (sin `region`): `{"caja":[...]}`, `{"poligono":[...]}`, o una lista `[x0,y0,x1,y1]`
(caja) / `[[x,y],...]` (polígono). Con `opciones.resto = true` (por defecto) los píxeles del sujeto que
ninguna pieza reclamó forman la pieza `resto`.

**Salida de `piezas` (HTTP/MCP):**
```json
{"id":"...","tipo":"piezas","stats":{"piezas":6,"colores":4,...},"lienzo":{"ancho":240,"alto":320},
 "piezas":[{"id":"cabeza","nombre":"Cabeza","padre":"cuerpo","hijos":[],"z":3,"pivote":[120,100],
            "bbox":[...],"area":...,"colores":[...]}],
 "raices":["cuerpo"],"rig":{"version":...,"lienzo":{...},"piezas":[{"id":...,"capas":[{...d...}]}]},
 "avisos":[],"vista":"/api/exportar?id=...&formato=png&ver=1"}
```

---

## 4. Animación del rig (JSON)

```json
{
  "duracion": 1.0,
  "fps": 12,
  "keyframes": [
    {"t": 0.0, "piezas": {"brazo-izq": {"rot": 0}}},
    {"t": 0.5, "piezas": {"brazo-izq": {"rot": -45, "dx": 4, "dy": -2}}},
    {"t": 1.0, "piezas": {"brazo-izq": {"rot": 0}}}
  ]
}
```
o bien `{"preset": "caminar", "duracion": 1.0}` (los 11 presets están en §9;
`amplitud` los escala).

- Canales por pieza (en el espacio de su padre, relativos a su pivote):
  `rot` grados (+ = horario en pantalla), `dx`, `dy` px, `sx`, `sy` factores, `escala` uniforme.
  Los valores por defecto son `rot:0, dx:0, dy:0, sx:1, sy:1, escala:1`. Las hijas heredan la
  transformación del padre.
- `t` en segundos. Interpolación `suave` (smoothstep) o `lineal` (`opciones.interpolacion`).
  `fps`/`duracion` en la animación se usan si `opciones.fps`/`opciones.duracion` son 0.
- `opciones` (`OpcionesAnim`): `fps`, `duracion`, `escala`, `fondo`, `interpolacion`, `bucle`,
  `columnas_hoja`, `nitido`, `svg_animado`, `compositar`.

**Respuesta de `animar-rig` (HTTP/MCP):**
`id, tipo:"rig_anim", ancho, alto, lienzo_w, lienzo_h, cuadros, fps, duracion, duraciones_ms, preset,
poses[] (estado de cada pieza por cuadro), segundos, sheet_meta, tiene_svg_animado, vista (GIF), vista_hoja`.

---

## 5. Servidor HTTP local (`servidor.py`)

Se levanta con `Animavector.bat` (http://127.0.0.1:8770, escucha solo en local). Guarda resultados
en memoria (`_guardados`, últimos 60) con un `id` hexadecimal; se exportan con `GET /api/exportar`.

- **Quién puede pedir:** su propia ventana y los programas del equipo. Un pedido con `Origin` de otra página, o con un
  `Host` que no sea `127.0.0.1`/`localhost`, recibe 403. Desde un script no mandes `Origin` y funciona igual que siempre.
- **Errores (JSON `{"error": "..."}`):** 400 pedido inválido o fuera de los topes, 403 otra página, 404 `id` caducado,
  503 fila llena (2 trabajos a la vez + 8 en espera: reintenta), 504 vtracer se pasó de tiempo.
- **Avance y cancelar:** manda en cualquier POST la cabecera `X-Trabajo: <id que tú inventes, 8 a 64 letras, números o guiones>` y pregunta mientras corre a
  `GET /api/avance?id=<ese id>` → `{estado:"espera"|"trabajando"|"desconocido", texto, hecho, total, segundos}`. Para
  cancelar, cierra la conexión del POST: el trabajo se corta en su siguiente paso.
- **Topes** (`vectorizador/limites.py`, valen también para la CLI y el MCP; se cambian con variables de entorno):
  `ANIMAVECTOR_MAX_CUADROS` 600, `ANIMAVECTOR_MAX_MPX_ENTRADA` 120 (una imagen), `ANIMAVECTOR_MAX_MPX_SALIDA` 300 (todos los
  cuadros sumados), `ANIMAVECTOR_VTRACER_SEG` 120. Cada envío: 80 MB. `/api/info` los informa en `limites`.

| Método y ruta | Cuerpo | Respuesta |
|---|---|---|
| `GET /api/info` | — | opciones por defecto, presets, formatos, `pixel`, `piezas`, `animacion`, `modelo3d` |
| `POST /api/vectorizar` | `{nombre, imagen(b64), opciones, borrar?, recortar?}` | resultado clásico + métricas |
| `POST /api/autoajustar` | igual | ganador + variantes |
| `POST /api/pixel` | `{nombre, imagen\|imagenes[], hoja?, opciones, fps?, alinear?, columnas_hoja?}` | estático: `modo:"estatico", svg, stats, vista`; animado: `modo:"animado", frames, sheet_meta, paleta, stats, vista(GIF), vista_hoja` |
| `POST /api/animar` | igual que pixel (fuerza animado) | igual que pixel animado |
| `POST /api/piezas` | `{nombre, imagen(b64), opciones, piezas?:[...]}` | ver §3 |
| `POST /api/rig/animar` | `{rig? \| rig_id? \| imagen+piezas?, animacion:{preset\|keyframes}, opciones}` | ver §4 |
| `POST /api/modelo3d` | `{rig? \| rig_id? \| imagen+piezas?, opciones:{formato, profundidad, ...}}` | `id, tipo:"modelo3d", formato, stats{mallas,vertices,caras,jerarquia,...}, vista` |
| `POST /api/rig/actualizar` | `{rig \| rig_id, imagen(b64), piezas:[{id,region,...}], opciones?}` | nuevo `id` de rig completo, con solo las capas listadas redibujadas |
| `POST /api/posar` | `{rig \| rig_id \| imagen+piezas?, pose, alto?}` | un cuadro SVG y PNG transparentes en base64 |
| `POST /api/depixelar` | `{imagen(b64), opciones?}` | SVG/PNG transparentes, paleta, rejilla y método |
| `POST /api/hoja-poses` | `{imagen(b64), opciones?}` | 15 PNG de poses en base64 |
| `POST /api/componer` | `{escena, alto?}` | escena SVG/PNG transparente en base64 |
| `POST /api/estilo` | `{svg, estilo, opciones?}` | SVG/PNG con acabado |
| `GET /api/personajes` | — | `personajes[{id, nombre, plantilla, tiene_espalda, faltas, avisos}]`, `con_error{plantilla: motivo}`, `movimientos[{nombre, titulo, categoria, cuadros, duracion, bucle, gira}]`, `interpolaciones`. Relee `plantillas/` cada vez |
| `GET /api/personaje/dibujo?id=` | — | SVG del personaje en reposo |
| `POST /api/personaje/animar` | `{personaje, movimiento, escala? (0.25–2), alto_px? (16–256), interpolacion?}` | `id, tipo:"movimiento", cuadros, fps, duracion, validacion, vista(GIF), vista_8bit, vista_hoja`. `personaje` es un id de la lista, no una ruta |
| `GET /api/exportar` | query: `id, formato[, capa, cuadro, ver=1]` | archivo. Sin `ver` → `Content-Disposition: attachment`; con `ver=1` → vista para `<img>` |
| `GET /api/hoja?id=` | — | PNG de comparación (vectorizar) |
| `POST /api/zip` | `{ids:[...], formatos:[...]}` | ZIP con todo; los ids que ya no estén en memoria se omiten y vienen en la cabecera `X-Faltantes` (404 si no queda ninguno) |

Formatos de `/api/exportar` por `tipo`:
- `piezas`: `json` (rig completo), `svg` (rig con metadata), `svg&capa=<id>` (una capa), `png` (preview),
  `zip` (rig.json + capas + preview).
- `rig_anim`: `gif`, `apng`, `sheet`, `frame&cuadro=n` (o `png&cuadro=n`), `svg`, `json`, `zip`.
- `movimiento`: `gif`, `apng`, `sheet` (o `png`), `json`, `gif8`, `sheet8`, `zip` (lo mismo que escribe la CLI, con cada cuadro).
- `modelo3d`: el `formato` generado (`glb`, `obj` o `stl`).
- `pixel` estático: `svg`, `png` (vista nítida), `json`.
- `pixel`/`animar` animado: `gif`, `apng`, `sheet` (o `png`, hoja PNG), `svg` (SMIL), `zip`, `json`.
- `vector` (clásico): `svg`, `pdf`, `dxf`, `eps`.

Las imágenes en los cuerpos POST pueden ser base64 puro o data URL (`data:image/png;base64,...`).
La ventana (`web/`) usa estos mismos endpoints en tres secciones: `/#vectorizar`, `/#estudio` (*Piezas y rig*, *Pixel art* y
*Animación*) y `/#personajes`.

---

**Sección Píxel.** `POST /api/pixelar` `{imagen, colores?: 2-64, paleta?: ["#rrggbb"], quitar_fondo?}` → `{candidatos: [{titulo, ancho,
alto, colores, png_base64}]}`; si la imagen ya era pixel art agrandado, el primero es su rejilla original.
`POST /api/sprite/exportar` `{nombre, ancho, alto, cuadros, pixeles, duraciones?, etiquetas?: [{nombre, desde, hasta, bucle}],
pivote?: {x, y}, escala?, columnas?, ppu?}`, con `pixeles` = base64(zlib(RGBA de todos los cuadros seguidos)) → `{id}`; se descarga
como `sheet, gif, apng, meta` (Unity), `tres` (Godot 4), `json` o `zip`. Los cuadros cuentan desde 0 y el pivote va en píxeles desde
arriba a la izquierda. `GET /api/paleta?lospec=<nombre>` baja una paleta de internet. Desde Python: `pixelar.candidatos(datos)` y
`exportar_juego`. Los efectos están en `web/js/efectos.js`: para agregar uno basta con ponerlo en su lista; el panel arma los
controles con sus `ajustes`.

## 6. MCP (stdio)

Ejecutable: `py C:\ruta\a\Animavector\mcp_servidor.py` — JSON-RPC 2.0 por stdin/stdout, sin dependencias.
Configuración para OpenCode (`opencode.json`, `mcp.servers`):

```json
"vectorizador": {
  "type": "local",
  "command": ["py", "C:/ruta/a/Animavector/mcp_servidor.py"],
  "enabled": true
}
```
Equivalente para clientes con formato Claude (`mcpServers: {"vectorizador": {"command": "py", "args": ["C:/ruta/a/Animavector/mcp_servidor.py"]}}`).

Herramientas:

| tool | Argumentos | Notas |
|---|---|---|
| `esquema` | — | devuelve el JSON de `cli.py esquema` |
| `vectorizar` | `imagen`, `opciones?`, `formato?`, `salida?`, `devolver_svg?` | SVG suave/PDF/DXF/EPS |
| `pixel_art` | `imagen?` / `imagenes[]`, `hoja?`, `filas?`, `cols?`, `celda?`, `margen?`, `opciones?`, `fps?`, `alinear?`, `columnas_hoja?`, `salida?`, `animar?` | estático (`salida` = archivo `.svg`/`.png` o carpeta) o animado (`salida` = carpeta) según entrada |
| `piezas_rig` | `imagen`, `piezas?` (lista), `opciones?`, `directorio?`, `prefijo?`, `incluir_rig?` | escribe rig y capas si hay `directorio` |
| `animar_sprites` | `imagenes[]` / `imagen`, `hoja?`, `filas?`, `cols?`, `celda?`, `margen?`, `opciones?`, `fps?`, `alinear?`, `columnas_hoja?`, `directorio?` | GIF/APNG/hoja/SVG |
| `animar_rig` | `rig?` (objeto o ruta), `rig_id?`, `imagen?`, `piezas?`, `opciones_piezas?`, `animacion?`, `preset?`, `duracion?`, `amplitud?`, `opciones?`, `directorio?` | GIF/APNG/hoja/SVG/poses |
| `modelo_3d` | `rig?`, `rig_id?`, `imagen?`, `piezas?`, `opciones_piezas?`, `formato?`, `profundidad?`, `opciones?`, `salida?`, `devolver_base64?` | GLB/OBJ/STL |
| `posar` | `rig?`, `rig_id?`, `imagen?`, `pose`, `alto?`, `directorio?` | cuadro SVG/PNG de una pose |
| `actualizar_rig` | `rig`, `imagen`, `piezas[]`, `opciones?`, `directorio?` | redibuja solo capas elegidas; conserva el resto del rig |
| `depixelar` | `imagen`, `opciones?`, `salida?` | curvas SVG, PNG transparente y paleta |
| `hoja_poses` | `imagen`, `opciones?`, `directorio?` | sprites transparentes desde una hoja 5×3 |
| `componer` | `escena`, `alto?`, `salida?` | combina SVG/PNG/rig+pose/accesorios; acepta ancla |
| `estilo` | `svg`, `estilo`, `opciones?`, `salida?` | posterizar, icono, grabado o paleta |
| `video` | `accion` (info/descargar/tomas/referencia/biblioteca), `video?`, `url?`, `inicio?`, `fin?`, `opciones?`, `salida?`, `manifiesto?`, `solo?`, `forzar?` | referencias de video: cuadros, recorte YOLO, SVG plano, hoja, GIF, atlas |

- `imagen`/`imagenes` aceptan **ruta local, base64 o data URL**. `rig` acepta objeto o **ruta a rig.json**.
- Si hay `directorio` (o `salida`), escribe los archivos y devuelve `archivos` con sus rutas.
- Resultado: `content[0].text` con el JSON de la respuesta (incluye `"ok": true`); error → `isError: true`.
- `rig_id` solo sirve contra un servidor HTTP vivo que ya haya generado ese rig; en MCP puro usar `rig` o `imagen`+`piezas`.

---

## 7. Recetas típicas (probadas)

**A) Personaje ilustrado → rig → animación → GLB 3D**
```powershell
py cli.py piezas -i personaje.png --piezas piezas.json -o rig/ --json
py cli.py animar-rig --rig rig/rig.json --preset caminar -o anim_rig/ --fps 12 --duracion 1.0 --json
py cli.py modelo3d --rig rig/rig.json --formato glb --profundidad 0.12 -o personaje.glb --json
```
Resultado de referencia (personaje de 6 piezas, 240×320): rig con 6 piezas/pivotes/jerarquía; animación
de 12 cuadros por `caminar`; GLB de ~11 KB, 8 mallas, 188 vértices, 352 caras, con jerarquía padre→hijo.

**B) Hoja de sprites pixel art → GIF/APNG/SVG animado**
```powershell
py cli.py animar -i hoja.png --hoja --filas 2 --cols 2 -o anim/ --fps 8 --escala 2 --json
```
Sin `--filas/--cols` detecta la rejilla; cada celda se vectoriza en la rejilla art nativa (px=10 en el
ejemplo de 80×80 px con sprite de 8×8).

**C) Pixel art estático con paleta de marca**
```powershell
py cli.py pixel -i logo_pixel.png -o logo_pixel.svg --paleta "#39D5D2,#FFFFFF,#0A0E11" --escala 4 --json
```

**D) Auto-rig rápido sin definir piezas** (aceptable para siluetas simples):
```powershell
py cli.py piezas -i objeto.png -o rig/ --modo auto --pivote centroide --json
```

---

## 8. Errores y buenas prácticas

- **Piezas definidas vacías / coordenadas mal**: la respuesta trae `avisos` (`"pieza x: la región no tiene
  píxeles del sujeto"`, `"componente n fuera de rango"`). Corrige región, `z` (la de mayor z gana esos
  píxeles) o `color`. No es error del servidor: responde 200 con `avisos`.
- **Padres inválidos**: auto-padre y ciclos se cortan y se reportan en `avisos` (el rig sigue siendo válido).
- **Sin piezas automáticas**: sube `min_px`/baja `min_area` o pasa a definidas.
- **`animar-rig` / `modelo3d` sin rig**: si no das `rig`, da `imagen` + `piezas` (o `modo auto`).
- **`pixel` con sprite diminuto**: indica `--px` (tamaño del píxel en px de la imagen) si la detección
  automática se equivoca; `--escala` solo multiplica la salida, no cambia la rejilla.
- **`modelo3d` GLB pesado**: sube `area_min`, usa `simplificar` (tolerancia px) o reduce `profundidad`.
- **Rendimiento**: vectorizar cada pieza usa potrace; imágenes grandes con muchas piezas tardan varios
  segundos. El servidor atiende 2 trabajos a la vez (cola interna).
- **No usa vtracer para pixel art, rig, animación ni 3D**; solo `vectorizar`/`piezas` pueden usar el motor
  clásico (vtracer corre en `py -3.11` aparte).
- **Pruebas:** `py pruebas/probar_todo.py` corre todas en paralelo (~75 s) y resume; `probar_todo.py huellas servidor` corre
  solo esas; `--lista` las enseña. Registros en `pruebas/salidas/`. Córrelas antes de cada commit.
- **Huellas de Kitzu** (`pruebas/probar_huellas.py`): los 17 movimientos y las 4 secuencias, exportados como los entrega la CLI (pose, SVG,
  píxeles, 8 bits, GIF, APNG y JSON). Si falla, dice qué capa cambió, en qué cuadros y cuánto se movió. Si el cambio es a propósito:
  `py pruebas/probar_huellas.py --actualizar lanzar` (sin nombre: todos) y revisa el diff de `huellas_kitzu.json`.
  Un movimiento nuevo también se registra así.
- **Instalar:** `py -m pip install -r requirements.txt` y `py -3.11 -m pip install -r requirements-vtracer.txt`; extras (redes,
  YOLO, videos) en `requirements-opcional.txt`. Un `import` nuevo debe declararse ahí o falla `probar_dependencias.py`.

---

## 9. Plantillas ilustradas por código, IK y sprites 8 bits (v1.3)

```powershell
py cli.py plantilla --listar --json
py cli.py plantilla -n kitzu_ilustrado --pose puno_arriba --expresion grito --paleta whitefoxies --accesorios '[{"tipo":"megafono"}]' -o salida/kitzu --json
py cli.py sprites8bit -p kitzu_ilustrado --hoja --poses reposo,saludar_mano,correr_a,correr_b,saltar --alto-px 64 --paleta-8bit wf -o salida/sheet_8bit --json
py cli.py sprites8bit -p kitzu_ilustrado --preset correr --alto-px 64 --paleta-8bit pico8 -o salida/correr_8bit --json
```

- **Plantillas en `plantillas/`**: cada módulo `.py` expone `NOMBRE`, `LIENZO`, `PALETA_BASE`, `PALETAS`, `POSES`, `EXPRESIONES`, `CADENAS_IK`, `ANCLAS_ACCESORIO` y `construir(paleta, opciones) -> ModeloRig`.
- **Cadenas sin costuras**: `Pieza.svg_contorno` + `Pieza.grupo_contorno` dibujan el contorno exterior combinado antes de los rellenos (sin líneas de codo/rodilla al rotar).
- **Anclas semánticas**: `Pieza.anclas` se transforma con `piezas.anclas_mundo(modelo, pose)`; los accesorios pasan `"ancla"` (ej. `"cabeza_top"`, `"mano_der"`, `"ojos"`, `"suelo"`) y se ajustan solos en cualquier pose.
- **IK 2 huesos**: agrega `"ik": {"brazo_der": {"objetivo": [540, 420]}}` en una pose o usa `animacion.aplicar_ik_a_pose(...)`.
- **Presets de animación** (lista única: `animacion.PRESETS`; también en `/api/info` y `cli.py esquema`): `respirar`, `flotar`, `girar`, `balanceo`, `saludar`, `caminar`, `correr`, `saltar`, `celebrar`, `lanzar`, `parpadear`.
- **8 bits (reglas de skills `sprite-batalla-gba`, `rig-pixel-wf`, `animar-sprites`)**: `--alto-px 64`, `--paleta-8bit wf|gameboy|pico8|nes|cga|plantilla`, `--dither 0..1`, `--numero 23` (overlay bitmap 3×5 legible), escala común y alineación por pies en `hoja.png` + `hoja.json` (atlas TexturePacker).
- **MCP**: `plantilla_render` y `sprites_8bit` en `mcp_servidor.py`.

---

## 10. Referencias de video para sprites y animación (v1.4)

```powershell
py cli.py video info --video referencias/_videos/rkbVNFDAz-4.mp4 --json
py cli.py video descargar --url "https://www.youtube.com/shorts/rkbVNFDAz-4" --json
py cli.py video tomas --video referencias/_videos/rkbVNFDAz-4.mp4 --umbral-escena 0.3 --min-duracion 0.5 --json
py cli.py video referencia --video referencias/_videos/rkbVNFDAz-4.mp4 --inicio 1.63 --fin 7.2 --personas 2 --fps 5 --alto 480 -o referencias/jump_ball --json
py cli.py video biblioteca --manifiesto referencias/manifiesto.json --json
py cli.py video biblioteca --manifiesto referencias/manifiesto.json --solo jump_ball --forzar --json
```

- **Módulo `vectorizador/video.py`**: `info`, `descargar` (yt-dlp vía `py -m yt_dlp`), `detectar_tomas`,
  `extraer_cuadros`, `recortar_sujetos`, `vectorizar_cuadros`, `hoja_contacto`, `gif_animado`, `atlas`,
  `referencia` y `biblioteca`. Requiere `ffmpeg`/`ffprobe` en el PATH.
- **`OpcionesVideo`** (valores por defecto): `fps=5`, `alto=480`, `umbral_escena=0.30`, `min_duracion=0.6`,
  `recortar=true`, `personas=1`, `margen=0.12`, `lado=384`, `confianza=0.25`, `colores=6`, `aplanar=6`,
  `detalle_min=24`, `vectorizar="todos"` (`todos|clave|ninguno`), `clave=4`, `max_cuadros=600`.
  En CLI las opciones van como flags (`--fps`, `--personas`, `--colores`… ver `cli.py esquema`).
- **Recorte de atletas**: YOLO11n (`ultralytics`, pesos en `modelos/yolo11n.pt`, se descargan solos si faltan) detecta
  personas (clase 0), toma las `personas` cajas más grandes, encuadra su unión en un cuadrado con `margen` y lo
  reescala a `lado × lado` (fondo rellenado con el color mediano). Sin detección → franja central; si ultralytics
  o los pesos fallan → sigue con cuadros completos y `aviso` en el JSON. `--sin-recorte` lo desactiva.
- **Vectorización**: modo `capas` (posterizado plano k-means + potrace) con los `colores`/`aplanar` dados;
  cada SVG queda en `svg/` con el mismo número que su cuadro. `vectorizar="clave"` solo traza `clave` cuadros
  repartidos (índice `svg` en `atlas.json`).
- **Salida de `referencia`**: `cuadros/sujeto_XXXX.png` (o `cuadros/cuadro_XXXX.png` sin recorte), `svg/*.svg`,
  `hoja.png`, `animacion.gif`, `atlas.json` (`frames[]` con `t`, `duracion_ms`, `png`, `svg?`), `referencia.json`,
  `LEEME.md`. Si `referencia.json` ya existe y no se pasa `--forzar`, devuelve el resultado guardado.
- **Biblioteca (`referencias/manifiesto.json`)**: `videos{id:{url,titulo}}`, `categorias{nombre:{…OpcionesVideo}}`
  y `referencias[{nombre,categoria,video,inicio,fin,tags,notas,opciones}]`; `video` puede ser id del diccionario
  (busca en `_videos/<id>.mp4`) o ruta. Escribe `indice.json`, `LEEME.md` en la raíz y `referencia.json` por clip.
  Biblioteca actual: `referencias/` (`movimientos/`, `jump_ball/`, `torneo/`, `jugadas/`).
- **MCP**: herramienta `video` (`accion` info|descargar|tomas|referencia|biblioteca). Pruebas: `py pruebas/probar_video.py`.

---

## 11. Movimientos de Kitzu y motor generalizado (v1.6)

```powershell
py cli.py movimiento --listar --json
py cli.py movimiento --accion mov_spin,celebrar -o salida/mov --json
py cli.py movimiento --accion atrapar,quitar_bandera --sin-8bit -o salida/mov --json
py cli.py movimiento --claves animaciones/ejemplos/ruta_y_corte.json -o salida/mov --json
py cli.py movimiento --secuencia trotar,celebrar -o salida/mov --json
py cli.py movimiento --accion reposo --interpolacion neural -o salida/mov --json
```

- **Biblioteca (`vectorizador/coreografia.py`, `MOVIMIENTOS`/`ALIAS`/`SECUENCIAS`):** 21 movimientos —
  esquives (`mov_dip`, `mov_hip_flip`, `mov_dip_spin`, `mov_cut_back`, `mov_s`, `mov_spin`), básicos y carrera
  (`reposo`, `caminar`, `trotar`, `correr`, `correr_balon`, `saltar`, `celebrar`), pase/recepción/defensa
  (`lanzar`, `atrapar`, `jump_ball`, `quitar_bandera`) y jugadas (`touchdown`, `ruta_atrapada`, `defensa`,
  `pase_completo`). `--listar` imprime la tabla; `--accion todas` las genera todas; `--secuencia a,b,c`
  encadena (con `--nombre` para la carpeta).
- **Claves JSON propias (`--claves archivo.json`):** `{"nombre": "mi_mov", "cuadros": 19, "fps": 12, "bucle": false,
  "claves": [ {"t": 0.0, "cy": 20, "brazos": "cuna", "ex": "determinada", "balon": "der"},
  {"trote": {"t0": 0.2, "n": 2, "T": 0.25, "lleva": "der"}},
  {"paso": {"lado": "izq", "t_a": 0.8, "t_b": 1.0, "x_ant": 266, "x_nuevo": 240}},
  {"usar": "mov_spin", "desde": 1.2} ]}`. Cada clave acepta `cx, cy, inc, giro, sy, sx, ex, mira, brazos`
  (`POSES_BRAZOS`: `cuna, alas, lleva_izq, lleva_der, listo, diamante, arriba, puños, cadera`), ángulos de brazo
  `bi, abi, bd, abd, rmi, rmd`, `mano_i`/`mano_d`, `balon`, `bandera`, pies `ix, iy, dx, dy, elev_i, elev_d` y
  `corto: true` (desenrolla brazos ±360). Campos continuos: `cx, cy, inc, giro, sy, cab, cola, bi, abi, bd, abd,
  rmi, rmd, pix_i, alt_i, pix_d, alt_d`; discretos: `man_i, man_d` (`abierta, puno, senala, agarra, paz`),
  `ex`, `balon` (`null|izq|der`), `bandera` (`null|izq|der`). Macros: `trote`, `paso`, `usar`; o usa
  `mano_en`/`manos_en` en Python.
- **Salida:** `<salida>/<nombre>/` con `cuadros/*.png` (escala 0.5 de 800×1080), `svg/*.svg`, `hoja.png`,
  `animacion.gif`, `animacion.apng`, `atlas.json`, `anim.json` y `8bit/` (`cuadros/*.png`, `hoja.png`,
  `hoja_nativa.png`, `hoja.json`, `animacion.gif`, `animacion.apng`); en la raíz `<personaje>_rig.json`
  (reproducible con `animar-rig`) e `indice.json` (fusiona sin borrar lo previo).
- **Opciones:** `--personaje kitzu|robot|<ruta.py>` (sin él manda el campo `personaje` del JSON; ver sección 12), `--escala 0.5`, `--sin-8bit`, `--alto-px 64`,
  `--paleta-8bit wf|gameboy|pico8|nes|cga|plantilla`, `--interpolacion
  pchip|lineal|suave|catmull|akima|neural` (defecto `pchip`). `--accion`/`--claves`/`--secuencia` escriben en
  `-o` (defecto `salida/movimientos/<personaje>`). El modo anterior del rig frontal de flag sigue vivo:
  `py cli.py movimiento generar|seguir|inspeccionar --config ... --salida ...` (lo delega a `movimiento_cli.py`).
- **Python:** `from vectorizador import coreografia as co` → `co.generar(acciones=["trotar"], salida="salida/x")`,
  `co.MOVIMIENTOS`, `co.listar()`, `co.construir("kitzu")` → `(modelo, meta)`, `co.hornear(modelo, meta, claves, n)`,
  `co.estado_a_pose(modelo, meta, estado)`, `co.validar(...)`, `co.encadenar(partes)`, `co.mano_en("der", x, y,
  codo="arriba"|"abajo")`, `co.manos_en((xi, yi), (xd, yd))`, `co.POSES_BRAZOS`, `co.ALIAS`.
- **Rendimiento:** `vectorizador/raster.py` usa un `ProcessPoolExecutor` para `resvg` (`ANIMAVECTOR_PROCESOS`
  fija procesos; mínimo 6 cuadros; `resvg_py` retiene el GIL, así que hilos no sirven). `animar_rig` acepta
  `solo_cuadros=True` (sin GIF/APNG/hoja/SVG animado) y `rasterizar=False` (solo SVG y poses);
  `sprites8bit.svgs_a_8bit(..., solo_imagen=True)` convierte en lote. Generador completo de 6 esquives:
  ~52 s → ~23 s.
- **Intercalado neuronal (opt-in):** `vectorizador/intercalado.py` (redes `mlp` y `gru` que aprenden un residuo
  sobre PCHIP con compuerta `|b|/(|b|+0.05)` para no mover claves ni pies plantados). Modelos:
  `modelos/intercalado_v1/{mlp.pt,gru.pt}`; `--interpolacion neural` elige la mejor (`mlp`). Se entrena con
  `py experimentos/neural/experimento.py --entrenar --epocas 40` y el informe con tablas y figuras está en
  `docs/experimento_neural.md` (`docs/img/`): PCHIP gana en real 24 fps, real 12 fps y curvas de Kitzu; la red
  solo aporta cuando faltan claves. Pistas de pose YOLO: `experimentos/neural/extraer_poses.py` →
  `experimentos/neural/datos/poses/` (`modelos/yolo11n-pose.pt`).
- **Generador de los 6 esquives:** `py animaciones/kitzu/generar_kitzu_animacion.py [--solo a,b] [--salida dir]
  [--sin-8bit] [--interpolacion pchip] [--claves dir] [--listar]` es ahora un envoltorio de `coreografia` que
  añade `analisis.md`, `LEEME.md` e `indice.json`. Prueba: `py pruebas/probar_animacion_kitzu.py`.

## 12. Personajes propios

```powershell
py cli.py personaje --json                      # los que se pueden animar y las plantillas con error
py cli.py personaje --revisar robot --json      # faltas (impiden animarlo), avisos y medidas calculadas
py cli.py movimiento --personaje robot --accion correr,lanzar --json
```

- **En la ventana:** sección Personajes; «Volver a leer» recarga `plantillas/` y muestra faltas y avisos sin reiniciar.
- **Crear uno:** copia `plantillas/robot_ejemplo.py`, cambia puntos y dibujos, y revisa con `personaje --revisar`. Dibújalo de
  frente, de pie y con los brazos caídos; izquierda y derecha son las de la pantalla.
- **Ficha mínima:** `FICHA = {"id": "robot", "nombre": "Robot"}` (en plantillas JSON, clave `ficha`). Opcionales: `paleta`,
  `numero`, `paleta_8bit` (defecto: los colores de la plantilla), `filtro_calidos` (solo personajes de colores fríos),
  `colores` (`bandera`, `brillo`, `tinta`: hex o nombre de su paleta) y `medidas`.
- **Piezas obligatorias:** `torso`; `cabeza`, `brazo-*` y `muslo-*` cuelgan de él; `antebrazo-*` del brazo, `mano-*` del antebrazo,
  `pierna-*` del muslo (`*` = `izq`/`der`). Opcionales: `ojos` y `boca` (de `cabeza`) y `colas` (sin padre).
- **Medidas:** salen de pivotes, cajas y anclas (`pie_*`, `mano_*`, `pecho`, `cadera`, `boca`, `cabeza_top`). Solo si algo queda mal,
  corrige esa en `FICHA["medidas"]`; los nombres válidos son los de `personajes.MEDIDAS`.
- **Espalda:** `vista_espalda(paleta) -> {"torso": svg, "cabeza": svg}` o una variante `espalda` en esas piezas. Sin ella, los
  movimientos con giro se omiten con un aviso (`omitidos`) y los demás se generan.
- **Claves:** siempre se escriben en las medidas de Kitzu (640x960), sea cual sea el personaje; el motor las adapta.
- **Limitación:** el pie es parte de la pierna, así que con piernas muy cortas la punta baja un poco del piso al cruzarlas.

### Personajes de sprites (sin rig)

`sprites/<nombre>/` con `ficha.json` y una tira PNG horizontal por movimiento (`correr.png`). Salen tal cual, ampliados sin suavizar.

```powershell
py cli.py movimiento --personaje mi_personaje --listar --json
py cli.py movimiento --personaje mi_personaje --accion todas -o salida/mi_personaje --json
```

- **Ficha:** `id`, `nombre`, `celda` [ancho, alto], `escala` (entero), `portada` y `movimientos` (`nombre`, `titulo`, `categoria`,
  `ms` por cuadro, `bucle` y, si no cabe en la del personaje, su propia `celda`). Una ficha con error se muestra en la lista con su motivo.
- **Salida por movimiento:** `cuadros/`, `hoja.png`, `hoja_nativa.png` (la tira original), `animacion.gif`, `animacion.apng`, `anim.json`.
- No aceptan `--claves` ni `--secuencia`; `--escala`, `--alto-px` e `--interpolacion` no tienen efecto.
