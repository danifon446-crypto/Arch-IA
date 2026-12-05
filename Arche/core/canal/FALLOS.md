# Lista de fallos de Arché Explica: los que pasaron, los que pueden pasar y cómo se evitan

Cada fila tiene su revisión automática. «Código» = el que aparece en `calidad.md` / REVISION.md de cada video.
Las revisiones del GUION y las ESCENAS se hacen ANTES de montar el video (guion.validar → si falla, Arché rehace solo lo que falló).

## A. Fallos que ya pasaron
| Código | Qué salió mal | Cómo se evita ahora |
|---|---|---|
| F01 | Video de 63 s (quiz + datos de más) | duración estimada en el informe; tope de palabras en `validar` |
| F10 | «mira cómo camina» con imagen estática | el gancho debe mostrar lo prometido en movimiento (robot que rueda, `movimiento`) |
| F11 | Imagen aparece después de la palabra que la nombra | cada escena lleva `ancla` y entra 0,5 s antes de la palabra |
| F12 | Fotos que no tratan del tema (robot con trompeta, dinosaurio) | la foto debe nombrar lo buscado (≥2 palabras) y el tema; si no, pasa a dibujo |
| F13 | Etiquetas cortadas por el zoom | márgenes de 78 px en las etiquetas |
| F14 | Títulos pisados por el dibujo | el dibujo se achicó y bajó; zoom máximo 1,12 |
| F15 | «(extracto 1)» dicho en voz alta | se borra del texto hablado en `_completar` |
| F16 | Chip con «IA» fijo en cualquier tema | el rótulo ahora es opcional (`texto`) |
| F17 | Groq 413/429 por prompts gigantes; JSON vacío | generación en dos llamadas, ~4000 tokens cada una, `reasoning_effort` bajo |
| F18 | Hugging Face sin proveedor (StopIteration); descarga de 5 GB en una PC de 7 GB | prueba varios modelos; modo CPU apagado por defecto |
| F19 | Voz robótica de Edge | filtro robot quitado; voz Ethan por `--voz-web` |
| F20 | El gancho no dice de qué trata el video | revisión: el gancho nombra el concepto en sus 2 primeras frases |
| F21 | Se explica el chip sin decir qué es una compuerta AND | revisión: definición («X es …») en las 2 primeras frases del dato |
| F22 | Se recita la hoja de datos (voltajes, mA, ns, °C) | revisión: ≥3 medidas sin que el tema las pida → se rehace |
| F23 | Quiz sobre algo que el video nunca explicó | revisión: el quiz debe tratar de lo que enseña el dato |
| F30 | Escenas que no tienen que ver (router, reloj, barra suelta) | revisión: toda escena debe compartir palabras con el tema o la frase |
| F31 | Iconos de relleno en el dato y el úsalo | revisión + el director debe usar «esquema» (dibujo de la frase) |
| F32 | La misma escena repetida | revisión: no repetir objeto/vista |

## B. Fallos que pueden pasar (y qué hace Arché)
| Riesgo | Qué hace |
|---|---|
| El tema es abstracto (lógica, matemática, física) y no hay «objeto» que dibujar | «esquema» con piezas lógicas (compuerta, tabla, interruptor, bombilla) o diagrama/símbolo de Wikimedia Commons (sobre fondo blanco) |
| Wikimedia no tiene foto del tema | la escena pasa a dibujo; el dibujo lo planea, se critica y se guarda como lección (`aprender.py`) |
| El dibujo sale feo o incompleto | crítica medible (llena el cuadro, partes tapadas, piezas flotando, partes faltantes) + 2 correcciones; si no llega a 70 pide maestro |
| Groq responde distinto cada vez | validación de forma + correcciones dirigidas; solo se rehace texto o escenas, no todo |
| Las fuentes no hablan del tema | búsqueda ampliada (arXiv, Wikipedia por concepto); si no, queda NO VERIFICADO y se avisa |
| Fuente inventada («Según la OMS») | revisión: toda entidad citada debe aparecer en los extractos |
| Mala ortografía | `ortografia.corregir` antes de la voz |
| La voz no coincide con las escenas | alineación por palabras (Whisper) y `ancla` |

## C. Lo que ninguna revisión automática puede garantizar (hay que mirar)
- Que un dibujo hecho por Groq SE VEA bien (Groq gratis no ve imágenes): `canal.py aprender "objeto"` deja un PNG para mirarlo.
- Que un dato de las fuentes sea cierto: la tabla de comprobación de REVISION.md.
