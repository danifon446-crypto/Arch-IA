"""Escenas de «ejemplo real»: maquetas con zoom y foco, líneas de tiempo, mapas, personajes y atmósfera.

Tipos: maqueta (navegador · mensaje) · linea_tiempo · mapa · ejemplo
Todo se dibuja con Pillow (sin GPU, sin derechos de autor). Las maquetas usan nombres inventados: nunca imitan una marca real.
"""
import json
import math
import re
import unicodedata
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from . import config, iconos
from .escenas import (FOCO, APAGADO, CX, H, NARANJA, PANEL, ROJO, TEXTO, W, _caches, brillo, capa_texto, flecha,
                      ondas, pegar, pegar_icono, rebote, suave)
from .util import fuente

REG_Y, REG_H = 340, 1000                  # zona de contenido (entre la marca y los subtítulos)
CY_REG = REG_Y + REG_H // 2


# ---- escenario: la escena llena la pantalla, no es una tarjeta sobre fondo negro --------------
_LAVADO = {"gancho": (163, 36, 43), "dato": (232, 112, 25), "usalo": (40, 120, 130), "cierre": (232, 112, 25)}


def escenario(f, e, tl):
    """Luz de color según la sección (rojo = gancho, naranja = dato, verde azulado = acción) y un icono gigante de fondo."""
    col = _LAVADO.get(e.get("sec"), (232, 112, 25))
    clave = ("lavado", col)
    lav = _caches["img"].get(clave)
    if lav is None:
        yy, xx = np.mgrid[0:H, 0:W]
        d = np.clip(np.hypot((xx - CX) / 1000.0, (yy - 880) / 1150.0), 0, 1)
        a = (1 - d) ** 2 * 0.30
        arr = np.zeros((H, W, 4), np.uint8)
        arr[..., 0], arr[..., 1], arr[..., 2] = col
        arr[..., 3] = (a * 255).astype(np.uint8)
        lav = _caches["img"][clave] = Image.fromarray(arr, "RGBA")
    f.paste(lav, (0, 0), lav)
    ic = e.get("icono")
    if ic and e.get("tipo") in ("icono", "cifra", "hub", "anatomia", "flujo", "ejemplo"):
        pegar_icono(f, ic, CX + 30 * math.sin(tl * 0.4), 880 + 20 * math.sin(tl * 0.5), 1150, 0.07, 1.0, e.get("color", ""))


# ---- atmósfera ---------------------------------------------------------------------------
def atmosfera(f, tl):
    """Un cono de luz desde arriba y partículas que flotan: da profundidad al fondo plano."""
    cono = _caches["img"].get("cono")
    if cono is None:
        yy, xx = np.mgrid[0:1500, 0:W]
        ancho = 140 + yy * 0.6
        a = np.clip(1 - np.abs(xx - CX) / ancho, 0, 1) ** 1.6 * np.clip(1 - yy / 1500.0, 0, 1) * 0.15
        arr = np.zeros((1500, W, 4), np.uint8)
        arr[..., 0], arr[..., 1], arr[..., 2] = 255, 236, 218
        arr[..., 3] = (a * 255).astype(np.uint8)
        cono = _caches["img"]["cono"] = Image.fromarray(arr, "RGBA")
        punto = Image.new("RGBA", (14, 14), (0, 0, 0, 0))
        ImageDraw.Draw(punto).ellipse((2, 2, 11, 11), fill=(255, 240, 225, 150))
        _caches["img"]["punto"] = punto
    f.paste(cono, (0, 0), cono)
    punto = _caches["img"]["punto"]
    rnd = np.random.default_rng(7)
    xs, ys, ph = rnd.random(16) * W, rnd.random(16) * 1300 + 300, rnd.random(16) * 6.28
    for i in range(16):
        x = xs[i] + 24 * math.sin(tl * 0.5 + ph[i])
        y = (ys[i] - tl * (14 + 10 * (i % 3))) % 1300 + 300
        pegar(f, punto, x, y, 0.35 + 0.35 * math.sin(tl * 1.3 + ph[i]) ** 2, 0.5 + (i % 3) * 0.3)


# ---- maquetas -----------------------------------------------------------------------------
SS = 2                                                   # las maquetas se dibujan al doble y se reducen: se ven nítidas con zoom


def _partes_url(url):
    m = re.match(r"^(https?)://([^/\s]+)(/\S*)?$", str(url).strip(), re.I)
    if m:
        esquema, host, ruta = m.group(1).lower(), m.group(2), m.group(3) or ""
    else:
        esquema, host, ruta = "https", str(url).strip().split("/")[0], ""
    labels = host.split(".")
    n = 3 if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in ("com", "org", "gov", "net", "edu", "co") else 2
    n = min(n, len(labels))
    return esquema, ".".join(labels[:-n]), ".".join(labels[-n:]), ruta


def _candado(d, x, y, s, col, abierto=False):
    d.rounded_rectangle((x, y + s * 0.42, x + s * 0.8, y + s), radius=s * 0.12, fill=col)
    r = s * 0.28
    cx = x + s * 0.4
    d.arc((cx - r, y, cx + r, y + s * 0.75), 180 + (30 if abierto else 0), 360 + (30 if abierto else 0), fill=col, width=max(2, int(s * 0.12)))


def _maq_navegador(e):
    """Navegador de CELULAR (vertical, como lo ve la gente). Devuelve (imagen RGBA, {parte: rect}) en píxeles SS."""
    k = SS
    w, h = 780 * k, 1240 * k
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=70 * k, fill=(24, 26, 31, 255), outline=(90, 95, 108, 255), width=5 * k)
    d.rounded_rectangle((300 * k, 18 * k, 480 * k, 38 * k), radius=10 * k, fill=(8, 8, 10, 255))
    d.text((60 * k, 24 * k), "9:41", font=fuente(26 * k), fill=(235, 238, 245, 255))
    partes = {}
    titulo_pag = str(e.get("pagina") or "Tienda Ejemplo")[:26]
    barra = (36 * k, 74 * k, 744 * k, 150 * k)
    d.rounded_rectangle(barra, radius=38 * k, fill=(52, 56, 66, 255))
    esquema, sub, dom, ruta = _partes_url(e.get("url", "https://tienda-ejemplo.com/pago"))
    seguro = bool(e.get("seguro", esquema == "https"))
    x = barra[0] + 26 * k
    yb = barra[1] + 16 * k
    if seguro:
        _candado(d, x, yb + 2 * k, 38 * k, (70, 200, 120, 255))
        partes["candado"] = (x - 12 * k, barra[1] + 6 * k, x + 52 * k, barra[3] - 6 * k)
        x += 64 * k
    else:
        d.polygon([(x + 19 * k, yb), (x + 40 * k, yb + 38 * k), (x - 2 * k, yb + 38 * k)], fill=(240, 190, 70, 255))
        d.text((x + 11 * k, yb + 8 * k), "!", font=fuente(26 * k), fill=(30, 30, 30, 255))
        partes["candado"] = (x - 12 * k, barra[1] + 6 * k, x + 52 * k, barra[3] - 6 * k)
        x += 58 * k
    texto = [("esquema", esquema + "://", (150, 156, 170, 255))]
    if sub:
        texto.append(("subdominio", sub + ".", (150, 156, 170, 255)))
    texto += [("dominio", dom, (255, 255, 255, 255)), ("ruta", ruta, (150, 156, 170, 255))]
    tam = 30
    while tam > 16 and sum(fuente(tam * k).getlength(tx) for _, tx, _c in texto) > (barra[2] - x - 24 * k):
        tam -= 2
    fu = fuente(tam * k)
    for clave, tx, col in texto:
        if not tx:
            continue
        wt = d.textlength(tx, font=fu)
        d.text((x, barra[1] + (76 * k - tam * k * 1.2) / 2), tx, font=fu, fill=col)
        partes[clave] = (x - 4 * k, barra[1] + 8 * k, x + wt + 4 * k, barra[3] - 8 * k)
        x += wt
    partes["pestana"] = (36 * k, 74 * k, 744 * k, 150 * k)
    # la página (todo de mentira)
    d.rounded_rectangle((20 * k, 176 * k, 760 * k, 1218 * k), radius=40 * k, fill=(240, 241, 245, 255))
    d.rectangle((20 * k, 176 * k, 760 * k, 262 * k), fill=(56, 62, 84, 255))
    d.text((52 * k, 196 * k), titulo_pag, font=fuente(40 * k), fill=(255, 255, 255, 255))
    d.rounded_rectangle((50 * k, 292 * k, 730 * k, 460 * k), radius=26 * k, fill=(205, 214, 235, 255))
    d.text((84 * k, 346 * k), "Ofertas de la semana", font=fuente(42 * k), fill=(56, 62, 84, 255))
    for j in range(2):
        for i in range(2):
            x0, y0 = (50 + i * 350) * k, (490 + j * 330) * k
            d.rounded_rectangle((x0, y0, x0 + 330 * k, y0 + 310 * k), radius=22 * k, fill=(255, 255, 255, 255), outline=(206, 210, 222, 255), width=2 * k)
            d.rounded_rectangle((x0 + 22 * k, y0 + 20 * k, x0 + 308 * k, y0 + 170 * k), radius=14 * k, fill=(222, 226, 238, 255))
            d.rounded_rectangle((x0 + 22 * k, y0 + 190 * k, x0 + 170 * k, y0 + 212 * k), radius=7 * k, fill=(170, 176, 196, 255))
            d.rounded_rectangle((x0 + 22 * k, y0 + 240 * k, x0 + 200 * k, y0 + 284 * k), radius=22 * k, fill=(232, 112, 25, 255))
    d.rounded_rectangle((50 * k, 1150 * k, 730 * k, 1206 * k), radius=28 * k, fill=(56, 62, 84, 255))
    partes["pagina"] = (20 * k, 176 * k, 760 * k, 1218 * k)
    return img, partes


def _maq_mensaje(e):
    k = SS
    w, h = 760 * k, 640 * k
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((0, 0, w - 1, h - 1), radius=40 * k, fill=(30, 32, 38, 255), outline=(78, 82, 94, 255), width=3 * k)
    d.rounded_rectangle((0, 0, w - 1, 120 * k), radius=40 * k, fill=(46, 50, 60, 255))
    d.rectangle((0, 80 * k, w, 120 * k), fill=(46, 50, 60, 255))
    d.ellipse((30 * k, 28 * k, 92 * k, 90 * k), fill=(120, 126, 142, 255))
    d.text((112 * k, 34 * k), str(e.get("remitente") or "Número desconocido")[:28], font=fuente(34 * k), fill=(255, 255, 255, 255))
    d.text((112 * k, 76 * k), "Mensaje de texto", font=fuente(22 * k), fill=(160, 166, 180, 255))
    partes = {"remitente": (20 * k, 18 * k, w - 20 * k, 104 * k)}
    cuerpo = str(e.get("texto") or "Tu cuenta será bloqueada hoy.")
    enlace = str(e.get("enlace") or "")
    fu = fuente(36 * k)
    lineas = _envolver_ss(cuerpo, fu, 620 * k)
    alto_l = 50 * k
    alto = (len(lineas) + (1 if enlace else 0)) * alto_l + 56 * k
    y0 = 170 * k
    d.rounded_rectangle((40 * k, y0, w - 60 * k, y0 + alto), radius=30 * k, fill=(64, 69, 82, 255))
    y = y0 + 26 * k
    for l in lineas:
        d.text((70 * k, y), l, font=fu, fill=(240, 242, 247, 255))
        y += alto_l
    partes["texto"] = (40 * k, y0, w - 60 * k, y)
    if enlace:
        d.text((70 * k, y), enlace, font=fu, fill=(120, 170, 255, 255))
        wl = d.textlength(enlace, font=fu)
        d.line((70 * k, y + 42 * k, 70 * k + wl, y + 42 * k), fill=(120, 170, 255, 255), width=2 * k)
        partes["enlace"] = (62 * k, y - 4 * k, 78 * k + wl, y + 50 * k)
        y += alto_l
    d.text((60 * k, y0 + alto + 20 * k), "Hoy, 3:14 p. m.", font=fuente(22 * k), fill=(150, 156, 170, 255))
    d.rounded_rectangle((30 * k, h - 96 * k, w - 30 * k, h - 30 * k), radius=33 * k, fill=(46, 50, 60, 255))
    d.text((60 * k, h - 80 * k), "Escribe un mensaje…", font=fuente(28 * k), fill=(130, 136, 150, 255))
    return img, partes


def _envolver_ss(s, f, ancho):
    lineas, actual = [], ""
    for p in s.split():
        prueba = (actual + " " + p).strip()
        if actual and f.getlength(prueba) > ancho:
            lineas.append(actual)
            actual = p
        else:
            actual = prueba
    return (lineas + [actual]) if actual else (lineas or [""])


def _maqueta_cache(e):
    clave = ("maq", json.dumps({k: e.get(k) for k in ("modelo", "url", "pagina", "seguro", "remitente", "texto", "enlace")}, sort_keys=True))
    c = _caches["img"].get(clave)
    if c is None:
        c = _caches["img"][clave] = (_maq_mensaje(e) if e.get("modelo") == "mensaje" else _maq_navegador(e))
    return c


_ETIQ_PARTE = {"candado": "Candado", "esquema": "Protocolo", "subdominio": "Subdominio", "dominio": "Dominio", "ruta": "Ruta",
               "pestana": "Pestaña", "pagina": "La página", "remitente": "Quién escribe", "texto": "El mensaje", "enlace": "El enlace"}


def _foco_defecto(e, partes):
    orden = ("candado", "dominio") if e.get("modelo") != "mensaje" else ("remitente", "texto", "enlace")
    return [{"parte": p, "texto": _ETIQ_PARTE[p]} for p in orden if p in partes]


def _maqueta(f, e, tl, dur):
    capa, partes = _maqueta_cache(e)
    foco = [fo for fo in (e.get("foco") or []) if fo.get("parte") in partes] or _foco_defecto(e, partes)
    foco = foco[:4]
    if e.get("titulo"):
        pegar(f, capa_texto(e["titulo"].upper(), 46, APAGADO, 940, 1), CX, REG_Y - 20, suave(tl / 0.4))
    cw, ch = capa.size
    t_ini = 1.0
    n = max(1, len(foco))
    largo = max(1.3, (dur - t_ini - 0.25) / n)
    esc_total = min(980.0 / cw, 960.0 / ch)                 # cabe entera en la zona de contenido

    def estado(i):
        if i < 0:
            return (cw / 2, ch / 2, esc_total)
        x0, y0, x1, y1 = partes[foco[i]["parte"]]
        s = min(esc_total * 3.6, max(esc_total * 1.2, 700.0 / max(x1 - x0, 60 * SS)))
        return ((x0 + x1) / 2, (y0 + y1) / 2, s)
    idx = int((tl - t_ini) // largo) if tl >= t_ini else -1
    idx = min(idx, len(foco) - 1)
    ant, act = estado(idx - 1), estado(idx)
    p = suave(((tl - t_ini) - idx * largo) / 0.6) if idx >= 0 else 0.0
    ccx, ccy, esc = (ant[0] + (act[0] - ant[0]) * p, ant[1] + (act[1] - ant[1]) * p, ant[2] + (act[2] - ant[2]) * p)
    entrada = suave(tl / 0.5)
    reg = Image.new("RGBA", (W, REG_H), (0, 0, 0, 0))
    gran = capa.resize((max(2, int(cw * esc)), max(2, int(ch * esc))), Image.LANCZOS)
    ox, oy = CX - ccx * esc, REG_H / 2 - ccy * esc + (1 - entrada) * 50
    reg.paste(gran, (int(ox), int(oy)), gran)
    if entrada < 1:
        reg.putalpha(reg.getchannel("A").point(lambda v: int(v * entrada)))
    if idx >= 0:                                            # oscurecer todo menos lo que se señala
        x0, y0, x1, y1 = partes[foco[idx]["parte"]]
        r = (ox + x0 * esc - 14, oy + y0 * esc - 10, ox + x1 * esc + 14, oy + y1 * esc + 10)
        FOCO["p"] = ((r[0] + r[2]) / 2, REG_Y + (r[1] + r[3]) / 2)
        a = suave(((tl - t_ini) - idx * largo) / 0.45)
        vel = Image.new("RGBA", (W, REG_H), (8, 8, 10, int(185 * a)))
        ImageDraw.Draw(vel).rounded_rectangle(r, radius=18, fill=(0, 0, 0, 0))
        reg = Image.alpha_composite(reg, vel)
        dr = ImageDraw.Draw(reg)
        pulso = 1 + 0.5 * math.sin(tl * 6)
        dr.rounded_rectangle(r, radius=18, outline=NARANJA + (int(255 * a),), width=int(5 + 2 * pulso))
        txt = foco[idx].get("texto") or _ETIQ_PARTE.get(foco[idx]["parte"], "")
        if txt and a > 0.2:
            etiq = capa_texto(txt, 50, TEXTO, 860, 2, 30, 4)
            ey = r[3] + 78 if r[3] + 78 + etiq.height / 2 < REG_H - 10 else r[1] - 78
            ey = min(max(ey, etiq.height / 2 + 10), REG_H - etiq.height / 2 - 10)
            pill = Image.new("RGBA", (etiq.width + 56, etiq.height + 22), (0, 0, 0, 0))
            ImageDraw.Draw(pill).rounded_rectangle((0, 0, pill.width - 1, pill.height - 1), radius=pill.height // 2,
                                                   fill=PANEL + (235,), outline=NARANJA + (255,), width=4)
            pill.paste(etiq, (28, 11), etiq)
            pegar_en(reg, pill, CX, ey, a)
    f.paste(reg, (0, REG_Y), reg)


def pegar_en(destino, capa, cx, cy, alfa=1.0):
    if alfa < 0.995:
        capa = capa.copy()
        capa.putalpha(capa.getchannel("A").point(lambda v: int(v * alfa)))
    destino.alpha_composite(capa, (max(0, int(cx - capa.width / 2)), max(0, int(cy - capa.height / 2))))


# ---- línea de tiempo --------------------------------------------------------------------
def _linea_tiempo(f, e, tl):
    items = [it for it in (e.get("items") or []) if isinstance(it, dict)][:6]
    if not items:
        return
    n = len(items)
    if e.get("titulo"):
        pegar(f, capa_texto(e["titulo"].upper(), 44, APAGADO, 900, 1), CX, REG_Y - 20, suave(tl / 0.4))
    y0, y1 = 470, 1190
    ys = [y0 + (y1 - y0) * i / max(n - 1, 1) for i in range(n)] if n > 1 else [900]
    xl = 330
    d = ImageDraw.Draw(f)
    paso = 0.95
    activo = min(n - 1, int(tl / paso))
    prog = min(n - 1.0, tl / paso)
    if n > 1:
        d.line((xl, ys[0], xl, ys[-1]), fill=(58, 48, 42), width=8)
        d.line((xl, ys[0], xl, ys[0] + (ys[-1] - ys[0]) * (prog / (n - 1))), fill=NARANJA, width=8)
    for i, it in enumerate(items):
        a = suave((tl - i * paso) / 0.4)
        if a <= 0:
            continue
        y = ys[i]
        viva = i == activo
        brillo(f, xl, y, 70, 0.7 * a * (1 if viva else 0.3))
        d.ellipse((xl - 17, y - 17, xl + 17, y + 17), fill=NARANJA if viva else (200, 110, 50), outline=(25, 25, 25), width=4)
        pegar(f, capa_texto(str(it.get("fecha", "")), 62, NARANJA, 270, 2, 34, 5), 175 - (1 - a) * 40, y, a)
        t = capa_texto(str(it.get("texto", "")), 46, TEXTO if viva else (214, 208, 200), 640, 3, 30, 4, alinear="izq")
        pegar(f, t, 400 + t.width / 2 + (1 - a) * 50, y, a)


# ---- mapa -----------------------------------------------------------------------------------
REGIONES = {"europa": (-12, 34, 45, 72), "mundo": (-170, -56, 180, 80), "america_latina": (-118, -56, -32, 33),
            "america_norte": (-168, 12, -52, 72), "asia": (30, -12, 150, 58), "africa": (-20, -36, 54, 38),
            "oriente_medio": (24, 12, 66, 42), "america": (-168, -56, -34, 72), "oceania": (110, -48, 180, -2)}

_ES_EN = {
    "alemania": "Germany", "francia": "France", "reino unido": "United Kingdom", "inglaterra": "United Kingdom",
    "gran bretana": "United Kingdom", "italia": "Italy", "espana": "Spain", "portugal": "Portugal", "polonia": "Poland",
    "rusia": "Russia", "union sovietica": "Russia", "urss": "Russia", "ucrania": "Ukraine", "bielorrusia": "Belarus",
    "estados unidos": "United States of America", "eeuu": "United States of America", "ee uu": "United States of America",
    "canada": "Canada", "mexico": "Mexico", "colombia": "Colombia", "venezuela": "Venezuela", "brasil": "Brazil",
    "argentina": "Argentina", "chile": "Chile", "peru": "Peru", "ecuador": "Ecuador", "bolivia": "Bolivia",
    "paraguay": "Paraguay", "uruguay": "Uruguay", "cuba": "Cuba", "panama": "Panama", "costa rica": "Costa Rica",
    "guatemala": "Guatemala", "honduras": "Honduras", "el salvador": "El Salvador", "nicaragua": "Nicaragua",
    "republica dominicana": "Dominican Rep.", "haiti": "Haiti", "china": "China", "japon": "Japan", "india": "India",
    "corea del sur": "South Korea", "corea del norte": "North Korea", "turquia": "Turkey", "grecia": "Greece",
    "austria": "Austria", "hungria": "Hungary", "rumania": "Romania", "bulgaria": "Bulgaria", "suiza": "Switzerland",
    "belgica": "Belgium", "paises bajos": "Netherlands", "holanda": "Netherlands", "dinamarca": "Denmark",
    "noruega": "Norway", "suecia": "Sweden", "finlandia": "Finland", "irlanda": "Ireland", "islandia": "Iceland",
    "republica checa": "Czechia", "chequia": "Czechia", "eslovaquia": "Slovakia", "croacia": "Croatia",
    "serbia": "Serbia", "eslovenia": "Slovenia", "bosnia": "Bosnia and Herz.", "albania": "Albania", "lituania": "Lithuania",
    "letonia": "Latvia", "estonia": "Estonia", "moldavia": "Moldova", "egipto": "Egypt", "libia": "Libya", "argelia": "Algeria",
    "marruecos": "Morocco", "tunez": "Tunisia", "sudafrica": "South Africa", "nigeria": "Nigeria", "etiopia": "Ethiopia",
    "kenia": "Kenya", "israel": "Israel", "irak": "Iraq", "iran": "Iran", "arabia saudita": "Saudi Arabia", "siria": "Syria",
    "jordania": "Jordan", "libano": "Lebanon", "afganistan": "Afghanistan", "pakistan": "Pakistan", "indonesia": "Indonesia",
    "filipinas": "Philippines", "vietnam": "Vietnam", "tailandia": "Thailand", "australia": "Australia",
    "nueva zelanda": "New Zealand", "kazajistan": "Kazakhstan", "mongolia": "Mongolia", "groenlandia": "Greenland"}


def _norm(s):
    s = unicodedata.normalize("NFD", str(s).lower())
    return re.sub(r"[^a-z0-9 ]", "", "".join(c for c in s if unicodedata.category(c) != "Mn")).strip()


def _paises():
    d = _caches["img"].get("paises")
    if d is None:
        ruta = Path(__file__).parent / "datos" / "paises.json"
        d = _caches["img"]["paises"] = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    return d


def nombre_pais(nombre):
    """Nombre en español (o inglés) -> clave del archivo de mapas, o None."""
    datos = _paises()
    n = _norm(nombre)
    if n in _ES_EN and _ES_EN[n] in datos:
        return _ES_EN[n]
    for k in datos:
        if _norm(k) == n:
            return k
    return None


def _bbox(e):
    reg = _norm(e.get("region", "")).replace(" ", "_")
    if reg in REGIONES:
        return REGIONES[reg]
    pts = []
    for it in e.get("items") or []:
        k = nombre_pais(it.get("pais", "")) if isinstance(it, dict) else None
        if k:
            for poly in _paises()[k]:
                pts += poly
    if not pts:
        return REGIONES["mundo"]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    mx, my = max((x1 - x0) * 0.35, 6), max((y1 - y0) * 0.35, 5)
    return (x0 - mx, y0 - my, x1 + mx, y1 + my)


def _proyector(bb, w, h):
    x0, y0, x1, y1 = bb
    c = math.cos(math.radians((y0 + y1) / 2))
    s = min(w / ((x1 - x0) * c), h / (y1 - y0))
    ox, oy = (w - (x1 - x0) * c * s) / 2, (h - (y1 - y0) * s) / 2
    return lambda lon, lat: (ox + (lon - x0) * c * s, oy + (y1 - lat) * s)


COL_GRUPO = [NARANJA, (150, 160, 175), ROJO, (90, 160, 200)]
TIERRA, BORDE = (50, 45, 42), (88, 72, 62)


def _mapa(f, e, tl):
    items = [it for it in (e.get("items") or []) if isinstance(it, dict) and nombre_pais(it.get("pais", ""))][:8]
    bb = _bbox(e)
    w, h = 980, 940
    proy = _proyector(bb, w, h)
    clave = ("mapa", bb)
    base = _caches["img"].get(clave)
    if base is None:
        base = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(base)
        for nombre, polys in _paises().items():
            if nombre == "Antarctica":
                continue
            for poly in polys:
                pts = [proy(*p) for p in poly]
                if max(p[0] for p in pts) < -50 or min(p[0] for p in pts) > w + 50 or max(p[1] for p in pts) < -50 or min(p[1] for p in pts) > h + 50:
                    continue
                d.polygon(pts, fill=TIERRA + (255,), outline=BORDE + (255,))
        _caches["img"][clave] = base
    if e.get("titulo"):
        pegar(f, capa_texto(e["titulo"].upper(), 44, APAGADO, 900, 1), CX, REG_Y - 20, suave(tl / 0.4))
    capa = base.copy()
    d = ImageDraw.Draw(capa)
    centros = {}
    for i, it in enumerate(items):
        k = nombre_pais(it["pais"])
        g = int(it.get("grupo", 0) or 0) % len(COL_GRUPO)
        p = suave((tl - 0.5 - i * 0.55) / 0.5)
        mezcla = tuple(int(a + (b - a) * p) for a, b in zip(TIERRA, COL_GRUPO[g]))
        mayor = max(_paises()[k], key=lambda q: len(q))
        for poly in _paises()[k]:
            pts = [proy(*q) for q in poly]
            d.polygon(pts, fill=mezcla + (255,), outline=(20, 20, 20, 255))
        pts = [proy(*q) for q in mayor]
        centros[k] = (sum(q[0] for q in pts) / len(pts), sum(q[1] for q in pts) / len(pts))
    puestas = []
    for i, it in enumerate(items):
        k = nombre_pais(it["pais"])
        et = capa_texto(str(it.get("texto") or it["pais"]), 30, TEXTO, 260, 2, 22, 4)
        x, y = centros[k][0], centros[k][1]
        for _ in range(8):                              # si choca con otra etiqueta, se baja
            if all(abs(x - px) > (et.width + pw) / 2 or abs(y - py) > (et.height + ph) / 2 for px, py, pw, ph in puestas):
                break
            y += et.height * 0.9
        puestas.append((x, y, et.width, et.height))
        p = suave((tl - 0.9 - i * 0.55) / 0.4)
        if p > 0:
            pegar_en(capa, et, x, y - 4, p)
    flechas = [fl for fl in (e.get("flechas") or []) if isinstance(fl, dict)][:4]
    t_fl = 0.9 + len(items) * 0.55
    for j, fl in enumerate(flechas):
        a, b = nombre_pais(fl.get("de", "")), nombre_pais(fl.get("a", ""))
        if not (a and b and a in centros and b in centros):
            continue
        p = suave((tl - t_fl - j * 0.7) / 0.7)
        if p <= 0:
            continue
        (xa, ya), (xb, yb) = centros[a], centros[b]
        xe, ye = xa + (xb - xa) * p, ya + (yb - ya) * p
        d.line((xa, ya, xe, ye), fill=TEXTO + (255,), width=9)
        if p > 0.85:
            ang = math.atan2(yb - ya, xb - xa)
            d.polygon([(xe + 8 * math.cos(ang), ye + 8 * math.sin(ang)),
                       (xe - 30 * math.cos(ang) + 20 * math.sin(ang), ye - 30 * math.sin(ang) - 20 * math.cos(ang)),
                       (xe - 30 * math.cos(ang) - 20 * math.sin(ang), ye - 30 * math.sin(ang) + 20 * math.cos(ang))], fill=TEXTO + (255,))
    ley = [str(x) for x in (e.get("leyenda") or []) if str(x).strip()][:4]
    for i, t in enumerate(ley):
        yy = 18 + i * 44
        d.rounded_rectangle((16, yy, 46, yy + 30), radius=8, fill=COL_GRUPO[i % len(COL_GRUPO)] + (255,))
        pegar_en(capa, capa_texto(t, 32, TEXTO, 340, 1, 22, 4, alinear="izq"), 62 + 170, yy + 15)
    pegar_en(capa, capa_texto("Mapa con fronteras actuales", 28, APAGADO, 520, 1, 20, 3), 270, h - 20)
    entrada = suave(tl / 0.5)
    capa.putalpha(capa.getchannel("A").point(lambda v: int(v * entrada)))
    f.paste(capa, ((W - w) // 2, REG_Y + 20), capa)
    vivos = [nombre_pais(it["pais"]) for i, it in enumerate(items) if tl > 0.5 + i * 0.55]
    if vivos and vivos[-1] in centros:
        FOCO["p"] = ((W - w) // 2 + centros[vivos[-1]][0], REG_Y + 20 + centros[vivos[-1]][1])


# ---- personaje y ejemplo ----------------------------------------------------------------------
_PIEL = [(232, 190, 150), (200, 150, 110), (150, 105, 75), (245, 210, 180)]
_ROPA = [(232, 112, 25), (163, 36, 43), (90, 120, 160), (130, 130, 140)]


def _personaje(nombre, reaccion, tam=360):
    clave = ("pers", nombre, reaccion, tam)
    c = _caches["img"].get(clave)
    if c is not None:
        return c
    s = 3
    img = Image.new("RGBA", (tam * s, tam * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    h = sum(map(ord, str(nombre)))
    piel, ropa = _PIEL[h % len(_PIEL)], _ROPA[(h // 3) % len(_ROPA)]
    u = tam * s / 360.0
    d.rounded_rectangle((70 * u, 218 * u, 290 * u, 352 * u), radius=60 * u, fill=ropa + (255,))
    d.rectangle((158 * u, 196 * u, 202 * u, 236 * u), fill=piel + (255,))
    d.ellipse((98 * u, 40 * u, 262 * u, 214 * u), fill=piel + (255,))
    pelo = (40 + h % 40, 30 + h % 25, 28)
    d.pieslice((92 * u, 28 * u, 268 * u, 190 * u), 180, 360, fill=pelo + (255,))
    ojos = (140, 220)
    for ex in ojos:
        d.ellipse(((ex - 8) * u, 122 * u, (ex + 8) * u, 142 * u), fill=(30, 30, 30, 255))
    ceja = {"duda": (-8, 8), "alerta": (-10, -10), "ok": (0, 0)}.get(reaccion, (0, 0))
    d.line((124 * u, (104 + ceja[0]) * u, 156 * u, (100 + ceja[1]) * u), fill=pelo + (255,), width=int(7 * u))
    d.line((204 * u, (100 + ceja[1]) * u, 236 * u, (104 + ceja[0]) * u), fill=pelo + (255,), width=int(7 * u))
    if reaccion == "alerta":
        d.ellipse((166 * u, 164 * u, 194 * u, 196 * u), fill=(120, 40, 40, 255))
    elif reaccion == "ok":
        d.arc((142 * u, 150 * u, 218 * u, 196 * u), 15, 165, fill=(120, 40, 40, 255), width=int(7 * u))
    else:
        d.line((150 * u, 180 * u, 210 * u, 176 * u), fill=(120, 40, 40, 255), width=int(7 * u))
    c = img.resize((tam, tam), Image.LANCZOS)
    _caches["img"][clave] = c
    return c


def _ejemplo(f, e, tl, nivel):
    reac = e.get("reaccion") if e.get("reaccion") in ("duda", "alerta", "ok") else "duda"
    nombre = str(e.get("personaje") or "Ana")[:16]
    brillo(f, CX, 900, 620, 0.35 + 0.1 * math.sin(tl * 2))
    px, py = 320, 1010
    pegar(f, _personaje(nombre, reac, 440), px, py + 7 * math.sin(tl * 1.6), min(1, tl * 4), rebote(tl / 0.55))
    pegar(f, capa_texto(nombre, 42, APAGADO, 300, 1, 26, 4), px, py + 245, suave((tl - 0.2) / 0.3))
    ic = e.get("icono") or "telefono"
    ix, iy = 790, 1010
    FOCO["lado"] = "der"
    if e.get("efecto") == "ondas" or reac == "alerta":
        ondas(f, ix, iy, tl, 120, 330)
    pegar_icono(f, ic, ix, iy + 8 * math.sin(tl * 1.4 + 1), 330, min(1, (tl - 0.4) * 4), rebote((tl - 0.4) / 0.5))
    if e.get("texto"):
        a = suave((tl - 0.9) / 0.4)
        b = capa_texto(str(e["texto"]), 46, (30, 30, 32), 520, 4, 30, 0)
        bw, bh = b.width + 70, b.height + 56
        burbuja = Image.new("RGBA", (bw, bh + 30), (0, 0, 0, 0))
        dd = ImageDraw.Draw(burbuja)
        dd.rounded_rectangle((0, 0, bw - 1, bh - 1), radius=36, fill=(244, 240, 234, 255))
        dd.polygon([(bw * 0.2, bh - 4), (bw * 0.2 + 50, bh - 4), (bw * 0.2 + 10, bh + 28)], fill=(244, 240, 234, 255))
        burbuja.paste(b, (35, 28), b)
        pegar(f, burbuja, CX, 640 - (1 - a) * 20, a, 0.92 + 0.08 * a)
    if e.get("titulo"):
        pegar(f, capa_texto(e["titulo"], 54, NARANJA, 900, 2), CX, 1330, suave((tl - 1.5) / 0.4))


# ---- entrada -------------------------------------------------------------------------------
def dibujar(e, tl, fondo, nivel, dur):
    tipo = e.get("tipo")
    if tipo == "maqueta":
        _maqueta(fondo, e, tl, dur)
    elif tipo == "linea_tiempo":
        _linea_tiempo(fondo, e, tl)
    elif tipo == "mapa":
        _mapa(fondo, e, tl)
    elif tipo == "ejemplo":
        _ejemplo(fondo, e, tl, nivel)
