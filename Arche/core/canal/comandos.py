"""Órdenes en lenguaje natural para el canal. Sirve para el chat y para la voz.

    manejar("temas para el canal")  ->  texto de respuesta, o None si no es una orden del canal.

Lo largo (producir un video) corre en segundo plano y avisa por `avisar` cuando termina.
"""
import re
import threading

from . import borrador, config, groq, temas
from .util import sin_tildes

_ultimos_temas = []
_ocupado = threading.Lock()


def _linea_estado(e):
    marca = {"borrador": "BORRADOR", "aprobado": "APROBADO", "rechazado": "rechazado",
             "produciendo": "produciendo…", "error": "ERROR"}.get(e["estado"], e["estado"])
    return "%s · %s · %s" % (e["id"].split("-")[0], marca, e["tema"][:70])


def _resumen_revision(e):
    g, inf = e["guion"], e.get("verificacion", {})
    ok = "comprobación automática limpia" if inf.get("ok") else "⚠ " + (inf.get("motivo") or "hay puntos sin respaldo")
    return ("Video %s listo como borrador (%.0f s). %s.\n"
            "Gancho: %s\nÚsalo: %s\nRevisa a fondo: %s\n"
            "Ábrelo en %s y comprueba cada cifra con su fuente." % (
                e["id"].split("-")[0], e.get("duracion", 0), ok, g["gancho"], g["usalo"],
                (config.VIDEOS / e["id"] / "REVISION.md"), (config.VIDEOS / e["id"] / "video.mp4")))


def _segundo_plano(fn, avisar, inicio, ok_msg=None):
    if not _ocupado.acquire(blocking=False):
        return "Ya estoy armando un video; te aviso cuando termine y empiezo el siguiente."

    def trabajo():
        try:
            res = fn()
            avisar(ok_msg(res) if ok_msg else str(res))
        except groq.ErrorGroq as e:
            avisar("No pude terminar el video: %s" % e)
        except Exception as e:
            avisar("El video se detuvo con un error: %s" % e)
        finally:
            _ocupado.release()

    threading.Thread(target=trabajo, daemon=True).start()
    return inicio


def manejar(texto, avisar=print, segundo_plano=True):
    orig = texto.strip()
    t = sin_tildes(orig).lower()
    t = re.sub(r"\s+", " ", t).strip()
    if not t:
        return None

    # --- temas ---
    if re.search(r"^(canal|serie)\s*[:,-]?\s*(temas|ideas)|\btemas para el canal\b|\bque temas (hay|tienes) para el canal", t):
        global _ultimos_temas
        _ultimos_temas = temas.proponer(6)
        if not _ultimos_temas:
            return "No tengo temas nuevos ahora. Pega comentarios con «comentarios: …» o dime un tema."
        filas = ["%d. %s  [%s · %s · %s]" % (x["n"], x["tema"], x["categoria"], x["alcance"], x["origen"]) for x in _ultimos_temas]
        return "Temas para el canal:\n" + "\n".join(filas) + "\nDi «produce el tema 2» o «produce un video sobre …»."

    # --- producir ---
    m = re.search(r"\b(produce|producir|haz|crea|genera|arma)\b (?:el |un |otro )?(?:tema|video|short)(?: numero| n)?(?:\s*(\d+))?(?:\s+(?:de la|del|de|sobre|acerca de)\b)?\s*[:,-]?\s*(.*)$", t)
    if m and re.search(r"canal|video|short|tema", t):
        n_ref, resto_n = m.group(2), m.group(3)
        resto = orig[len(orig) - len(resto_n):] if resto_n else ""
        url = re.search(r"https?://\S+", resto)
        fuente_url = url.group(0) if url else None
        if url:
            resto = (resto[:url.start()] + resto[url.end():]).replace("con fuente", "").strip(" ,:-")
        toque = ""
        mt = re.search(r"(?:y )?con (?:mi )?toque\s*[:,-]?\s*(.+)$", resto, re.I)
        if mt:
            toque, resto = mt.group(1).strip(), resto[:mt.start()].strip(" ,:-")
        cat, alc = None, "Global"
        if n_ref and not resto:
            idx = int(n_ref) - 1
            if not (0 <= idx < len(_ultimos_temas)):
                return "No tengo el tema %s en la lista. Di «temas para el canal» primero." % n_ref
            x = _ultimos_temas[idx]
            resto, cat, alc = x["tema"], x["categoria"], x["alcance"]
        if len(resto) < 6:
            return "¿De qué tema? Di «temas para el canal» o «produce un video sobre …»."
        if not groq.disponible():
            return "Falta la clave de Groq (variable GROQ_API_KEY o el archivo %s)." % config.CLAVE_GROQ

        def hacer():
            return borrador.producir(resto, cat, alc, fuente_url, toque, progreso=lambda m_: None)
        inicio = "Daniel, empiezo el video sobre «%s». Tarda unos minutos; puedes seguir usando el PC y te aviso." % resto
        if not segundo_plano:
            return _resumen_revision(hacer())
        return _segundo_plano(hacer, avisar, inicio, _resumen_revision)

    # --- comentarios ---
    m = re.search(r"^(?:canal\s*[:,-]?\s*)?comentarios\s*:\s*(.+)$", t, re.S)
    if m:
        cuerpo = orig[orig.lower().find(":") + 1:] if ":" in orig else ""
        n = temas.guardar_comentarios(cuerpo)
        return "Guardé %d comentarios. Los uso la próxima vez que pida «temas para el canal»." % n
    if re.search(r"importa(r)? (los )?comentarios de youtube", t):
        n, err = temas.importar_youtube()
        return err or "Importé %d comentarios de YouTube." % n

    # --- lista / estado ---
    if re.search(r"\b(borradores|videos) del canal\b|\bestado del canal\b|\bcanal\s*[:,-]?\s*(estado|lista)\b", t):
        todos = borrador.listar()
        if not todos:
            return "Todavía no hay videos del canal."
        return "Videos del canal:\n" + "\n".join(_linea_estado(e) for e in todos[-12:])

    # --- revisar ---
    m = re.search(r"\b(?:revisa|muestrame|abre)\b (?:el )?(?:video|borrador) (\d+)", t)
    if m:
        vid = borrador.resolver_id(m.group(1))
        if not vid:
            return "No encuentro el video %s." % m.group(1)
        return _resumen_revision(borrador.leer(vid))

    # --- toque / edición ---
    m = re.search(r"\btoque (?:del |al |para el )?video (\d+)\s*:\s*(.+)$", t, re.S)
    if m:
        vid = borrador.resolver_id(m.group(1))
        if not vid:
            return "No encuentro el video %s." % m.group(1)
        frase = orig[len(orig) - len(m.group(2)):].strip()
        if not segundo_plano:
            return _resumen_revision(borrador.rehacer(vid, toque=frase))
        return _segundo_plano(lambda: borrador.rehacer(vid, toque=frase), avisar,
                              "Listo, reescribo el video %s con tu toque y lo vuelvo a montar." % m.group(1), _resumen_revision)
    m = re.search(r"\bedita (?:el )?video (\d+) (gancho|dato|usalo|cierre)\s*:\s*(.+)$", t, re.S)
    if m:
        vid = borrador.resolver_id(m.group(1))
        if not vid:
            return "No encuentro el video %s." % m.group(1)
        nuevo = orig[len(orig) - len(m.group(3)):].strip()
        sec = m.group(2)
        if not segundo_plano:
            return _resumen_revision(borrador.rehacer(vid, ediciones={sec: nuevo}))
        return _segundo_plano(lambda: borrador.rehacer(vid, ediciones={sec: nuevo}), avisar,
                              "Cambio el %s del video %s y lo vuelvo a montar." % (sec, m.group(1)), _resumen_revision)

    # --- aprobar (dos pasos) ---
    m = re.search(r"\bconfirmo los datos (?:del )?video (\d+)(.*)$", t)
    if m:
        vid = borrador.resolver_id(m.group(1))
        if not vid:
            return "No encuentro el video %s." % m.group(1)
        extra = m.group(2)
        return borrador.aprobar(vid, True, "sin verificar" in extra, "sin toque" in extra)["mensaje"]
    m = re.search(r"\baprueba (?:el )?video (\d+)", t)
    if m:
        vid = borrador.resolver_id(m.group(1))
        if not vid:
            return "No encuentro el video %s." % m.group(1)
        return borrador.aprobar(vid, False, False, False)["mensaje"]

    m = re.search(r"\b(?:rechaza|descarta) (?:el )?video (\d+)\s*:?\s*(.*)$", t)
    if m:
        vid = borrador.resolver_id(m.group(1))
        if not vid:
            return "No encuentro el video %s." % m.group(1)
        return borrador.rechazar(vid, m.group(2))["mensaje"]
    return _estadisticas(orig, t, avisar)


# ---- estadísticas de YouTube (core/canal/estadisticas.py) ------------------------------------------------------------
_vigilancia_revisada = False


def _fondo(fn, avisar, inicio):
    def trabajo():
        try:
            avisar(fn())
        except Exception as e:                       # noqa: BLE001  (se le cuenta a Daniel, no se pierde)
            avisar("No pude terminar el análisis del canal: %s" % e)
    threading.Thread(target=trabajo, daemon=True).start()
    return inicio


def _estadisticas(orig, t, avisar):
    from . import estadisticas as E
    from . import youtube_datos as Y
    global _vigilancia_revisada
    if not _vigilancia_revisada:
        _vigilancia_revisada = True
        try:
            E.asegurar_vigilancia(avisar)
        except Exception:
            pass
    canal = r"(?:mi |el |del |de mi |tu )?canal(?: de youtube)?"
    t = t.replace("¿", "").replace("¡", "").strip()
    try:
        m = re.search(r"\b(?:mi canal(?: de youtube)? es|conecta(?:r)? mi canal|mi canal:)\s*(.+)$", orig, re.I)
        if m:
            ref = Y.guardar_canal(m.group(1))
            if not Y.clave():
                return ("Anoté tu canal (%s). Falta la clave de la API de YouTube: guárdala en la variable YOUTUBE_API_KEY "
                        "o en %s (ver LEEME_CANAL, «Estadísticas del canal»)." % (ref, config.CLAVE_YOUTUBE))
            cid = Y.resolver_canal(ref)
            Y.guardar_canal(cid)
            return "Listo, ya sé cuál es tu canal (%s). Di «noticias del canal» o «estadísticas del canal»." % cid
        if re.search(r"\bdesconecta(r)? (youtube )?analytics\b", t):
            Y.desconectar_analytics()
            return "Quité el permiso de YouTube Analytics de Arché."
        if re.search(r"\bconecta(r)? (youtube )?analytics\b|\bconecta(r)? las estadisticas completas\b", t):
            if not Y._cliente():
                return ("Para conectar YouTube Analytics falta el archivo %s (ver LEEME_CANAL, «Estadísticas completas»)." % Y.CLIENTE_OAUTH)
            return _fondo(lambda: Y.conectar_analytics() and "Conectado: ya puedo leer retención, suscriptores por video y tu público.",
                          avisar, "Te abro el navegador: entra con la cuenta del canal y acepta el permiso de solo lectura.")
        if re.search(r"\bdeja de vigilar\b|\bno vigiles\b|\bapaga la vigilancia\b", t) and "canal" in t:
            return E.vigilar(avisar, False)
        if re.search(r"\b(vigila|vigilar|monitorea|cuida)\b.*\bcanal\b", t):
            if not (Y.clave() and Y.canal_guardado()):
                return "Primero necesito tu canal y la clave de la API de YouTube (ver LEEME_CANAL, «Estadísticas del canal»)."
            return E.vigilar(avisar, True)
        m = re.search(r"\bque (?:significa|es|quiere decir)\s+(?:el |la |los |las |una |un )?(.+?)\??$", t)
        if m:
            g = E.glosario(m.group(1))
            if g and len(m.group(1)) <= 40:
                return g
        if re.search(r"\b(noticias|novedades|que hay de nuevo|que ha pasado|que paso)\b.*" + canal, t) or \
                re.search(r"\bponme al dia (con|del) (mi |el )?canal\b", t):
            return E.noticias()
        if re.search(r"\binforme (?:completo )?" + r"(?:del |de mi )?canal\b|\breporte del canal\b", t):
            return _fondo(lambda: "Informe listo: %s" % E.informe(), avisar,
                          "Armo el informe completo del canal; tarda un minuto y te aviso.")
        if re.search(r"\bmis (\d+ )?mejores videos\b|\b(ranking|mejores videos|top videos)\b.*\bcanal\b", t):
            return E.ranking()
        if re.search(r"\bmis (\d+ )?peores videos\b|\bpeores videos\b.*\bcanal\b|\bmis videos (que )?(fallaron|flojos|no funcionaron)\b", t):
            return E.ranking(peores=True)
        m = re.search(r"\b(?:como le (?:fue|va) (?:a|al)|como va|estadisticas de(?:l)?|ficha del?)\s+(?:mi |el )?(?:ultimo )?video\s*(?:numero |n )?(.*)$", t)
        if m and not re.search(r"\b(produce|edita|toque|rechaza|aprueba|revisa)\b", t):
            ref = m.group(1).strip(" «»\"'?:")
            if re.search(r"\bultimo video\b", t) and not ref:
                ref = "ultimo"
            if not ref:
                return "¿Qué video? Di «ranking del canal» y luego «cómo le fue al video 2», o parte de su título."
            return E.video(ref)
        if re.search(r"^que (me )?(funciono|funciona)( en (mi|el) canal| mejor)?\??$|\bque (me )?(funciono|funciona)\b.*\bcanal\b|"
                     r"\bque le gusta a (mi|la) (publico|gente|audiencia)\b|\bque ideas tuvieron mas publico\b|"
                     r"\bpatrones del canal\b|\banaliza (mi |el )?canal\b", t):
            return E.que_funciono()
        if re.search(r"\b(quien me ve|quienes me ven|mi publico|mi audiencia|de donde (llega|viene) (la gente|mi publico))\b", t):
            return E.publico()
        if re.search(r"\bque (dice|opina) la gente( de mis videos| del canal| en (mi|el) canal| de mi canal)?\??$|"
                     r"\bcomentarios (del|de mi) canal\b|\bque comentan (en )?(mis videos|mi canal)\b", t):
            return E.gente()
        if re.search(r"\bideas ganadoras\b|\bque video (hago|subo|deberia hacer)\b|\bideas (para el|del) canal segun\b|\bque hago (despues|ahora) en (el|mi) canal\b", t):
            return _fondo(E.ideas, avisar, "Busco ideas parecidas a tus videos que mejor funcionaron…")
        if re.search(r"\b(estadisticas|metricas|numeros|como va|como esta|resumen)\b.*" + canal, t):
            return E.resumen()
    except Y.ErrorYouTube as e:
        return str(e)
    return None
