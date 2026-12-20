# Canal de Arché — «Sin Letra Pequeña»

Videos verticales de 45–60 s con datos útiles. Arché hace todo menos publicar: **tú revisas y apruebas**.

## Instalar (una sola vez)
1. Copia la carpeta `core/canal/` dentro de tu `core/` y el archivo `canal.py` junto a tu `main` (como prefieres: copiando/reemplazando).
2. `pip install -r requirements_canal.txt`
3. FFmpeg: en Windows `winget install Gyan.FFmpeg` (reinicia la terminal).
4. Clave de Groq: variable de entorno `GROQ_API_KEY`, o guárdala en `Database/canal/groq_key.txt`.
5. `python canal.py modelos` muestra qué modelo de Groq usará Arché (lo elige solo entre los de tu cuenta; puedes forzar uno con la variable `ARCHE_GROQ_MODELO`).
6. `python canal.py diagnostico` → todo debe decir OK.
6. **`python canal.py voz`** → genera la voz REAL y la oyes antes de producir nada (`python canal.py voces` lista las voces en español; cámbiala con `--voz es-MX-DaliaNeural` y deja la que te guste en `VOZ_EDGE` de `config.py`).
7. `python canal.py simulacro` → arma un video de mentira para probar el montaje (sin internet). **Su voz es un zumbido de prueba, no la real.** Quedará en `Database/canal/videos/001-…/video.mp4`.

## Conectarlo a Arché
Donde Arché recibe un texto (chat, voz o Telegram):

```python
from core.canal import comandos
resp = comandos.manejar(texto, avisar=tu_funcion_que_responde)
if resp is not None:
    responder(resp)      # era una orden del canal
```
Producir un video tarda unos minutos y corre en segundo plano; `avisar` recibe el mensaje cuando termina.

## Órdenes
| Dices | Pasa |
|---|---|
| `temas para el canal` | Lista 6 temas: primero los pedidos en comentarios, luego el banco, luego ideas nuevas |
| `produce el tema 2` / `produce un video sobre …` | Busca fuentes, escribe el guion, voz, música, video |
| `… con fuente https://… y con toque: …` | Usa tu fuente y tu observación |
| `comentarios: …` (uno por línea) | Guarda comentarios de la gente como temas |
| `importa comentarios de youtube` | Los trae solos (pide clave de API de YouTube; ver abajo) |
| `videos del canal` / `revisa el video 3` | Estado y resumen |
| `toque video 3: …` | Reescribe el guion con tu observación y remonta |
| `edita video 3 gancho: …` (o dato, usalo, cierre) | Cambia esa parte y remonta |
| `confirmo los datos del video 3` | Aprueba (ver reglas) |
| `rechaza video 3: motivo` | Descarta y libera el tema |

También por terminal: `python canal.py producir "tema"`, `lista`, `revisar 3`, `aprobar 3 --confirmo`, etc.

## Cómo se aprueba (no se puede saltar)
Cada video queda en `Database/canal/videos/NNN-tema/` con `video.mp4`, `portada.png`, `subtitulos.srt` y **`REVISION.md`**, que lista cada afirmación, su cita y su fuente. Para pasar a `listos/` hace falta:
1. Que digas `confirmo los datos del video N` (después de revisar).
2. Que la comprobación automática esté limpia, o que digas «sin verificar» asumiendo tú la revisión.
3. Que hayas agregado tu toque (o digas «sin toque»).

Al aprobar se crea `publicacion.txt` (título, descripción, fuentes, hashtags). **Arché no sube nada**: lo subes tú a YouTube Shorts y TikTok.

## Cómo evita inventar datos
- Groq solo recibe extractos de páginas descargadas y debe citar una frase literal de cada afirmación.
- El sistema comprueba que cada **cifra hablada o en pantalla** (en dígitos o en letras: «setenta y cinco» = 75) aparezca en las fuentes, y que cada cita esté en el texto. Si falla, pide una corrección automática una vez.
- Temas de salud, dinero o legales exigen fuente oficial/institucional, llevan aviso en pantalla y quedan marcados como sensibles.
- Si no hay fuentes descargables, el borrador sale marcado **NO VERIFICADO**.
- Límite honesto: la comprobación ve que la cifra esté escrita en la página, **no** si el video la interpreta bien. Eso es tu revisión.
- Las cifras de la acción «úsalo así hoy» (p. ej. «camina 20 minutos») no vienen de la fuente: salen listadas aparte para que juzgues si son razonables y seguras.

## Variedad (para no sonar repetitivo ni producido en serie)
- Cierres: 30 frases que siempre invitan a comentar; ninguna se repite en los últimos 20 videos. Puedes agregar más en `Database/canal/cierres_extra.json`.
- Cada video cambia de tipo de gancho y de familia de ángulo respecto a los anteriores; la música se compone distinta por video (semilla propia, sin derechos de autor).

## Imágenes del video (estilo explicador animado)
El video es una serie de **escenas a pantalla completa que ilustran lo que se dice**, con subtítulos grandes palabra por palabra encima (la palabra que suena en naranja). Cada escena aparece justo cuando se nombra lo que ilustra, cambia cada 4–7 s y se funde con la siguiente.
- **Ilustraciones dibujadas por Arché** (40 iconos en tu paleta: celular, wifi, escudo, candado, moneda, tarjeta, banco, reloj, calendario, corazón, balanza…): *icono* (con ondas o pulso), *flujo* (A → B → C con flechas), *cifra* (número que cuenta hacia arriba), *barras* que crecen, *lista*, *pasos* y *mito vs. realidad*. Sin GPU, sin derechos de autor. Todo texto y toda cifra de las escenas se comprueba contra las fuentes.
- **Fotos de stock (opcional)** de Pexels, a pantalla completa y entonadas con la paleta, con crédito en `REVISION.md` y `publicacion.txt`. Clave gratis en pexels.com/api → variable `PEXELS_API_KEY` o `Database/canal/pexels_key.txt`. Sin clave el video usa solo ilustraciones.
- Si un tema necesita un icono que no existe, se usa el hexágono de la marca; puedes agregar iconos nuevos en `core/canal/iconos.py`.
- Límite honesto: son ilustraciones geométricas, no animaciones 3D como las de los reels de referencia (eso requeriría generación de imagen con GPU). Revisa en `REVISION.md` que cada escena corresponda a lo que se dice.

## Cómo explica el video (storyboard)
- **Empieza con un gancho:** una tarjeta enorme con el titular, mientras la voz entra con fuerza en la primera frase (máx. 10 palabras: pregunta incómoda, cifra que sorprende o error común).
- **Cada frase del dato tiene su escena**, que muestra el mecanismo y no solo un dibujo: *hub* (algo en el centro y lo que lo rodea, con ondas o puntos que viajan), *anatomía* (un objeto con sus partes señaladas), *proceso* (pasos con su explicación), *flujo* (A → B con lo que pasa en la flecha), *barras*, *cifra*, *comparar*, *lista* y *pasos*. 50 iconos.
- Groq recibe la orden de que cada etiqueta use palabras del tema y de que las escenas se entiendan sin oír el audio. Aun así revisa en `REVISION.md` que cada escena explique lo correcto.

## Escenas de ejemplo real (nuevas)
Además de los iconos, Arché dibuja la cosa real de la que se habla:
- **maqueta · navegador:** una ventana con barra de direcciones (https, candado, subdominio, dominio, ruta). La cámara se acerca a cada parte, oscurece el resto, la marca y la nombra, en el orden en que la voz la explica. **maqueta · mensaje:** un SMS o chat con remitente, texto y enlace señalados. Las webs y nombres son siempre inventados (nunca una marca real).
- **linea_tiempo:** fechas y hechos que aparecen uno a uno. **mapa:** países que se pintan, con flechas y leyenda (datos propios en `core/canal/datos/paises.json`; usa fronteras ACTUALES y lo dice en pantalla, así que para historia antigua conviene la línea de tiempo). **ejemplo:** una persona con su reacción, lo que recibe y qué demuestra el caso.
- Groq debe incluir al menos un ejemplo o maqueta en cada video. Todo texto, fecha y cifra de estas escenas se comprueba contra las fuentes, salvo el caso inventado de la maqueta/ejemplo, que debes revisar tú.
- Todas las escenas llevan ahora fondo con cono de luz y partículas, para dar profundidad.
- Límite honesto: siguen siendo dibujos hechos por código, no imágenes generadas por IA como en tus reels de referencia.

## Música y voz (ajustes en `core/canal/config.py`)
- Música: ahora es solo un colchón grave y casi imperceptible, sin melodía, a `MUSICA_VOL = 0.22`. Bájala más, o `MUSICA = False` para solo voz.
- Voz: ritmo `VOZ_RITMO_BASE = 6` (más ágil); cada sección tiene su energía en `VOZ_PERFIL` (el gancho más vivo, las preguntas suben el tono). Prueba voces con `python canal.py voz --todas` (incluye voces «Multilingual», que suelen sonar más expresivas aunque con algo de acento: pruébalas).

## Imagen y voz
- Tres hexágonos anidados (negro, naranja `#e87019`, rojo `#a3242b`) sobre `#191919`, medidos de tu captura. Giran lento y pulsan con la voz; nacen anillos al empezar cada sección.
- Voz: `es-CO-GonzaloNeural` por defecto (la que elegiste; `es-MX-JorgeNeural` es la alternativa). Es online, sin GPU. Ajustes de ritmo y energía: ver «Música y voz» arriba. El guion habla 92–125 palabras para caer en 45–60 s.
- El orbe es la marca del canal: pequeño, arriba de cada escena, y sigue pulsando con la voz.
- Subtítulos palabra por palabra, fuente y aviso en pantalla, dentro de la zona segura de Shorts/TikTok.

## Monetización: lo que sí controlas
Las plataformas premian contenido original y con aporte humano, y no pagan el contenido repetitivo hecho en masa. Por eso el flujo te obliga a agregar **tu toque** y a revisar. Aun así, la elegibilidad la decide cada plataforma y sus reglas cambian; revisa las vigentes antes de publicar. Si la plataforma pide marcar contenido con voz sintética, márcalo (la descripción ya lo dice).

## Rendimiento (tu PC de 7 GB)
Renderiza en prioridad baja y con 2 hilos de FFmpeg. En el entorno de pruebas un video de 53 s tardó ~40 s; en tu PC puede tardar más. Si va lento, `CALIDAD = "720"` en `config.py`.

## Importar comentarios de YouTube (opcional)
Crea una clave de API de YouTube Data v3 (solo lectura) y guárdala en `YOUTUBE_API_KEY` o `Database/canal/youtube_key.txt`; pon el ID de tu canal (`UC…`) en `Database/canal/youtube_canal.txt`. Los comentarios se tratan como datos: no pueden darle órdenes a Arché.
TikTok no ofrece lectura de comentarios sencilla: pégalos con `comentarios: …`.

## Lo que NO pude probar aquí
Mi entorno no tiene acceso a Groq, a la búsqueda web ni a la voz online. Probé con el simulacro (guion y fuente inventados, voz sintética de prueba) todo el resto: montaje, subtítulos, música, mezcla, verificación de cifras, autocorrección, aprobación, comandos y variedad de cierres. **El primer video real es la prueba de las tres partes de internet**; revísalo con lupa.

## Atención y retención (nuevo)
- **Alerta de apertura** (`config.ALERTA`): el video abre con «¡CUIDADO!/¡ATENCIÓN!/¡OJO!» a pantalla completa (⚠ que golpea, franjas, luz que palpita, «COMPRUÉBALO ▼») con golpe y alarma; la primera frase hablada dice lo mismo. Ya no hay tarjeta de título. Solo se usa para riesgos que respaldan las fuentes.
- **Quiz** (`config.QUIZ`): entre el gancho y el dato, pregunta con opciones A–D que aparecen al ritmo de la voz, «Piénsalo» con cuenta atrás (`PAUSA_PIENSALO`), subida de tensión y campanita al revelar en verde. La respuesta sale de las fuentes y se verifica como las demás cifras.
- **Sonido con eventos**: golpe, alarma, whoosh en cada corte, impacto en cifras, tachón en mitos, tic suave en micro-cortes, pop por opción, tic de cuenta atrás, riser y ding. Volumen en `SFX_VOL`; `SFX=False` los apaga.
- Si el quiz o la alerta no te gustan: `QUIZ = False` / `ALERTA = False` en `core/canal/config.py`.

## Ajustes de ritmo, voz y ejemplos
- Quiz con **3 opciones** (A–C).
- **Voz continua**: las frases se dicen en tandas de ~22 palabras (la primera del gancho aparte), con pausas mínimas entre frases y secciones (`PAUSA_FRASE`, `PAUSAS`) y ritmo base 9.
- **Más movimiento**: escenas de 1,5 a 3 s (14–17 por video).
- **Viñeta** (nuevo tipo de escena): mini historia de 2–3 cuadros con la misma persona («Imagina a Ana…»). El guion exige al menos 3 escenas de situación cotidiana (viñeta, ejemplo o maqueta).

## Estadísticas del canal (Arché analiza tu YouTube y te lo explica)
Arché lee tu canal (**solo lectura**: nunca publica, edita ni responde nada) y te traduce los números a lenguaje claro: «de cada 100 personas que lo vieron, 4 le dieron me gusta; lo normal en tu canal es 2».

**Configurar (una vez, 5 minutos):**
1. En console.cloud.google.com crea un proyecto → «APIs y servicios» → activa **YouTube Data API v3** → «Credenciales» → «Crear clave de API».
2. Guarda la clave en la variable `YOUTUBE_API_KEY` o en `Database/canal/youtube_key.txt` (una sola línea).
3. En Arché di: `mi canal es https://www.youtube.com/@tucanal` (sirve el enlace, el @usuario o el ID `UC…`).

| Dices | Arché te dice |
|---|---|
| `noticias del canal` / `qué hay de nuevo en mi canal` | Qué cambió desde la última revisión: suscriptores, videos nuevos, hitos (1.000 vistas…), un video viejo que «despertó», videos estancados, comentarios y preguntas nuevas |
| `estadísticas del canal` | Resumen: video típico, el mejor, cada cuánto publicas, suscriptores por día y cuándo llegarías al siguiente hito, esta semana contra la anterior |
| `ranking del canal` / `mis peores videos` | Videos con su **nota** (veces lo normal en tu canal para un video de esa edad, así un video de ayer no pierde contra uno de hace un mes) |
| `cómo le fue al video 2` / `cómo le fue al video phishing` / `cómo le fue a mi último video` | La ficha del video explicada número por número, con diagnóstico («llegó a mucha gente pero no enganchó», «gusta pero YouTube lo mostró poco: cambia el título») y cómo lo hizo Arché (categoría, gancho, ángulo) |
| `qué le gusta a mi público` / `analiza mi canal` | Patrones: categoría, tipo de gancho, ángulo, quiz, título con pregunta o número, duración, día y hora de publicación. Cada uno con lo seguro que es (corazonada, pista, bastante claro) |
| `quién me ve` | De dónde llega la gente, países, edades, sexo, celular o PC, suscritos o nuevos (necesita Analytics) |
| `qué dice la gente de mis videos` | Ánimo, preguntas sin responder, pedidos de temas, comentarios con más me gusta y resumen con Groq |
| `ideas ganadoras` / `qué video hago` | 5 temas parecidos a tus éxitos, con por qué, título y gancho. Entran a `temas para el canal` como «lo que funciona» |
| `informe del canal` | Todo junto en `Database/canal/estadisticas/informes/informe_FECHA.md` |
| `vigila el canal` / `deja de vigilar el canal` | Revisa cada 6 horas y te avisa **solo** si pasa algo importante. Se acuerda al reabrir Arché |
| `qué significa CTR` (retención, impresiones, engagement…) | Glosario en palabras simples |

Por terminal: `python canal.py estadisticas noticias` (o resumen, ranking, peores, funciono, publico, gente, ideas, informe, `video 3`).

### Estadísticas completas (opcional): retención, suscriptores por video y tu público
La clave de API solo ve lo público. Para saber **cuánto de cada video ve la gente**, cuántos suscriptores trajo cada video, compartidos, de dónde llegan, países y edades:
1. En el mismo proyecto de Google Cloud activa **YouTube Analytics API**.
2. «Pantalla de consentimiento de OAuth» → tipo Externo → agrégate como usuario de prueba.
3. «Credenciales» → «Crear ID de cliente OAuth» → tipo **App de escritorio** → descarga el JSON y guárdalo como `Database/canal/youtube_oauth_cliente.json`.
4. Di `conecta youtube analytics`: se abre el navegador, entras con la cuenta del canal y aceptas (solo lectura). El permiso queda en `Database/canal/youtube_oauth_token.json`: **no lo compartas**. Para quitarlo: `desconecta youtube analytics`.

### Cómo calcula la nota (para que sepas qué creerle)
- Compara cada video con la **mediana de tu canal**, Shorts con Shorts y largos con largos. Los videos de menos de 36 horas se marcan «muy nuevos» y no se juzgan.
- Mezcla alcance (50 %), me gusta (15 %) y comentarios (10 %), y si hay Analytics también retención (15 %) y suscriptores (10 %).
- Las vistas se proyectan según la edad (un Short junta casi todo en sus primeros días). Es una aproximación, no una ley.
- Los patrones con 2 videos son corazonadas: úsalos para probar, no para decidir solo con eso.
- Los comentarios son texto de desconocidos: se analizan como datos y no pueden darle órdenes a Arché.
- Cuota: cada revisión gasta ~15 de las 10.000 unidades diarias gratis. Las revisiones se reutilizan durante 30 minutos.
