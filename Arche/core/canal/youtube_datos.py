"""Lectura de TU canal de YouTube (solo lectura: Arché nunca publica, edita ni responde nada).

Dos niveles:
  1. PÚBLICO (clave de API de YouTube Data v3): vistas, me gusta, comentarios, duración, fecha, suscriptores
     del canal y los comentarios de la gente.
  2. COMPLETO (opcional, YouTube Analytics con tu cuenta de Google, una sola vez): retención (cuánto del video
     ven), minutos vistos, suscriptores ganados por video, compartidos, de dónde llega la gente, países,
     edades y sexo del público.

Sin librerías nuevas: solo `requests` (ya la usa el canal).
"""
import base64
import datetime
import hashlib
import http.server
import os
import re
import secrets
import threading
import time
import urllib.parse
import webbrowser

from . import config
from .util import escribir_json, leer_json

API = "https://www.googleapis.com/youtube/v3/"
API_ANALYTICS = "https://youtubeanalytics.googleapis.com/v2/reports"
OAUTH_AUTH = "https://accounts.google.com/o/oauth2/v2/auth"
OAUTH_TOKEN = "https://oauth2.googleapis.com/token"
ALCANCES = "https://www.googleapis.com/auth/yt-analytics.readonly https://www.googleapis.com/auth/youtube.readonly"

CARPETA = config.BASE / "estadisticas"
INSTANTANEAS = CARPETA / "instantaneas"
CLIENTE_OAUTH = config.BASE / "youtube_oauth_cliente.json"   # lo descargas de Google Cloud (tipo «App de escritorio»)
TOKEN_OAUTH = config.BASE / "youtube_oauth_token.json"       # lo crea Arché al conectar; NO lo compartas
MAX_VIDEOS = 200
MAX_INSTANTANEAS = 120


class ErrorYouTube(Exception):
    pass


# ---- configuración -----------------------------------------------------------------------------------------------
def clave():
    k = os.environ.get("YOUTUBE_API_KEY", "").strip()
    if not k and config.CLAVE_YOUTUBE.exists():
        k = config.CLAVE_YOUTUBE.read_text(encoding="utf-8").strip()
    return k


def canal_guardado():
    return config.CANAL_YOUTUBE.read_text(encoding="utf-8").strip() if config.CANAL_YOUTUBE.exists() else ""


def guardar_canal(texto):
    """Acepta el ID (UC…), el @usuario o cualquier enlace del canal."""
    texto = (texto or "").strip().strip("<>\"' ")
    if not texto:
        raise ErrorYouTube("No me diste el canal.")
    config.CANAL_YOUTUBE.parent.mkdir(parents=True, exist_ok=True)
    config.CANAL_YOUTUBE.write_text(texto, encoding="utf-8")
    return texto


def analytics_conectado():
    return TOKEN_OAUTH.exists() and bool((leer_json(TOKEN_OAUTH, {}) or {}).get("refresh_token"))


def _get(url, params, token=None, timeout=25):
    import requests
    cab = {"Authorization": "Bearer " + token} if token else {}
    try:
        r = requests.get(url, params=params, headers=cab, timeout=timeout)
    except requests.RequestException as e:
        raise ErrorYouTube("Sin conexión con YouTube (%s)." % str(e)[:120])
    if r.status_code == 200:
        return r.json()
    try:
        err = r.json().get("error", {})
        motivo = (err.get("errors") or [{}])[0].get("reason", "") or err.get("status", "")
        msg = err.get("message", "")
    except ValueError:
        motivo, msg = "", r.text[:150]
    if r.status_code == 403 and "quota" in (motivo + msg).lower():
        raise ErrorYouTube("Se acabó la cuota diaria de la API de YouTube. Vuelve a intentar mañana.")
    if r.status_code in (400, 403) and "key" in (motivo + msg).lower():
        raise ErrorYouTube("YouTube rechazó la clave de API (%s). Revisa que esté completa y que la API "
                           "«YouTube Data API v3» esté activada en tu proyecto." % (motivo or r.status_code))
    raise ErrorYouTube("YouTube respondió %s: %s %s" % (r.status_code, motivo, re.sub(r"<[^>]+>", "", msg)[:160]))


def _pub(endpoint, **params):
    params["key"] = clave()
    return _get(API + endpoint, params)


# ---- identificar el canal ----------------------------------------------------------------------------------------
def resolver_canal(texto):
    """Devuelve el ID UC… a partir de un ID, @usuario o enlace."""
    t = (texto or "").strip()
    m = re.search(r"(UC[0-9A-Za-z_-]{22})", t)
    if m:
        return m.group(1)
    m = re.search(r"@([0-9A-Za-z_.\-]{3,})", t)
    if m:
        r = _pub("channels", part="id", forHandle="@" + m.group(1))
        if r.get("items"):
            return r["items"][0]["id"]
        raise ErrorYouTube("No encontré el canal @%s." % m.group(1))
    m = re.search(r"youtube\.com/(?:user|c)/([^/?#\s]+)", t)
    nombre = m.group(1) if m else t
    r = _pub("channels", part="id", forUsername=nombre)
    if r.get("items"):
        return r["items"][0]["id"]
    r = _pub("search", part="snippet", q=nombre, type="channel", maxResults=1)
    if r.get("items"):
        return r["items"][0]["snippet"]["channelId"]
    raise ErrorYouTube("No pude identificar el canal «%s». Dame el enlace o el @usuario." % t[:60])


def duracion_seg(iso):
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", iso or "")
    if not m:
        return 0
    d, h, mi, s = (int(x or 0) for x in m.groups())
    return d * 86400 + h * 3600 + mi * 60 + s


# ---- descarga pública ----------------------------------------------------------------------------------------------
def _datos_publicos(canal_id, max_videos=MAX_VIDEOS):
    r = _pub("channels", part="snippet,statistics,contentDetails", id=canal_id)
    if not r.get("items"):
        raise ErrorYouTube("YouTube no devolvió el canal %s." % canal_id)
    c = r["items"][0]
    st = c.get("statistics", {})
    canal = {"id": canal_id, "nombre": c["snippet"].get("title", ""), "creado": c["snippet"].get("publishedAt", ""),
             "suscriptores": int(st.get("subscriberCount", 0) or 0),
             "suscriptores_ocultos": bool(st.get("hiddenSubscriberCount")),
             "vistas": int(st.get("viewCount", 0) or 0), "num_videos": int(st.get("videoCount", 0) or 0)}
    subidas = c.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    ids, pagina = [], None
    while subidas and len(ids) < max_videos:
        p = dict(part="contentDetails", playlistId=subidas, maxResults=50)
        if pagina:
            p["pageToken"] = pagina
        r = _pub("playlistItems", **p)
        ids += [it["contentDetails"]["videoId"] for it in r.get("items", [])]
        pagina = r.get("nextPageToken")
        if not pagina:
            break
    videos = []
    for i in range(0, len(ids[:max_videos]), 50):
        r = _pub("videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]), maxResults=50)
        for v in r.get("items", []):
            sn, st, cd = v.get("snippet", {}), v.get("statistics", {}), v.get("contentDetails", {})
            videos.append({
                "id": v["id"], "titulo": sn.get("title", ""), "publicado": sn.get("publishedAt", ""),
                "descripcion": (sn.get("description") or "")[:600], "etiquetas": (sn.get("tags") or [])[:20],
                "duracion": duracion_seg(cd.get("duration")),
                "vistas": int(st.get("viewCount", 0) or 0), "likes": int(st.get("likeCount", 0) or 0),
                "comentarios": int(st.get("commentCount", 0) or 0),
                "en_vivo": sn.get("liveBroadcastContent", "none") != "none"})
    return canal, videos


def comentarios_recientes(canal_id, videos, max_videos=10, por_video=40):
    """Comentarios principales de los videos más recientes, con si el canal ya respondió."""
    salida = []
    recientes = sorted(videos, key=lambda v: v.get("publicado", ""), reverse=True)[:max_videos]
    for v in recientes:
        if not v.get("comentarios"):
            continue
        try:
            r = _pub("commentThreads", part="snippet,replies", videoId=v["id"], maxResults=por_video,
                     order="relevance", textFormat="plainText")
        except ErrorYouTube as e:
            if "desactivad" in str(e).lower() or "disabled" in str(e).lower():
                continue
            raise
        for t in r.get("items", []):
            top = t["snippet"]["topLevelComment"]["snippet"]
            respuestas = (t.get("replies") or {}).get("comments", [])
            respondio = any(x["snippet"].get("authorChannelId", {}).get("value") == canal_id for x in respuestas)
            if top.get("authorChannelId", {}).get("value") == canal_id:
                continue                                           # tus propios comentarios no cuentan
            salida.append({"video": v["id"], "video_titulo": v["titulo"], "autor": top.get("authorDisplayName", "")[:40],
                           "texto": (top.get("textDisplay") or "")[:500], "likes": int(top.get("likeCount", 0) or 0),
                           "fecha": top.get("publishedAt", ""), "respuestas": int(t["snippet"].get("totalReplyCount", 0)),
                           "respondido": respondio})
    return salida


# ---- YouTube Analytics (opcional) ------------------------------------------------------------------------------------
def _cliente():
    d = leer_json(CLIENTE_OAUTH, None)
    if not isinstance(d, dict):
        return None
    d = d.get("installed") or d.get("web") or d
    if d.get("client_id") and d.get("client_secret"):
        return d
    return None


def conectar_analytics(abrir=webbrowser.open, espera=240):
    """Abre el navegador para que autorices (solo lectura). Guarda el permiso en TOKEN_OAUTH."""
    import requests
    cli = _cliente()
    if not cli:
        raise ErrorYouTube("Falta el archivo %s (ver LEEME_CANAL, «Estadísticas completas»)." % CLIENTE_OAUTH)
    verificador = secrets.token_urlsafe(64)
    reto = base64.urlsafe_b64encode(hashlib.sha256(verificador.encode()).digest()).decode().rstrip("=")
    estado = secrets.token_urlsafe(16)
    recibido = {}

    class Manejador(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            if q.get("state", [""])[0] == estado:
                recibido.update({k: v[0] for k, v in q.items()})
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            ok = "code" in recibido
            self.wfile.write(("<h2>%s</h2><p>Puedes cerrar esta pestaña y volver con Arché.</p>" % (
                "Listo: Arché ya puede leer tus estadísticas." if ok else "No se completó el permiso.")).encode("utf-8"))

        def log_message(self, *a):
            pass

    srv = http.server.HTTPServer(("127.0.0.1", 0), Manejador)
    redirect = "http://127.0.0.1:%d" % srv.server_address[1]
    url = OAUTH_AUTH + "?" + urllib.parse.urlencode({
        "client_id": cli["client_id"], "redirect_uri": redirect, "response_type": "code", "scope": ALCANCES,
        "access_type": "offline", "prompt": "consent", "state": estado,
        "code_challenge": reto, "code_challenge_method": "S256"})
    hilo = threading.Thread(target=lambda: [srv.handle_request() for _ in range(3) if "code" not in recibido], daemon=True)
    srv.timeout = espera
    hilo.start()
    abrir(url)
    hilo.join(espera + 5)
    srv.server_close()
    if "code" not in recibido:
        raise ErrorYouTube("No llegó el permiso de Google (%s)." % recibido.get("error", "tiempo agotado"))
    r = requests.post(OAUTH_TOKEN, data={"code": recibido["code"], "client_id": cli["client_id"],
                                         "client_secret": cli["client_secret"], "redirect_uri": redirect,
                                         "grant_type": "authorization_code", "code_verifier": verificador}, timeout=25)
    if r.status_code != 200:
        raise ErrorYouTube("Google no entregó el permiso: %s" % r.text[:200])
    tok = r.json()
    tok["vence"] = time.time() + int(tok.get("expires_in", 3600)) - 60
    escribir_json(TOKEN_OAUTH, tok)
    return True


def desconectar_analytics():
    if TOKEN_OAUTH.exists():
        TOKEN_OAUTH.unlink()


def _token():
    import requests
    tok = leer_json(TOKEN_OAUTH, None)
    if not tok or not tok.get("refresh_token"):
        return None
    if tok.get("vence", 0) > time.time() and tok.get("access_token"):
        return tok["access_token"]
    cli = _cliente()
    if not cli:
        return None
    r = requests.post(OAUTH_TOKEN, data={"client_id": cli["client_id"], "client_secret": cli["client_secret"],
                                         "refresh_token": tok["refresh_token"], "grant_type": "refresh_token"}, timeout=25)
    if r.status_code != 200:
        raise ErrorYouTube("El permiso de YouTube Analytics venció o lo quitaste. Di «conecta youtube analytics» otra vez.")
    nuevo = r.json()
    tok.update(access_token=nuevo["access_token"], vence=time.time() + int(nuevo.get("expires_in", 3600)) - 60)
    escribir_json(TOKEN_OAUTH, tok)
    return tok["access_token"]


def _reporte(token, inicio, fin, metricas, dimensiones=None, orden=None, max_filas=None, filtros=None):
    p = {"ids": "channel==MINE", "startDate": inicio, "endDate": fin, "metrics": metricas}
    if dimensiones:
        p["dimensions"] = dimensiones
    if orden:
        p["sort"] = orden
    if max_filas:
        p["maxResults"] = max_filas
    if filtros:
        p["filters"] = filtros
    r = _get(API_ANALYTICS, p, token=token)
    cols = [c["name"] for c in r.get("columnHeaders", [])]
    return [dict(zip(cols, fila)) for fila in r.get("rows", []) or []]


def _datos_analytics(canal):
    """Devuelve un dict con lo que se pudo leer; cada parte falla por separado sin tumbar el resto."""
    token = _token()
    if not token:
        return None
    hoy = datetime.date.today()
    fin = hoy.isoformat()
    inicio_total = (canal.get("creado") or "2005-01-01")[:10]
    hace28 = (hoy - datetime.timedelta(days=28)).isoformat()
    hace56 = (hoy - datetime.timedelta(days=56)).isoformat()
    a, errores = {}, []

    def parte(nombre, fn):
        try:
            a[nombre] = fn()
        except ErrorYouTube as e:
            errores.append("%s: %s" % (nombre, e))

    parte("por_video", lambda: _reporte(token, inicio_total, fin,
          "views,estimatedMinutesWatched,averageViewDuration,averageViewPercentage,subscribersGained,subscribersLost,likes,shares,comments",
          "video", "-views", 200))
    parte("dias", lambda: _reporte(token, hace56, fin, "views,estimatedMinutesWatched,subscribersGained,subscribersLost", "day", "day"))
    parte("fuentes", lambda: _reporte(token, hace28, fin, "views,estimatedMinutesWatched", "insightTrafficSourceType", "-views"))
    parte("paises", lambda: _reporte(token, hace28, fin, "views", "country", "-views", 10))
    parte("edad_sexo", lambda: _reporte(token, hace28, fin, "viewerPercentage", "ageGroup,gender"))
    parte("suscritos", lambda: _reporte(token, hace28, fin, "views,averageViewPercentage", "subscribedStatus"))
    parte("dispositivos", lambda: _reporte(token, hace28, fin, "views", "deviceType", "-views"))
    a["errores"] = errores
    return a


# ---- instantáneas ------------------------------------------------------------------------------------------------------
def instantaneas():
    INSTANTANEAS.mkdir(parents=True, exist_ok=True)
    return sorted(INSTANTANEAS.glob("*.json"))


def ultima(n=1):
    """La instantánea n-ésima desde el final (1 = la más reciente)."""
    lst = instantaneas()
    return leer_json(lst[-n], None) if len(lst) >= n else None


def descargar(forzar=False, con_comentarios=True, max_edad_min=30):
    """Trae todo y guarda una instantánea fechada. Reusa la última si tiene menos de `max_edad_min` minutos."""
    previa = ultima()
    if previa and not forzar:
        try:
            edad = time.time() - datetime.datetime.fromisoformat(previa["fecha"]).timestamp()
            if edad < max_edad_min * 60:
                return previa
        except (KeyError, ValueError):
            pass
    if not clave():
        raise ErrorYouTube("Falta la clave de la API de YouTube (variable YOUTUBE_API_KEY o el archivo %s). "
                           "Ver LEEME_CANAL, «Estadísticas del canal»." % config.CLAVE_YOUTUBE)
    ref = canal_guardado()
    if not ref:
        raise ErrorYouTube("Aún no sé cuál es tu canal. Dime «mi canal es https://youtube.com/@tucanal».")
    canal_id = ref if re.fullmatch(r"UC[0-9A-Za-z_-]{22}", ref) else resolver_canal(ref)
    if canal_id != ref:
        guardar_canal(canal_id)                                   # la próxima vez no gasta cuota resolviéndolo
    canal, videos = _datos_publicos(canal_id)
    foto = {"fecha": datetime.datetime.now().isoformat(timespec="seconds"), "canal": canal, "videos": videos,
            "comentarios": [], "analytics": None, "avisos": []}
    if con_comentarios:
        try:
            foto["comentarios"] = comentarios_recientes(canal_id, videos)
        except ErrorYouTube as e:
            foto["avisos"].append("Comentarios: %s" % e)
    if analytics_conectado():
        try:
            foto["analytics"] = _datos_analytics(canal)
        except ErrorYouTube as e:
            foto["avisos"].append("Analytics: %s" % e)
    INSTANTANEAS.mkdir(parents=True, exist_ok=True)
    nombre = foto["fecha"].replace(":", "-")
    ruta, k = INSTANTANEAS / (nombre + ".json"), 1
    while ruta.exists():                                         # dos revisiones en el mismo segundo
        k += 1
        ruta = INSTANTANEAS / ("%s_%d.json" % (nombre, k))
    escribir_json(ruta, foto)
    lst = instantaneas()
    for viejo in lst[:-MAX_INSTANTANEAS]:
        try:
            viejo.unlink()
        except OSError:
            pass
    return foto
