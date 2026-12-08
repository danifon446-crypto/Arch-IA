"""Escenas animadas a pantalla completa: ilustran lo que se dice con iconos, ondas, flechas, cifras y barras.

dibujar(escena, tl, fondo, nivel) pinta la escena sobre `fondo` (RGB 1080×1920) en el instante `tl`
(segundos desde que empezó la escena). Todo es geometría dibujada con Pillow: sin GPU, sin derechos de autor.

Tipos: titular (gancho) · icono · flujo · hub · anatomia · proceso · cifra · barras · lista · pasos · comparar · foto
"""
import math
import os
import re

import numpy as np
from PIL import Image, ImageDraw

from . import config, iconos
from .util import fuente

P = config.PALETA
W, H = config.W, config.H
CX = W // 2
NARANJA, ROJO, TEXTO, APAGADO = P["naranja"], P["rojo"], P["texto"], P["apagado"]
PANEL = (34, 30, 29)
ZOOM_FOTO = 1.12

_medidor = ImageDraw.Draw(Image.new("RGB", (1, 1)))
_caches = {"texto": {}, "capa": {}, "img": {}}


# ---- utilidades -------------------------------------------------------------------------
def suave(x):
    x = min(max(x, 0.0), 1.0)
    return 1 - (1 - x) ** 3


def rebote(x):
    x = min(max(x, 0.0), 1.0)
    c1 = 1.70158
    return 1 + (c1 + 1) * (x - 1) ** 3 + c1 * (x - 1) ** 2


def _envolver(s, f, ancho):
    lineas, actual = [], ""
    for p in s.split():
        prueba = (actual + " " + p).strip()
        if actual and _medidor.textlength(prueba, font=f) > ancho:
            lineas.append(actual)
            actual = p
        else:
            actual = prueba
    if actual:
        lineas.append(actual)
    return lineas or [""]


def capa_texto(s, tam, col=TEXTO, ancho=900, max_lineas=2, tam_min=34, stroke=5, alinear="centro"):
    clave = (s, tam, col, ancho, max_lineas, stroke, alinear)
    c = _caches["texto"]
    if clave in c:
        return c[clave]
    for t in range(tam, tam_min - 1, -4):
        f = fuente(t)
        lineas = _envolver(s, f, ancho)
        if len(lineas) <= max_lineas and all(_medidor.textlength(l, font=f) <= ancho for l in lineas):
            break
    alto = int(t * 1.22)
    img = Image.new("RGBA", (ancho + 2 * stroke + 8, alto * len(lineas) + 2 * stroke + 8), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for i, l in enumerate(lineas):
        w = _medidor.textlength(l, font=f)
        x = (img.width - w) / 2 if alinear == "centro" else stroke + 4
        d.text((x, stroke + 4 + i * alto), l, font=f, fill=col, stroke_width=stroke, stroke_fill=(0, 0, 0))
    c[clave] = img
    return img


def pegar(f, capa, cx, cy, alfa=1.0, escala=1.0):
    if alfa <= 0.01 or escala <= 0.01:
        return
    if abs(escala - 1.0) > 0.005:
        capa = capa.resize((max(2, int(capa.width * escala)), max(2, int(capa.height * escala))), Image.BILINEAR)
    if alfa < 0.995:
        capa = capa.copy()
        capa.putalpha(capa.getchannel("A").point(lambda v: int(v * alfa)))
    f.paste(capa, (int(cx - capa.width / 2), int(cy - capa.height / 2)), capa)


FOCO = {"p": None}          # punto de la pantalla que la escena está señalando (el orbe-guía lo mira)
COL_TONO = {"verde": (60, 190, 110), "ambar": (240, 180, 50), "rojo": (225, 70, 70), "azul": (90, 160, 220), "": NARANJA}


def pegar_icono(f, nombre, cx, cy, tam, alfa=1.0, pop=1.0, tono=""):
    pegar(f, iconos.icono(nombre, tono), cx, cy, alfa, tam / 512.0 * pop)


def brillo(f, cx, cy, radio, fuerza, tono=""):
    """Resplandor suave detrás de un elemento (naranja, o el color con significado)."""
    col = COL_TONO.get(tono, NARANJA)
    g = _caches["img"].get(("glow", col))
    if g is None:
        n = 400
        yy, xx = np.mgrid[0:n, 0:n]
        d = np.hypot(xx - n / 2, yy - n / 2) / (n / 2)
        a = np.clip(1 - d, 0, 1) ** 2.2
        arr = np.zeros((n, n, 4), np.uint8)
        arr[..., 0], arr[..., 1], arr[..., 2] = col
        arr[..., 3] = (a * 255).astype(np.uint8)
        g = _caches["img"][("glow", col)] = Image.fromarray(arr, "RGBA")
    pegar(f, g, cx, cy, min(1.0, fuerza), radio * 2 / 400.0)


def fondo_base():
    """Fondo de todas las escenas: degradado oscuro con los hexágonos de la marca muy tenues."""
    b = _caches["img"].get("base")
    if b is None:
        yy, xx = np.mgrid[0:H, 0:W]
        d = np.clip(np.hypot((xx - CX) / 760.0, (yy - 800) / 1050.0), 0, 1)
        c0, c1 = np.array([42, 35, 31], float), np.array([19, 19, 19], float)
        arr = (c0 + (c1 - c0) * d[..., None]).astype(np.uint8)
        b = Image.fromarray(arr, "RGB")
        dr = ImageDraw.Draw(b)
        for r, col, ang in ((560, (36, 30, 27), 14), (430, (46, 30, 22), 41), (300, (48, 26, 26), 18)):
            pts = [(CX + r * math.cos(math.radians(ang + 60 * k)), 800 + r * math.sin(math.radians(ang + 60 * k)))
                   for k in range(6)]
            dr.line(pts + [pts[0]], fill=col, width=4, joint="curve")
        _caches["img"]["base"] = b
    return b


# ---- piezas animadas -----------------------------------------------------------------
def ondas(f, cx, cy, tl, r0=190, r1=520, tono=""):
    ov = Image.new("RGBA", (1100, 1100), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    for k in range(3):
        ph = (tl * 0.55 + k / 3.0) % 1.0
        r = r0 + (r1 - r0) * ph
        a = int(255 * (1 - ph) ** 1.6 * min(1.0, tl * 2))
        d.ellipse((550 - r, 550 - r, 550 + r, 550 + r), outline=COL_TONO.get(tono, NARANJA) + (a,), width=7)
    f.paste(ov, (int(cx - 550), int(cy - 550)), ov)


def flecha(f, x0, x1, y, p, col=TEXTO, grosor=11):
    if p <= 0:
        return
    xe = x0 + (x1 - x0) * suave(p)
    d = ImageDraw.Draw(f)
    d.line((x0, y, xe, y), fill=col, width=grosor)
    if p > 0.8:
        d.polygon([(xe + 4, y), (xe - 28, y - 22), (xe - 28, y + 22)], fill=col)


def _barra_titulo(f, e, tl, y=500):
    if e.get("titulo") and e["tipo"] in ("flujo", "barras", "lista", "pasos"):
        pegar(f, capa_texto(e["titulo"].upper(), 46, APAGADO, 900, 2), CX, y, suave(tl / 0.4))


# ---- plantillas ---------------------------------------------------------------------
def _icono(f, e, tl, nivel):
    cx, cy = CX, 690
    efecto, tono = e.get("efecto", ""), e.get("color", "")
    brillo(f, cx, cy, 640, 0.55 + 0.15 * math.sin(tl * 2.2) + 0.25 * nivel, tono)
    if efecto == "ondas":
        ondas(f, cx, cy, tl, 230, 560, tono)
    pulso = 1 + (0.06 * math.sin(tl * 5.5) if efecto == "pulso" else 0.015 * math.sin(tl * 2.0))
    pegar_icono(f, e.get("icono", "hexagono"), cx, cy + 10 * math.sin(tl * 1.5), 520,
                min(1.0, tl * 5), rebote(tl / 0.55) * pulso, tono)
    if e.get("titulo"):
        pegar(f, capa_texto(e["titulo"], 88, TEXTO, 940, 2), CX, 1040 - (1 - suave((tl - 0.3) / 0.4)) * 24,
              suave((tl - 0.3) / 0.35))
    if e.get("detalle"):
        pegar(f, capa_texto(e["detalle"], 54, COL_TONO.get(tono, NARANJA), 700, 3), CX, 1210, suave((tl - 0.55) / 0.35))


def _flujo(f, e, tl, nivel):
    items = e.get("items", [])[:3]
    n = len(items)
    if n == 0:
        return _icono(f, e, tl, nivel)
    _barra_titulo(f, e, tl, 530)
    tam = 360 if n == 2 else 280
    xs = [260, 820] if n == 2 else [185, 540, 895]
    y = 830
    brillo(f, CX, y, 640, 0.4 + 0.1 * math.sin(tl * 2))
    for i, it in enumerate(items):
        d = i * 0.6
        a = suave((tl - d) / 0.4)
        pegar_icono(f, it.get("icono", "hexagono"), xs[i], y + 8 * math.sin(tl * 1.4 + i), tam, min(1, a * 3),
                    rebote((tl - d) / 0.5), it.get("color", ""))
        pegar(f, capa_texto(it.get("texto", ""), 46, TEXTO, 330 if n == 2 else 290, 2, stroke=4),
              xs[i], y + tam / 2 + 70, suave((tl - d - 0.2) / 0.35))
    for i in range(n - 1):
        d = (i + 1) * 0.6 - 0.15
        sep = 24
        flecha(f, xs[i] + tam / 2 + sep, xs[i + 1] - tam / 2 - sep, y, (tl - d) / 0.45)
        via = str(items[i].get("via", "")).strip()
        if via:
            hueco = int(xs[i + 1] - xs[i] - tam - 2 * sep + 40)
            pegar(f, capa_texto(via, 36, NARANJA, max(hueco, 120), 3, 24, 4), (xs[i] + xs[i + 1]) / 2, y - 78,
                  suave((tl - d - 0.3) / 0.35))


def _cifra(f, e, tl, nivel):
    brillo(f, CX, 820, 600, 0.5 + 0.2 * nivel)
    if e.get("icono"):
        pegar_icono(f, e["icono"], CX, 560, 280, min(1, tl * 5), rebote(tl / 0.5))
    titulo = e.get("titulo", "")
    m = re.match(r"^(\D*?)(\d+(?:[.,]\d+)?)(\D*)$", titulo)
    texto = titulo
    if m:
        num = float(m.group(2).replace(",", "."))
        v = num * suave(tl / 1.0)
        dec = "," in m.group(2) or "." in m.group(2)
        texto = m.group(1) + (("%.1f" % v).replace(".", ",") if dec else "%d" % round(v)) + m.group(3)
    ancho = 940
    capa = capa_texto(texto, _tam_fijo(titulo, 310, ancho), NARANJA, ancho, 1, 40, 7)   # tamaño fijo: no «baila» al contar
    pegar(f, capa, CX, 890, suave(tl / 0.3), 0.92 + 0.08 * rebote(tl / 0.5))
    if e.get("detalle"):
        pegar(f, capa_texto(e["detalle"], 58, TEXTO, 900, 2), CX, 1100, suave((tl - 0.5) / 0.4))


def _tam_fijo(s, tam, ancho):
    for t in range(tam, 59, -4):
        if _medidor.textlength(s, font=fuente(t)) <= ancho:
            return t
    return 60


def _barras(f, e, tl, nivel):
    items = [it for it in e.get("items", []) if isinstance(it.get("valor"), (int, float))][:4]
    if not items:
        return _icono(f, e, tl, nivel)
    _barra_titulo(f, e, tl, 545)
    n = len(items)
    mx = max(it["valor"] for it in items) or 1
    sep = min(270, 900 / n)
    ancho = min(190, sep - 40)
    base = 1190
    alto = 500
    d = ImageDraw.Draw(f)
    d.line((CX - sep * n / 2 - 20, base, CX + sep * n / 2 + 20, base), fill=(90, 80, 72), width=5)
    for i, it in enumerate(items):
        x = CX + (i - (n - 1) / 2) * sep
        p = suave((tl - 0.2 * i - 0.15) / 0.9)
        h = max(6, alto * it["valor"] / mx * p)
        col = NARANJA if i % 2 == 0 else ROJO
        d.rounded_rectangle((x - ancho / 2, base - h, x + ancho / 2, base), radius=18, fill=col)
        v = it["valor"]
        txt = ("%d" % round(v * p)) if float(v).is_integer() else ("%.1f" % (v * p)).replace(".", ",")
        pegar(f, capa_texto(txt, 74, TEXTO, int(sep), 1, 40, 5), x, base - h - 52, suave((tl - 0.2 * i) / 0.3))
        pegar(f, capa_texto(it.get("texto", ""), 42, TEXTO, int(sep - 10), 2, 28, 4), x, base + 58,
              suave((tl - 0.2 * i - 0.1) / 0.4))


def _fila(e, i, texto, numerada):
    clave = ("fila", id(e), i)
    c = _caches["capa"]
    if clave in c:
        return c[clave]
    img = Image.new("RGBA", (900, 150), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 8, 899, 142), radius=30, fill=PANEL + (255,), outline=(70, 50, 38), width=3)
    if numerada:
        d.ellipse((26, 33, 112, 119), outline=NARANJA, width=6)
        t = str(i + 1)
        f = fuente(52)
        d.text((69, 77), t, font=f, fill=NARANJA, anchor="mm")
    else:
        ic = iconos.icono("check").resize((96, 96), Image.LANCZOS)
        img.paste(ic, (22, 27), ic)
    t = capa_texto(texto, 50, TEXTO, 690, 2, 34, 4, alinear="izq")
    img.paste(t, (135, 75 - t.height // 2), t)
    c[clave] = img
    return img


def _lista(f, e, tl, nivel, numerada=False):
    items = [str(x) for x in e.get("items", [])][:4]
    if not items:
        return _icono(f, e, tl, nivel)
    from . import escenas4
    if e.get("titulo"):
        escenas4._titular(f, e, tl, 330)
    n = len(items)
    y0 = 880 - (n - 1) * 90
    t_todos = (n - 1) * 0.7 + 0.45
    ya = int((tl - t_todos) / 1.2) % n if tl > t_todos else -1        # cuando ya salieron todas, el resalte va pasando de una a otra: nada se queda quieto
    for i, t in enumerate(items):
        a = suave((tl - i * 0.7) / 0.45)
        activa = (i == ya)
        if activa:
            brillo(f, CX, y0 + i * 180, 420, 0.35, "")
        pegar(f, _fila(e, i, t, numerada), CX + (1 - a) * 90, y0 + i * 180, a * (1.0 if (ya < 0 or activa) else 0.6), 1.04 if activa else 1.0)


def _comparar(f, e, tl, nivel):
    """Mito y realidad en secuencia: primero sale el mito, se tacha, y recién entonces aparece la verdad."""
    items = [str(x) for x in e.get("items", [])][:2]
    if len(items) < 2:
        return _icono(f, e, tl, nivel)
    t_tacha, t_real = 1.5, 1.9
    for i, (rot, col, ic, tono) in enumerate((("LO QUE SE CREE", ROJO, "cruz", "rojo"), ("LA REALIDAD", NARANJA, "check", "verde"))):
        clave = ("cmp", id(e), i)
        capa = _caches["capa"].get(clave)
        if capa is None:
            capa = Image.new("RGBA", (960, 470), (0, 0, 0, 0))
            d = ImageDraw.Draw(capa)
            borde = COL_TONO["rojo"] if i == 0 else COL_TONO["verde"]
            d.rounded_rectangle((0, 0, 959, 469), radius=40, fill=PANEL + (255,), outline=borde, width=7)
            d.text((44, 34), rot, font=fuente(44), fill=borde)
            ic_img = iconos.icono(ic, "rojo" if i == 0 else "verde").resize((200, 200), Image.LANCZOS)
            capa.paste(ic_img, (36, 175), ic_img)
            t = capa_texto(items[i], 68, TEXTO, 620, 4, 36, 5, alinear="izq")
            capa.paste(t, (270, 285 - t.height // 2 + 10), t)
            _caches["capa"][clave] = capa
        if i == 0:
            a = suave(tl / 0.4)
            apagado = suave((tl - t_tacha) / 0.4)
            x = CX + (1 - a) * -300 + (math.sin(tl * 40) * 8 * (1 - apagado) if tl > t_tacha and tl < t_tacha + 0.3 else 0)
            pegar(f, capa, x, 610 + apagado * -20, a * (1 - 0.55 * apagado), 1.0 - 0.06 * apagado)
            if tl > t_tacha:                                   # raya que tacha el mito
                p = suave((tl - t_tacha) / 0.3)
                y = 610 - 20 * apagado
                ImageDraw.Draw(f).line((CX - 430, y + 40, CX - 430 + 860 * p, y - 20), fill=COL_TONO["rojo"], width=12)
        else:
            if tl < t_real:
                continue
            a = suave((tl - t_real) / 0.45)
            pulso = 1 + 0.015 * math.sin(tl * 4)
            brillo(f, CX, 1130, 620, 0.5 * a, "verde")
            pegar(f, capa, CX + (1 - a) * 300, 1130, a, (0.92 + 0.08 * rebote((tl - t_real) / 0.5)) * (1 + 0.02 * math.sin(tl * 7)) * pulso)


def _capa_titular(texto):
    """Titular enorme: las palabras con cifras y la última van en naranja."""
    c = _caches["texto"]
    clave = ("titular", texto)
    if clave in c:
        return c[clave]
    palabras = texto.split()
    for tam in range(150, 69, -6):
        f = fuente(tam)
        lineas = _envolver(texto, f, 900)
        if len(lineas) <= 3 and all(_medidor.textlength(l, font=f) <= 900 for l in lineas):
            break
    alto = int(tam * 1.18)
    img = Image.new("RGBA", (960, alto * len(lineas) + 30), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cont = 0
    for n, linea in enumerate(lineas):
        ws = linea.split()
        total = _medidor.textlength(linea, font=f)
        x = (img.width - total) / 2
        for w in ws:
            cont += 1
            col = NARANJA if (re.search(r"\d", w) or cont == len(palabras)) else TEXTO
            d.text((x, 10 + n * alto), w, font=f, fill=col, stroke_width=9, stroke_fill=(0, 0, 0))
            x += _medidor.textlength(w + " ", font=f)
    c[clave] = img
    return img


def _titular(f, e, tl, nivel):
    """Tarjeta de gancho: lo primero que se ve y se oye; frena el dedo."""
    brillo(f, CX, 800, 760, 0.6 + 0.25 * nivel)
    pegar_icono(f, e.get("icono", "alerta"), CX, 800, 820, 0.14, 1.0 + 0.05 * math.sin(tl * 3.0))
    capa = _capa_titular(e.get("titulo", ""))
    k = 0.62 + 0.38 * rebote(tl / 0.42)
    zoom = 1.0 + 0.04 * min(tl, 3.0) / 3.0
    pegar(f, capa, CX, 800, min(1.0, tl * 7), k * zoom)
    ancho = int(capa.width * 0.7 * suave((tl - 0.25) / 0.5))
    if ancho > 4:
        yy = 800 + capa.height * k * zoom / 2 + 14
        ImageDraw.Draw(f).rounded_rectangle((CX - ancho / 2, yy, CX + ancho / 2, yy + 12), radius=6, fill=NARANJA)


def _hub(f, e, tl, nivel):
    """Algo en el centro y las cosas que lo rodean (router y dispositivos, banco y cobros…)."""
    items = [it for it in e.get("items", []) if isinstance(it, dict)][:5]
    n = len(items)
    if n < 2:
        return _icono(f, e, tl, nivel)
    cy = 885
    brillo(f, CX, cy, 640, 0.45 + 0.1 * math.sin(tl * 2))
    if e.get("efecto") == "ondas":
        ondas(f, CX, cy, tl, 150, 480)
    ang0 = -90 if n % 2 else -90 + 180 / n
    pts = [(CX + 285 * math.cos(math.radians(ang0 + 360 * i / n)), cy + 340 * math.sin(math.radians(ang0 + 360 * i / n)))
           for i in range(n)]
    d = ImageDraw.Draw(f)
    for i, (px, py) in enumerate(pts):
        p = suave((tl - 0.3 - i * 0.45) / 0.45)
        if p <= 0:
            continue
        vx, vy = px - CX, py - cy
        dist = math.hypot(vx, vy)
        ux, uy = vx / dist, vy / dist
        x0, y0, x1, y1 = CX + ux * 150, cy + uy * 150, CX + ux * (dist - 100), cy + uy * (dist - 100)
        d.line((x0, y0, x0 + (x1 - x0) * p, y0 + (y1 - y0) * p), fill=(120, 74, 40), width=6)
        if p >= 1:                                         # un puntito viaja por la línea: algo se está transmitiendo
            ph = (tl * 0.7 + i * 0.23) % 1.0
            d.ellipse((x0 + (x1 - x0) * ph - 9, y0 + (y1 - y0) * ph - 9, x0 + (x1 - x0) * ph + 9, y0 + (y1 - y0) * ph + 9),
                      fill=NARANJA)
    pegar_icono(f, e.get("icono", "hexagono"), CX, cy, 330, min(1, tl * 5), rebote(tl / 0.5), e.get("color", ""))
    if e.get("titulo"):
        pegar(f, capa_texto(e["titulo"], 48, NARANJA, 340, 2, 30, 5), CX, cy + 225, suave((tl - 0.3) / 0.4))
    for i, (px, py) in enumerate(pts):
        dl = 0.3 + i * 0.45
        a = suave((tl - dl) / 0.4)
        pegar_icono(f, items[i].get("icono", "hexagono"), px, py, 210, min(1, a * 3), rebote((tl - dl) / 0.5), items[i].get("color", ""))
        pegar(f, capa_texto(items[i].get("texto", ""), 40, TEXTO, 250, 2, 26, 4), px, py + 140, suave((tl - dl - 0.2) / 0.35))


def _anatomia(f, e, tl, nivel):
    """Un objeto grande con sus partes señaladas y rotuladas (como en los reels de referencia)."""
    partes = [it for it in e.get("items", []) if isinstance(it, dict) and str(it.get("texto", "")).strip()][:4]
    if not partes:
        return _icono(f, e, tl, nivel)
    tam, cx, cy = 480, CX, 800
    x0, y0 = cx - tam / 2, cy - tam / 2
    brillo(f, cx, cy, 560, 0.5 + 0.15 * math.sin(tl * 2))
    pegar_icono(f, e.get("icono", "hexagono"), cx, cy, tam, min(1, tl * 5), rebote(tl / 0.5))
    izq = [p for p in partes if float(p.get("x", 0.5)) < 0.5]
    der = [p for p in partes if float(p.get("x", 0.5)) >= 0.5]
    while len(izq) > 2 and len(izq) > len(der) + 1:
        der.append(izq.pop())
    while len(der) > 2 and len(der) > len(izq) + 1:
        izq.append(der.pop())
    d = ImageDraw.Draw(f)
    orden = 0
    for lado, grupo in (("izq", izq), ("der", der)):
        grupo = sorted(grupo, key=lambda p: float(p.get("y", 0.5)))
        ys = []
        for p in grupo:
            y = y0 + min(max(float(p.get("y", 0.5)), 0.15), 0.85) * tam
            if ys and y - ys[-1] < 150:
                y = ys[-1] + 150
            ys.append(min(y, 1120))
        for p, yl in zip(grupo, ys):
            dl = 0.6 + orden * 0.8
            orden += 1
            clave = ("anat", id(e), p.get("texto"))
            capa = _caches["capa"].get(clave)
            if capa is None:
                capa = Image.new("RGBA", (310, 120), (0, 0, 0, 0))
                dd = ImageDraw.Draw(capa)
                dd.rounded_rectangle((0, 0, 309, 119), radius=26, fill=PANEL + (255,), outline=NARANJA, width=4)
                t = capa_texto(str(p["texto"]), 38, TEXTO, 270, 3, 24, 3)
                capa.paste(t, (155 - t.width // 2, 60 - t.height // 2), t)
                _caches["capa"][clave] = capa
            lx = 165 if lado == "izq" else 915
            ex = lx + (155 if lado == "izq" else -155)
            px = x0 + min(max(float(p.get("x", 0.5)), 0.2), 0.8) * tam
            py = y0 + min(max(float(p.get("y", 0.5)), 0.2), 0.8) * tam
            a = suave((tl - dl) / 0.4)
            pegar(f, capa, lx, yl, a)
            g = suave((tl - dl - 0.15) / 0.4)
            if g > 0:
                d.line((ex, yl, ex + (px - ex) * g, yl + (py - yl) * g), fill=NARANJA, width=5)
            if g >= 1:
                r = 15 + 5 * math.sin(tl * 5 + orden)
                d.ellipse((px - r, py - r, px + r, py + r), outline=NARANJA, width=4)
                d.ellipse((px - 7, py - 7, px + 7, py + 7), fill=NARANJA)
    if e.get("titulo"):
        pegar(f, capa_texto(e["titulo"], 64, TEXTO, 900, 2), CX, 1160, suave((tl - 0.2) / 0.4))


def _proceso(f, e, tl, nivel):
    """Pasos en vertical, cada uno con su icono y su explicación, unidos por flechas."""
    items = [it for it in e.get("items", []) if isinstance(it, dict)][:4]
    if len(items) < 2:
        return _icono(f, e, tl, nivel)
    n = len(items)
    sep = 235 if n == 4 else 265
    ys = [860 + (i - (n - 1) / 2) * sep for i in range(n)]
    d = ImageDraw.Draw(f)
    for i, it in enumerate(items):
        clave = ("proc", id(e), i)
        capa = _caches["capa"].get(clave)
        if capa is None:
            capa = Image.new("RGBA", (960, 195), (0, 0, 0, 0))
            dd = ImageDraw.Draw(capa)
            dd.rounded_rectangle((0, 0, 959, 194), radius=34, fill=PANEL + (255,), outline=(70, 50, 38), width=3)
            ic = iconos.icono(it.get("icono", "hexagono")).resize((140, 140), Image.LANCZOS)
            capa.paste(ic, (26, 27), ic)
            t = capa_texto(str(it.get("texto", "")), 54, TEXTO, 740, 3, 30, 4, alinear="izq")
            capa.paste(t, (190, 97 - t.height // 2), t)
            _caches["capa"][clave] = capa
        dl = i * 0.8
        a = suave((tl - dl) / 0.45)
        pegar(f, capa, CX + (1 - a) * 80, ys[i], a)
        if i < n - 1:
            p = suave((tl - dl - 0.45) / 0.3)
            if p > 0:
                xa, ya0, ya1 = 66 + 26 + 70, ys[i] + 100, ys[i] + 100 + (sep - 200) * p
                d.line((xa, ya0, xa, ya1 + 4), fill=TEXTO, width=8)
                if p > 0.8:
                    d.polygon([(xa, ya1 + 12), (xa - 14, ya1 - 8), (xa + 14, ya1 - 8)], fill=TEXTO)
    if e.get("titulo"):
        pegar(f, capa_texto(e["titulo"].upper(), 44, APAGADO, 900, 1), CX, 340, suave(tl / 0.4))


def _foto(e, tl, dur, i_escena):
    img = _caches["img"].get(e["archivo"])
    if img is None:
        img = _caches["img"][e["archivo"]] = Image.open(e["archivo"]).convert("RGB")
    u = min(max(tl / max(dur, 0.1), 0.0), 1.0)
    k = 1.0 + 0.10 * u
    cw, ch = img.width / k, img.height / k
    dx = (img.width - cw) * (0.5 + (0.3 if i_escena % 2 else -0.3) * (u - 0.5))
    dy = (img.height - ch) * (0.5 + 0.2 * (u - 0.5))
    return img.resize((W, H), Image.BILINEAR, box=(dx, dy, dx + cw, dy + ch))


def dibujar(e, tl, fondo, nivel=0.0, dur=5.0, i_escena=0):
    return _dibujar(e, tl, fondo, nivel, dur, i_escena)


_CLIPS = {}


def _clip_ia(e, tl, fondo):
    """Reproduce el clip generado por IA (carpeta de fotogramas a 24 fps) a pantalla completa; si se acaba, va y viene."""
    import glob
    ruta = e["clip"]
    fr = _CLIPS.get(ruta)
    if fr is None:
        fr = _CLIPS[ruta] = sorted(glob.glob(os.path.join(ruta, "f*.jpg")))
    if not fr:
        return fondo
    n = len(fr)
    k = int(max(tl, 0) * 24)
    k = k % (2 * n - 2) if n > 1 else 0
    if n > 1 and k >= n:
        k = 2 * n - 2 - k
    im = Image.open(fr[k]).convert("RGB")
    return _cubrir_pantalla(im)


def _cubrir_pantalla(im):
    s = max(W / im.width, H / im.height)
    im = im.resize((int(im.width * s) + 1, int(im.height * s) + 1), Image.BILINEAR)
    x, y = (im.width - W) // 2, (im.height - H) // 2
    return im.crop((x, y, x + W, y + H))


def _dibujar(e, tl, fondo, nivel=0.0, dur=5.0, i_escena=0):
    """Pinta la escena `e` en el instante `tl`. Devuelve la imagen resultante (RGB W×H)."""
    tipo = e.get("tipo", "icono")
    FOCO["p"] = None
    FOCO["lado"] = None
    if tipo == "foto" and e.get("archivo"):
        return _foto(e, tl, dur, i_escena)
    if tipo == "ia" and e.get("clip"):
        return _clip_ia(e, tl, fondo)
    from . import escenas2, escenas3
    if tipo.startswith("logica_"):                                   # compuertas y chips lógicos (core/canal/logica.py)
        from . import logica
        escenas2.escenario(fondo, e, tl)
        escenas2.atmosfera(fondo, tl)
        logica.dibujar(tipo, fondo, e, tl, dur)
        return fondo
    if tipo == "alerta":
        escenas3.alerta(fondo, e, tl)
        return fondo
    escenas2.escenario(fondo, e, tl)
    escenas2.atmosfera(fondo, tl)
    if tipo == "pregunta":
        escenas3.pregunta(fondo, e, tl, dur)
        return fondo
    if tipo == "vineta":
        escenas3.vineta(fondo, e, tl, dur)
        return fondo
    if tipo in ("ventana", "codigo", "tecla", "resultado", "proximo", "editor", "navegador"):
        from . import escenas4
        getattr(escenas4, tipo)(fondo, e, tl, dur)
        return fondo
    if tipo == "ilustracion" and (e.get("dibujo") or e.get("svg_png")):
        from . import ilustra
        ilustra.escena(fondo, e, tl, dur)
        return fondo
    if tipo in ("maqueta", "linea_tiempo", "mapa", "ejemplo"):
        escenas2.dibujar(e, tl, fondo, nivel, dur)
        return fondo
    if tipo == "flujo":
        _flujo(fondo, e, tl, nivel)
    elif tipo == "cifra":
        _cifra(fondo, e, tl, nivel)
    elif tipo == "barras":
        _barras(fondo, e, tl, nivel)
    elif tipo == "lista":
        _lista(fondo, e, tl, nivel)
    elif tipo == "pasos":
        _lista(fondo, e, tl, nivel, True)
    elif tipo == "comparar":
        _comparar(fondo, e, tl, nivel)
    elif tipo == "titular":
        _titular(fondo, e, tl, nivel)
    elif tipo == "hub":
        _hub(fondo, e, tl, nivel)
    elif tipo == "anatomia":
        _anatomia(fondo, e, tl, nivel)
    elif tipo == "proceso":
        _proceso(fondo, e, tl, nivel)
    else:
        _icono(fondo, e, tl, nivel)
    return fondo
