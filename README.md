# Animavector

Convierte imágenes en vectores y anima personajes, en tu propia computadora: sin IA, sin cuentas y sin subir nada a internet.

![Kitzu haciendo un dip](animaciones/kitzu/mov_dip/animacion.gif)

## Qué hace

- **Vectorizar:** logos, escudos y dibujos a SVG, PDF, DXF o EPS, con comparación contra el original.
- **Estudio:** separa un dibujo en piezas para animarlo, convierte pixel art a SVG de bordes rectos, arma animaciones de sprites y
  saca un modelo 3D sencillo (GLB, OBJ, STL).
- **Personajes:** 21 movimientos listos (esquives, carrera, salto, pase, recepción…) para Kitzu, el robot de ejemplo o un personaje
  tuyo. Salen en GIF, APNG, hoja de sprites, SVG y versión de 8 bits.
- **Píxel:** editor de pixel art con capas, cuadros y paletas. Convierte imágenes a pixel art, aplica 23 efectos que se pueden quitar
  cuando quieras (contorno, sombra, resplandor, estela, estallar…) y exporta para Unity, Godot 4 o JSON como el de Aseprite.

Se usa desde una ventana en el navegador, desde la terminal o conectado a un asistente por MCP.

## Instalar (Windows)

Necesitas Python 3.14 y, para el modo a color, también Python 3.11.

```powershell
git clone https://github.com/riverajosue862-cell/Animavector.git
cd Animavector
py -m pip install -r requirements.txt
py -3.11 -m pip install -r requirements-vtracer.txt
```

## Abrir

Doble clic en `Animavector.bat`, o:

```powershell
py servidor.py
```

Se abre en http://127.0.0.1:8770. Desde la terminal:

```powershell
py cli.py vectorizar -i logo.png -o logo.svg
py cli.py movimiento --personaje kitzu --accion correr -o salida/correr
```

## Más información

- [GUIA_IA.md](GUIA_IA.md): todos los comandos, la API y el servidor MCP.
- [requirements-opcional.txt](requirements-opcional.txt): extras para video, redes neuronales y pruebas de la ventana.
- Pruebas: `py pruebas/probar_todo.py`

Kitzu es la mascota del equipo de flag football White Foxies.
