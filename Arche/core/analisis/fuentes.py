"""
core/analisis/fuentes.py  —  DE DÓNDE SACA ARCHÉ EL CONTENIDO
==============================================================

Convierte cualquier cosa que le pidas analizar en TEXTO (con marcas de tiempo si es un video):

  * YouTube (enlace)          -> los subtítulos del video (rápido, sin bajar nada). Si no tiene,
                                 baja SOLO el audio y lo transcribe en tu PC (Whisper).
  * Otro video con enlace     -> TikTok, Instagram, Vimeo, X, Facebook... (lo que entienda yt-dlp):
                                 baja el audio y lo transcribe en tu PC.
  * Video / audio de tu PC    -> lo transcribe en tu PC y además mide el ritmo de edición (cortes por minuto).
  * Página web                -> el texto del artículo (sin menús ni anuncios), título, autor, descripción.
  * PDF / Word / txt / md     -> en tu PC o con enlace.

Lo único que toca la red: _descargar() (pasa por el escudo de Arché, que bloquea direcciones internas)
y yt-dlp / youtube-transcript-api. Todo lo demás se puede probar sin conexión.
"""

import glob
import os
import re
import tempfile
import time
import urllib.parse
import urllib.request

EXT_VIDEO = {".mp4", ".mkv", ".mov", ".avi", ".webm", ".flv", ".wmv", ".m4v", ".3gp", ".mpeg", ".mpg", ".ts"}
EXT_AUDIO = {".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus", ".wma"}
EXT_DOC = {".pdf", ".docx", ".txt", ".md", ".srt", ".vtt", ".html", ".htm", ".csv", ".json", ".py"}
EXT_TODAS = EXT_VIDEO | EXT_AUDIO | EXT_DOC

MAX_TEXTO = 400_000          # ~ un libro corto; más que eso se corta
MAX_DESCARGA = 40_000_000    # 40 MB para páginas y PDFs con enlace
MAX_DURACION_AUDIO = 4 * 3600

_R_URL = re.compile(r"https?://[^\s<>\"'«»]+", re.I)
_R_YT = re.compile(r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|shorts/|live/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})", re.I)
_R_RUTA = re.compile(r"[A-Za-z]:[\\/][^<>|?*\"«»\n]+")

_whisper = {}


class ErrorFuente(Exception):
    """No se pudo sacar el contenido (el texto es para decírselo al usuario)."""


def _contenido(tipo, titulo, origen, texto, **extra):
    return {"tipo": tipo, "titulo": (titulo or "").strip() or "Sin título", "origen": origen,
            "texto": (texto or "")[:MAX_TEXTO], "con_tiempos": bool(extra.pop("con_tiempos", False)),
            "autor": extra.pop("autor", "") or "", "duracion": extra.pop("duracion", 0) or 0,
            "como": extra.pop("como", ""), "extra": extra}


# ------------------------------------------------------------------
# Reconocer qué te pidieron
# ------------------------------------------------------------------

def buscar_url(texto):
    m = _R_URL.search(texto or "")
    return m.group(0).rstrip(".,;:)]?!¿¡") if m else None


def id_youtube(url):
    m = _R_YT.search(url or "")
    return m.group(1) if m else None


def buscar_ruta(texto):
    """Una ruta de Windows escrita en la frase (con o sin comillas), si existe."""
    for m in _R_RUTA.finditer(texto or ""):
        candidato = m.group(0).strip().strip("'\"")
        # «analiza C:\videos\clase 1.mp4 y dime...»: se recorta por el final hasta que exista
        while candidato:
            if os.path.isfile(candidato):
                return candidato
            corte = max(candidato.rfind(" "), -1)
            if corte <= 3:
                break
            candidato = candidato[:corte].rstrip()
    return None


def carpetas_usuario():
    casa = os.path.expanduser("~")
    nombres = ("Downloads", "Descargas", "Videos", "Vídeos", "Desktop", "Escritorio", "Documents",
               "Documentos", "Music", "Música", os.path.join("OneDrive", "Desktop"),
               os.path.join("OneDrive", "Documents"), os.path.join("OneDrive", "Escritorio"))
    vistas, salida = set(), []
    for n in nombres:
        c = os.path.join(casa, n)
        if os.path.isdir(c) and os.path.realpath(c).lower() not in vistas:
            vistas.add(os.path.realpath(c).lower())
            salida.append(c)
    return salida


def _archivos(carpetas, extensiones, profundidad=3):
    for raiz in carpetas:
        base = raiz.rstrip("\\/").count(os.sep)
        for actual, dirs, archivos in os.walk(raiz):
            if actual.count(os.sep) - base >= profundidad:
                dirs[:] = []
            dirs[:] = [d for d in dirs if not d.startswith(".") and d.lower() not in ("node_modules", "appdata", "$recycle.bin")]
            for a in archivos:
                if os.path.splitext(a)[1].lower() in extensiones:
                    yield os.path.join(actual, a)


def ultimo_archivo(extensiones, carpetas=None):
    """El archivo más reciente con esas extensiones (p. ej. «el último video que descargué»)."""
    mejor, cuando = None, 0
    for ruta in _archivos(carpetas or carpetas_usuario(), extensiones, profundidad=2):
        try:
            t = os.path.getmtime(ruta)
        except OSError:
            continue
        if t > cuando:
            mejor, cuando = ruta, t
    return mejor


def buscar_por_nombre(palabras, extensiones, carpetas=None):
    """Archivos cuyo nombre contiene TODAS las palabras (sin tildes ni mayúsculas). El más reciente primero."""
    from core.nucleo import comun
    palabras = [comun.norm(p) for p in palabras if len(p) >= 2]
    if not palabras:
        return []
    hallados = []
    for ruta in _archivos(carpetas or carpetas_usuario(), extensiones):
        nombre = comun.norm(os.path.basename(ruta)).replace("_", " ").replace("-", " ")
        if all(p in nombre for p in palabras):
            try:
                hallados.append((os.path.getmtime(ruta), ruta))
            except OSError:
                pass
    return [r for _, r in sorted(hallados, reverse=True)]


# ------------------------------------------------------------------
# Tiempos
# ------------------------------------------------------------------

def mmss(segundos):
    s = int(segundos or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60:02d}:{s % 60:02d}"


def _con_marcas(trozos, cada=None):
    """[(inicio_seg, texto)] -> líneas «[mm:ss] texto» agrupadas cada ~20 segundos (menos tokens, mismo sentido).
    En videos de menos de 10 minutos, cada ~10 segundos (los minutos de las ideas salen más exactos)."""
    trozos = list(trozos)
    if cada is None:
        cada = 10 if (not trozos or trozos[-1][0] < 600) else 20
    lineas, inicio, buffer = [], None, []
    for t, texto in trozos:
        texto = " ".join(str(texto).replace("\n", " ").split())
        if not texto or texto in ("[Música]", "[Music]", "[Aplausos]", "[Applause]"):
            continue
        if inicio is None:
            inicio = t
        buffer.append(texto)
        if t - inicio >= cada:
            lineas.append(f"[{mmss(inicio)}] {' '.join(buffer)}")
            inicio, buffer = None, []
    if buffer:
        lineas.append(f"[{mmss(inicio)}] {' '.join(buffer)}")
    return "\n".join(lineas)


# ------------------------------------------------------------------
# YouTube y otros videos con enlace
# ------------------------------------------------------------------

IDIOMAS = ["es", "es-419", "es-ES", "es-MX", "en", "en-US", "en-GB", "pt", "fr", "it", "de"]


def subtitulos_youtube(video_id):
    """Texto con marcas de tiempo usando los subtítulos (manuales o automáticos). '' si no hay."""
    from youtube_transcript_api import YouTubeTranscriptApi
    api = YouTubeTranscriptApi()
    try:
        datos = api.fetch(video_id, languages=IDIOMAS)
    except Exception:
        try:                                   # cualquier idioma que tenga
            lista = list(api.list(video_id))
            if not lista:
                return "", ""
            datos = lista[0].fetch()
        except Exception:
            return "", ""
    trozos = [(getattr(s, "start", 0), getattr(s, "text", "")) for s in datos]
    return _con_marcas(trozos), getattr(datos, "language_code", "")


def _ydl(opciones):
    import yt_dlp
    base = {"quiet": True, "no_warnings": True, "noplaylist": True, "noprogress": True}
    base.update(opciones)
    return yt_dlp.YoutubeDL(base)


def metadatos_video(url):
    """Título, canal, duración, descripción, capítulos, vistas... ({} si yt-dlp no puede)."""
    try:
        with _ydl({"skip_download": True}) as y:
            info = y.extract_info(url, download=False) or {}
    except Exception:
        return {}
    capitulos = [f"[{mmss(c.get('start_time'))}] {c.get('title', '')}" for c in (info.get("chapters") or [])]
    return {"titulo": info.get("title") or "", "autor": info.get("uploader") or info.get("channel") or "",
            "duracion": info.get("duration") or 0, "descripcion": (info.get("description") or "")[:3000],
            "capitulos": capitulos, "vistas": info.get("view_count"), "me_gusta": info.get("like_count"),
            "fecha": info.get("upload_date") or "", "plataforma": info.get("extractor_key") or "",
            "etiquetas": (info.get("tags") or [])[:15]}


def bajar_audio(url, carpeta):
    """Baja solo el audio (no el video) a `carpeta`. Devuelve la ruta."""
    plantilla = os.path.join(carpeta, "audio.%(ext)s")
    with _ydl({"format": "bestaudio[filesize<300M]/bestaudio/best[filesize<300M]/best",
               "outtmpl": plantilla, "max_filesize": 400_000_000}) as y:
        y.download([url])
    hechos = glob.glob(os.path.join(carpeta, "audio.*"))
    if not hechos:
        raise ErrorFuente("no pude bajar el audio de ese video")
    return hechos[0]


def _modelo_whisper(nombre):
    if nombre not in _whisper:
        from faster_whisper import WhisperModel
        _whisper[nombre] = WhisperModel(nombre, device="cpu", compute_type="int8",
                                        cpu_threads=max(1, (os.cpu_count() or 2)))
    return _whisper[nombre]


def transcribir(ruta, avisar=None, duracion=0):
    """Transcribe un audio o video en TU PC (Whisper). Devuelve (texto con marcas, idioma, duración)."""
    # «small» entiende mejor pero es ~3 veces más lento: solo para clips cortos (en un PC sin tarjeta gráfica
    # «base» ya va cerca del tiempo real)
    nombre = "small" if (duracion and duracion <= 3 * 60) else "base"
    if avisar:
        largo = f" (~{int(duracion // 60)} min)" if duracion else ""
        avisar(f"Escuchando el audio{largo} en tu PC con Whisper «{nombre}». Puede tardar un rato...")
    modelo = _modelo_whisper(nombre)
    segmentos, info = modelo.transcribe(ruta, vad_filter=True, beam_size=1)
    trozos, ultimo_aviso = [], time.time()
    total = getattr(info, "duration", 0) or duracion
    for s in segmentos:
        trozos.append((s.start, s.text))
        if avisar and total and time.time() - ultimo_aviso > 45:
            avisar(f"...voy en {mmss(s.end)} de {mmss(total)}")
            ultimo_aviso = time.time()
        if s.end > MAX_DURACION_AUDIO:
            break
    return _con_marcas(trozos), getattr(info, "language", ""), total


def desde_video_enlace(url, avisar=None):
    import threading
    vid = id_youtube(url)
    caja = {}
    hilo = threading.Thread(target=lambda: caja.update(meta=metadatos_video(url)), daemon=True)
    hilo.start()                                   # los datos del video se buscan mientras leo los subtítulos
    texto, idioma, como = "", "", ""
    if vid:
        if avisar:
            avisar("Leyendo los subtítulos del video...")
        texto, idioma = subtitulos_youtube(vid)
        como = "subtítulos de YouTube"
    hilo.join(timeout=60)
    meta = caja.get("meta") or {}
    if not texto:
        if not meta and not vid:
            raise ErrorFuente("no reconozco ese enlace como un video")
        if meta.get("duracion") and meta["duracion"] > MAX_DURACION_AUDIO:
            raise ErrorFuente(f"el video dura {mmss(meta['duracion'])}; lo máximo que escucho son 4 horas")
        with tempfile.TemporaryDirectory(prefix="arche_audio_") as tmp:
            if avisar:
                avisar("No tiene subtítulos: bajo solo el audio para escucharlo...")
            try:
                ruta = bajar_audio(url, tmp)
            except ErrorFuente:
                raise
            except Exception as e:
                raise ErrorFuente(f"no pude bajar el audio ({str(e)[:160]})")
            texto, idioma, _ = transcribir(ruta, avisar, meta.get("duracion", 0))
        como = "audio transcrito en tu PC"
    if not texto.strip():
        raise ErrorFuente("el video no tiene voz que pueda entender (¿es solo música?)")
    meta = meta or {}
    extra = {k: meta[k] for k in ("descripcion", "capitulos", "vistas", "me_gusta", "fecha", "plataforma", "etiquetas")
             if meta.get(k)}
    return _contenido("video", meta.get("titulo") or f"Video {vid or ''}", url, texto, con_tiempos=True,
                      autor=meta.get("autor"), duracion=meta.get("duracion"), como=como, idioma=idioma, **extra)


# ------------------------------------------------------------------
# Videos y audios de tu PC
# ------------------------------------------------------------------

def ritmo_visual(ruta, max_muestras=1800):
    """Mira el video a ~2 cuadros por segundo y cuenta los cortes de escena. {} si no se puede."""
    try:
        import cv2
        import numpy as np
    except Exception:
        return {}
    cap = cv2.VideoCapture(ruta)
    if not cap.isOpened():
        return {}
    fps = cap.get(cv2.CAP_PROP_FPS) or 30
    cuadros = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
    ancho, alto = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)), int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    duracion = cuadros / fps if fps else 0
    salto = max(1, int(fps / 2))
    if duracion and duracion * 2 > max_muestras:          # videos largos: muestras repartidas
        salto = max(1, int(cuadros / max_muestras))
    anterior, cortes, momentos, i, brillo = None, 0, [], 0, []
    while True:
        if not cap.grab():
            break
        if i % salto == 0:
            ok, cuadro = cap.retrieve()
            if not ok:
                break
            chico = cv2.resize(cuadro, (64, 36))
            hsv = cv2.cvtColor(chico, cv2.COLOR_BGR2HSV)
            hist = cv2.calcHist([hsv], [0, 1], None, [16, 8], [0, 180, 0, 256])
            cv2.normalize(hist, hist)
            brillo.append(float(np.mean(hsv[:, :, 2])))
            if anterior is not None and cv2.compareHist(anterior, hist, cv2.HISTCMP_BHATTACHARYYA) > 0.45:
                cortes += 1
                if len(momentos) < 40:
                    momentos.append(mmss(i / fps))
            anterior = hist
        i += 1
    cap.release()
    minutos = max(duracion / 60, 1 / 60)
    return {"duracion": duracion, "resolucion": f"{ancho}x{alto}", "vertical": alto > ancho,
            "cortes": cortes, "cortes_por_minuto": round(cortes / minutos, 1), "momentos_de_corte": momentos,
            "brillo_medio": round(sum(brillo) / len(brillo)) if brillo else None}


def desde_archivo_media(ruta, avisar=None):
    ext = os.path.splitext(ruta)[1].lower()
    es_video = ext in EXT_VIDEO
    ritmo = {}
    if es_video:
        if avisar:
            avisar("Mirando el video (ritmo de edición, formato)...")
        ritmo = ritmo_visual(ruta)
    texto, idioma, duracion = transcribir(ruta, avisar, ritmo.get("duracion", 0))
    if not texto.strip() and not ritmo:
        raise ErrorFuente("no encontré voz en ese archivo (¿es solo música o está dañado?)")
    extra = {"ritmo": ritmo} if ritmo else {}
    titulo = os.path.splitext(os.path.basename(ruta))[0].replace("_", " ")
    return _contenido("video" if es_video else "audio", titulo, ruta, texto or "(sin voz)", con_tiempos=True,
                      duracion=duracion, como="transcrito en tu PC", idioma=idioma, **extra)


# ------------------------------------------------------------------
# Páginas web y documentos
# ------------------------------------------------------------------

_NAVEGADOR = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36"


def _descargar(url):
    """(tipo_de_contenido, bytes). Pasa por el escudo (bloquea direcciones internas).
    Primero se presenta como navegador; si el sitio lo rechaza (403/429, p. ej. Wikipedia), como Arché."""
    import urllib.error
    from core import web
    ultimo = None
    for agente in (_NAVEGADOR, web.USER_AGENT):
        req = urllib.request.Request(url, headers={"User-Agent": agente,
                                                   "Accept-Language": "es-419,es;q=0.9,en;q=0.6"})
        try:
            with web._abrir(req, 20) as r:
                tipo = (r.headers.get("Content-Type") or "").lower()
                datos = r.read(MAX_DESCARGA + 1)
            break
        except urllib.error.HTTPError as e:
            ultimo = e
            if e.code not in (403, 429, 406):
                raise
    else:
        raise ultimo
    if len(datos) > MAX_DESCARGA:
        raise ErrorFuente("ese archivo es demasiado grande (más de 40 MB)")
    return tipo, datos


def _limpiar(fragmento):
    import html as _html
    t = re.sub(r"(?is)<br\s*/?>", "\n", fragmento or "")
    t = re.sub(r"<[^>]+>", " ", t)
    return " ".join(_html.unescape(t).split())


def _meta(pagina, *nombres):
    for n in nombres:
        m = re.search(r'(?is)<meta[^>]+(?:name|property)\s*=\s*["\']' + re.escape(n) +
                      r'["\'][^>]*content\s*=\s*["\']([^"\']*)', pagina)
        if not m:
            m = re.search(r'(?is)<meta[^>]+content\s*=\s*["\']([^"\']*)["\'][^>]*(?:name|property)\s*=\s*["\']' +
                          re.escape(n) + '["\']', pagina)
        if m and m.group(1).strip():
            return _limpiar(m.group(1))
    return ""


_R_SECCION_RUIDO = re.compile(
    r"^\s*(?:referencias?|bibliograf[ií]a|notas(?:\s+y\s+referencias)?|enlaces\s+externos|v[eé]ase\s+tambi[eé]n|"
    r"fuentes|lecturas?\s+adicionales|para\s+saber\s+m[aá]s|art[ií]culos\s+relacionados|comentarios|"
    r"references?|bibliography|notes|external\s+links|see\s+also|further\s+reading|sources|related\s+(?:posts|articles)|"
    r"comments?|newsletter|suscr[ií]bete.*|share\s+this.*|compartir)\s*(?:\[editar\])?\s*$", re.I)


def texto_de_html(pagina):
    """(título, autor, descripción, texto). Se queda con el artículo: títulos y párrafos con sustancia."""
    titulo = _meta(pagina, "og:title", "twitter:title")
    if not titulo:
        m = re.search(r"(?is)<title[^>]*>(.*?)</title>", pagina)
        titulo = _limpiar(m.group(1)) if m else ""
    autor = _meta(pagina, "author", "article:author", "og:site_name")
    descripcion = _meta(pagina, "description", "og:description", "twitter:description")
    limpio = re.sub(r"(?is)<(script|style|noscript|nav|header|footer|aside|form|svg|iframe|button|select)[^>]*>.*?</\1>",
                    " ", pagina)
    limpio = re.sub(r"(?is)<!--.*?-->", " ", limpio)
    cuerpo = re.search(r"(?is)<(article|main)[^>]*>(.*)</\1>", limpio)
    zona = cuerpo.group(2) if cuerpo and len(_limpiar(cuerpo.group(2))) > 600 else limpio
    lineas, vistas, nivel_fin = [], set(), None
    for etiqueta, contenido in re.findall(r"(?is)<(h[1-4]|p|li|blockquote|pre|td)[^>]*>(.*?)</\1>", zona):
        t = _limpiar(contenido)
        clave = t.lower()[:120]
        es_titulo = etiqueta.lower().startswith("h")
        # «Referencias», «Bibliografía», «Enlaces externos»...: ruido para el análisis, se salta la sección
        if es_titulo:
            if nivel_fin is not None and etiqueta.lower() <= nivel_fin:
                nivel_fin = None
            if _R_SECCION_RUIDO.match(t):
                nivel_fin = etiqueta.lower()
                continue
        if nivel_fin is not None or t.startswith(("↑", "^ ")):
            continue
        if clave in vistas:
            continue
        if es_titulo and 3 <= len(t) <= 160:
            lineas.append(f"\n## {t}")
            vistas.add(clave)
        elif len(t) > 40 or (etiqueta.lower() == "li" and len(t) > 15):
            lineas.append(("• " if etiqueta.lower() == "li" else "") + t)
            vistas.add(clave)
    texto = "\n".join(lineas).strip()
    if len(texto) < 300:
        texto = _limpiar(limpio)
    return titulo, autor, descripcion, texto


def texto_de_pdf(datos=None, ruta=None):
    import fitz
    doc = fitz.open(stream=datos, filetype="pdf") if datos is not None else fitz.open(ruta)
    try:
        titulo = (doc.metadata or {}).get("title") or ""
        autor = (doc.metadata or {}).get("author") or ""
        partes = []
        for n, pagina in enumerate(doc, 1):
            t = pagina.get_text().strip()
            if t:
                partes.append(f"[pág {n}]\n{t}")
            if sum(len(p) for p in partes) > MAX_TEXTO:
                break
        return titulo, autor, "\n\n".join(partes), len(doc)
    finally:
        doc.close()


def desde_pagina(url, avisar=None):
    if avisar:
        avisar("Leyendo la página...")
    try:
        tipo, datos = _descargar(url)
    except ErrorFuente:
        raise
    except Exception as e:
        raise ErrorFuente(f"no pude abrir esa página ({str(e)[:160]})")
    if "pdf" in tipo or datos[:5] == b"%PDF-":
        titulo, autor, texto, paginas = texto_de_pdf(datos=datos)
        if not texto.strip():
            raise ErrorFuente("ese PDF es una imagen escaneada (no tiene texto que pueda leer)")
        return _contenido("documento", titulo or os.path.basename(urllib.parse.urlparse(url).path), url, texto,
                          autor=autor, como="PDF con enlace", paginas=paginas)
    m = re.search(r"charset=([\w-]+)", tipo)
    pagina = datos.decode(m.group(1) if m else "utf-8", errors="replace")
    titulo, autor, descripcion, texto = texto_de_html(pagina)
    if len(texto) < 200:
        raise ErrorFuente("esa página casi no tiene texto que pueda leer (puede que se arme con JavaScript "
                          "o pida iniciar sesión)")
    sitio = urllib.parse.urlparse(url).netloc.replace("www.", "")
    return _contenido("pagina", titulo or sitio, url, texto, autor=autor, como="página web",
                      descripcion=descripcion, sitio=sitio)


def desde_documento(ruta):
    ext = os.path.splitext(ruta)[1].lower()
    titulo = os.path.splitext(os.path.basename(ruta))[0].replace("_", " ")
    if ext == ".pdf":
        t, autor, texto, paginas = texto_de_pdf(ruta=ruta)
        if not texto.strip():
            raise ErrorFuente("ese PDF es una imagen escaneada (no tiene texto que pueda leer)")
        return _contenido("documento", t or titulo, ruta, texto, autor=autor, como="PDF", paginas=paginas)
    if ext == ".docx":
        import docx
        d = docx.Document(ruta)
        partes = []
        for p in d.paragraphs:
            if p.text.strip():
                estilo = (p.style.name or "").lower() if p.style is not None else ""
                partes.append(("\n## " if estilo.startswith(("heading", "título", "titulo")) else "") + p.text.strip())
        for tabla in d.tables:
            for fila in tabla.rows:
                partes.append(" | ".join(c.text.strip() for c in fila.cells))
        return _contenido("documento", d.core_properties.title or titulo, ruta, "\n".join(partes),
                          autor=d.core_properties.author, como="Word")
    with open(ruta, "r", encoding="utf-8", errors="replace") as f:
        crudo = f.read(MAX_TEXTO * 2)
    if ext in (".html", ".htm"):
        t, autor, descripcion, texto = texto_de_html(crudo)
        return _contenido("pagina", t or titulo, ruta, texto, autor=autor, como="página guardada")
    if ext in (".srt", ".vtt"):          # subtítulos: se conservan los tiempos
        trozos = []
        for bloque in re.split(r"\n\s*\n", crudo):
            m = re.search(r"(\d+):(\d+):(\d+)[,.]\d+\s*-->", bloque)
            if m:
                inicio = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + int(m.group(3))
                texto = " ".join(l for l in bloque.splitlines()[1:] if "-->" not in l and not l.strip().isdigit())
                trozos.append((inicio, re.sub(r"<[^>]+>", "", texto)))
        return _contenido("video", titulo, ruta, _con_marcas(trozos), con_tiempos=True, como="subtítulos")
    return _contenido("documento", titulo, ruta, crudo, como=ext.lstrip(".") or "texto")


# ------------------------------------------------------------------
# La puerta de entrada
# ------------------------------------------------------------------

def es_enlace_de_video(url):
    if id_youtube(url):
        return True
    host = urllib.parse.urlparse(url).netloc.lower()
    return any(s in host for s in ("tiktok.com", "instagram.com", "vimeo.com", "twitch.tv", "dailymotion.com",
                                   "facebook.com", "fb.watch", "x.com", "twitter.com", "kick.com", "rumble.com",
                                   "bilibili.com", "streamable.com", "loom.com", "soundcloud.com", "spotify.com/episode"))


def obtener(objetivo, avisar=None):
    """`objetivo`: un enlace o una ruta. Devuelve el contenido (dict) o lanza ErrorFuente."""
    if re.match(r"https?://", objetivo or "", re.I):
        ruta_url = urllib.parse.urlparse(objetivo).path.lower()
        if os.path.splitext(ruta_url)[1] in EXT_VIDEO | EXT_AUDIO or es_enlace_de_video(objetivo):
            return desde_video_enlace(objetivo, avisar)
        return desde_pagina(objetivo, avisar)
    if not os.path.isfile(objetivo or ""):
        raise ErrorFuente("no encuentro ese archivo")
    ext = os.path.splitext(objetivo)[1].lower()
    if ext in EXT_VIDEO | EXT_AUDIO:
        return desde_archivo_media(objetivo, avisar)
    if ext in EXT_DOC:
        if avisar:
            avisar("Leyendo el documento...")
        return desde_documento(objetivo)
    raise ErrorFuente(f"no sé leer archivos «{ext}» (sí: videos, audios, PDF, Word, txt, páginas guardadas)")
