# Poses de flag con los originales de WhiteFoxies

El comando `flag` usa el rig de `femenina-local-sin-gorro` y la biblioteca de cuadros
de WhiteFoxies. La configuración está en `config/whitefoxies_flag.json`. Se puede pasar
otra con `--config`. Los archivos originales permanecen intactos.

## Uso local

Desde la carpeta del Animavector

```powershell
py cli.py flag biblioteca --json
py cli.py flag generar --secuencia correr --salida pruebas/correr_nuevo --json
py cli.py flag generar --secuencia centro --salida pruebas/centro_nuevo --json
py cli.py flag ajustar --objetivo "RUTA/07_lanza.png" --referencia --balon-libre --pesos modelos/flag_whitefoxies_v1/modelo.pt --salida pruebas/ajuste_nuevo --json
py cli.py flag generar --pose pruebas/ajuste_nuevo/pose.json --salida pruebas/replica_nueva --json
py cli.py flag replicar --objetivo "RUTA/07_lanza.png" --referencia --balon-libre --pesos modelos/flag_whitefoxies_v1/modelo.pt --salida pruebas/replica_completa --json
```

Las secuencias de biblioteca reutilizan cuadros aprobados. La secuencia `centro` es
una prueba de movimiento con posiciones del balón editables. Cada secuencia produce
PNG por cuadro, hoja, GIF y atlas. Los cuadros de una secuencia comparten lienzo
de 112 × 112 píxeles. La animación usa fondo claro para revisión.

Para crear movimientos, añade una secuencia a una copia de la configuración.
Cada cuadro admite `fuente` con el nombre de un cuadro de fábrica o `angulos`
con rotaciones de torso, cabeza, brazos y piernas. El bloque opcional `balon`
admite `independiente`, `posicion` en coordenadas de la fuente, `rot` en grados y
`visible`. Sin ese bloque el balón permanece unido al brazo original.

## Red y entrenamiento

La red MLP estima seis ángulos a partir de una imagen de 24 × 24 con cuatro
canales. Se entrena en CPU con transformaciones sintéticas del rig original.
El ajuste posterior minimiza el error visual por búsqueda local. La red usa
PyTorch y la guía de regresión de la skill `redes-neuronales`.

```powershell
py cli.py flag entrenar --cantidad 1800 --epocas 100 --salida modelos/flag_v2 --json
```

Se guardan pesos, métricas y una firma del rig. Al cambiar las piezas o pivotes
se requiere entrenar otra vez. Las métricas actuales están en
`modelos/flag_whitefoxies_v1/metricas.json`. La prueba reservada contiene
transformaciones del mismo rig. La red no aprende anatomía nueva a partir de
imágenes arbitrarias.

## Referencias y límites

`--referencia` normaliza cuadros transparentes de fábrica con la altura configurada
en `alto_referencia`. Para otras imágenes, se requiere el lienzo canónico de
112 × 112 o el tamaño exacto de la fuente del rig. El detector `--balon-libre`
busca la región café del balón. Si hay otras regiones cafés grandes, puede
seleccionar una incorrecta.

El rig original tiene brazos y piernas rígidos de una sola pieza. Una pose
con codos o rodillas flexionados, manos nuevas o vistas distintas requiere
ampliar el rig o incorporar un cuadro de referencia. La prueba de centro
permite ajustar el vuelo del balón, pero la unión mano-balón y la postura
requieren revisión visual. El ajuste neuronal de una pose fuera del rig puede
quedar incompleto. La comparación y el informe guardan el resultado medido.
No se descargan modelos ni se envían imágenes a servicios externos.

## Verificación

```powershell
py -m unittest discover -s pruebas -p probar_flag_neural.py -v
```
