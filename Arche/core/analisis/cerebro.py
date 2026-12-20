"""
core/analisis/cerebro.py  —  ARCHÉ PIENSA SOBRE LO QUE VIO / LEYÓ
==================================================================

Recibe el contenido (de fuentes.py) y saca:

  • la idea central en una frase          • en 30 segundos (el resumen de ascensor)
  • las ideas clave, con el MINUTO exacto  • frases que vale la pena citar
  • para qué te sirve (cosas que puedes hacer hoy)
  • ojo crítico (lo flojo, lo que no dice, posibles sesgos)
  • una metáfora para recordarlo           • si fuera un tuit
  • una pregunta para quedarte pensando    • veredicto: ¿vale la pena verlo/leerlo entero?

Contenidos largos (un podcast de 2 horas) se leen por partes: de cada parte se sacan notas
(con sus minutos) y con las notas se arma el análisis final.

Usa la nube de Arché si está (Groq/Gemini/Claude: entiende mucho mejor) y si no, Ollama en tu PC.
Si la nube gratis dice «espera, vas muy rápido» (límite por minuto), espera y reintenta.
"""

import re
import time

from core.nucleo import comun

TROZO = 12_000            # caracteres por parte (~3.000 tokens: cabe en el cupo por minuto de Groq gratis)
MAX_PARTES = 14           # ~ 3 horas de charla; más que eso se muestrea
ESPERAS_LIMITE = (20, 40)  # segundos a esperar si la nube dice «límite» (el de por minuto se libera solo)
PAUSA_NUBE = 15 * 60       # si aun así sigue en el límite (el diario), no se la vuelve a molestar en 15 min

# Si la nube no está, se piensa con el primer modelo de esta lista que tengas en Ollama. Van primero los de
# ~3B: en un PC sin tarjeta gráfica uno de 7B tarda MÁS DE 15 MINUTOS por análisis (medido). Si ninguno
# está, usa el modelo de siempre de Arché (rápido, pero chico para resumir textos largos).
# Recomendado sin internet:  ollama pull qwen2.5:3b
# Para forzar otro (p. ej. si tienes tarjeta gráfica): Database/analisis/config.json -> {"modelo_local": "qwen2.5:7b"}
MODELOS_LOCALES = ("qwen2.5:3b", "llama3.2:3b", "qwen3:4b", "gemma3:4b", "phi3:mini", "gemma2:2b")
MUESTRA_LOCAL = 9000       # sin nube se piensa sobre ~9.000 caracteres (inicio, medio y final)
CONTEXTO_LOCAL = 8192    # tokens que ve el modelo local (por defecto Ollama solo ve ~4.000 y corta el texto)

SISTEMA = ("Eres Arché, un asistente que analiza videos, páginas y documentos con mirada aguda y creativa. "
           "Respondes SIEMPRE en español, aunque el contenido esté en otro idioma. Eres concreto: nada de "
           "relleno ni frases genéricas como «el video habla de varios temas». Si algo no está en el contenido, "
           "no lo inventas.")


# ------------------------------------------------------------------
# Pensar (con reintentos si la nube gratis pide calma)
# ------------------------------------------------------------------

def _modelo_local():
    if "modelo" not in _local:
        _local["modelo"] = None
        try:
            from core import rutas
            import os
            elegido = comun.cargar(os.path.join(rutas.DATABASE, "analisis", "config.json"), {}).get("modelo_local")
            if elegido:
                _local["modelo"] = elegido
                return elegido
        except Exception:
            pass
        try:
            import ollama
            lista = ollama.list()
            modelos = getattr(lista, "models", None) or (lista.get("models", []) if isinstance(lista, dict) else [])
            nombres = set()
            for m in modelos:
                n = getattr(m, "model", None) or (m.get("model") or m.get("name") if isinstance(m, dict) else None)
                if n:
                    nombres.add(n)
                    nombres.add(n.replace(":latest", ""))
            _local["modelo"] = next((m for m in MODELOS_LOCALES if m in nombres), None)
        except Exception:
            pass
    return _local["modelo"]


def pensar_local(prompt, max_tokens=1500, temperatura=0.5, sistema=SISTEMA):
    modelo = _modelo_local()
    if modelo:
        try:
            import ollama
            r = ollama.chat(model=modelo, messages=[{"role": "system", "content": sistema},
                                                    {"role": "user", "content": prompt}],
                            options={"num_ctx": CONTEXTO_LOCAL, "temperature": temperatura, "num_predict": max_tokens},
                            keep_alive="5m")
            texto = (r.get("message") or {}).get("content", "") if isinstance(r, dict) else r.message.content
            if texto and texto.strip():
                ultimo["quien"] = f"Ollama ({modelo})"
                return texto.strip()
        except Exception as e:
            ultimo["error"] = str(e)[:200]
    ultimo["quien"] = "Ollama"
    return comun._ollama(prompt, sistema=sistema, temperatura=temperatura, max_tokens=max_tokens).strip()


def pensar(prompt, max_tokens=1500, temperatura=0.5, sistema=SISTEMA):
    if comun.nube_lista() and time.time() > _local.get("nube_en_pausa_hasta", 0):
        from core.IA import nube
        try:
            from core.nucleo import escudo
            enviado, sis = escudo.proteger_salida(prompt), escudo.proteger_salida(sistema)
        except Exception:
            enviado, sis = prompt, sistema
        for intento in range(len(ESPERAS_LIMITE) + 1):
            try:
                texto = nube.responder([{"role": "user", "content": enviado}], sistema=sis,
                                       max_tokens=max_tokens, temperature=temperatura)
                if texto and texto.strip():
                    ultimo["quien"] = "nube"
                    return texto.strip()
            except Exception as e:
                ultimo["error"] = str(e)[:200]
                codigo = getattr(e, "codigo", None)
                bajo = str(e).lower()
                limite = codigo == 429 or any(p in bajo for p in ("límite", "limite", "rate", "demasiad", "espera"))
                if limite and intento < len(ESPERAS_LIMITE):
                    if avisar_espera:
                        avisar_espera(f"La nube gratis pide una pausa (límite de uso); sigo en {ESPERAS_LIMITE[intento]} s...")
                    time.sleep(ESPERAS_LIMITE[intento])
                    continue
                if limite:
                    _local["nube_en_pausa_hasta"] = time.time() + PAUSA_NUBE
                    if avisar_espera:
                        avisar_espera("La nube llegó a su límite (puede ser el diario): sigo con el modelo de tu PC.")
                break
    return pensar_local(prompt, max_tokens=max_tokens, temperatura=temperatura, sistema=sistema)


ultimo = {"quien": "", "error": ""}
_local = {}
avisar_espera = None      # lo fija __init__ para que veas por qué tarda


# ------------------------------------------------------------------
# Partir contenidos largos
# ------------------------------------------------------------------

def partir(texto, tam=None):
    """Partes de ~tam caracteres, cortando en saltos de línea (no a mitad de frase)."""
    tam = tam or TROZO
    partes, actual = [], []
    largo = 0
    for linea in texto.splitlines(keepends=True):
        while len(linea) > tam:                       # línea gigante (un PDF sin saltos)
            corte = linea.rfind(". ", 0, tam)
            corte = corte + 1 if corte > tam // 2 else tam
            if actual:
                partes.append("".join(actual))
                actual, largo = [], 0
            partes.append(linea[:corte])
            linea = linea[corte:]
        if largo + len(linea) > tam and actual:
            partes.append("".join(actual))
            actual, largo = [], 0
        actual.append(linea)
        largo += len(linea)
    if actual and "".join(actual).strip():
        partes.append("".join(actual))
    if len(partes) > MAX_PARTES:                       # se muestrea parejo (inicio, medio y final)
        paso = len(partes) / MAX_PARTES
        partes = [partes[int(i * paso)] for i in range(MAX_PARTES)]
    return partes


def _ficha(c):
    from core.analisis.fuentes import mmss
    tipos = {"video": "Video", "audio": "Audio", "pagina": "Página web", "documento": "Documento"}
    lineas = [f"{tipos.get(c['tipo'], 'Contenido')}: {c['titulo']}"]
    if c.get("autor"):
        lineas.append(f"Autor / canal: {c['autor']}")
    if c.get("duracion"):
        lineas.append(f"Duración: {mmss(c['duracion'])}")
    ex = c.get("extra", {})
    if ex.get("descripcion"):
        lineas.append(f"Descripción: {ex['descripcion'][:700]}")
    if ex.get("capitulos"):
        lineas.append("Capítulos: " + " · ".join(ex["capitulos"][:25]))
    if ex.get("vistas"):
        lineas.append(f"Vistas: {ex['vistas']:,}".replace(",", "."))
    r = ex.get("ritmo") or {}
    if r:
        lineas.append(f"Formato: {'vertical' if r.get('vertical') else 'horizontal'} {r.get('resolucion')}, "
                      f"{r.get('cortes')} cortes de escena ({r.get('cortes_por_minuto')} por minuto)")
    return "\n".join(lineas)


def notas_de_parte(c, parte, n, total):
    tiempos = ("Conserva las marcas [mm:ss] de cada idea." if c.get("con_tiempos") else
               "Si hay marcas [pág N], conserva la página de cada idea.")
    prompt = (f"{_ficha(c)}\n\nEsta es la parte {n} de {total} del contenido. Saca NOTAS densas en español "
              f"(máx. 12 viñetas): ideas, datos, ejemplos, historias y frases textuales potentes. {tiempos}\n\n"
              f"--- PARTE {n}/{total} ---\n{parte}")
    return pensar(prompt, max_tokens=900, temperatura=0.3)


def usa_nube():
    return comun.nube_lista() and time.time() > _local.get("nube_en_pausa_hasta", 0)


def muestra(texto, maximo=MUESTRA_LOCAL):
    """Inicio, medio y final del texto (para el modelo local, que en un PC sin tarjeta gráfica es lento)."""
    if len(texto) <= maximo:
        return texto
    partes = partir(texto, maximo // 6)
    paso = len(partes) / 6
    return "\n[...]\n".join(partes[int(i * paso)] for i in range(6))


def material(c, avisar=None):
    """El texto que verá el modelo para el análisis final: entero si es corto, o notas por partes si es largo.
    Sin nube: una muestra del texto (una sola pasada; con el modelo local leerlo todo tardaría demasiado)."""
    if not usa_nube():
        if len(c["texto"]) > MUESTRA_LOCAL and avisar:
            avisar("Sin nube: lo pienso en tu PC con una muestra del contenido (inicio, medio y final). Puede tardar "
                   "unos minutos y queda menos fino que con la nube.")
        return muestra(c["texto"]), False
    partes = partir(c["texto"])
    if len(partes) <= 1:
        return c["texto"], False
    notas = []
    for i, parte in enumerate(partes, 1):
        if not usa_nube():                      # la nube se agotó a mitad: lo que falta va en muestra
            resto = muestra("".join(partes[i - 1:]), MUESTRA_LOCAL // 2)
            notas.append(f"--- Fragmentos del resto (partes {i} a {len(partes)}) ---\n{resto}")
            break
        if avisar:
            avisar(f"Es largo: leyendo la parte {i} de {len(partes)}...")
        nota = notas_de_parte(c, parte, i, len(partes))
        if nota:
            notas.append(f"--- Notas de la parte {i}/{len(partes)} ---\n{nota}")
    return "\n\n".join(notas), True


# ------------------------------------------------------------------
# El análisis completo
# ------------------------------------------------------------------

CAMPOS = ("idea_central", "en_30_segundos", "ideas_clave", "citas", "para_que_te_sirve", "ojo_critico",
          "metafora", "en_un_tuit", "pregunta", "publico", "tono", "temas", "veredicto")


def _prompt_analisis(c, texto, son_notas, enfoque=""):
    tiempo = ('"momento": el [mm:ss] donde aparece (copia la marca más cercana del texto)' if c.get("con_tiempos")
              else '"momento": la página si hay marcas [pág N], si no ""')
    extra_enfoque = f"\nEL USUARIO QUIERE FIJARSE ESPECIALMENTE EN: {enfoque}\n" if enfoque else ""
    ritmo = ""
    if (c.get("extra", {}).get("ritmo") or {}).get("cortes") is not None:
        ritmo = ('\n  "forma": "2-3 frases sobre CÓMO está hecho (ritmo de edición, formato, gancho del inicio) '
                 'y qué se podría mejorar",')
    return f"""{_ficha(c)}
{extra_enfoque}
{'NOTAS POR PARTES (el contenido era largo)' if son_notas else 'CONTENIDO'}:
\"\"\"
{texto}
\"\"\"

Analízalo y responde SOLO con un JSON válido (sin Markdown, sin texto fuera del JSON), así:
{{
  "idea_central": "UNA frase potente: la tesis o el mensaje de fondo (no el tema: lo que AFIRMA)",
  "en_30_segundos": "3 o 4 frases para contárselo a alguien que no lo vio",
  "ideas_clave": [{{"idea": "título corto", "explicacion": "1-2 frases con el porqué o el ejemplo que da", {tiempo}}}],
  "citas": [{{"texto": "frase textual memorable (tradúcela al español si hace falta)", "momento": ""}}],
  "para_que_te_sirve": ["acción concreta que se puede hacer hoy gracias a esto"],
  "ojo_critico": ["punto débil, dato sin respaldo, sesgo, o lo importante que NO dice"],
  "metafora": "una analogía original para recordar la idea central",
  "en_un_tuit": "máx. 240 caracteres, con gancho",
  "pregunta": "una pregunta incómoda o profunda para quedarse pensando",
  "publico": "para quién es",
  "tono": "cómo lo cuenta (p. ej. divulgativo con humor, técnico, polémico)",
  "temas": ["3 a 6 palabras clave"],{ritmo}
  "veredicto": {{"vale_la_pena": "UNA sola palabra: sí, depende o no", "por_que": "una frase honesta"}}
}}
Entre 4 y 8 ideas_clave ordenadas como aparecen, 2 a 4 citas, 3 a 5 acciones, 2 a 4 puntos de ojo_critico."""


def analizar(c, avisar=None, enfoque=""):
    """Devuelve el análisis (dict con CAMPOS) o lanza RuntimeError si ningún modelo respondió."""
    texto, son_notas = material(c, avisar)
    if avisar:
        avisar("Pensando el análisis...")
    respuesta = pensar(_prompt_analisis(c, texto, son_notas, enfoque), max_tokens=2600 if usa_nube() else 1600,
                       temperatura=0.55)
    datos = comun.json_de(respuesta) if respuesta else None
    if not isinstance(datos, dict) or not datos.get("idea_central"):
        if not respuesta:
            raise RuntimeError("ningún modelo respondió (¿Ollama está abierto o la nube conectada?)")
        # el modelo local a veces no devuelve JSON: se guarda su texto tal cual
        return {"idea_central": "", "texto_libre": comun.sin_markdown(respuesta)}
    if c.get("con_tiempos") and isinstance(datos.get("ideas_clave"), list):   # en el orden en que aparecen
        datos["ideas_clave"].sort(key=lambda i: segundos(i.get("momento")) if isinstance(i, dict) else 0)
    return datos


def segundos(momento):
    """«[12:05]» o «1:02:03» -> segundos (sin momento: al final)."""
    m = re.search(r"(?:(\d+):)?(\d{1,2}):(\d{2})", str(momento or ""))
    if not m:
        return 10 ** 9
    return int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))


# ------------------------------------------------------------------
# Modos extra sobre lo último analizado
# ------------------------------------------------------------------

MODOS = {
    "quiz": ("Hazme un QUIZ de 6 preguntas (mezcla: opción múltiple a/b/c y verdadero/falso) para comprobar si "
             "entendí lo importante. Al final, las respuestas correctas con una línea de explicación cada una."),
    "shorts": ("Soy creador de contenido. Dame 5 ideas de VIDEOS CORTOS (TikTok/Shorts/Reels) inspirados en esto. "
               "Para cada una: el gancho de los primeros 3 segundos (frase exacta), el desarrollo en 3 pasos y el "
               "remate. Si es un video, indica qué minuto del original sirve de clip."),
    "facil": ("Explícamelo como si tuviera 10 años: con palabras simples, un ejemplo de la vida diaria y una "
              "comparación divertida. Máximo 8 frases."),
    "mapa": ("Haz un MAPA MENTAL en texto: la idea central arriba y de ella 4-6 ramas con sus sub-ideas, "
             "dibujado con sangrías y los caracteres ├─ └─ │. Nada más."),
    "debate": ("Haz de abogado del diablo: los 4 mejores contraargumentos a la tesis central, cada uno con por qué "
               "podría tener razón, y al final qué parte de la tesis sobrevive."),
    "acciones": ("Conviértelo en un PLAN DE ACCIÓN: pasos numerados, concretos y en orden, que puedo empezar hoy. "
                 "Incluye cuánto tiempo toma cada uno y cómo sé que lo hice bien."),
    "citas": "Dame las 8 frases más memorables, textuales (traducidas al español si hace falta), con su momento.",
    "conceptos": ("Lista los conceptos, nombres, libros, herramientas o términos técnicos que aparecen, cada uno "
                  "con una definición de una línea, para que pueda investigarlos después."),
}


def _relevante(c, pregunta, maximo=None):
    """Las partes del contenido que más tienen que ver con la pregunta (para no mandar todo)."""
    maximo = maximo or (TROZO if usa_nube() else MUESTRA_LOCAL)
    if len(c["texto"]) <= maximo:
        return c["texto"]
    claves = comun.palabras(pregunta)
    partes = partir(c["texto"], 3000)
    puntuadas = sorted(((len(claves & comun.palabras(p)), i) for i, p in enumerate(partes)), reverse=True)
    elegidas, total = [], 0
    for _, i in puntuadas:
        if total + len(partes[i]) > maximo:
            break
        elegidas.append(i)
        total += len(partes[i])
    return "\n[...]\n".join(partes[i] for i in sorted(elegidas))


def modo(c, analisis, cual):
    resumen = (analisis or {}).get("idea_central") or ""
    instruccion = MODOS[cual]
    texto = _relevante(c, resumen + " " + " ".join(str(i.get("idea", "")) for i in (analisis or {}).get("ideas_clave", [])
                                                       if isinstance(i, dict)))
    prompt = f"{_ficha(c)}\nIdea central: {resumen}\n\nCONTENIDO:\n\"\"\"\n{texto}\n\"\"\"\n\n{instruccion}"
    return comun.sin_markdown(pensar(prompt, max_tokens=1500, temperatura=0.7))


def preguntar(c, pregunta):
    texto = _relevante(c, pregunta)
    tiempos = " Cita el minuto [mm:ss] de donde lo sacas." if c.get("con_tiempos") else ""
    prompt = (f"{_ficha(c)}\n\nCONTENIDO:\n\"\"\"\n{texto}\n\"\"\"\n\nPregunta del usuario: {pregunta}\n\n"
              f"Responde basándote en el contenido, en máximo 6 frases.{tiempos} Si el contenido no lo dice, "
              f"dilo claramente y, si sabes algo útil por tu cuenta, agrégalo marcado como «(esto no lo dice, lo agrego yo)».")
    return comun.sin_markdown(pensar(prompt, max_tokens=900, temperatura=0.4))


def comparar(c1, a1, c2, a2):
    def bloque(c, a):
        ideas = "; ".join(str(i.get("idea", "")) for i in a.get("ideas_clave", []) if isinstance(i, dict))
        return f"{_ficha(c)}\nIdea central: {a.get('idea_central', '')}\nIdeas: {ideas}\nResumen: {a.get('en_30_segundos', '')}"
    prompt = (f"CONTENIDO A:\n{bloque(c1, a1)}\n\nCONTENIDO B:\n{bloque(c2, a2)}\n\n"
              "Compáralos: en qué coinciden, en qué se contradicen, qué aporta cada uno que el otro no, "
              "cuál es más sólido y por qué, y cuál recomiendas ver/leer primero. Máximo 12 frases.")
    return comun.sin_markdown(pensar(prompt, max_tokens=1200, temperatura=0.5))


# ------------------------------------------------------------------
# Mostrarlo
# ------------------------------------------------------------------

def _lista(valor):
    return valor if isinstance(valor, list) else ([valor] if valor else [])


def texto_consola(c, a):
    """El análisis en texto plano para la consola (y para el .txt)."""
    from core.analisis.fuentes import mmss
    if a.get("texto_libre"):
        return f"«{c['titulo']}»\n\n{a['texto_libre']}"
    L = [f"«{c['titulo']}»" + (f" — {c['autor']}" if c.get("autor") else "") +
         (f" ({mmss(c['duracion'])})" if c.get("duracion") else "")]
    L += ["", "💡 IDEA CENTRAL", f"   {a.get('idea_central', '')}"]
    if a.get("en_30_segundos"):
        L += ["", "⏱  EN 30 SEGUNDOS", f"   {a['en_30_segundos']}"]
    ideas = [i for i in _lista(a.get("ideas_clave")) if isinstance(i, dict)]
    if ideas:
        L += ["", "🔑 IDEAS CLAVE"]
        for n, i in enumerate(ideas, 1):
            momento = f" [{i['momento'].strip('[]')}]" if i.get("momento") else ""
            L.append(f"   {n}. {i.get('idea', '')}{momento}")
            if i.get("explicacion"):
                L.append(f"      {i['explicacion']}")
    citas = [q for q in _lista(a.get("citas")) if isinstance(q, dict) and q.get("texto")]
    if citas:
        L += ["", "💬 PARA CITAR"]
        L += [f"   «{q['texto'].strip('«»\"')}»" + (f" [{q['momento'].strip('[]')}]" if q.get("momento") else "")
              for q in citas]
    if a.get("para_que_te_sirve"):
        L += ["", "🛠  PARA QUÉ TE SIRVE"] + [f"   • {x}" for x in _lista(a["para_que_te_sirve"])]
    if a.get("forma"):
        L += ["", "🎬 CÓMO ESTÁ HECHO", f"   {a['forma']}"]
    if a.get("ojo_critico"):
        L += ["", "🧐 OJO CRÍTICO"] + [f"   • {x}" for x in _lista(a["ojo_critico"])]
    if a.get("metafora"):
        L += ["", "🎨 PARA RECORDARLO", f"   {a['metafora']}"]
    if a.get("en_un_tuit"):
        L += ["", "🐦 EN UN TUIT", f"   {a['en_un_tuit']}"]
    if a.get("pregunta"):
        L += ["", "❓ PARA PENSAR", f"   {a['pregunta']}"]
    v = a.get("veredicto") if isinstance(a.get("veredicto"), dict) else {}
    if v:
        L += ["", f"⚖  ¿VALE LA PENA? {str(v.get('vale_la_pena', '')).upper()} — {v.get('por_que', '')}"]
    extra = []
    if a.get("publico"):
        extra.append(f"Para: {a['publico']}")
    if a.get("tono"):
        extra.append(f"Tono: {a['tono']}")
    if extra:
        L += ["", "   " + " · ".join(extra)]
    return "\n".join(L)


def _esc(t):
    import html
    return html.escape(str(t or ""))


def _enlace_momento(c, momento):
    """Para YouTube, el minuto se vuelve un enlace que abre el video justo ahí."""
    from core.analisis.fuentes import id_youtube
    vid = id_youtube(c.get("origen", ""))
    m = re.match(r"^\[?(?:(\d+):)?(\d{1,2}):(\d{2})\]?$", str(momento or "").strip())
    if not momento:
        return ""
    if not (vid and m):
        return f'<span class="t">{_esc(momento)}</span>'
    seg = int(m.group(1) or 0) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
    return f'<a class="t" href="https://www.youtube.com/watch?v={vid}&t={seg}s" target="_blank">▶ {_esc(momento.strip("[]"))}</a>'


def html_informe(c, a):
    """Un informe bonito (un solo .html, sin internet) para abrir en el navegador."""
    from core.analisis.fuentes import mmss
    if a.get("texto_libre"):
        cuerpo = f"<section><pre>{_esc(a['texto_libre'])}</pre></section>"
    else:
        ideas = "".join(
            f'<li><div class="it"><b>{_esc(i.get("idea"))}</b>{_enlace_momento(c, i.get("momento"))}</div>'
            f'<p>{_esc(i.get("explicacion"))}</p></li>'
            for i in _lista(a.get("ideas_clave")) if isinstance(i, dict))
        citas = "".join(f'<blockquote>«{_esc(str(q.get("texto")).strip("«»"))}» {_enlace_momento(c, q.get("momento"))}</blockquote>'
                        for q in _lista(a.get("citas")) if isinstance(q, dict) and q.get("texto"))
        lista = lambda xs: "".join(f"<li>{_esc(x)}</li>" for x in _lista(xs))   # noqa: E731
        v = a.get("veredicto") if isinstance(a.get("veredicto"), dict) else {}
        color = {"si": "#3ddc97", "sí": "#3ddc97", "depende": "#ffc857", "no": "#ff6b6b"}.get(
            str(v.get("vale_la_pena", "")).strip().lower(), "#9aa4ff")
        temas = "".join(f"<span class='tag'>{_esc(t)}</span>" for t in _lista(a.get("temas")))
        cuerpo = f"""
<section class="hero"><div class="lbl">💡 Idea central</div><h2>{_esc(a.get('idea_central'))}</h2>
<p class="sub">{_esc(a.get('en_30_segundos'))}</p><div>{temas}</div></section>
<div class="grid">
<section class="wide"><h3>🔑 Ideas clave</h3><ol class="ideas">{ideas}</ol></section>
{f'<section><h3>💬 Para citar</h3>{citas}</section>' if citas else ''}
{f'<section><h3>🛠 Para qué te sirve</h3><ul>{lista(a.get("para_que_te_sirve"))}</ul></section>' if a.get('para_que_te_sirve') else ''}
{f'<section><h3>🎬 Cómo está hecho</h3><p>{_esc(a.get("forma"))}</p></section>' if a.get('forma') else ''}
{f'<section><h3>🧐 Ojo crítico</h3><ul>{lista(a.get("ojo_critico"))}</ul></section>' if a.get('ojo_critico') else ''}
{f'<section><h3>🎨 Para recordarlo</h3><p class="big">{_esc(a.get("metafora"))}</p></section>' if a.get('metafora') else ''}
{f'<section><h3>🐦 En un tuit</h3><p class="tweet">{_esc(a.get("en_un_tuit"))}</p></section>' if a.get('en_un_tuit') else ''}
{f'<section><h3>❓ Para pensar</h3><p class="big">{_esc(a.get("pregunta"))}</p></section>' if a.get('pregunta') else ''}
{f'<section class="wide verd" style="border-color:{color}"><h3>⚖ ¿Vale la pena?</h3><p><b style="color:{color}">{_esc(str(v.get("vale_la_pena", "")).upper())}</b> — {_esc(v.get("por_que"))}</p><p class="mini">{_esc(a.get("publico"))} · {_esc(a.get("tono"))}</p></section>' if v else ''}
</div>"""
    origen = c.get("origen", "")
    enlace = (f'<a href="{_esc(origen)}" target="_blank">{_esc(origen[:90])}</a>' if origen.startswith("http")
              else _esc(origen))
    meta = " · ".join(x for x in (_esc(c.get("autor")), mmss(c["duracion"]) if c.get("duracion") else "",
                                  _esc(c.get("como")), comun.ahora_txt()[:16]) if x)
    return f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Análisis · {_esc(c['titulo'])}</title>
<style>
:root{{--bg:#0d0f1a;--card:#161a2b;--tx:#e8ebff;--mu:#9aa0c3;--ac:#8c7bff;--ac2:#4fd1c5}}
*{{box-sizing:border-box}}body{{margin:0;background:radial-gradient(circle at 20% 0,#1d1640,var(--bg) 55%);color:var(--tx);
font:16px/1.55 "Segoe UI",system-ui,sans-serif;padding:32px 20px}}main{{max-width:1080px;margin:auto}}
header .k{{color:var(--ac2);letter-spacing:.18em;font-size:12px;text-transform:uppercase}}
header h1{{margin:.2em 0;font-size:30px}}header .m{{color:var(--mu);font-size:14px}}header a{{color:var(--mu)}}
section{{background:var(--card);border:1px solid #262b45;border-radius:16px;padding:18px 22px}}
.hero{{margin:22px 0;background:linear-gradient(135deg,#2a1f66,#123a4a);border:0}}
.hero h2{{font-size:25px;margin:.25em 0}}.lbl{{font-size:13px;color:#cfc8ff;text-transform:uppercase;letter-spacing:.12em}}
.sub{{color:#d7dcff}}.tag{{display:inline-block;background:#ffffff1a;border-radius:99px;padding:2px 10px;margin:4px 6px 0 0;font-size:13px}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}.wide{{grid-column:1/-1}}
h3{{margin:0 0 10px;font-size:17px}}ol.ideas{{padding-left:22px;margin:0;columns:2;column-gap:36px}}
ol.ideas li{{break-inside:avoid;margin-bottom:12px}}ol.ideas p{{margin:2px 0 0;color:var(--mu)}}
.it{{display:flex;gap:10px;align-items:baseline;flex-wrap:wrap}}
.t{{font-size:12px;color:var(--ac2);text-decoration:none;border:1px solid #4fd1c555;border-radius:6px;padding:0 6px}}
blockquote{{margin:0 0 10px;padding:6px 12px;border-left:3px solid var(--ac);font-style:italic}}
.big{{font-size:18px}}.tweet{{background:#0f1322;border-radius:12px;padding:12px}}.mini{{color:var(--mu);font-size:13px}}
.verd{{border-width:2px}}pre{{white-space:pre-wrap;font:inherit}}ul{{margin:0;padding-left:20px}}li{{margin-bottom:6px}}
@media(max-width:760px){{.grid{{grid-template-columns:1fr}}ol.ideas{{columns:1}}}}
</style></head><body><main>
<header><div class="k">Arché · análisis</div><h1>{_esc(c['titulo'])}</h1><div class="m">{meta}<br>{enlace}</div></header>
{cuerpo}
<p class="mini" style="margin-top:22px">Hecho por Arché. Pregúntale más: «pregúntale al video …», «hazme un quiz», «ideas para shorts», «explícamelo fácil».</p>
</main></body></html>"""
