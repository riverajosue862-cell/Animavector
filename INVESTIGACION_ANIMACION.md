# Investigación: Técnicas de Animación Digital, Redes Neuronales de Peso e Interfaces de Movimiento para Sprites 8 Bits y Rigs 2D

**Fecha:** 19 de diciembre de 2026  
**Proyecto:** Animavector (`C:\ruta\a\Animavector`) · Kitzu #23 y personajes White Foxies

---

## 1. Taxonomía de Técnicas de Animación Digital (2D, Cut-Out, Vector y 8 Bits)

La animación digital moderna combina cinco capas complementarias que determinan tanto la fidelidad visual como la capacidad de generar movimientos arbitrarios:

| Capa | Técnica | Qué resuelve | Costo / Límites | Aplicación en Animavector |
|---|---|---|---|---|
| **1. Cinemática y Rigging** | **FK** (Forward Kinematics) | Arcos pendulares orgánicos (brazos al correr, colas, cabeza). | Difícil mantener pies/manos fijos en el suelo. | `piezas.py`, rotaciones relativas jerárquicas. |
| **1. Cinemática y Rigging** | **IK** (Inverse Kinematics: Analítica 2-huesos, FABRIK, CCD, Jacobiano) | Clavar pies en el suelo (`pinning`), alcanzar el balón o una bandera sin patinar. | En piernas de 1 sola pieza no hay flexión de rodilla; requiere 2 segmentos o deformación por pesos. | `animacion.resolver_ik_2huesos` + IK de piernas/brazos en `generar_kitzu_animacion.py`. |
| **2. Deformación y Pesos** | **LBS** (Linear Blend Skinning) vs **DQS** (Dual Quaternion Skinning) vs **ARAP** | Evitar cortes rígidos ("cartón") y el efecto *candy-wrapper* (colapso de volumen en codos/rodillas/colas). | LBS colapsa en giros > 90°; DQS preserva volumen; ARAP requiere resolver malla local. | Deformación ponderada por distancia/curva en SVG y capas (`animacion_pesos` / `curva_colas`). |
| **3. Dinámica Secundaria** | **Follow-through / Resorte amortiguado** (Willett et al. 2017) + **Squash & Stretch** + **Smear Frames** | Quita la rigidez robótica propagando movimiento retrasado a colas, orejas, ropa y cabeza. | Exceso de elasticidad rompe el volumen en pixel art si no se cuantiza a rejilla limpia. | Resorte de 2º orden (rigidez $k$, amortiguación $c$) sobre colas/cabeza + líneas cinéticas + *smear*. |
| **4. Sustitución y Turnaround** | **Drawing Substitution** (ojos, bocas, manos) + **Z-Nudge dinámico** + **Vistas multi-ángulo** | Expresiones sin deformar trazos; cruce de brazos delante/detrás del torso; giros reales 360°. | Un rig frontal puro comprimido en $X$ (`cos(giro)`) se vuelve delgado de perfil si no cambia de vista. | `variantes_svg`, cambio de `z`, vista `espalda` y puente a las 6 vistas de `blender-rig/vistas/`. |
| **5. Síntesis Pixel Art (8 Bits)** | **PixelOE** (expansión de contorno por contraste) + **Rejilla común** + **Alineación por pies** | Evita borrosidad, pérdida de líneas de 1 px, saltos de escala y temblor (*jitter*) entre cuadros. | Transformar un sprite ya pixelado en ángulo continuo genera *pixel crawling*; hay que animar en alta/vector y hornear al final. | `sprites8bit.py` + `caja_fija` + paleta exacta + contorno Tinta 1 px + número 3×5 legible. |

---

## 2. Interfaces de Movimiento (*Motion Interfaces*)

Una **interfaz de movimiento** es la capa de interacción entre la intención del creador (o del motor de juego/IA) y las poses cuadro por cuadro. Las seis familias principales de la industria son:

### 2.1 Interfaces de Control Directo (Rigging UI)
- **Master Controllers (Toon Boom Harmony / Live2D):** deslizadores o pads XY que agrupan decenas de canales (p. ej. `giro_cuerpo` 0–360° sincronizando torso, cabeza, z-order de colas y cambio de ojos, o `mc_festejo` 0–1).
- **IK/FK Pinning & Matching:** fijar un efector (pie izquierdo plantado en $(x, y)$) mientras se mueve la cadera libremente, alternando entre espacio mundo (IK) y espacio padre (FK) sin saltos.

### 2.2 Interfaces por Trayectoria (*Trajectory Sketching*)
- **Trazado de ruta en lienzo:** el usuario dibuja una curva $P(t) = (x(t), y(t))$ (o una secuencia de puntos de control con velocidad implícita).
- El sistema extrae automáticamente:
  - Velocidad tangencial $v(t) = \|\dot{P}(t)\|$ $\rightarrow$ selecciona ritmo/zancada (reposo $\to$ trote $\to$ sprint).
  - Curvatura / aceleración lateral $\rightarrow$ activa inclinación (*banking*), pasos de corte (*cut back*, *dip*) o líneas cinéticas.
  - Componente vertical $\Delta y < 0$ $\rightarrow$ activa anticipación (*squash*), salto en el ápice (*stretch*) y aterrizaje amortiguado.

### 2.3 Máquinas de Estados y Árboles de Mezcla (*Rive State Machines / Blend Trees*)
- **Blend Trees 1D/2D:** parametrizan la pose por variables continuas como `(velocidad, dirección)` o `(energía, giro)`.
- **State Machines Reactivas (Rive / Unity):** transiciones con tiempo de mezcla (*cross-fade*) o eventos (*triggers*: `lanzar`, `atrapar`, `esquivar`). Su defecto clásico sin física es el **deslizamiento de pies (*foot skating*)**, que se corrige bloqueando el pie de apoyo con IK durante la fase de contacto.

### 2.4 *Motion Matching* y *Learned Motion Matching* (LMM, Holden et al. SIGGRAPH 2020)
- **Motion Matching clásico:** en cada cuadro busca en una base de poses el fragmento cuyo estado actual (poses recientes) y trayectoria futura deseada minimizan la distancia de características (*feature vector*: posición/velocidad de pies, cadera, rumbo futuro).
- **Learned Motion Matching:** comprime la búsqueda y la transición en redes neuronales (*Stepper* + *Projector* + *Decompressor*), logrando transiciones fluidas en espacio latente continuo con memoria mínima en CPU.

---

## 3. Redes Neuronales de Peso para Animación (*Neural Animation*)

Existen cuatro paradigmas principales de redes neuronales con pesos entrenados en CPU (PyTorch) aplicables directamente a Kitzu y a sprites 2D:

### 3.1 Estimación de Pose desde Imagen (*Image $\to$ Rig Weights*)
- **MLP plano** (ej. `flag_neural.py` v1: entrada $24\times24\times4 = 2304 \to 192 \to 96 \to 6$ ángulos): rápido, pero pierde estructura espacial 2D y sufre en poses con oclusión o extremidades levantadas.
- **CNN / PoseNet espacial con bordes:** convoluciones 2D sobre entrada $48\times48$ o $64\times64$ (RGBA + mapa de bordes Sobel) + predicción conjunta de ángulos + centro raíz + confianza por extremidad, refinada con descenso por coordenadas o IK.

### 3.2 *Phase-Functioned Neural Networks* (PFNN, Holden et al. SIGGRAPH 2017)
- **Idea clave:** los movimientos periódicos o por fases (caminar, correr, esquivar, saltar) dependen de una fase $\phi \in [0, 2\pi)$. Una red estándar confunde poses opuestas del ciclo si no recibe la fase explícita.
- **Cómo funciona:** las capas de la red generan sus **pesos efectivos** mezclando $K$ bancos de expertos mediante una función de la fase (base cúbica de Catmull-Rom o armónicos de Fourier $(\sin k\phi, \cos k\phi)$) más el vector de control (acción, velocidad, rumbo).
- **Ventaja en 2D / 8 bits:** garantiza ciclos perfectamente cerrados ($\phi=0 \equiv \phi=2\pi$), suavidad temporal $C^1$ y respuesta instantánea a cambios de velocidad/estilo.

### 3.3 *Mode-Adaptive Neural Networks* (MANN, Zhang et al. SIGGRAPH 2018) y *Neural State Machines* (Starke et al. 2019)
- **Idea clave:** reemplaza la fase rígida manual por una **red compuerta (*Gating Network*)** que calcula pesos de mezcla $\omega_1, \dots, \omega_E$ (con $\sum \omega_e = 1$, *softmax*) sobre $E$ redes expertas según el estado actual y la intención del usuario.
- **Ventaja:** maneja tanto ciclos continuos (correr, caminar) como acciones aperiódicas y transiciones arbitrarias (*correr $\to$ dip $\to$ giro 360 $\to$ salto $\to$ atrapada $\to$ festejo*) sin definir fases a mano para cada transición.

### 3.4 *Motion Variational Autoencoder* (MVAE, Ling et al. SIGGRAPH 2020) y GRU Secuencial
- **MVAE condicional:** codifica ventanas o poses de movimiento en un espacio latente continuo $z \in \mathbb{R}^d$ condicionado por acción/estilo, permitiendo interpolación semántica entre movimientos existentes y generación de variaciones nuevas (más agresivo, más cansado, más rápido).
- **GRU Autorregresiva / Secuencial:** recibe $(q_{t-1}, \dot{q}_{t-1}, u_t)$ donde $u_t$ es el comando de movimiento en el instante $t$ y predice el delta $\Delta q_t$ + contacto de pies $(c_{\text{izq}}, c_{\text{der}})$ para bloquear el suelo con IK.

---

## 4. Pipeline Recomendado para Animavector (8 Bits sin Artefactos)

De la investigación se desprende una arquitectura híbrida óptima para **Kitzu y cualquier personaje 8 bits**:

1. **Representación vectorial / multi-pieza como fuente canónica:** todos los sprites de Gemini se vectorizan (versión rectilínea `crispEdges` + versión suave `depixelar` con paleta exacta) y se vinculan a esqueletos o bibliotecas de poses.
2. **Interfaz de Movimiento unificada:** el usuario o agente elige mediante:
   - Comandos de trayectoria (*Trajectory Sketching*: camino, saltos, frenos, giros),
   - Mezcla de acciones / Máquina de estados / *Motion Matching* sobre biblioteca Gemini, o
   - Control directo por sliders / poses / IK.
3. **Núcleo neuronal con pesos entrenados (`modelos/`):** benchmark empírico en PyTorch CPU comparando `MLP`, `CNN-PoseNet`, `CVAE` latente, `PFNN` (gating por fase) y `MANN-GRU` (compuerta de expertos + memoria temporal) midiendo MAE angular, *jerk* temporal, patinaje de pies, IoU en 8 bits y latencia.
4. **Post-procesado cinemático y físico garantizado:**
   - **IK de pies plantados** (`resolver_ik_2huesos`) usando la etiqueta de contacto predicha por la red $\rightarrow$ patinaje $\approx 0\text{ px}$.
   - **Dinámica secundaria (resorte 2º orden)** en colas y cabeza $\rightarrow$ *follow-through* orgánico.
   - **Cambio automático de vista / Z-order** en giros ($\cos(\text{giro})$ + vista espalda / turnaround).
5. **Horneado 8 bits estricto:** renderizado con `caja_fija` (escala común), cuantización consciente de cálidos (`r > b + 25`), contorno exterior 1 px en Tinta (`#083C47` en WF), `numero_jersey` bitmap 3×5 legible, líneas cinéticas / *smear* en picos de velocidad y exportación simultánea a PNG, GIF, APNG, hoja + atlas TexturePacker/Phaser y SVG rectilíneo.
