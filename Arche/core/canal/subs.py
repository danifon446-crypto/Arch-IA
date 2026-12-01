"""Texto en pantalla y subtítulos (se dibujan con Pillow: no se pasa texto de nadie a FFmpeg)."""
import math
import re

from PIL import Image, ImageDraw

from . import config
from .util import fuente

P = config.PALETA
ANCHO_TXT = config.ZONA_SEGURA[1] - config.ZONA_SEGURA[0]      # 860
_medidor = ImageDraw.Draw(Image.new("RGB", (1, 1)))


def _ancho(s, f):
    return _medidor.textlength(s, font=f)


def _lineas(palabras, f, max_w):
    lineas, actual = [], []
    for p in palabras:
        prueba = " ".join(actual + [p])
        if actual and _ancho(prueba, f) > max_w:
            lineas.append(actual)
            actual = [p]
        else:
            actual.append(p)
    if actual:
        lineas.append(actual)
    return lineas


# ---- subtítulos palabra por palabra -------------------------------------------
def agrupar(palabras, max_pal=3, max_car=15):
    """Agrupa palabras en trozos cortos de lectura; corta en signos de puntuación."""
    grupos, actual = [], []
    for p in palabras:
        actual.append(p)
        largo = len(" ".join(x["w"] for x in actual))
        fin = re.search(r"[.,;:?!]$", p["w"]) is not None
        if len(actual) >= max_pal or largo >= max_car or (fin and len(actual) >= 2) or \
                (len(actual) >= 1 and fin and re.search(r"[.?!]$", p["w"])):
            grupos.append(actual)
            actual = []
    if actual:
        grupos.append(actual)
    # cada grupo dura hasta que empieza el siguiente (sin parpadeos entre grupos de una misma sección)
    for i, g in enumerate(grupos):
        g_t0 = g[0]["t0"]
        sig = grupos[i + 1][0] if i + 1 < len(grupos) else None
        fin_t = g[-1]["t1"] + 0.15
        if sig and sig["sec"] == g[-1]["sec"]:
            fin_t = max(fin_t, min(sig["t0"], g[-1]["t1"] + 0.6))
        for p in g:
            p["_g0"], p["_g1"] = g_t0, fin_t
    return grupos


def _srt_tiempo(t):
    ms = int(round(t * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def srt(grupos):
    filas = []
    for i, g in enumerate(grupos, 1):
        filas.append("%d\n%s --> %s\n%s\n" % (i, _srt_tiempo(g[0]["_g0"]), _srt_tiempo(g[0]["_g1"]),
                                              " ".join(p["w"] for p in g)))
    return "\n".join(filas)


def grupo_en(grupos, t):
    for g in grupos:
        if g[0]["_g0"] <= t < g[0]["_g1"]:
            return g
    return None


def capa_subtitulo(grupo, activo, tam=108):
    f = fuente(tam)
    palabras = [p["w"] for p in grupo]
    lineas = _lineas(palabras, f, ANCHO_TXT)
    alto = int(tam * 1.35)
    img = Image.new("RGBA", (ANCHO_TXT + 40, alto * len(lineas) + 24), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    i = 0
    for n, linea in enumerate(lineas):
        total = _ancho(" ".join(linea), f)
        x = (img.width - total) / 2
        y = 8 + n * alto
        for w in linea:
            col = P["naranja"] if i == activo else P["texto"] if i < activo else P["apagado"]
            d.text((x, y), w, font=f, fill=col, stroke_width=9, stroke_fill=(0, 0, 0))
            x += _ancho(w + " ", f)
            i += 1
    return img


# ---- titulares y rótulos --------------------------------------------------------
def capa_titular(texto):
    palabras = texto.split()
    for tam in range(88, 46, -6):
        f = fuente(tam)
        lineas = _lineas(palabras, f, ANCHO_TXT + 20)
        if len(lineas) <= 2:
            break
    alto = int(tam * 1.18)
    img = Image.new("RGBA", (ANCHO_TXT + 60, alto * len(lineas) + 30), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for n, linea in enumerate(lineas):
        total = _ancho(" ".join(linea), f)
        x = (img.width - total) / 2
        for w in linea:
            col = P["naranja"] if re.search(r"\d", w) else P["texto"]
            d.text((x, 10 + n * alto), w, font=f, fill=col, stroke_width=8, stroke_fill=(0, 0, 0))
            x += _ancho(w + " ", f)
    return img


def capa_chip(texto):
    f = fuente(38)
    w = int(_ancho(texto, f)) + 64
    img = Image.new("RGBA", (w, 76), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((2, 2, w - 3, 73), radius=36, outline=P["naranja"], width=4)
    d.text((32, 14), texto, font=f, fill=P["naranja"])
    return img


def capa_marca():
    f = fuente(34)
    texto = "  ".join(config.SERIE_PANTALLA)      # letras espaciadas
    w = int(_ancho(texto, f)) + 20
    img = Image.new("RGBA", (w, 100), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.text((10, 0), texto, font=f, fill=P["apagado"])
    sub = getattr(config, "MARCA_SUB", "")
    if sub:
        g = fuente(25)
        s2 = " ".join(sub)
        w2 = _ancho(s2, g)
        x0 = (w - w2) / 2 + 14
        d.text((x0, 52), s2, font=g, fill=P["naranja"])
        cx, cy, r = x0 - 22, 66, 11                  # hexágono de Arché junto a la firma
        pts = [(cx + r * math.cos(math.radians(30 + 60 * k)), cy + r * math.sin(math.radians(30 + 60 * k))) for k in range(6)]
        d.polygon(pts, outline=P["naranja"], fill=P["rojo"])
    else:
        d.line((w / 2 - 40, 58, w / 2 + 40, 58), fill=P["naranja"], width=4)
    return img


def capa_nota(texto, tam=36):
    f = fuente(tam)
    lineas = _lineas(texto.split(), f, ANCHO_TXT)
    alto = int(tam * 1.3)
    img = Image.new("RGBA", (ANCHO_TXT + 40, alto * len(lineas) + 10), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for n, linea in enumerate(lineas):
        s = " ".join(linea)
        d.text(((img.width - _ancho(s, f)) / 2, 4 + n * alto), s, font=f, fill=P["apagado"], stroke_width=4,
               stroke_fill=(0, 0, 0))
    return img


def capa_aviso(texto):
    """Etiqueta compacta con ícono «i» (discreta): paleta del canal, texto pequeño pero legible."""
    f = fuente(27)
    w = int(_ancho(texto, f)) + 82
    img = Image.new("RGBA", (w, 56), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((1, 1, w - 2, 54), radius=27, fill=(30, 26, 25, 235), outline=P["naranja"], width=2)
    d.ellipse((12, 12, 42, 42), outline=P["naranja"], width=3)
    d.text((27, 27), "i", font=fuente(24), fill=P["naranja"], anchor="mm")
    d.text((54, 28), texto, font=f, fill=P["texto"], anchor="lm")
    return img


def con_alfa(img, k):
    if k >= 0.999:
        return img
    out = img.copy()
    out.putalpha(img.getchannel("A").point(lambda v: int(v * max(0.0, k))))
    return out
