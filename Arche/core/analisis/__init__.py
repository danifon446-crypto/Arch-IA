"""
core/analisis  —  ARCHÉ ANALIZA VIDEOS, PÁGINAS Y DOCUMENTOS
=============================================================

«analiza https://youtu.be/...»  ·  «analiza C:\\clases\\clase3.mp4»  ·  «resume esta página https://...»
«analiza el último video que descargué»  ·  «analiza el pdf contrato»  ·  «analiza lo que copié»

Te da la idea central, lo importante con el MINUTO exacto, frases para citar, para qué te sirve,
ojo crítico, una metáfora, el tuit, una pregunta para pensar y si vale la pena verlo entero.
Además deja un informe bonito en HTML («abre el informe») y puedes seguir preguntándole:
«pregúntale al video ...», «hazme un quiz», «ideas para shorts», «explícamelo fácil», «compara con <enlace>».

  fuentes.py  -> saca el texto (subtítulos de YouTube, Whisper en tu PC, páginas, PDF, Word...)
  cerebro.py  -> lo piensa (nube de Arché si está; si no, Ollama) y lo muestra

main.py solo llama a:  analisis_arche.manejar(frase)  -> True si la frase era de aquí.
"""

import json
import os
import re
import subprocess
import threading
import time

from core.nucleo import comun
from core.analisis import cerebro, fuentes

AYUDA = """Arché analiza videos, páginas y documentos (y te dice lo que importa).

QUÉ PUEDO ANALIZAR
  analiza <enlace de YouTube>                · también TikTok, Instagram, Vimeo, X, Facebook, podcasts...
  analiza <enlace de una página o un PDF>    · artículos, noticias, blogs, documentación
  analiza C:\\ruta\\al\\video.mp4              · videos, audios, PDF, Word, txt, subtítulos .srt de tu PC
  analiza el video <nombre>                  · lo busco en Descargas, Videos, Escritorio y Documentos
  analiza el último video / audio / pdf      · el más reciente que tengas
  analiza lo que copié                       · el enlace o la ruta que tengas copiados
  resume <...> / idea central de <...>       · lo mismo, pero te muestro la versión corta
  analiza <...> enfocándote en <tema>        · le pongo lupa a lo que te interesa

DESPUÉS DE ANALIZAR (sobre lo último)
  pregúntale al video <pregunta>             · también «pregúntale a la página / al documento»
  hazme un quiz                              · 6 preguntas para ver si lo entendiste
  ideas para shorts                          · 5 videos cortos con gancho, inspirados en eso
  explícamelo fácil                          · como si tuvieras 10 años
  mapa mental del video                      · las ideas en árbol
  abogado del diablo                         · los mejores contraargumentos
  plan de acción del video                   · pasos concretos para aplicarlo
  frases del video / conceptos del video     · citas textuales / términos para investigar
  compara con <enlace o ruta>                · qué dicen igual, distinto y cuál es más sólido
  análisis completo  ·  abre el informe      · el texto entero / el informe bonito en el navegador
  transcripción del video                    · te guardo el texto completo y lo abro
  mis análisis                               · los últimos que hice

Videos sin subtítulos y archivos de tu PC los escucho EN TU PC (Whisper): el audio no sale de aquí.
El texto sí se piensa con la nube de Arché si la tienes conectada (si no, con Ollama)."""

_estado = {"ocupado": None, "contenido": None, "analisis": None, "carpeta": None, "lock": threading.Lock()}


# ------------------------------------------------------------------
# Guardar (Database/analisis/<fecha>_<titulo>/)
# ------------------------------------------------------------------

def _raiz():
    from core import rutas
    c = os.path.join(rutas.DATABASE, "analisis")
    os.makedirs(c, exist_ok=True)
    return c


def _nombre_carpeta(titulo):
    limpio = re.sub(r"[^a-z0-9]+", "_", comun.norm(titulo))[:50].strip("_") or "analisis"
    return time.strftime("%Y%m%d_%H%M%S_") + limpio


def guardar(c, a):
    carpeta = os.path.join(_raiz(), _nombre_carpeta(c["titulo"]))
    os.makedirs(carpeta, exist_ok=True)
    comun.guardar(os.path.join(carpeta, "contenido.json"), c)
    comun.guardar(os.path.join(carpeta, "analisis.json"), a)
    with open(os.path.join(carpeta, "informe.txt"), "w", encoding="utf-8") as f:
        f.write(cerebro.texto_consola(c, a) + f"\n\nFuente: {c.get('origen', '')}\n")
    with open(os.path.join(carpeta, "informe.html"), "w", encoding="utf-8") as f:
        f.write(cerebro.html_informe(c, a))
    comun.anotar(os.path.join(_raiz(), "historial.jsonl"),
                 {"cuando": comun.ahora_txt(), "titulo": c["titulo"], "tipo": c["tipo"], "origen": c.get("origen"),
                  "carpeta": os.path.basename(carpeta), "idea_central": a.get("idea_central", "")})
    return carpeta


def historial(n=10):
    try:
        registros = comun.leer_bitacora(os.path.join(_raiz(), "historial.jsonl")) or []
    except Exception:
        registros = []
    return registros[-n:][::-1]


def _cargar_ultimo():
    """Si Arché se reinició, recupera el último análisis desde el disco."""
    if _estado["contenido"] is not None:
        return True
    for r in historial(1):
        carpeta = os.path.join(_raiz(), r.get("carpeta", ""))
        c = comun.cargar(os.path.join(carpeta, "contenido.json"), {})
        a = comun.cargar(os.path.join(carpeta, "analisis.json"), {})
        if c.get("texto") is not None:
            _estado.update(contenido=c, analisis=a, carpeta=carpeta)
            return True
    return False


def _abrir(ruta):
    try:
        os.startfile(ruta)                      # noqa: el navegador / editor predeterminado
        return True
    except Exception:
        return False


# ------------------------------------------------------------------
# Hacer el análisis (en segundo plano: puede tardar)
# ------------------------------------------------------------------

def _avisar(texto):
    print(f"\nArché: {texto}")


def _trabajo(objetivo, corto=False, enfoque="", comparar_con=None):
    inicio = time.time()
    cerebro.avisar_espera = _avisar
    try:
        c = fuentes.obtener(objetivo, _avisar)
        a = cerebro.analizar(c, _avisar, enfoque=enfoque)
        carpeta = guardar(c, a)
        anterior = (_estado["contenido"], _estado["analisis"])
        _estado.update(contenido=c, analisis=a, carpeta=carpeta)

        if comparar_con is not None and anterior[0] is not None:
            _avisar("Comparando con el anterior...")
            texto = cerebro.comparar(anterior[0], anterior[1] or {}, c, a)
            comun.informe(f"⚖ «{anterior[0]['titulo']}» vs «{c['titulo']}»\n\n{texto}", titulo="Comparación lista",
                          importante=time.time() - inicio > 60, con_prefijo=False, origen="analisis")
            return

        if corto and not a.get("texto_libre"):
            ideas = [i.get("idea", "") for i in a.get("ideas_clave", []) if isinstance(i, dict)]
            texto = (f"«{c['titulo']}»\n\n💡 {a.get('idea_central', '')}\n\n{a.get('en_30_segundos', '')}\n\n"
                     + "\n".join(f"   • {x}" for x in ideas)
                     + "\n\n(Di «análisis completo» para ver todo, o «abre el informe».)")
        else:
            texto = (cerebro.texto_consola(c, a) + "\n\nTe dejé el informe con enlaces a cada minuto: «abre el informe». "
                     "Y puedes seguir: «pregúntale al video ...», «hazme un quiz», «ideas para shorts».")
        if cerebro.ultimo.get("quien", "").startswith("Ollama"):
            texto += (f"\n\n(Lo pensé con {cerebro.ultimo['quien']} en tu PC porque la nube no estaba disponible; "
                      "con la nube queda mejor." + (" Para analizar mejor sin nube: ollama pull qwen2.5:3b"
                                                    if cerebro.ultimo["quien"] == "Ollama" else "") + ")")
        comun.informe(texto, titulo=f"Análisis listo: {c['titulo'][:60]}", importante=time.time() - inicio > 60,
                      con_prefijo=False, origen="analisis")
        if a.get("idea_central"):
            comun.decir_en_voz("Listo. La idea central: " + a["idea_central"])
    except fuentes.ErrorFuente as e:
        _avisar(f"No pude analizarlo: {e}.")
    except Exception as e:
        _avisar(f"Algo falló analizando eso: {str(e)[:200]}")
        comun.anotar(os.path.join(_raiz(), "errores.jsonl"), {"cuando": comun.ahora_txt(), "objetivo": objetivo,
                                                              "error": repr(e)[:500]})
    finally:
        _estado["ocupado"] = None


def lanzar(objetivo, corto=False, enfoque="", comparar_con=None):
    with _estado["lock"]:
        if _estado["ocupado"]:
            comun.msg(f"Ahora estoy analizando «{_estado['ocupado'][:60]}». Cuando termine te aviso y me pides el siguiente.",
                      voz=False)
            return
        _estado["ocupado"] = objetivo
    nombre = os.path.basename(objetivo) if not objetivo.startswith("http") else objetivo
    comun.msg(f"Voy con eso: {nombre[:90]}. Te aviso cuando lo tenga (puedes seguir usándome).", voz=False)
    hilo = threading.Thread(target=_trabajo, args=(objetivo, corto, enfoque, comparar_con),
                            name="arche-analisis", daemon=True)
    hilo.start()


def _en_hilo(funcion, titulo):
    """Para los modos extra (quiz, shorts...): piensan en segundo plano y avisan."""
    def _correr():
        try:
            texto = funcion()
            comun.informe(texto or "No me salió nada útil, prueba otra vez.", titulo=titulo, con_prefijo=False,
                          origen="analisis")
        except Exception as e:
            _avisar(f"Algo falló: {str(e)[:200]}")
    comun.msg("Dame un momento...", voz=False)
    threading.Thread(target=_correr, name="arche-analisis-extra", daemon=True).start()


# ------------------------------------------------------------------
# Entender qué te pidieron
# ------------------------------------------------------------------

_VERBOS = (r"analiza(?:me|lo|la)?|analizar|analices|resume(?:me|lo|la)?|resumen\s+de|resumir|haz(?:me)?\s+un\s+resumen\s+de|"
           r"idea\s+central\s+de|ideas?\s+principal(?:es)?\s+de|lo\s+(?:mas\s+)?importante\s+de|de\s+que\s+trata|"
           r"que\s+dice|explica(?:me)?|desglosa(?:me)?|estudia|mira(?:te)?|lee(?:te)?|"
           r"que\s+opinas\s+de|que\s+tal\s+es|vale\s+la\s+pena")
_R_VERBO = re.compile(rf"^(?:oye\s+|arche\s+|por\s+favor\s+|puedes\s+|podrias\s+)*(?:{_VERBOS})\b\s*(.*)$")
_CORTO = re.compile(r"^(?:resume|resumen|resumir|haz(?:me)?\s+un\s+resumen|idea\s+central|ideas?\s+principal|"
                    r"lo\s+(?:mas\s+)?importante|de\s+que\s+trata)")
_BUSCA_NOMBRES = re.compile(r"^(?:oye\s+|arche\s+|por\s+favor\s+|puedes\s+|podrias\s+)*(?:analiz|resum|"
                            r"haz(?:me)?\s+un\s+resumen|idea|lo\s+(?:mas\s+)?importante|de\s+que\s+trata)")
_R_ENFOQUE =re.compile(r"\b(?:enfocandote|enfocate|fijandote|fijate|centrandote|centrate|poniendo\s+atencion)\s+en\s+(.+)$")

_TIPOS = {
    "video": fuentes.EXT_VIDEO, "videos": fuentes.EXT_VIDEO, "clip": fuentes.EXT_VIDEO, "grabacion": fuentes.EXT_VIDEO | fuentes.EXT_AUDIO,
    "audio": fuentes.EXT_AUDIO, "podcast": fuentes.EXT_AUDIO | fuentes.EXT_VIDEO,
    "nota de voz": fuentes.EXT_AUDIO, "pdf": {".pdf"}, "documento": fuentes.EXT_DOC, "word": {".docx"},
    "archivo": fuentes.EXT_TODAS, "subtitulos": {".srt", ".vtt"},
}
_RELLENO = set("el la los las un una de del mi mis tu que se llama llamado llamada esta este en con "
               "descargas descargue descargado tengo guarde guardado carpeta escritorio documentos videos "
               "ultimo ultima reciente nuevo nueva archivo pc compu computador".split())


def _portapapeles():
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"], capture_output=True,
                           text=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return (r.stdout or "").strip()
    except Exception:
        return ""


def resolver_objetivo(original, resto_norm, buscar_nombres=True):
    """(objetivo, problema). objetivo = enlace o ruta; problema = qué decirle al usuario si no se encontró;
    (None, None) = la frase no parece ser para mí."""
    url = fuentes.buscar_url(original)
    if url:
        return url, None
    ruta = fuentes.buscar_ruta(original)
    if ruta:
        return ruta, None
    if re.search(r"\b(?:lo\s+que\s+(?:copie|tengo\s+copiado)|(?:el\s+)?(?:enlace|link|ruta)\s+(?:que\s+)?copiad[oa]|"
                 r"(?:del?\s+)?portapapeles)\b", resto_norm):
        copiado = _portapapeles()
        objetivo = fuentes.buscar_url(copiado) or fuentes.buscar_ruta(copiado) or \
            (copiado.strip('"') if os.path.isfile(copiado.strip('"')) else None)
        return (objetivo, None) if objetivo else (None, "No tienes copiado ningún enlace ni ruta de archivo.")
    if re.search(r"\b(?:esta|esa)\s+(?:pagina|web)\b|\b(?:este|ese)\s+video\s+que\s+estoy\b|\blo\s+que\s+estoy\s+viendo\b",
                 resto_norm):
        return None, ("Todavía no veo la dirección de tu navegador: copia el enlace (Ctrl+L y Ctrl+C) "
                      "y dime «analiza lo que copié».")
    # «el último video», «el pdf contrato», «el video clase 3 de descargas»
    for palabra in sorted(_TIPOS, key=len, reverse=True):
        m = re.search(rf"\b{palabra}\b(.*)$", resto_norm)
        if not m:
            continue
        extensiones = _TIPOS[palabra]
        antes = resto_norm[:m.start()]
        if re.search(r"\bultim[oa]s?\b|\bmas\s+reciente\b", antes + m.group(1)):
            ruta = fuentes.ultimo_archivo(extensiones)
            return (ruta, None) if ruta else (None, f"No encontré ningún {palabra} en tus carpetas.")
        if not buscar_nombres:
            return None, None
        nombre = [p for p in re.findall(r"[a-z0-9]+", m.group(1)) if p not in _RELLENO]
        if not nombre:
            if palabra == "archivo":
                return None, None
            return None, f"¿Qué {palabra}? Dime el nombre («analiza el {palabra} clase 3»), una ruta o un enlace."
        hallados = fuentes.buscar_por_nombre(nombre, extensiones)
        if hallados:
            if len(hallados) > 1:
                _avisar(f"Encontré {len(hallados)}; tomo el más reciente: {hallados[0]}")
            return hallados[0], None
        return None, f"No encontré un {palabra} que se llame «{' '.join(nombre)}» en Descargas, Videos, Escritorio ni Documentos."
    return None, None


# ------------------------------------------------------------------
# Órdenes
# ------------------------------------------------------------------

_SOBRE = r"(?:del?\s+(?:video|audio|podcast|la\s+pagina|el\s+documento|documento|pdf|articulo|eso|lo\s+analizado|lo\s+ultimo))"
_MODOS_FRASES = [
    ("quiz", rf"^(?:haz(?:me)?|dame|crea(?:me)?|arma(?:me)?)\s+(?:un\s+)?(?:quiz|examen|test|cuestionario)(?:\s+{_SOBRE})?$|^quiz\s+{_SOBRE}$"),
    ("shorts", rf"^(?:dame\s+|haz(?:me)?\s+)?ideas?\s+(?:para|de)\s+(?:shorts?|tiktoks?|reels?|videos\s+cortos|contenido)(?:\s+{_SOBRE})?$"),
    ("facil", rf"^explica(?:me)?lo\s+(?:facil|simple|como\s+a\s+un\s+nino|como\s+si\s+tuviera\s+\d+\s+anos)$|^explicamelo\s+(?:facil|simple)$"),
    ("mapa", rf"^(?:haz(?:me)?\s+un\s+)?mapa\s+mental\s+{_SOBRE}$"),
    ("debate", rf"^(?:haz\s+de\s+)?abogado\s+del\s+diablo(?:\s+{_SOBRE})?$|^contraargumentos(?:\s+{_SOBRE})?$"),
    ("acciones", rf"^(?:dame\s+un\s+|haz(?:me)?\s+un\s+)?plan\s+de\s+accion\s+{_SOBRE}$|^como\s+lo\s+aplico$"),
    ("citas", rf"^(?:dame\s+las\s+)?(?:frases|citas)\s+{_SOBRE}$"),
    ("conceptos", rf"^(?:dame\s+los\s+)?(?:conceptos|terminos)\s+{_SOBRE}$"),
]
_R_PREGUNTA = re.compile(r"^(?:preguntale|pregunta|preguntarle)\s+(?:al|a\s+la|a\s+lo)\s+(?:video|audio|podcast|pagina|"
                         r"documento|pdf|articulo|analisis|analizado)\s*(.+)$|"
                         r"^(?:que\s+dice|que\s+dijo)\s+(?:el|la)\s+(?:video|audio|podcast|pagina|documento|pdf|articulo)\s+"
                         r"(?:sobre|de|acerca\s+de)\s+(.+)$|^sobre\s+lo\s+(?:analizado|ultimo)\s+(.+)$")


def _sin_analisis():
    comun.msg("Todavía no analicé nada. Prueba: «analiza https://youtu.be/...» o «ayuda del análisis».", voz=False)


def manejar(comando):
    original = (comando or "").strip()
    c = comun.norm(original)
    if not c:
        return False

    if c in ("ayuda del analisis", "ayuda de analisis", "que puedes analizar", "como analizas videos",
             "ayuda analisis", "analisis ayuda", "comandos del analisis", "analiza ayuda"):
        comun.msg(AYUDA, voz=False)
        return True

    # ---- sobre lo último analizado ----
    for cual, patron in _MODOS_FRASES:
        if re.search(patron, c):
            if not _cargar_ultimo():
                _sin_analisis()
                return True
            cont, an = _estado["contenido"], _estado["analisis"]
            titulos = {"quiz": "Quiz", "shorts": "Ideas para shorts", "facil": "Explicado fácil", "mapa": "Mapa mental",
                       "debate": "Abogado del diablo", "acciones": "Plan de acción", "citas": "Frases", "conceptos": "Conceptos"}
            _en_hilo(lambda: f"{titulos[cual]} · «{cont['titulo']}»\n\n" + cerebro.modo(cont, an, cual), titulos[cual])
            return True

    m = _R_PREGUNTA.match(c)
    if m:
        if not _cargar_ultimo():
            _sin_analisis()
            return True
        pregunta = next(g for g in m.groups() if g)
        cont = _estado["contenido"]
        _en_hilo(lambda: cerebro.preguntar(cont, pregunta), f"Sobre «{cont['titulo'][:50]}»")
        return True

    if c in ("analisis completo", "muestrame el analisis completo", "el analisis completo", "muestra el analisis",
             "ver analisis completo", "muestrame el analisis"):
        if not _cargar_ultimo():
            _sin_analisis()
        else:
            comun.msg(cerebro.texto_consola(_estado["contenido"], _estado["analisis"]), voz=False)
        return True

    if c in ("abre el informe", "abre el analisis", "abre el informe del analisis", "muestrame el informe",
             "abre el ultimo analisis", "abrir informe"):
        if not _cargar_ultimo():
            _sin_analisis()
        else:
            ruta = os.path.join(_estado["carpeta"], "informe.html")
            comun.msg("Abriendo el informe en tu navegador." if _abrir(ruta) else f"Está en: {ruta}", voz=False)
        return True

    if c in ("transcripcion del video", "dame la transcripcion", "guarda la transcripcion", "abre la transcripcion",
             "transcripcion", "texto completo del video", "el texto completo"):
        if not _cargar_ultimo():
            _sin_analisis()
        else:
            ruta = os.path.join(_estado["carpeta"], "transcripcion.txt")
            with open(ruta, "w", encoding="utf-8") as f:
                f.write(f"{_estado['contenido']['titulo']}\n{_estado['contenido'].get('origen', '')}\n\n"
                        f"{_estado['contenido']['texto']}")
            comun.msg("Te abrí la transcripción." if _abrir(ruta) else f"La guardé en: {ruta}", voz=False)
        return True

    if c in ("mis analisis", "historial de analisis", "ultimos analisis", "que has analizado", "analisis anteriores"):
        regs = historial(10)
        if not regs:
            _sin_analisis()
        else:
            comun.msg("Lo último que analicé:\n" + "\n".join(
                f"  {r['cuando'][:16]}  {r['titulo'][:60]}\n      💡 {r.get('idea_central', '')[:140]}" for r in regs), voz=False)
        return True

    m = re.match(r"^(?:compara(?:lo)?|comparalo)\s+con\s+(.+)$", c)
    if m:
        if not _cargar_ultimo():
            _sin_analisis()
            return True
        objetivo, problema = resolver_objetivo(original, m.group(1))
        if objetivo:
            lanzar(objetivo, comparar_con=True)
        else:
            comun.msg(problema or "¿Con qué lo comparo? Dame un enlace o una ruta.", voz=False)
        return True

    # ---- analizar algo nuevo ----
    m = _R_VERBO.match(c)
    if not m:
        # un enlace suelto de video también vale: «https://youtu.be/xyz»
        url = fuentes.buscar_url(original)
        if url and fuentes.es_enlace_de_video(url) and len(c.split()) <= 3 and re.match(r"^https?://", original):
            lanzar(url)
            return True
        return False
    resto = m.group(1)
    enfoque = ""
    me = _R_ENFOQUE.search(resto)
    if me:
        enfoque = me.group(1)
        resto = resto[:me.start()].strip()
    # solo «analiza / resume / idea central...» buscan archivos por nombre; «mira», «lee», «explica»
    # necesitan un enlace, una ruta, «lo que copié» o «el último ...» (para no robarse la charla)
    objetivo, problema = resolver_objetivo(original, resto, buscar_nombres=bool(_BUSCA_NOMBRES.match(c)))
    if objetivo:
        lanzar(objetivo, corto=bool(_CORTO.match(c)), enfoque=enfoque)
        return True
    if problema:
        comun.msg(problema, voz=False)
        return True
    return False
