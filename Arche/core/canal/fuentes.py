"""Fuentes: buscar, descargar (con cuidado) y comprobar que el guion no inventa cifras.

Todo lo que viene de internet se trata como TEXTO, nunca se ejecuta.
"""
import html
import ipaddress
import re
import socket
import urllib.parse
from html.parser import HTMLParser

from .util import normalizar


def _xml_seguro(texto):
    """Parsea XML remoto sin permitir DTD ni entidades (anti 'billion laughs')."""
    import xml.etree.ElementTree as _ET
    try:
        from defusedxml.ElementTree import fromstring as _fromstring_seguro
        return _fromstring_seguro(texto)
    except ImportError:
        muestra = texto.decode("utf-8", "ignore") if isinstance(texto, (bytes, bytearray)) else texto
        mayus = muestra.upper()
        if "<!DOCTYPE" in mayus or "<!ENTITY" in mayus:
            raise ValueError("XML con DTD/entidades rechazado")
        return _ET.fromstring(texto)

FUERTES = (".gov", ".gov.co", ".gob.es", ".gob.mx", ".edu", ".edu.co", "who.int", "paho.org", "un.org",
           "europa.eu", "nih.gov", "cdc.gov", "nhs.uk", "mayoclinic.org", "nist.gov", "cisa.gov",
           "incibe.es", "banrep.gov.co", "haveibeenpwned.com", "owasp.org")

DOMINIOS_POR_CATEGORIA = {
    "salud": ["who.int", "paho.org", "minsalud.gov.co", "cdc.gov", "nhs.uk", "mayoclinic.org"],
    "dinero": ["superfinanciera.gov.co", "banrep.gov.co", "fogafin.gov.co", "dian.gov.co", "minhacienda.gov.co"],
    "legal": ["sic.gov.co", "funcionpublica.gov.co", "mintrabajo.gov.co", "corteconstitucional.gov.co", "gov.co"],
    "seguridad": ["cisa.gov", "nist.gov", "incibe.es", "haveibeenpwned.com", "owasp.org"],
    "hogar": ["who.int", "cdc.gov", "nhs.uk", "minsalud.gov.co"],
    "estudio": ["nih.gov", "edu"],
}
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")                          # un User-Agent de bot suele ser bloqueado
CAB = {"User-Agent": UA, "Accept-Language": "es-419,es;q=0.9,en;q=0.5", "Accept": "text/html,application/xhtml+xml,*/*;q=0.8"}
contenido_busqueda = {}                                    # texto que ya trae el buscador (Tavily): sirve si la página no se deja descargar
diag = []                                                   # qué pasó en la última búsqueda/descarga (para `canal.py fuentes`)
MAX_BYTES = 1_500_000


def fuerza(url):
    host = (urllib.parse.urlparse(url).hostname or "").lower()
    return "fuerte" if any(host == d.lstrip(".") or host.endswith(d if d.startswith(".") else "." + d) for d in FUERTES) else "debil"


def nombre_corto(url):
    host = (urllib.parse.urlparse(url).hostname or "").lower().replace("www.", "")
    mapa = {"who.int": "OMS", "paho.org": "OPS", "cdc.gov": "CDC", "nih.gov": "NIH", "nhs.uk": "NHS",
            "mayoclinic.org": "Mayo Clinic", "superfinanciera.gov.co": "Superfinanciera",
            "banrep.gov.co": "Banco de la República", "sic.gov.co": "SIC", "dian.gov.co": "DIAN",
            "minsalud.gov.co": "MinSalud", "wikipedia.org": "Wikipedia", "britannica.com": "Britannica", "nasa.gov": "NASA", "ieee.org": "IEEE", "fogafin.gov.co": "Fogafín", "nist.gov": "NIST", "cisa.gov": "CISA", "base-logica-digital": "Base de lógica digital de Arché"}
    for k, v in mapa.items():
        if host == k or host.endswith("." + k):
            return v
    return host


# ---- Descarga segura ------------------------------------------------------
def _host_publico(url):
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False
    import time
    infos = None
    for i in range(3):                                   # el DNS de algunas casas falla a ratos
        try:
            infos = socket.getaddrinfo(p.hostname, None)
            break
        except OSError:
            time.sleep(1 + i)
    if infos is None:
        return False
    for i in infos:
        ip = ipaddress.ip_address(i[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False
    return True


class _Texto(HTMLParser):
    SALTAR = {"script", "style", "noscript", "nav", "footer", "header", "form", "svg", "aside"}

    def __init__(self):
        super().__init__()
        self.partes, self.hondo = [], 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SALTAR:
            self.hondo += 1

    def handle_endtag(self, tag):
        if tag in self.SALTAR and self.hondo:
            self.hondo -= 1
        if tag in ("p", "li", "h1", "h2", "h3", "tr", "div", "br"):
            self.partes.append("\n")

    def handle_data(self, d):
        if not self.hondo:
            self.partes.append(d)


def texto_de_html(cuerpo):
    p = _Texto()
    try:
        p.feed(cuerpo)
    except Exception:
        pass
    lineas = [re.sub(r"\s+", " ", html.unescape(l)).strip() for l in "".join(p.partes).split("\n")]
    return "\n".join(l for l in lineas if len(l) >= 20)[:30000]


def _get(url, **kw):
    """requests.get con reintentos: el DNS o la red de algunas casas fallan a ratos."""
    import time
    import requests
    ult = None
    for i in range(3):
        try:
            return requests.get(url, headers=CAB, timeout=15, **kw)
        except requests.RequestException as e:
            ult = e
            time.sleep(1.5 * (i + 1))
    raise ult


def descargar(url):
    """Devuelve {'url','texto','fuerza'} o None. Solo HTML/texto, máx 1.5 MB, sin ir a redes privadas."""
    actual = url
    try:
        for _ in range(4):
            if not _host_publico(actual):
                diag.append("descarga %s: dirección no pública o no resuelve" % url[:70])
                return None
            r = _get(actual, stream=True, allow_redirects=False)
            if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("Location"):
                actual = urllib.parse.urljoin(actual, r.headers["Location"])
                continue
            if r.status_code != 200:
                p = urllib.parse.urlparse(actual)
                if r.status_code in (404, 403, 400) and not getattr(descargar, "_alt", False):
                    alt = p._replace(netloc=p.netloc[4:] if p.netloc.startswith("www.") else "www." + p.netloc).geturl()
                    descargar._alt = True
                    try:
                        d2 = descargar(alt)
                    finally:
                        descargar._alt = False
                    if d2:
                        return d2
                diag.append("descarga %s: HTTP %s" % (url[:70], r.status_code))
                return None
            tipo = r.headers.get("Content-Type", "").lower()
            if not any(t in tipo for t in ("text/html", "text/plain", "xhtml")):
                diag.append("descarga %s: no es página web (%s)" % (url[:70], tipo[:30]))
                return None                    # PDFs y otros: no los leo (Daniel puede pegarte el texto)
            datos = b""
            for trozo in r.iter_content(65536):
                datos += trozo
                if len(datos) > MAX_BYTES:
                    break
            cuerpo = datos.decode(r.encoding or "utf-8", "replace")
            texto = texto_de_html(cuerpo) if "html" in tipo else cuerpo[:30000]
            if len(texto) < 300:
                diag.append("descarga %s: casi sin texto (¿página con JavaScript?)" % url[:70])
                return None
            diag.append("descarga %s: OK (%d caracteres)" % (url[:70], len(texto)))
            return {"url": actual, "texto": texto, "fuerza": fuerza(actual)}
    except Exception as e:
        diag.append("descarga %s: %s" % (url[:70], str(e)[:100]))
        return None
    return None


def descargar_varias(urls, max_ok=3, tema=""):
    vistos, salida = set(), []
    for u in urls:
        if u in vistos:
            continue
        vistos.add(u)
        d = None if ("wikipedia.org" in u or "arxiv.org" in u) and u in contenido_busqueda else descargar(u)
        if not d and len(contenido_busqueda.get(u, "")) > 300:
            d = {"url": u, "texto": contenido_busqueda[u], "fuerza": fuerza(u)}
            diag.append("descarga %s: usé el resumen del buscador" % u[:70])
        if d and tema and "wikipedia.org" in u:                   # un artículo de Wikipedia ajeno (la ciudad de Boston en un video de robots) no sirve
            clave = list(dict.fromkeys(palabras_clave(tema) + claves_extra))
            txt = normalizar(d["texto"][:9000])
            if len(clave) >= 3 and sum(1 for w in clave if w in txt) < 2:
                diag.append("descarga %s: descartada, el artículo no habla del tema" % u[:70])
                d = None
        if d and tema and "wikipedia.org" not in u:
            clave = list(dict.fromkeys(palabras_clave(tema) + claves_extra))
            txt = normalizar(d["texto"])
            if len(clave) >= 2 and sum(1 for w in clave if w in txt) < 2:
                diag.append("descarga %s: descartada, no habla del tema" % u[:70])
                d = None
        if d:
            salida.append(d)
        if len(salida) >= max_ok:
            break
    return salida


def extracto(texto, tema, chars):
    """Los párrafos que más hablan del tema (en su orden original), no simplemente el principio de la página."""
    if len(texto) <= chars:
        return texto
    claves = list(dict.fromkeys(palabras_clave(tema) + claves_extra))
    lineas = [l for l in texto.split("\n") if l.strip()]
    pun = [(sum(normalizar(l).count(k) for k in claves), i) for i, l in enumerate(lineas)]
    elegidas, total = set(), 0
    for p, i in sorted(pun, key=lambda x: (-x[0], x[1])):
        if total + len(lineas[i]) + 1 > chars:
            continue
        elegidas.add(i)
        total += len(lineas[i]) + 1
        if total >= chars - 40:
            break
    return "\n".join(lineas[i] for i in sorted(elegidas)) or texto[:chars]


# ---- Búsqueda: varios motores sin clave; si uno falla o te bloquea, sigue con el siguiente ----
def _limpia(u):
    mb = re.search(r"bing\.com/ck/a\?.*?[&;]u=a1([A-Za-z0-9_\-]+)", html.unescape(u))
    if mb:
        import base64
        try:
            b = mb.group(1)
            return base64.urlsafe_b64decode(b + "=" * (-len(b) % 4)).decode("utf-8", "replace")
        except Exception:
            return None
    m = re.search(r"uddg=([^&]+)", u)
    u = urllib.parse.unquote(m.group(1)) if m else html.unescape(u)
    if u.startswith("//"):
        u = "https:" + u
    return u if u.startswith("http") and "duckduckgo.com" not in u and "bing.com/aclick" not in u else None


def _motor_ddg(q):
    import time
    import requests
    r = None
    for i in range(3):
        try:
            r = requests.post("https://html.duckduckgo.com/html/", data={"q": q}, headers=CAB, timeout=15)
            break
        except requests.RequestException as e:
            if i == 2:
                raise
            time.sleep(2 * (i + 1))
    if r.status_code != 200:
        raise RuntimeError("HTTP %s" % r.status_code)
    return [u for u in (_limpia(h) for h in re.findall(r'class="result__a"[^>]*href="([^"]+)"', r.text)) if u]


def _motor_lite(q):
    import requests
    r = requests.post("https://lite.duckduckgo.com/lite/", data={"q": q}, headers=CAB, timeout=15)
    if r.status_code != 200:
        raise RuntimeError("HTTP %s" % r.status_code)
    return [u for u in (_limpia(h) for h in re.findall(r"href=[\"'](//duckduckgo\.com/l/\?[^\"']+)", r.text)) if u]


def _motor_bing(q):
    r = _get("https://www.bing.com/search?setlang=es&q=" + urllib.parse.quote(q))
    if r.status_code != 200:
        raise RuntimeError("HTTP %s" % r.status_code)
    return [u for u in (_limpia(h) for h in re.findall(r'<li class="b_algo"[^>]*>.*?<a[^>]*href="(http[^"]+)"', r.text, re.S)) if u]


def _wiki_articulos(q, idioma, n=2):
    """Los n artículos de Wikipedia que mejor responden a q, con el TEXTO COMPLETO (hasta 7000 caracteres), no solo la intro."""
    import time
    import requests
    cab = {"User-Agent": "ArcheCanal/1.0 (proyecto personal de divulgacion; python-requests)"}
    base = "https://%s.wikipedia.org/w/api.php" % idioma
    r = requests.get(base, headers=cab, timeout=20, params={"action": "query", "format": "json", "list": "search", "srsearch": q, "srlimit": n + 1})
    if r.status_code != 200:
        raise RuntimeError("HTTP %s" % r.status_code)
    urls = []
    for h in r.json().get("query", {}).get("search", [])[:n + 1]:
        time.sleep(0.4)
        r2 = requests.get(base, headers=cab, timeout=20, params={"action": "query", "format": "json", "prop": "extracts", "explaintext": 1,
                                                                 "exchars": 7000, "titles": h["title"], "redirects": 1})
        if r2.status_code != 200:
            continue
        for pg in r2.json().get("query", {}).get("pages", {}).values():
            ext = pg.get("extract", "")
            if len(ext) > 400 and "puede referirse a" not in ext[:300] and "may refer to" not in ext[:300]:
                u = "https://%s.wikipedia.org/wiki/%s" % (idioma, urllib.parse.quote(pg["title"].replace(" ", "_")))
                contenido_busqueda[u] = ext
                urls.append(u)
        if len(urls) >= n:
            break
    return urls


def _motor_wiki(q):
    """Wikipedia por su API (texto completo del artículo, en el idioma de la consulta y en el otro)."""
    en = bool(re.search(r"\b(the|how|to|and|of|for|ftc|online|safety|shopping|scam|secure|robot|robots|neural|network|control|wheel|wheeled|legged|biped|bipedal)\b", q.lower()))
    out = []
    for lg in (("en", "es") if en else ("es", "en")):
        try:
            out += [u for u in _wiki_articulos(q, lg, 2) if u not in out]
        except Exception:
            continue
    return out


_STOP_EN = set("the and for with from that this into over using based how what which about their there where when does have been were your more most such than also only like very very".split())
RX_TECNICO = re.compile(r"robot|neuron|algoritm|sensor|circuit|motor|program|inteligencia|\bia\b|f[ií]sica|qu[ií]mica|biolog|energ[ií]a|computad|"
                        r"el[eé]ctric|electr[oó]n|mec[aá]nic|cient[ií]f|tecnolog|software|datos|aprendizaje|control|se[ñn]al|bater[ií]a|dron|cohete|"
                        r"gen[eé]tic|cerebro|c[eé]lula|clima|planeta|sistema", re.I)


def _motor_arxiv(q):
    """Resúmenes de artículos científicos de arXiv (gratis, sin clave). La consulta debe tener palabras en inglés."""
    import requests
    import xml.etree.ElementTree as ET
    toks = [t for t in dict.fromkeys(re.findall(r"[a-z]{4,}", normalizar(q))) if t not in _STOP_EN][:5]
    if len(toks) < 2:
        raise RuntimeError("consulta sin palabras útiles para arXiv")
    ns = {"a": "http://www.w3.org/2005/Atom"}
    urls = []
    for op, n in ((" AND ", 4), (" OR ", 3)):
        r = requests.get("http://export.arxiv.org/api/query", headers=CAB, timeout=25,
                         params={"search_query": op.join("all:" + t for t in toks[:n]), "max_results": 3, "sortBy": "relevance"})
        if r.status_code != 200:
            raise RuntimeError("HTTP %s" % r.status_code)
        for en in _xml_seguro(r.text).findall("a:entry", ns):
            idu = (en.findtext("a:id", "", ns) or "").strip().replace("http://", "https://")
            resumen = " ".join((en.findtext("a:summary", "", ns) or "").split())
            titulo = " ".join((en.findtext("a:title", "", ns) or "").split())
            if idu and len(resumen) > 250:
                contenido_busqueda[idu] = "%s. %s (artículo científico, arXiv)" % (titulo, resumen)
                urls.append(idu)
        if urls:
            break
    return urls


def ampliar(tema):
    """Segunda ronda cuando las fuentes no alcanzan: cada concepto del tema por separado (Wikipedia en inglés y español + arXiv).
    Devuelve textos listos para el guion; el guion explica cómo se combinan los conceptos sin inventar cifras."""
    urls = []
    for c in list(conceptos)[:4]:
        for lg in ("en", "es"):
            try:
                urls += [u for u in _wiki_articulos(c, lg, 1) if u not in urls]
            except Exception:
                continue
        try:
            urls += [u for u in _motor_arxiv(c) if u not in urls]
        except Exception:
            pass
    for q in claves_extra[:0]:
        pass
    diag.append("ronda ampliada: %d páginas por concepto" % len(urls))
    return descargar_varias(urls, 4)


def _clave(nombre, env):
    import os
    from . import config
    v = os.environ.get(env, "").strip()
    if v:
        return v
    try:
        return (config.BASE / nombre).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _motor_tavily(q):
    import requests
    k = _clave("tavily_key.txt", "TAVILY_API_KEY")
    if not k:
        raise RuntimeError("sin clave (opcional)")
    r = requests.post("https://api.tavily.com/search", headers={"Authorization": "Bearer " + k},
                      json={"query": q, "max_results": 6, "search_depth": "basic"}, timeout=25)
    if r.status_code != 200:
        raise RuntimeError("HTTP %s %s" % (r.status_code, r.text[:80]))
    urls = []
    for x in r.json().get("results", []):
        urls.append(x["url"])
        if len(x.get("content", "")) > 200:
            contenido_busqueda[x["url"]] = x["content"]
    return urls


def _motor_brave(q):
    import requests
    k = _clave("brave_key.txt", "BRAVE_API_KEY")
    if not k:
        raise RuntimeError("sin clave (opcional)")
    r = requests.get("https://api.search.brave.com/res/v1/web/search", params={"q": q, "count": 8, "country": "ALL"},
                     headers={"X-Subscription-Token": k, "Accept": "application/json"}, timeout=20)
    if r.status_code != 200:
        raise RuntimeError("HTTP %s %s" % (r.status_code, r.text[:80]))
    return [x["url"] for x in r.json().get("web", {}).get("results", [])]


MOTORES = (("Tavily", _motor_tavily), ("Brave", _motor_brave), ("DuckDuckGo", _motor_ddg), ("DuckDuckGo lite", _motor_lite), ("Bing", _motor_bing), ("Wikipedia", _motor_wiki))


_VACIAS = set("como cual cuales para por que una uno unos unas los las del con sin sobre entre desde hasta esta este esto son ser fue era mas muy hay hoy saber hacer tener puedes puede funciona funcionan realmente manera forma".split())


def palabras_clave(tema):
    return [w for w in normalizar(tema).split() if len(w) >= 5 and w not in _VACIAS]


conceptos = []                                              # títulos de Wikipedia que Groq propone para explicar el tema
claves_extra = []                                           # palabras del tema en español e inglés para el filtro de relevancia
sugeridas = []                                              # páginas oficiales que Groq cree conocer (se comprueban al descargarlas)


def consultas_inteligentes(tema, categoria=""):
    """Le pide a Groq 3 consultas de búsqueda precisas (la frase del tema suelta trae resultados ajenos: «saber» → examen Saber 11)."""
    try:
        from . import groq
        r = groq.pedir_json('Eres un experto en búsqueda de información confiable. Responde SOLO JSON: {"consultas":["...","...","..."],"urls":["https://..."],"palabras_clave":["..."],"conceptos":["..."]}',
                            "Tema de un video de datos útiles: %s\nCategoría: %s\nEscribe 3 consultas de búsqueda web DISTINTAS y muy específicas "
                            "para encontrar páginas oficiales o de organismos reconocidos que lo expliquen (una en español, una en inglés con el nombre "
                            "de la entidad probable, p. ej. FTC, OMS, CISA, y una que combine tema + «site:» de un dominio oficial). Sin comillas. En \"palabras_clave\" da 8 palabras sueltas del tema, mitad en español y mitad en inglés (p. ej. compras, tienda, phishing, shopping, scam, secure). En \"conceptos\" da 3 títulos de artículos de Wikipedia (en inglés o español) que expliquen lo central del tema, tal como se titulan (p. ej. \"Bipedal robot\", \"Artificial neural network\", \"Wheeled robot\"). Además da en \"urls\" hasta 5 páginas OFICIALES concretas (ftc.gov, consumer.ftc.gov, cisa.gov, who.int, gob.mx, sic.gov.co, etc.) que estés MUY seguro de que existen y tratan este tema; si dudas de una URL, no la pongas." % (tema, categoria),
                            0.2, 450)
        q = [str(x).strip() for x in r.get("consultas", []) if str(x).strip()][:3]
        conceptos[:] = [str(x).strip()[:60] for x in r.get("conceptos", []) if str(x).strip()][:3]
        claves_extra[:] = [normalizar(str(x)) for x in r.get("palabras_clave", []) if len(str(x).strip()) >= 4][:12]
        sugeridas.extend(u for u in (str(x).strip() for x in r.get("urls", [])) if u.startswith("https://") and u not in sugeridas)
        return q
    except Exception as e:
        diag.append("no pude pedir consultas a Groq (%s); uso el tema tal cual" % str(e)[:60])
        return []


SEMILLAS_SEGURIDAD = ("https://consumer.ftc.gov/articles/how-recognize-and-avoid-phishing-scams",
                      "https://www.cisa.gov/secure-our-world/recognize-and-report-phishing",
                      "https://www.cisa.gov/news-events/news/avoiding-social-engineering-and-phishing-attacks")
SEMILLAS_COMPRAS = ("https://www.incibe.es/ciudadania/tematicas/compras-seguras-online",)
_CLAVES_COMPRAS = ("compra", "tienda", "comercio", "pagina de compras", "pago en linea")
_CLAVES_SEGURIDAD = ("phishing", "estafa", "fraude", "compras", "pagina", "segura", "contrasena", "hackeo", "wifi", "enlace", "tienda")


def buscar(tema, categoria="", alcance="", max_urls=6):
    del diag[:]
    del sugeridas[:]
    del claves_extra[:]
    del conceptos[:]
    dominios = DOMINIOS_POR_CATEGORIA.get(categoria, [])[:2]
    extra = consultas_inteligentes(tema, categoria)
    if extra:
        diag.append("consultas de Groq: " + " | ".join(extra))
    consultas = extra or ([tema] + ["%s site:%s" % (tema, d) for d in dominios])
    urls = list(sugeridas)
    if any(k in normalizar(tema) for k in _CLAVES_SEGURIDAD):
        if any(k in normalizar(tema) for k in _CLAVES_COMPRAS):
            urls = list(SEMILLAS_COMPRAS) + urls
        urls = list(SEMILLAS_SEGURIDAD) + urls                 # páginas oficiales de la FTC y CISA sobre estafas y phishing
    if sugeridas:
        diag.append("páginas oficiales sugeridas por Groq: %d (se comprueba que existan y hablen del tema)" % len(sugeridas))
    for q in consultas:
        for nombre, motor in MOTORES:
            if nombre == "Wikipedia" and len([u for u in urls if "wikipedia.org" in u]) >= 3:
                continue
            try:
                hallados = motor(q)
            except Exception as e:
                if "sin clave" not in str(e):
                    diag.append("%s falló con «%s»: %s" % (nombre, q[:40], str(e)[:90]))
                continue
            diag.append("%s: %d resultados para «%s»" % (nombre, len(hallados), q[:40]))
            urls += [u for u in hallados[:4] if u not in urls]       # lo mejor de cada consulta, no solo de la primera
            if hallados and nombre != "Wikipedia":
                break                                    # este motor respondió: no hace falta probar los demás
    # conceptos clave en inglés y español: la Wikipedia de cada uno aporta explicaciones completas y comprobables
    if len([u for u in urls if "wikipedia.org" in u]) < 3:
        for kw in conceptos[:3]:
            try:
                nuevos = _motor_wiki(kw)
            except Exception:
                continue
            urls += [u for u in nuevos[:2] if u not in urls]
            diag.append("Wikipedia: %d artículos para «%s»" % (len(nuevos), kw))
            if len([u for u in urls if "wikipedia.org" in u]) >= 3:
                break
    if RX_TECNICO.search(tema) or categoria in ("otro", "estudio", ""):      # temas de ciencia y tecnología: también artículos científicos
        for q in (extra[1:2] + extra[:1] + [tema]):
            try:
                nuevos = _motor_arxiv(q)
            except Exception as e:
                diag.append("arXiv falló con «%s»: %s" % (q[:40], str(e)[:80]))
                continue
            diag.append("arXiv: %d artículos para «%s»" % (len(nuevos), q[:40]))
            urls += [u for u in nuevos if u not in urls]
            if nuevos:
                break
    urls.sort(key=lambda u: 0 if fuerza(u) == "fuerte" else 1)
    return urls[:max_urls + len(sugeridas) + 5]


# ---- Comprobación de cifras ----------------------------------------------
_U = {"cero": 0, "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7,
      "ocho": 8, "nueve": 9}
_T = {"diez": 10, "once": 11, "doce": 12, "trece": 13, "catorce": 14, "quince": 15, "dieciseis": 16,
      "diecisiete": 17, "dieciocho": 18, "diecinueve": 19, "veinte": 20, "veintiun": 21, "veintiuno": 21,
      "veintiuna": 21, "veintidos": 22, "veintitres": 23, "veinticuatro": 24, "veinticinco": 25,
      "veintiseis": 26, "veintisiete": 27, "veintiocho": 28, "veintinueve": 29}
_D = {"treinta": 30, "cuarenta": 40, "cincuenta": 50, "sesenta": 60, "setenta": 70, "ochenta": 80, "noventa": 90}
_C = {"cien": 100, "ciento": 100, "doscientos": 200, "doscientas": 200, "trescientos": 300, "trescientas": 300,
      "cuatrocientos": 400, "cuatrocientas": 400, "quinientos": 500, "quinientas": 500, "seiscientos": 600,
      "seiscientas": 600, "setecientos": 700, "setecientas": 700, "ochocientos": 800, "ochocientas": 800,
      "novecientos": 900, "novecientas": 900}
_M = {"mil": 1000}
_MM = {"millon": 10 ** 6, "millones": 10 ** 6}
_CLASES = (("U", _U), ("T", _T), ("D", _D), ("C", _C), ("M", _M), ("MM", _MM))
_SIGUE = {"U": {"M", "MM"}, "T": {"M"}, "D": {"M"}, "C": {"D", "T", "U", "M"}, "M": {"C", "D", "T", "U"},
          "MM": {"C", "D", "T", "U", "M"}}


def _clase(tok):
    for nombre, tabla in _CLASES:
        if tok in tabla:
            return nombre
    return None


def _valor(seq):
    total = actual = 0
    for tk in seq:
        if tk in _M:
            actual = max(actual, 1) * 1000
            total += actual
            actual = 0
        elif tk in _MM:
            total = (total + actual or 1) * 10 ** 6
            actual = 0
        else:
            actual += (_U.get(tk) if tk in _U else _T.get(tk) if tk in _T else _D.get(tk) if tk in _D else _C[tk])
    return total + actual


def numeros_palabras(texto):
    """Cifras escritas con letras: «setenta y cinco» -> 75, «ciento cincuenta» -> 150, «dos mil veinte» -> 2020."""
    toks = normalizar(texto).split()
    res, i = set(), 0
    while i < len(toks):
        c = _clase(toks[i])
        if c is None:
            i += 1
            continue
        seq, prev, j = [toks[i]], c, i + 1
        while j < len(toks):
            t = toks[j]
            if t == "y" and prev == "D" and j + 1 < len(toks) and _clase(toks[j + 1]) == "U" and toks[j + 1] != "cero":
                seq.append(toks[j + 1])
                prev = "U"
                j += 2
                continue
            cj = _clase(t)
            if cj and cj in _SIGUE[prev]:
                seq.append(t)
                prev = cj
                j += 1
                continue
            break
        if not (len(seq) == 1 and seq[0] in ("un", "uno", "una", "cero")):     # «uno» suelta es pronombre, no cifra
            res.add(str(_valor(seq)))
        i = j
    return res


def numeros_en(texto):
    """Conjunto de cifras que aparecen (en dígitos o en letras). Los separadores se ignoran."""
    return set(re.findall(r"\d+", normalizar_num(texto))) | numeros_palabras(texto)


def normalizar_num(texto):
    # "1.500", "1,5" y "1 500" -> "1500", "15", "1500": se comparan igual en ambos lados
    return re.sub(r"(?<=\d)[.,\s](?=\d)", "", texto or "")


def _tokens(s):
    return [w for w in normalizar(s).split() if len(w) > 3]


def cita_respaldada(cita, texto_fuente):
    """La cita (≤25 palabras) debe estar en la fuente: literal normalizada o ≥90% de sus palabras seguidas cerca."""
    c, f = normalizar(cita), normalizar(texto_fuente)
    if not c:
        return False
    if c in f:
        return True
    toks = _tokens(cita)
    if len(toks) < 4:
        return False
    conj = set(f.split())
    return sum(t in conj for t in toks) / len(toks) >= 0.9


def verificar(guion, fuentes_texto):
    """Revisa el guion contra los textos de fuente descargados. Devuelve un informe."""
    informe = {"afirmaciones": [], "numeros_sin_respaldo": [], "cifras_accion": [], "ok": True, "motivo": ""}
    if not fuentes_texto:
        informe.update(ok=False, motivo="No pude descargar ninguna fuente: nada está comprobado.")
        return informe
    for a in guion.get("afirmaciones", []):
        i = a.get("fuente", 0)
        txt = fuentes_texto[i]["texto"] if isinstance(i, int) and 0 <= i < len(fuentes_texto) else ""
        faltan = sorted(n for n in numeros_en(a.get("texto", "")) if n not in numeros_en(txt))
        cita_ok = cita_respaldada(a.get("cita", ""), txt)
        informe["afirmaciones"].append({"texto": a.get("texto", ""), "fuente": i, "cita": a.get("cita", ""),
                                        "cita_en_fuente": cita_ok, "cifras_faltantes": faltan})
        if faltan or not cita_ok:
            informe["ok"] = False
    todo = " ".join(f["texto"] for f in fuentes_texto)
    nums_fuente = numeros_en(todo)
    pan = guion.get("pantalla") or {}
    def _txt_escenas(secs):
        t = []
        for e in guion.get("escenas", []):
            if e.get("sec") in secs and e.get("tipo") not in ("ventana", "codigo", "tecla", "resultado"):    # interfaz, código y pasos no son datos
                t += [str(e.get("titulo", "")), str(e.get("detalle", "")), str(e.get("texto", ""))]
                for it in e.get("items") or []:
                    if isinstance(it, dict):
                        t.append(" ".join(("%g" % v) if k == "valor" else str(v) for k, v in it.items()
                                          if k in ("texto", "valor", "via", "fecha")))
                    else:
                        t.append(str(it))
        return " ".join(t)
    q = guion.get("quiz") or {}
    txt_quiz = " ".join([str(q.get("pregunta", "")), str(q.get("explica", ""))] + [str(o) for o in q.get("opciones", [])])
    hechos = " ".join([guion.get("gancho", ""), guion.get("dato", ""), pan.get("gancho", ""), pan.get("dato", ""),
                       _txt_escenas(("gancho", "dato")), txt_quiz, str((guion.get("alerta") or {}).get("frase", ""))])
    hechos = re.sub(r"(?i)\b(pasos?\s+(uno|dos|tres|cuatro|cinco|seis|\d+)|(dos|tres|cuatro|cinco|seis|\d+)\s+pasos)\b", " ", hechos)   # el orden de un tutorial no es un dato
    sin = sorted(n for n in numeros_en(hechos) if n not in nums_fuente)
    informe["numeros_sin_respaldo"] = sin
    # las cifras de la ACCIÓN sugerida («camina 20 minutos») no son datos de la fuente: se listan para revisarlas a mano
    informe["cifras_accion"] = sorted(n for n in numeros_en(guion.get("usalo", "") + " " + pan.get("usalo", "") + " " + _txt_escenas(("usalo",)))
                                      if n not in nums_fuente)
    if sin:
        informe["ok"] = False
    if not guion.get("afirmaciones"):
        informe.update(ok=False, motivo="El guion no trae afirmaciones con cita.")
    elif not informe["ok"]:
        informe["motivo"] = "Hay cifras o citas que no aparecen en las fuentes."
    return informe
