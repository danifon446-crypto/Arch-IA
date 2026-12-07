"""Fotos de stock a pantalla completa (Pexels, con crédito). Las demás escenas las dibuja escenas.py.

Sin clave de Pexels, o si no hay resultado, la escena de foto se cambia por una ilustración con su icono y título:
el video siempre sale. Las fotos se «entonan» con la paleta del canal para que se vean como una sola serie.
"""
import hashlib
import io
import os
import urllib.parse

from PIL import Image

from . import config, escenas
from .util import escribir_json, leer_json

P = config.PALETA
W, H = config.W, config.H
ZOOM = escenas.ZOOM_FOTO
import re
_GENTE = re.compile(r"\b(man|men|woman|women|girl|boy|child|children|kid|people|person|portrait|face|couple|"
                    r"family|baby|student|doctor|nurse|worker|businessman|businesswoman|smiling|selfie)\b", re.I)

simulador_fotos = None                  # las pruebas ponen aquí una función (consulta, indice) -> (PIL.Image, credito)


def clave_pexels():
    k = os.environ.get("PEXELS_API_KEY", "").strip()
    if not k and config.CLAVE_PEXELS.exists():
        k = config.CLAVE_PEXELS.read_text(encoding="utf-8").strip()
    return k


def fotos_disponibles():
    return bool(simulador_fotos or clave_pexels() or getattr(config, "FOTOS_WIKIMEDIA", True))


def entonar(img):
    """Más oscura, algo desaturada, con velo cálido y bordes oscuros (arriba para la marca, abajo para subtítulos)."""
    from PIL import ImageChops
    img = img.convert("RGB")
    img = Image.blend(img, img.convert("L").convert("RGB"), 0.35)
    img = Image.blend(img, Image.new("RGB", img.size, P["fondo"]), 0.34)
    img = Image.blend(img, Image.new("RGB", img.size, P["naranja"]), 0.06)
    deg = Image.linear_gradient("L").resize(img.size)                      # 0 arriba -> 255 abajo
    abajo = deg.point(lambda v: int(max(0, v - 90) * 1.25))
    arriba = deg.point(lambda v: int(max(0, 70 - v) * 2.4))
    velo = ImageChops.lighter(abajo, arriba)
    return Image.composite(Image.new("RGB", img.size, P["fondo"]), img, velo)


def _cubrir(img, w, h):
    r = max(w / img.width, h / img.height)
    img = img.resize((max(w, int(img.width * r + 0.5)), max(h, int(img.height * r + 0.5))), Image.LANCZOS)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def _enmarcar(foto, titulo="", credito=None):
    """Foto real del tema en una tarjeta con fondo desenfocado (sirve para fotos horizontales y esquemas), con título y crédito."""
    from PIL import ImageDraw, ImageFilter
    from .util import fuente, fuente_titulo
    foto = foto.convert("RGB")
    bg = entonar(_cubrir(foto.copy(), W, H).filter(ImageFilter.GaussianBlur(30)))
    zx0, zx1, zy0, zy1 = 50, W - 50, 300, 1290
    r = min((zx1 - zx0) / foto.width, (zy1 - zy0) / foto.height)
    w, h = int(foto.width * r), int(foto.height * r)
    foto = foto.resize((w, h), Image.LANCZOS)
    x, y = (W - w) // 2, zy0 + (zy1 - zy0 - h) // 2
    sombra = Image.new("RGBA", (w + 80, h + 80), (0, 0, 0, 0))
    ImageDraw.Draw(sombra).rounded_rectangle((40, 50, w + 40, h + 50), radius=30, fill=(0, 0, 0, 150))
    sombra = sombra.filter(ImageFilter.GaussianBlur(18))
    bg.paste(sombra, (x - 40, y - 40), sombra)
    mascara = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mascara).rounded_rectangle((0, 0, w - 1, h - 1), radius=28, fill=255)
    bg.paste(foto, (x, y), mascara)
    d = ImageDraw.Draw(bg)
    d.rounded_rectangle((x - 3, y - 3, x + w + 3, y + h + 3), radius=30, outline=P["naranja"], width=4)
    if titulo:
        ft = fuente_titulo(66)
        t = titulo.upper()[:34]
        tw = d.textlength(t, font=ft)
        d.text(((W - tw) / 2, 190), t, font=ft, fill=(255, 255, 255), stroke_width=3, stroke_fill=(10, 8, 8))
    if credito:
        txt = "Imagen: %s%s%s" % (credito.get("fuente", ""), " · " + credito["fotografo"][:40] if credito.get("fotografo") else "",
                                 " · " + credito["licencia"] if credito.get("licencia") else "")
        fc = fuente(22)
        tw = d.textlength(txt, font=fc)
        d.text(((W - tw) / 2, min(y + h + 16, 1330)), txt, font=fc, fill=(150, 146, 142))
    return bg


def _host_ok(url):
    p = urllib.parse.urlparse(url)
    h = (p.hostname or "").lower()
    return p.scheme == "https" and (h == "images.pexels.com" or h.endswith(".pexels.com"))


def buscar_foto(consulta, usadas):
    """Devuelve (PIL.Image, credito) o None. `usadas` = ids ya elegidos en este video."""
    import requests
    k = clave_pexels()
    if not k or not consulta.strip():
        return None
    try:
        r = requests.get("https://api.pexels.com/v1/search", headers={"Authorization": k},
                         params={"query": consulta[:80], "orientation": "portrait", "per_page": 15}, timeout=20)
        if r.status_code != 200:
            return None
        fotos = [f for f in r.json().get("photos", []) if f.get("id") not in usadas]
    except Exception:
        return None
    sin_gente = [f for f in fotos if not _GENTE.search(f.get("alt", "") or "")]
    orden = sin_gente + [f for f in fotos if f not in sin_gente]
    for f in orden[:5]:
        src = f.get("src") or {}
        url = src.get("portrait") or src.get("large2x") or src.get("large")
        if not url or not _host_ok(url):
            continue
        try:
            d = requests.get(url, timeout=25, stream=True)
            datos, completo = b"", True
            for trozo in d.iter_content(65536):
                datos += trozo
                if len(datos) > 8_000_000:
                    completo = False
                    break
            if not completo:
                continue
            img = Image.open(io.BytesIO(datos))
            img.load()
            if img.width >= 600:
                usadas.add(f["id"])
                return img, {"id": f["id"], "fotografo": f.get("photographer", ""), "pagina": f.get("url", ""),
                             "alt": f.get("alt", ""), "consulta": consulta}
        except Exception:
            continue
    return None


TEMA_FILTRO = {"tokens": set()}       # palabras del tema (español e inglés): una foto debe tratar de ellas, no de otra cosa (un cerebro en un video de robots)


def _relevante(busqueda, titulo=""):
    toks = TEMA_FILTRO["tokens"]
    if not toks:
        return True
    from .util import normalizar
    palabras = {w[:6] for w in normalizar("%s %s" % (busqueda, titulo)).split() if len(w) >= 4}
    return bool(palabras & {t[:6] for t in toks})


def preparar(carpeta, lista, progreso=lambda m: None):
    """Descarga las fotos y deja cada escena lista. Una foto sin resultado pasa a ser una ilustración."""
    dest = carpeta / "imagenes"
    dest.mkdir(parents=True, exist_ok=True)
    usadas, usadas_wiki, salida = set(), set(), []
    for i, e in enumerate(lista):
        e = dict(e)
        if e.get("tipo") == "foto":
            base = hashlib.sha1(("%s|%s" % (i, e.get("busqueda"))).encode(), usedforsecurity=False).hexdigest()[:8]
            ruta = dest / ("foto_%02d_%s.jpg" % (i, base))
            cred = ruta.with_suffix(".json")
            if ruta.exists():
                e["archivo"], e["credito"] = str(ruta), leer_json(cred, None)
            else:
                progreso("Buscando foto %d de %d…" % (i + 1, len(lista)))
                r = simulador_fotos(e.get("busqueda", ""), i) if simulador_fotos else None
                real = False
                if not r and not _relevante(e.get("busqueda", ""), e.get("titulo", "")):
                    progreso("La foto «%s» no trata del tema; la cambio por un dibujo." % str(e.get("busqueda", ""))[:40])
                    e.update(tipo="ilustracion", objeto=e.get("titulo") or e.get("busqueda") or "", sin_foto=True)
                    salida.append(e)
                    continue
                if not r and getattr(config, "FOTOS_WIKIMEDIA", True):          # primero lo REAL: la cosa de la que habla el video
                    from . import wikimedia
                    r = wikimedia.buscar_imagen(e.get("busqueda", ""), usadas_wiki, filtro=TEMA_FILTRO["tokens"] or None)
                    real = bool(r)
                if not r:
                    r = buscar_foto(e.get("busqueda", ""), usadas)
                if r:
                    foto, credito = r
                    if real:
                        marco = _enmarcar(foto, e.get("titulo", ""), credito)
                        marco.resize((int(W * ZOOM), int(H * ZOOM)), Image.LANCZOS).save(ruta, quality=92)
                    else:
                        entonar(_cubrir(foto.convert("RGB"), int(W * ZOOM), int(H * ZOOM))).save(ruta, quality=90)
                    escribir_json(cred, credito)
                    e["archivo"], e["credito"] = str(ruta), credito
                else:                                    # sin foto: se intenta un dibujo del objeto; si no, ilustración con icono
                    obj = e.get("busqueda") or e.get("titulo") or ""
                    e["tipo"] = "ilustracion"
                    e["objeto"] = e.get("titulo") or obj
                    e["sin_foto"] = True
        salida.append(e)
    return salida


def respaldo_desde_pantalla(g):
    """Si Groq no dio escenas válidas: una ilustración por sección con el titular de pantalla."""
    pan = g.get("pantalla") or {}
    iconos_sec = {"gancho": "lupa", "dato": "documento", "usalo": "check"}
    return [{"sec": s, "ancla": "", "tipo": "icono", "icono": iconos_sec[s], "titulo": pan.get(s, ""), "detalle": "",
             "items": [], "busqueda": "", "efecto": "pulso"}
            for s in ("gancho", "dato", "usalo") if pan.get(s)]
