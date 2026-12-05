"""Imágenes REALES del tema desde Wikipedia y Wikimedia Commons (gratis, sin clave, con crédito y licencia).

Si el video habla de un multímetro, aquí sale la foto de un multímetro; si habla de un robot bípedo, un robot bípedo.
Orden: imagen principal de los artículos de Wikipedia que coinciden con la búsqueda (es y en) y, después, la búsqueda
directa en Commons. Todo con https y solo desde upload.wikimedia.org.
"""
import io
import re
import unicodedata
import urllib.parse

UA = "ArcheCanal/1.0 (proyecto personal de divulgacion; python-requests)"
MALOS = re.compile(r"\b(logo|icon|icono|flag|bandera|banner|stub|symbol|signature|firma|button|wikimedia|commons-|"
                   r"pictogram|coat of arms|escudo|sprite|screenshot of wikipedia|ambox|portal)\b", re.I)


def _norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def _toks(s):
    return {t for t in re.findall(r"[a-z0-9]{3,}", _norm(s))}


def _limpio(html):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html or "")).strip()[:90]


def _host_ok(url):
    p = urllib.parse.urlparse(url)
    return p.scheme == "https" and (p.hostname or "").lower() == "upload.wikimedia.org"


def _api(dominio, params):
    import requests
    r = requests.get("https://%s/w/api.php" % dominio, params=dict(params, format="json", formatversion=2),
                     headers={"User-Agent": UA}, timeout=20)
    if r.status_code != 200:
        return {}
    return r.json()


def _candidatos(consulta, idiomas=("es", "en")):
    """Devuelve [{url, ancho, alto, titulo, pagina, autor, licencia, puntos}]."""
    q = consulta.strip()
    out = []
    tq = _toks(q)
    for lg in idiomas:
        try:
            d = _api("%s.wikipedia.org" % lg, {"action": "query", "generator": "search", "gsrsearch": q, "gsrlimit": 4,
                                               "prop": "pageimages", "piprop": "thumbnail|name", "pithumbsize": 1400,
                                               "redirects": 1})
        except Exception:
            continue
        for pg in (d.get("query", {}).get("pages") or []):
            th = pg.get("thumbnail") or {}
            u = th.get("source", "")
            nombre = pg.get("pageimage", "") or ""
            if not u or not _host_ok(u) or "/wikipedia/commons/" not in u or MALOS.search(nombre.replace("_", " ")):
                continue                                  # solo Commons (licencia libre); las subidas locales pueden ser de uso justo
            ti = _toks(pg.get("title", ""))
            pts = 10 + 6 * len(tq & ti) - pg.get("index", 9)
            out.append({"url": u, "ancho": th.get("width", 0), "alto": th.get("height", 0), "titulo": pg.get("title", ""),
                        "pagina": "https://commons.wikimedia.org/wiki/File:" + urllib.parse.quote(nombre),
                        "archivo": nombre, "autor": "", "licencia": "", "puntos": pts})
    try:
        d = _api("commons.wikimedia.org", {"action": "query", "generator": "search", "gsrnamespace": 6, "gsrsearch": q,
                                           "gsrlimit": 10, "prop": "imageinfo", "iiprop": "url|size|mime|extmetadata",
                                           "iiurlwidth": 1400})
        for pg in (d.get("query", {}).get("pages") or []):
            ii = (pg.get("imageinfo") or [{}])[0]
            u = ii.get("thumburl") or ii.get("url", "")
            if not u or not _host_ok(u) or ii.get("mime", "") not in ("image/jpeg", "image/png", "image/svg+xml", "image/webp"):
                continue
            tit = pg.get("title", "")
            if MALOS.search(tit):
                continue
            em = ii.get("extmetadata") or {}
            desc = _limpio((em.get("ImageDescription") or {}).get("value", ""))
            pts = 4 + 6 * len(tq & _toks(tit + " " + desc)) - pg.get("index", 9) * 0.5
            out.append({"desc": desc[:300], "url": u, "ancho": ii.get("thumbwidth", ii.get("width", 0)), "alto": ii.get("thumbheight", ii.get("height", 0)),
                        "titulo": tit.replace("File:", ""), "pagina": ii.get("descriptionurl", ""),
                        "archivo": tit, "autor": _limpio((em.get("Artist") or {}).get("value", "")),
                        "licencia": _limpio((em.get("LicenseShortName") or {}).get("value", "")), "puntos": pts})
    except Exception:
        pass
    out = [c for c in out if c["ancho"] >= 500 and c["alto"] >= 350]
    out.sort(key=lambda c: -c["puntos"])
    return out


def _coincide_consulta(c, q):
    from .util import normalizar
    qt = {x[:5] for x in re.split(r"[^a-z0-9]+", normalizar(q)) if len(x) >= 4}
    if len(qt) < 2:
        return True
    txt = normalizar("%s %s %s" % (c.get("titulo", ""), str(c.get("archivo", "")).replace("_", " "), c.get("desc", "")))
    pal = {x[:5] for x in re.split(r"[^a-z0-9]+", txt) if len(x) >= 4}
    return len(pal & qt) >= 2


def _trata_del_tema(c, filtro):
    from .util import normalizar
    txt = normalizar("%s %s" % (c.get("titulo", ""), str(c.get("archivo", "")).replace("_", " ")))
    pal = {x[:5] for x in re.split(r"[^a-z0-9]+", txt) if len(x) >= 4}
    return bool(pal & {t[:5] for t in filtro})


def buscar_imagen(consulta, usadas, minimo=1, filtro=None):
    """Devuelve (PIL.Image, credito) o None. `usadas` = conjunto de urls ya elegidas en este video."""
    import requests
    from PIL import Image
    variantes = [consulta]
    base = re.sub(r"\b(closeup|close up|photo|picture|image|diagram|real|stock)\b", "", consulta, flags=re.I).strip()
    if base and base != consulta:
        variantes.append(base)
    for q in variantes:
        for c in _candidatos(q)[:8]:
            if c["url"] in usadas:
                continue
            if not _coincide_consulta(c, q):                   # la foto debe nombrar LO QUE SE PIDIÓ, no solo una palabra suelta («robot» → robot con trompeta)
                continue
            if filtro and not _trata_del_tema(c, filtro):      # «bipedal» trajo un dinosaurio: el título debe nombrar el tema
                continue
            try:
                r = requests.get(c["url"], headers={"User-Agent": UA}, timeout=30, stream=True)
                if r.status_code != 200:
                    continue
                datos = b""
                for trozo in r.iter_content(65536):
                    datos += trozo
                    if len(datos) > 8_000_000:
                        datos = b""
                        break
                if not datos:
                    continue
                img = Image.open(io.BytesIO(datos))
                img.load()
                if img.mode in ("RGBA", "LA", "P"):               # los diagramas SVG vienen transparentes: sobre fondo oscuro no se verían
                    img = img.convert("RGBA")
                    fondo = Image.new("RGB", img.size, (255, 255, 255))
                    fondo.paste(img, mask=img.split()[3])
                    img = fondo
                if img.width < 500:
                    continue
                usadas.add(c["url"])
                return img, {"fuente": "Wikimedia Commons", "fotografo": c["autor"] or "autor en Wikimedia", "pagina": c["pagina"],
                             "licencia": c["licencia"] or "licencia libre en Commons", "alt": c["titulo"], "consulta": consulta, "id": c["archivo"]}
            except Exception:
                continue
    return None
