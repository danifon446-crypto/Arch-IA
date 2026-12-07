
## Novedades de esta versión

- Nombre del canal: ARCHÉ EXPLICA (alternativas: ARCHÉ EN CLARO, ARCHÉ AL GRANO, ASÍ LO EXPLICA ARCHÉ). Se cambia en `config.py` (SERIE, SERIE_PANTALLA).
- Ilustración protagonista (`ilustra.py`): para objetos se dibuja el exterior y la vista interior con partes etiquetadas; orden de búsqueda: carpeta `Database/canal/ilustraciones`, biblioteca `datos/ilustraciones.json`, y si no existe, la genera Groq (sin probar aquí; corrígela en el estudio).
- Aperturas (`aperturas.py`, 10 formas, rotan y no repiten inicio) y finales (`cierres.py`, 7 formas; un adelanto o pregunta abierta queda registrado como tema prometido).
- Quiz de 3 opciones con cuenta atrás de 3 s, solo si la apertura es alerta o mito.
- Aviso de salud/dinero/legal: etiqueta discreta solo en la tarjeta final; ya no sale en el pie.
- Voz: sigue es-CO-GonzaloNeural con robot medio, pero por tandas y pausas mínimas. `python canal.py voz --comparar` mide 3 ajustes (requiere internet para Edge-TTS).
- Estudio local: `python canal.py estudio` (127.0.0.1:8765). Para corregir guion, fuentes, dibujos y re-renderizar. Aprobar sigue siendo manual.
- `INVESTIGACION_ATENCION.md`: fuentes leídas y reglas de honestidad.
Nada fuera de `canal.py` (comando `estudio`) y `core/canal` necesita cambios.

## Estudio en el celular

`python canal.py estudio --cel` imprime una dirección (http://192.168.x.x:8765/) y una clave de 6 cifras. Abre esa dirección en el celular con el mismo wifi y escribe la clave. La clave cambia cada vez que arrancas; 5 fallos bloquean 10 minutos; solo acepta direcciones de red local. Si no abre, permite Python en el Firewall de Windows (red privada). Sin `--cel` solo funciona en el PC.
En cada video, la tarjeta «Voz y música de este video» cambia voz, efecto robot, ritmo, pausa, volúmenes, música (otra nota base) y efectos; «Probar voz» reproduce una frase con esos ajustes. Se aplican con «Rehacer todo».

## Estilo tutorial y voz ElevenLabs

- Escenas nuevas (`escenas4.py`): `ventana` (programa real con campos que se escriben y cursor que hace clic), `codigo` (editor que escribe y resalta), `tecla`, `resultado` (juego o personaje moviéndose con flechas), `proximo` (tarjeta final con el próximo video y la palabra para pedirlo) y la barra «PASO n DE N» (campos `paso` y `de` en cualquier escena). Titulares en tipografía condensada (Anton, incluida en `datos/fuentes`).
- El guion exige coherencia (lo que el gancho promete se ve, ninguna escena ajena al tema, sin gráficas inventadas) y un campo `continuacion` que da un final concreto («Se mueve, pero aún no salta; en el próximo video…»), que además queda registrado como tema prometido.
- Voz ElevenLabs («Ethan - Expresive & Warm»): pon la clave en la variable `ELEVENLABS_API_KEY` (PowerShell: `setx ELEVENLABS_API_KEY "tu_clave"` y abre otra terminal) o en `Database\canal\elevenlabs.key`. Lista tus voces con `python canal.py voces --eleven`; si el nombre no coincide, pon el id en `ELEVENLABS_VOZ_ID` de `config.py`. Sin clave sigue la voz Edge, ahora con ritmo menos apresurado (VOZ_RITMO_BASE -2, pausas algo mayores, guion de 100 a 150 palabras).
- Prueba: `python canal.py simulacro --tema godot` (también multimetro, tarjeta, candado).

## Orbe presentador, «dónde buscarlo» y voz natural

- El orbe ahora tiene ojos que miran lo que se señala, parpadea y abre la boca con la voz; en los tutoriales presenta desde la esquina inferior, salta al empezar cada paso y celebra cuando algo funciona.
- Escena `navegador`: la dirección se escribe, el botón se resalta con «AQUÍ» y se hace clic con barra de descarga. El gancho de un tutorial lleva un `sello` que golpea en el segundo 1 (con sonido). Los clics, teclas y soltar archivos suenan.
- Las listas resaltan una a una (nada se queda quieto) y usan el titular condensado.
- Voz de ElevenLabs: se usa SIN efecto robot (`ELEVENLABS_ROBOT = ""`), con tu muestra como base (estabilidad 0.50, similitud 0.75) y más expresiva en el gancho y el cierre (`ELEVENLABS_PERFILES`). Cada frase se pide con la anterior y la siguiente como contexto para que la entonación sea continua. En la consola aparece «Voz usada: …»; si dice Microsoft Edge es que falta la clave.

## Novedades (2 dic): imágenes reales, orbe dinámico, corrector, investigación
- **Imágenes reales del tema** (`wikimedia.py`): fotos y esquemas de Wikipedia/Wikimedia Commons (gratis, sin clave, con crédito y licencia en el video y en `publicacion.txt`). Si no aparece la imagen, se dibuja el objeto; solo en último caso sale un icono.
- **El guion debe mostrar la cosa del tema** (multímetro → multímetro, robot → robot y sus partes). `validar` rechaza personajes/casas/chat de celular en temas técnicos, y exige al menos 2 escenas «foto» o «ilustracion».
- **Orbe sin cara**: se mueve de lado a lado, salta al entrar cada escena, se inclina hacia lo que explica, señala con el haz punteado y celebra el resultado.
- **Flechas del teclado** dibujadas como triángulos (antes salían cuadros vacíos).
- **Corrector de ortografía** (`ortografia.py`): diccionario de tildes + pasada con Groq (solo cambios pequeños).
- **Investigación**: artículos completos de Wikipedia (es y en) a partir de los conceptos que propone Groq; la etiqueta FUENTE sale solo de páginas realmente leídas (si no hubo, no se muestra).
- **Voz con Ethan**: `producir "tema" --voz-web` y `revoz N` (ver arriba).


## Dibujo de aparatos con piezas (piezas.py)
Groq ya no dibuja polígonos sueltos: arma el objeto con piezas bien dibujadas (rueda, motor, servo, batería, chip, sensor, cámara, pantalla,
engranaje, red neuronal, barra…) y las etiqueta. Hay dibujos listos (con vista exterior e interior) de multímetro, router, celular, tarjeta, pila,
laptop, **robot bípedo con ruedas** y **red neuronal** en `datos/ilustraciones.json`. Para probar: `python canal.py simulacro --tema robot`.
La vista «interior» ahora sí llega al video (antes se perdía al limpiar el guion).


## Más fuentes de investigación
Además de Tavily/Brave/DuckDuckGo/Bing y Wikipedia (es y en), los temas de ciencia y tecnología buscan **artículos científicos en arXiv** (gratis, sin clave).
Si aun así las fuentes no alcanzan, hay una **segunda ronda** que busca cada concepto del tema por separado (p. ej. «robot bípedo» y «red neuronal»)
y escribe cómo se combinan usando solo lo que dicen. Solo si ni así hay material, el video sale marcado NO VERIFICADO.
El guion ya no puede decir «según la OMS» (u otra entidad) si esa entidad no aparece en los extractos, ni usar escenas icono genéricas en el dato/úsalo,
ni abrir con relleno («te muestro el dato que casi nadie…»). Una foto de Wikimedia que no trata del tema (un cerebro en un video de robots) se cambia por un dibujo.


## Dibujos con movimiento y sincronía
Las ilustraciones pueden moverse: las ruedas y engranajes giran y, si el dibujo tiene `"movimiento": "rodar"` (el robot bípedo con ruedas lo trae), el objeto
rueda de un lado a otro con las ruedas girando de verdad, se balancea y el suelo pasa por debajo. Cada imagen sale ~0.5 s antes de que la voz nombre lo que muestra.
Si Groq insiste en escenas sin sentido (iconos sueltos en el dato/úsalo, personas u órganos dibujados como cajas grises), en el último intento se quitan solas.

## Escenas «esquema» (cualquier tema)
El director de escenas puede pedir `tipo:"esquema"` con `escena` (una oración con todos los elementos y su relación) y `etiquetas`. `ilustra.resolver` la
dibuja con Groq a partir de la frase (`libre=True`: no usa la biblioteca ni la ensucia) con piezas, incluidas `grafica`, `pista`, `onda`, `codigo`,
`barras`, `mundo`, `candado`. Así cada frase del dato/úsalo tiene su propio dibujo y no un icono de relleno.

## Arché aprende a dibujar (`aprender.py`)
Para un objeto nuevo: recuerda lecciones parecidas → PLANEA (partes, pieza de cada una, composición, proporciones) → dibuja → se critica con reglas
medibles (llena el cuadro, partes tapadas, piezas flotando, partes pedidas que faltan) → corrige hasta 2 veces → guarda la LECCIÓN (objeto + receta +
dibujo + arreglos que hicieron falta) en `Database/canal/aprendizaje/lecciones.json`. Si no llega a nota 70 pide ayuda al maestro: con clave de
Anthropic (`ANTHROPIC_API_KEY` o `config.MAESTRO_CLAVE`) aprende al instante; sin clave deja un pedido en `Database/canal/maestro/`.
Comandos: `canal.py aprender "objeto" [--partes a,b]` (deja un PNG para que lo mires), `practicar --n 5` (sus propios ejercicios),
`maestro "objeto"`, `ensenar archivo.json` (la respuesta del maestro), `lecciones`.

## Control de calidad y lista de fallos
`FALLOS.md` lista lo que ya salió mal y lo que puede salir mal, con su prevención. `calidad.py` convierte esos fallos en revisiones automáticas
(gancho que nombra el tema, definición antes del mecanismo, sin datos de catálogo, quiz coherente, escenas relacionadas, sin iconos de relleno ni
repetidas). `guion.validar` las usa: Arché rehace solo lo que falló. Cada video trae su `calidad.md` dentro de REVISION.md.


## Dibujo libre en SVG para cualquier tema (svg_libre.py)
Viene del proyecto `ilustrador_prueba`. Cuando las piezas de `ilustra.py` no alcanzan (un concepto, algo que no está en el catálogo de piezas), la escena «ilustracion»
se dibuja en SVG libre con este ciclo: referencias reales (Wikimedia) → lista de partes obligatorias con id → el modelo escribe el SVG guiado por ejemplos verificados
→ revisiones automáticas (XML, viewBox, partes presentes, textos que no se montan ni se salen, fondo de la paleta, no vacío, no toca el borde) → comparación con las
referencias usando un modelo con visión de Groq (nota mínima 7/10) → si algo falla, vuelve a dibujar con la lista de errores y su dibujo anterior (máx. 3 intentos).
- Estados: `aprobado` (con comparación visual) · `aprobado_parcial` (solo revisiones automáticas) · `rechazado` (la escena usa su respaldo de siempre, el icono) · `omitido`.
- Aprende: lo `aprobado` con visión se guarda en `Database/canal/svg_ejemplos` y guía los siguientes dibujos. Lo `aprobado_parcial` NO se guarda solo: míralo y, si te gusta, `python canal.py svg-aceptar "tema"`.
- Ajustes en `config.py`: `SVG_LIBRE` = "respaldo" (por defecto) · "primero" (las escenas «esquema» de conceptos van primero a SVG) · "no"; `SVG_VISION` = True/False. Modelo de visión: variable `ARCHE_GROQ_VISION` (por defecto meta-llama/llama-4-scout-17b-16e-instruct; si tu cuenta no lo tiene, se aprueba solo con las revisiones automáticas).
- Probar un tema: `python canal.py svg "compuerta lógica XOR"` (deja el PNG en `Database/canal/svg_libre/…/final.png`). Sin visión: `--sin-vision`. Rehacer: `--rehacer`.
- Necesita `pip install resvg-py` (ya está en `requirements_canal.txt`). Sin motor de render, avisa y todo sigue como antes.
- Prueba sin internet: `python prueba_svg_libre.py`.
