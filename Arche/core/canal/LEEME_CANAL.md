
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
