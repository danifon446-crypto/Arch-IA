"""Escenas de TUTORIAL: enseñar el programa o el resultado de verdad, no un icono que lo menciona.

ventana   — ventana de un programa con campos que se escriben solos, botones y un cursor que hace clic.
codigo    — editor de código: las líneas se escriben, se resalta lo importante.
tecla     — una tecla grande que se pulsa (y, si hace falta, el cuadro que aparece).
resultado — lo que se obtiene, en movimiento: un personaje que se mueve con las flechas, o una escena de juego.
paso      — cualquier escena puede llevar «paso»: n y «de»: N; se dibuja «PASO n DE N» y la barra de avance de pasos.

Todas dibujan a partir del tiempo de la escena (tl) y de su duración, así que no dependen de la voz ni de internet.
"""
import math
import re

import numpy as np
from PIL import Image, ImageDraw

from . import config
from .escenas import APAGADO, CX, COL_TONO, FOCO, H, NARANJA, TEXTO, W, _caches, brillo, capa_texto, pegar, rebote, suave
from .util import fuente, fuente_mono, fuente_titulo

BG = (24, 29, 36)
BG2 = (33, 39, 49)
LINEA = (62, 70, 84)
GRIS = (150, 158, 172)
BLANCO = (238, 240, 244)
X0, X1 = 70, W - 70                      # ancho de las ventanas (940 px)
_med = ImageDraw.Draw(Image.new("RGB", (1, 1)))


# ---- piezas comunes ----------------------------------------------------------------------
def _titular(f, e, tl, y=330):
    """Título grande en tipografía condensada; la última palabra va en naranja. Entra desde arriba."""
    txt = str(e.get("titulo") or "").upper().strip()
    if not txt:
        return
    clave = ("t4", txt)
    img = _caches["img"].get(clave)
    if img is None:
        palabras = txt.split()
        for tam in (120, 108, 96, 84, 72, 62):
            ft = fuente_titulo(tam)
            if _med.textlength(txt, font=ft) <= 900:
                break
        lineas = [txt]
        if _med.textlength(txt, font=ft) > 900 and len(palabras) > 1:
            m = len(palabras) // 2
            lineas = [" ".join(palabras[:m]), " ".join(palabras[m:])]
        alto = int(tam * 1.18)
        img = Image.new("RGBA", (960, alto * len(lineas) + 16), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        ultima = palabras[-1]
        for k, ln in enumerate(lineas):
            w = _med.textlength(ln, font=ft)
            x = (960 - w) / 2
            if k == len(lineas) - 1 and ln.endswith(ultima):
                resto = ln[:len(ln) - len(ultima)]
                d.text((x, 4 + k * alto), resto, font=ft, fill=BLANCO, stroke_width=5, stroke_fill=(0, 0, 0))
                d.text((x + _med.textlength(resto, font=ft), 4 + k * alto), ultima, font=ft, fill=NARANJA, stroke_width=5,
                       stroke_fill=(0, 0, 0))
            else:
                d.text((x, 4 + k * alto), ln, font=ft, fill=BLANCO, stroke_width=5, stroke_fill=(0, 0, 0))
        _caches["img"][clave] = img
    p = suave(tl / 0.35)
    pegar(f, img, CX, y - (1 - p) * 40, p)


def _sombra(f, caja, r=26, op=120):
    clave = ("sombra4", caja[2] - caja[0], caja[3] - caja[1], op)
    s = _caches["img"].get(clave)
    if s is None:
        w, h = caja[2] - caja[0] + 80, caja[3] - caja[1] + 80
        s = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(s).rounded_rectangle((40, 50, w - 40, h - 30), radius=r, fill=(0, 0, 0, op))
        from PIL import ImageFilter
        s = s.filter(ImageFilter.GaussianBlur(18))
        _caches["img"][clave] = s
    f.paste(s, (caja[0] - 40, caja[1] - 40), s)


def _marco(f, caja, titulo="", r=26):
    """Ventana con barra de título y tres botones de colores."""
    _sombra(f, caja, r)
    d = ImageDraw.Draw(f)
    d.rounded_rectangle(caja, radius=r, fill=BG, outline=LINEA, width=3)
    d.rounded_rectangle((caja[0], caja[1], caja[2], caja[1] + 58), radius=r, fill=BG2)
    d.rectangle((caja[0] + 2, caja[1] + 36, caja[2] - 2, caja[1] + 58), fill=BG2)
    for k, c in enumerate(((255, 96, 92), (255, 189, 68), (0, 202, 78))):
        d.ellipse((caja[0] + 26 + k * 34, caja[1] + 20, caja[0] + 44 + k * 34, caja[1] + 38), fill=c)
    if titulo:
        ft = fuente(26)
        w = _med.textlength(titulo, font=ft)
        d.text(((caja[0] + caja[2]) / 2 - w / 2, caja[1] + 14), titulo, font=ft, fill=GRIS)
    return d


def _cursor(f, x, y, apretado=False):
    """Flecha de ratón (negra con borde blanco); al hacer clic se encoge y suelta un aro."""
    esc = 0.85 if apretado else 1.0
    pts = [(0, 0), (0, 40), (11, 31), (19, 50), (27, 46), (19, 28), (34, 28)]
    pts = [(x + px * esc, y + py * esc) for px, py in pts]
    d = ImageDraw.Draw(f)
    d.polygon(pts, fill=(250, 250, 250), outline=(10, 10, 10))
    d.line(pts + [pts[0]], fill=(10, 10, 10), width=3)


def _aro(f, x, y, p):
    if 0 < p < 1:
        r = 14 + 56 * p
        d = ImageDraw.Draw(f)
        d.ellipse((x - r, y - r, x + r, y + r), outline=(255, 190, 120), width=max(2, int(6 * (1 - p))))


def _entre(a, b, u):
    return a + (b - a) * u


def _ruta(puntos, tl):
    """Posición del cursor siguiendo (t, x, y) con suavizado."""
    if tl <= puntos[0][0]:
        return puntos[0][1], puntos[0][2]
    for (t0, x0, y0), (t1, x1, y1) in zip(puntos, puntos[1:]):
        if tl <= t1:
            u = suave((tl - t0) / max(t1 - t0, 1e-6))
            return _entre(x0, x1, u), _entre(y0, y1, u)
    return puntos[-1][1], puntos[-1][2]


# ---- ventana con campos --------------------------------------------------------------------
def ventana(f, e, tl, dur):
    _titular(f, e, tl)
    campos = [c for c in (e.get("campos") or []) if isinstance(c, dict)][:4]
    opciones = [str(o)[:16] for o in (e.get("opciones") or [])][:4]
    botones = [str(b)[:22] for b in (e.get("botones") or [])][:3]
    sel = int(e.get("sel", 0) or 0)
    alto = 150 + len(campos) * 150 + (130 if opciones else 0) + (130 if botones else 0)
    y0 = 520
    caja = (X0, y0, X1, y0 + alto)
    p = suave(tl / 0.4)
    if p < 1:
        caja = (caja[0], caja[1] + int((1 - p) * 90), caja[2], caja[3] + int((1 - p) * 90))
    d = _marco(f, caja, str(e.get("ventana") or "")[:40])
    y = y0 + 90
    t_ini = 0.55
    total_car = sum(len(str(c.get("valor", ""))) for c in campos) or 1
    t_escribe = max(0.8, min(dur * 0.45, 0.07 * total_car))
    vel = total_car / t_escribe
    gastado, ultimo = 0.0, None
    for c in campos:
        et, val = str(c.get("etiqueta", ""))[:30], str(c.get("valor", ""))[:40]
        d.text((caja[0] + 44, y), et, font=fuente(28), fill=GRIS)
        cr = (caja[0] + 44, y + 44, caja[2] - 44, y + 112)
        activo = tl >= t_ini + gastado / vel and tl < t_ini + (gastado + len(val)) / vel + 0.2
        d.rounded_rectangle(cr, radius=14, fill=(18, 22, 28), outline=NARANJA if activo else LINEA, width=4 if activo else 2)
        n = int(max(0, min(len(val), (tl - t_ini - gastado / vel) * vel)))
        txt = val[:n]
        fm = fuente_mono(34)
        d.text((cr[0] + 22, cr[1] + 14), txt, font=fm, fill=BLANCO)
        if activo and int(tl * 3) % 2 == 0:
            xc = cr[0] + 22 + _med.textlength(txt, font=fm) + 3
            d.rectangle((xc, cr[1] + 14, xc + 4, cr[1] + 52), fill=NARANJA)
        if n:
            ultimo = (cr[0] + 60 + _med.textlength(txt, font=fm), cr[1] + 40)
        gastado += len(val)
        y += 150
    if opciones:
        d.text((caja[0] + 44, y), str(e.get("opciones_titulo") or "")[:30], font=fuente(28), fill=GRIS)
        ancho = (caja[2] - caja[0] - 88) / len(opciones)
        for k, o in enumerate(opciones):
            r = (caja[0] + 44 + k * ancho, y + 44, caja[0] + 44 + (k + 1) * ancho - 12, y + 108)
            on = (k == sel)
            d.rounded_rectangle(r, radius=12, fill=(48, 36, 28) if on else BG2, outline=NARANJA if on else LINEA, width=3 if on else 2)
            fo = fuente(28)
            w = _med.textlength(o, font=fo)
            d.text(((r[0] + r[2]) / 2 - w / 2, r[1] + 16), o, font=fo, fill=NARANJA if on else GRIS)
        y += 130
    objetivo = None
    if botones:
        n = len(botones)
        ancho = (caja[2] - caja[0] - 88 - (n - 1) * 24) / n
        t_clic = max(t_ini + t_escribe + 0.9, dur * 0.72)
        for k, b in enumerate(botones):
            r = (caja[0] + 44 + k * (ancho + 24), y + 20, caja[0] + 44 + k * (ancho + 24) + ancho, y + 100)
            primario = (k == n - 1)
            apretado = primario and t_clic <= tl < t_clic + 0.18
            relleno = (255, 130, 40) if primario else (52, 58, 70)
            if apretado:
                relleno = (200, 90, 20)
            d.rounded_rectangle(r, radius=16, fill=relleno)
            fb = fuente(32)
            w = _med.textlength(b, font=fb)
            d.text(((r[0] + r[2]) / 2 - w / 2, r[1] + 20), b, font=fb, fill=(255, 255, 255))
            if primario:
                objetivo = (r[2] - 70, (r[1] + r[3]) / 2 + 14)
    # el cursor sigue lo que se escribe y, al final, va al botón principal y hace clic
    if tl > 0.3 and (campos or botones):
        pts = [(0.3, caja[2] - 140, caja[1] + 420)]
        if ultimo:
            pts.append((t_ini + 0.4, ultimo[0], ultimo[1]))
            pts.append((t_ini + t_escribe, ultimo[0], ultimo[1]))
        if objetivo:
            pts.append((t_clic - 0.15 if botones else dur, objetivo[0], objetivo[1]))
        cx, cy = _ruta(pts, tl) if len(pts) > 1 else pts[0][1:]
        _cursor(f, cx, cy, botones and t_clic <= tl < t_clic + 0.18)
        if botones:
            _aro(f, objetivo[0], objetivo[1], (tl - t_clic) / 0.5)
        FOCO["p"] = (cx, cy)


# ---- editor de código -----------------------------------------------------------------------
_CLAVES = re.compile(r"\b(extends|func|var|const|if|elif|else|for|while|return|in|class|def|import|from|print|pass|true|false|null|and|or|not)\b")
_NUM = re.compile(r"\b\d+(\.\d+)?\b")
_CAD = re.compile(r"\"[^\"]*\"?|'[^']*'?")
_COM = re.compile(r"#.*$")


def _colorear(linea):
    """Lista de (texto, color) con un resaltado de sintaxis sencillo (palabras clave, números, textos, comentarios)."""
    col = [BLANCO] * len(linea)
    for rx, c in ((_CLAVES, (86, 200, 190)), (_NUM, (255, 160, 90)), (_CAD, (150, 220, 120)), (_COM, (110, 118, 130))):
        for m in rx.finditer(linea):
            for i in range(m.start(), m.end()):
                col[i] = c
    return col


def codigo(f, e, tl, dur):
    _titular(f, e, tl)
    lineas = [str(x)[:44] for x in (e.get("lineas") or [])][:9]
    res = e.get("resaltar") if isinstance(e.get("resaltar"), (list, tuple)) and len(e["resaltar"]) == 2 else None
    alto = 90 + 66 * max(len(lineas), 5) + 60
    y0 = 520
    caja = (X0, y0, X1, y0 + alto + 60)
    p = suave(tl / 0.4)
    if p < 1:
        caja = (caja[0], caja[1] + int((1 - p) * 90), caja[2], caja[3] + int((1 - p) * 90))
    d = _marco(f, caja, str(e.get("archivo") or "codigo")[:30])
    ft = fuente(26)
    yb = caja[1] + 62
    for k, t in enumerate(("2D", "3D", "Script")):
        on = (t == "Script")
        d.text((caja[0] + 40 + k * 110, yb + 8), t, font=ft, fill=NARANJA if on else GRIS)
        if on:
            d.line((caja[0] + 36 + k * 110, yb + 44, caja[0] + 36 + k * 110 + 90, yb + 44), fill=NARANJA, width=4)
    yc = yb + 70
    fm = fuente_mono(31)
    t_ini = 0.5
    total = sum(len(x) for x in lineas) or 1
    t_escribe = max(1.2, min(dur * 0.62, total * 0.045))
    vel = total / t_escribe
    n_total = int(max(0, (tl - t_ini) * vel))
    if res:
        a, b = max(0, int(res[0])), min(len(lineas) - 1, int(res[1]))
        resalte = Image.new("RGBA", (caja[2] - caja[0] - 60, 66 * (b - a + 1)), (255, 130, 40, 0))
        ImageDraw.Draw(resalte).rounded_rectangle((0, 0, resalte.width - 1, resalte.height - 1), radius=10, fill=(255, 130, 40, 46),
                                                  outline=(255, 150, 70, 150), width=2)
        quedan = sum(len(x) for x in lineas[:a])
        if n_total > quedan:
            f.paste(resalte, (caja[0] + 30, yc + a * 66 - 8), resalte)
    visto, cursor_xy = 0, None
    for k, ln in enumerate(lineas):
        yl = yc + k * 66
        d.text((caja[0] + 44, yl), str(k + 1), font=fuente_mono(24), fill=(90, 98, 112))
        mostrar = max(0, min(len(ln), n_total - visto))
        if mostrar:
            cols = _colorear(ln)
            x = caja[0] + 100
            i = 0
            while i < mostrar:
                j = i
                while j < mostrar and cols[j] == cols[i]:
                    j += 1
                seg = ln[i:j]
                d.text((x, yl), seg, font=fm, fill=cols[i])
                x += _med.textlength(seg, font=fm)
                i = j
            cursor_xy = (x, yl)
        elif visto <= n_total < visto + max(len(ln), 1) and cursor_xy is None:
            cursor_xy = (caja[0] + 100, yl)
        visto += len(ln)
    if cursor_xy and int(tl * 3) % 2 == 0 and n_total < total:
        d.rectangle((cursor_xy[0] + 2, cursor_xy[1] + 2, cursor_xy[0] + 6, cursor_xy[1] + 40), fill=NARANJA)
    if e.get("nota"):
        nota = capa_texto(str(e["nota"])[:50], 38, (255, 255, 255), 880, 1, 28, 3)
        fn = suave((tl - max(t_ini + t_escribe, dur * 0.6)) / 0.3)
        if fn > 0:
            r = Image.new("RGBA", (nota.width + 60, 76), (0, 0, 0, 0))
            ImageDraw.Draw(r).rounded_rectangle((0, 0, r.width - 1, 75), radius=34, fill=(255, 130, 40, 245))
            r.alpha_composite(nota, (30, 10))
            pegar(f, r, CX, caja[3] + 70, fn)
    if cursor_xy:
        FOCO["p"] = (cursor_xy[0], cursor_xy[1])


# ---- tecla ----------------------------------------------------------------------------------
def tecla(f, e, tl, dur):
    _titular(f, e, tl)
    nombre = str(e.get("tecla") or "F5")[:10].upper()
    cx, cy = CX, 700
    brillo(f, cx, cy, 420, 0.45 + 0.15 * math.sin(tl * 3), "")
    pulso = 1 + 0.05 * math.sin(tl * 5)
    pr = 0.0
    t_p = min(1.0, dur * 0.35)
    if t_p <= tl < t_p + 0.2:
        pr = 1.0
    clave = ("tecla4", nombre)
    img = _caches["img"].get(clave)
    if img is None:
        img = Image.new("RGBA", (360, 330), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        d.rounded_rectangle((10, 40, 350, 320), radius=40, fill=(120, 54, 12))
        d.rounded_rectangle((10, 10, 350, 290), radius=40, fill=(255, 130, 40), outline=(255, 190, 120), width=4)
        ft = fuente_titulo(150 if len(nombre) <= 3 else 96)
        w = _med.textlength(nombre, font=ft)
        d.text((180 - w / 2, 150 - (ft.size * 0.62)), nombre, font=ft, fill=(255, 255, 255))
        _caches["img"][clave] = img
    desp = 22 * pr
    f.paste(img, (int(cx - 180), int(cy - 165 + desp)), img)
    d = ImageDraw.Draw(f)
    for k in range(2):
        r = 200 + k * 50 + 20 * math.sin(tl * 3 + k)
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=(255, 150, 70), width=3)
    if e.get("dialogo") and tl > t_p + 0.3:
        dlg = e["dialogo"] if isinstance(e["dialogo"], dict) else {}
        pa = suave((tl - t_p - 0.3) / 0.35)
        caja = (X0 + 80, 1000 + int((1 - pa) * 60), X1 - 80, 1300 + int((1 - pa) * 60))
        dd = _marco(f, caja, str(dlg.get("titulo", ""))[:36], 20)
        cuerpo = capa_texto(str(dlg.get("texto", ""))[:80], 40, BLANCO, 700, 2, 28, 0)
        pegar(f, cuerpo, CX, caja[1] + 130, pa)
        bt = str(dlg.get("boton", ""))[:20]
        if bt:
            r = (CX - 190, caja[3] - 90, CX + 190, caja[3] - 26)
            dd.rounded_rectangle(r, radius=14, fill=(255, 130, 40))
            w = _med.textlength(bt, font=fuente(30))
            dd.text((CX - w / 2, r[1] + 14), bt, font=fuente(30), fill=(255, 255, 255))
    FOCO["p"] = (cx, cy)


# ---- resultado en movimiento ------------------------------------------------------------------
def _sprite(tam=120):
    clave = ("sprite4", tam)
    s = _caches["img"].get(clave)
    if s is None:
        s = Image.new("RGBA", (tam, tam), (0, 0, 0, 0))
        d = ImageDraw.Draw(s)
        u = tam / 120.0
        d.rounded_rectangle((18 * u, 28 * u, 102 * u, 100 * u), radius=int(22 * u), fill=(255, 130, 40), outline=(255, 200, 150), width=3)
        d.rounded_rectangle((30 * u, 44 * u, 90 * u, 78 * u), radius=int(12 * u), fill=(20, 22, 28))
        d.ellipse((42 * u, 54 * u, 52 * u, 64 * u), fill=(120, 220, 255))
        d.ellipse((68 * u, 54 * u, 78 * u, 64 * u), fill=(120, 220, 255))
        d.line((60 * u, 28 * u, 60 * u, 12 * u), fill=(255, 200, 150), width=4)
        d.ellipse((54 * u, 4 * u, 66 * u, 16 * u), fill=(255, 90, 60))
        _caches["img"][clave] = s
    return s


def _cielo(w, h):
    clave = ("cielo4", w, h)
    c = _caches["img"].get(clave)
    if c is None:
        yy = np.linspace(0, 1, h)[:, None]
        arr = np.zeros((h, w, 3), np.float32)
        a, b = np.array([40, 30, 90]), np.array([250, 140, 80])
        arr[:] = (a + (b - a) * yy)[:, None, :].reshape(h, 1, 3)
        c = _caches["img"][clave] = Image.fromarray(arr.astype(np.uint8), "RGB")
    return c


def resultado(f, e, tl, dur):
    """modo «juego»: escena de plataformas con monedas y el personaje; modo «movimiento»: cuadrícula gris y flechas."""
    modo = e.get("modo") if e.get("modo") in ("juego", "movimiento") else "juego"
    completa = bool(e.get("completa")) and modo == "juego"
    if completa:                                    # el gancho: el resultado ocupa la pantalla y el titular va encima
        vx0, vy0, vx1, vy1 = 0, 0, W, 1480
    else:
        _titular(f, e, tl)
        alto = 520 if modo == "movimiento" else 760
        caja = (X0, 520, X1, 520 + alto)
        d = _marco(f, caja, str(e.get("ventana") or "Resultado")[:40])
        vx0, vy0, vx1, vy1 = caja[0] + 12, caja[1] + 62, caja[2] - 12, caja[3] - 12
    vw, vh = vx1 - vx0, vy1 - vy0
    vista = Image.new("RGB", (vw, vh))
    sp = _sprite(130)
    if modo == "juego":
        vista.paste(_cielo(vw, vh), (0, 0))
        dv = ImageDraw.Draw(vista)
        sx, sy = vw * 0.78, vh * 0.28
        dv.ellipse((sx - 60, sy - 60, sx + 60, sy + 60), fill=(255, 220, 140))
        for k, (amp, col, base) in enumerate(((60, (86, 52, 120), 0.62), (40, (60, 36, 96), 0.72))):
            pts = [(0, vh)] + [(x, vh * base + amp * math.sin((x + tl * (40 + 30 * k)) / 120.0 + k)) for x in range(0, vw + 20, 20)] + [(vw, vh)]
            dv.polygon(pts, fill=col)
        suelo = int(vh * 0.86)
        dv.rectangle((0, suelo, vw, vh), fill=(60, 150, 80))
        dv.rectangle((0, suelo, vw, suelo + 10), fill=(110, 220, 120))
        for k in range(5):
            mx = (k * 210 + 260 - tl * 120) % (vw + 120) - 60
            my = suelo - 150 - 40 * math.sin(tl * 3 + k)
            ancho = abs(math.cos(tl * 5 + k)) * 16 + 4
            dv.ellipse((mx - ancho, my - 20, mx + ancho, my + 20), fill=(255, 205, 60), outline=(255, 240, 150))
        px = vw * 0.32
        py = suelo - 125 - abs(math.sin(tl * 4)) * 36
        vista.paste(sp, (int(px), int(py)), sp)
        FOCO["p"] = None
    else:
        dv = ImageDraw.Draw(vista)
        vista.paste((72, 72, 76), (0, 0, vw, vh))
        for gx in range(0, vw, 60):
            dv.line((gx, 0, gx, vh), fill=(84, 84, 90))
        for gy in range(0, vh, 60):
            dv.line((0, gy, vw, gy), fill=(84, 84, 90))
        ciclo = (tl * 0.55) % 4.0
        dirs = [(1, 0), (0, 1), (-1, 0), (0, -1)]
        k = int(ciclo)
        dx, dy = dirs[k]
        u = suave(ciclo - k)
        rx0, ry0, rx1, ry1 = 90, 60, vw - 220, vh - 190
        esq = [(rx0, ry0), (rx1, ry0), (rx1, ry1), (rx0, ry1)]
        a, b = esq[k], esq[(k + 1) % 4]
        px, py = _entre(a[0], b[0], u), _entre(a[1], b[1], u)
        for s in range(1, 6):
            ux = max(0.0, u - s * 0.05)
            tx, ty = _entre(a[0], b[0], ux), _entre(a[1], b[1], ux)
            r = sp.copy()
            r.putalpha(r.getchannel("A").point(lambda v, s=s: int(v * (0.5 - s * 0.08))))
            vista.paste(r, (int(tx), int(ty)), r)
        vista.paste(sp, (int(px), int(py)), sp)
    f.paste(vista, (vx0, vy0))
    if completa:
        sombra = Image.new("RGBA", (W, 620), (0, 0, 0, 0))
        sd = ImageDraw.Draw(sombra)
        for yy in range(620):
            sd.line((0, yy, W, yy), fill=(0, 0, 0, int(190 * (1 - yy / 620) ** 1.4)))
        f.paste(sombra, (0, 0), sombra)
        _titular(f, e, tl, y=300)
        if e.get("sello") and tl >= 1.2:
            u = tl - 1.2
            esc_ = 1 + 0.55 * max(0.0, 1 - u / 0.18) + 0.03 * math.sin(u * 6)
            ft = fuente_titulo(92)
            txt = str(e["sello"]).upper()
            w = int(_med.textlength(txt, font=ft)) + 90
            sello = Image.new("RGBA", (w, 150), (0, 0, 0, 0))
            sd2 = ImageDraw.Draw(sello)
            sd2.rounded_rectangle((0, 0, w - 1, 149), radius=30, fill=(255, 130, 40, 250), outline=(255, 235, 200, 255), width=5)
            sd2.text((45, 22), txt, font=ft, fill=(255, 255, 255))
            sello = sello.rotate(-5, expand=True, resample=Image.BICUBIC)
            if u < 0.3:                                        # sacudida de impacto
                dx_, dy_ = 9 * math.sin(u * 90) * (1 - u / 0.3), 7 * math.cos(u * 70) * (1 - u / 0.3)
            else:
                dx_ = dy_ = 0
            pegar(f, sello, CX + dx_, 1010 + dy_, min(1.0, u / 0.08), esc_)
    if modo == "movimiento":
        d = ImageDraw.Draw(f)
        k = int((tl * 0.55) % 4.0)
        activa = {0: 3, 1: 1, 2: 0, 3: 2}[k]
        centros = [(CX - 140, 1190), (CX, 1190), (CX, 1062), (CX + 140, 1190)]       # izq, abajo, arriba, der (como un teclado real)
        for j, (x, y) in enumerate(centros):
            on = (j == activa)
            d.rounded_rectangle((x - 58, y - 54, x + 58, y + 54), radius=18, fill=(255, 130, 40) if on else (52, 58, 70),
                                outline=(255, 190, 120) if on else LINEA, width=3)
            col = (255, 255, 255) if on else (170, 176, 188)
            g = 24                                                                   # flecha dibujada (la tipografía no trae ◀▲▼▶)
            if j == 0:
                pts = [(x - g, y), (x + g * 0.7, y - g), (x + g * 0.7, y + g)]
            elif j == 3:
                pts = [(x + g, y), (x - g * 0.7, y - g), (x - g * 0.7, y + g)]
            elif j == 2:
                pts = [(x, y - g), (x - g, y + g * 0.7), (x + g, y + g * 0.7)]
            else:
                pts = [(x, y + g), (x - g, y - g * 0.7), (x + g, y - g * 0.7)]
            d.polygon(pts, fill=col)
    if e.get("leyenda"):
        pegar(f, capa_texto(str(e["leyenda"])[:50], 52, NARANJA, 880, 1, 36, 4), CX, 1300 if modo == "movimiento" else 1340, suave((tl - 0.5) / 0.3))


# ---- barra de pasos (sirve a cualquier escena con «paso») ---------------------------------------
def pasos_marca(f, e, tl):
    """«PASO n DE N» arriba y la fila de círculos abajo: los hechos con visto, el actual en naranja."""
    n, N = int(e.get("paso", 0) or 0), int(e.get("de", 0) or 0)
    if not (1 <= n <= N <= 8):
        return
    d = ImageDraw.Draw(f)
    y = 1738
    sep = 80
    x0 = CX - (N - 1) * sep / 2
    for k in range(N):
        x = x0 + k * sep
        if k + 1 < N:
            d.line((x + 22, y, x + sep - 22, y), fill=NARANJA if k + 1 < n else LINEA, width=5)
    for k in range(N):
        x = x0 + k * sep
        if k + 1 < n:
            d.ellipse((x - 22, y - 22, x + 22, y + 22), fill=(255, 130, 40))
            d.line((x - 10, y, x - 3, y + 8, x + 11, y - 9), fill=(255, 255, 255), width=5)
        elif k + 1 == n:
            r = 24 + 3 * math.sin(tl * 5)
            d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 130, 40))
            fo = fuente(30)
            w = _med.textlength(str(n), font=fo)
            d.text((x - w / 2, y - 18), str(n), font=fo, fill=(255, 255, 255))
        else:
            d.ellipse((x - 22, y - 22, x + 22, y + 22), fill=(48, 52, 62), outline=LINEA, width=3)
            fo = fuente(26)
            w = _med.textlength(str(k + 1), font=fo)
            d.text((x - w / 2, y - 16), str(k + 1), font=fo, fill=GRIS)


def proximo(f, e, tl, dur):
    """Tarjeta final con un gancho concreto: qué falta, de qué trata el próximo video y la palabra para pedirlo."""
    brillo(f, CX, 800, 560, 0.5 + 0.12 * math.sin(tl * 2.4), "")
    clave = ("prox4",)
    img = _caches["img"].get(clave)
    if img is None:
        ft = fuente_titulo(130)
        img = Image.new("RGBA", (960, 170), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        w = _med.textlength("PRÓXIMO VIDEO", font=ft)
        palabra1, palabra2 = "PRÓXIMO ", "VIDEO"
        tw = _med.textlength(palabra1 + palabra2, font=ft)
        x = 480 - tw / 2
        d.text((x, 8), palabra1, font=ft, fill=BLANCO, stroke_width=5, stroke_fill=(0, 0, 0))
        d.text((x + _med.textlength(palabra1, font=ft), 8), palabra2, font=ft, fill=NARANJA, stroke_width=5, stroke_fill=(0, 0, 0))
        _caches["img"][clave] = img
    p = suave(tl / 0.4)
    pegar(f, img, CX, 560 - (1 - p) * 40, p)
    pegar_icono = __import__("core.canal.escenas", fromlist=["pegar_icono"]).pegar_icono if False else None
    from .escenas import pegar_icono as _pi
    _pi(f, "hexagono", CX, 880, 360, min(1.0, tl * 4), rebote(tl / 0.6) * (1 + 0.04 * math.sin(tl * 4)), "")
    if e.get("detalle"):
        pegar(f, capa_texto(str(e["detalle"]), 66, BLANCO, 880, 3, 40, 5), CX, 1060, suave((tl - 0.35) / 0.35))
    if e.get("palabra"):
        t = "COMENTA: " + str(e["palabra"]).upper()
        pa = suave((tl - 0.9) / 0.35)
        ft = fuente_titulo(66)
        w = _med.textlength(t, font=ft)
        r = Image.new("RGBA", (int(w) + 90, 110), (0, 0, 0, 0))
        dd = ImageDraw.Draw(r)
        dd.rounded_rectangle((0, 0, r.width - 1, 109), radius=55, fill=(255, 130, 40, 245))
        dd.text((45, 14), t, font=ft, fill=(255, 255, 255))
        pegar(f, r, CX, 1250, pa, 1 + 0.03 * math.sin(tl * 5))


# ---- editor con paneles (viewport, árbol de nodos, inspector) ----------------------------------
def _cuadricula(w, h, tl):
    d_img = Image.new("RGB", (w, h), (40, 46, 56))
    d = ImageDraw.Draw(d_img)
    for gx in range(0, w, 50):
        d.line((gx, 0, gx, h), fill=(52, 59, 71))
    for gy in range(0, h, 50):
        d.line((0, gy, w, gy), fill=(52, 59, 71))
    ox, oy = w * 0.45, h * 0.55
    d.line((0, oy, w, oy), fill=(190, 70, 70), width=3)
    d.line((ox, 0, ox, h), fill=(90, 190, 110), width=3)
    return d_img, ox, oy


def editor(f, e, tl, dur):
    """Un editor de programa con tres zonas: viewport (cuadrícula), árbol de nodos e inspector. Todo se va armando solo."""
    _titular(f, e, tl)
    arbol = [str(x)[:26] for x in (e.get("arbol") or [])][:6]
    sel = int(e.get("sel", len(arbol) - 1) or 0) if arbol else -1
    filas = [r for r in ((e.get("inspector") or {}).get("filas") or []) if isinstance(r, dict)][:3]
    tit_insp = str((e.get("inspector") or {}).get("titulo", "Inspector"))[:20]
    archivo = str(e.get("arrastrar") or "")[:20]
    x0, y0, x1, y1 = X0, 470, X1, 1370
    p = suave(tl / 0.4)
    dy = int((1 - p) * 90)
    caja = (x0, y0 + dy, x1, y1 + dy)
    d = _marco(f, caja, str(e.get("ventana") or "Editor")[:30])
    ft = fuente(24)
    for k, t in enumerate(("2D", "3D", "Script")):
        d.text((x0 + 40 + k * 110, y0 + dy + 70), t, font=ft, fill=NARANJA if k == 0 else GRIS)
    d.polygon([(x1 - 66, y0 + dy + 70), (x1 - 66, y0 + dy + 98), (x1 - 40, y0 + dy + 84)], fill=(90, 210, 120))
    vx0, vy0, vx1, vy1 = x0 + 14, y0 + dy + 112, x1 - 14, y0 + dy + 540
    vw, vh = vx1 - vx0, vy1 - vy0
    vista, ox, oy = _cuadricula(vw, vh, tl)
    # tiempos
    t_arbol = 0.5
    t_drag = max(t_arbol + 0.35 * len(arbol) + 0.5, dur * 0.42) if archivo else 99
    t_suelta = t_drag + 0.9
    sprite_on = bool(archivo) and tl >= t_suelta or (not archivo and bool(e.get("sprite")) and tl > t_arbol + 0.4)
    sp = _sprite(150)
    if sprite_on:
        a = rebote((tl - t_suelta) / 0.4) if archivo else 1.0
        tam = max(30, int(150 * a))
        spp = sp.resize((tam, tam))
        px, py = int(ox - tam / 2), int(oy - tam / 2 - 80)
        vista.paste(spp, (px, py), spp)
        dv = ImageDraw.Draw(vista)
        dv.rectangle((px - 6, py - 6, px + tam + 6, py + tam + 6), outline=(80, 170, 255), width=3)
    # miniatura del archivo en el panel de archivos (si se va a arrastrar)
    fx, fy = 40, 36
    dv = ImageDraw.Draw(vista)
    if archivo:
        dv.rounded_rectangle((14, 10, 250, 170), radius=10, fill=(30, 35, 43), outline=LINEA, width=2)
        dv.text((26, 16), "Sistema de archivos", font=fuente(20), fill=GRIS)
        if tl < t_drag + 0.15:
            mini = sp.resize((60, 60))
            vista.paste(mini, (30, 64), mini)
        dv.text((26, 134), archivo, font=fuente(18), fill=GRIS)
    f.paste(vista, (vx0, vy0))
    d = ImageDraw.Draw(f)
    # paneles de abajo
    py0 = vy1 + 12
    mitad = (x1 - x0) // 2
    d.rounded_rectangle((x0 + 14, py0, x0 + mitad - 7, y1 + dy - 14), radius=14, fill=(28, 33, 41), outline=LINEA, width=2)
    d.rounded_rectangle((x0 + mitad + 7, py0, x1 - 14, y1 + dy - 14), radius=14, fill=(28, 33, 41), outline=LINEA, width=2)
    d.text((x0 + 34, py0 + 10), "Escena", font=fuente(24), fill=GRIS)
    d.text((x0 + mitad + 28, py0 + 10), tit_insp, font=fuente(24), fill=(120, 190, 255))
    fm = fuente_mono(26)
    ult = None
    for k, nd in enumerate(arbol):
        t_k = t_arbol + 0.35 * k
        a = suave((tl - t_k) / 0.25)
        if a <= 0:
            continue
        yy = py0 + 52 + k * 46 + int((1 - a) * 14)
        nivel = len(nd) - len(nd.lstrip())
        etq = nd.strip()
        if k == sel and tl >= t_k + 0.2:
            d.rounded_rectangle((x0 + 24, yy - 4, x0 + mitad - 17, yy + 38), radius=8, fill=(70, 50, 30), outline=NARANJA, width=2)
        d.ellipse((x0 + 40 + nivel * 18, yy + 8, x0 + 54 + nivel * 18, yy + 22), fill=(120, 190, 255) if "2D" in etq else (255, 130, 40))
        d.text((x0 + 66 + nivel * 18, yy), etq, font=fm, fill=BLANCO)
        ult = (x0 + 70 + nivel * 18 + _med.textlength(etq, font=fm), yy + 18)
    # inspector: la fila se escribe tras soltar el archivo (o al aparecer el nodo)
    t_fila = (t_suelta + 0.1) if archivo else (t_arbol + 0.35 * len(arbol) + 0.3)
    for k, r in enumerate(filas):
        yy = py0 + 52 + k * 60
        d.text((x0 + mitad + 28, yy + 6), str(r.get("prop", ""))[:14], font=fuente(24), fill=GRIS)
        cr = (x0 + mitad + 190, yy, x1 - 30, yy + 46)
        d.rounded_rectangle(cr, radius=8, fill=(18, 22, 28), outline=LINEA, width=2)
        val = str(r.get("valor", ""))[:24]
        n = int(max(0, min(len(val), (tl - t_fila - 0.2 * k) * 22)))
        d.text((cr[0] + 12, cr[1] + 8), val[:n] if n else "<vacío>", font=fuente_mono(24), fill=BLANCO if n else (100, 108, 120))
    # cursor
    if archivo:
        cx0, cy0 = vx0 + 60, vy0 + 94
        gx, gy = vx0 + ox, vy0 + oy - 80
        pts = [(0.4, vx1 - 120, vy0 + 300), (t_drag, cx0, cy0), (t_suelta, gx, gy + 30)]
        cx, cy = _ruta(pts, tl)
        if t_drag <= tl < t_suelta:
            mini = sp.resize((70, 70))
            f.paste(mini, (int(cx - 20), int(cy - 20)), mini)
        _cursor(f, cx, cy, t_drag <= tl < t_suelta)
        if t_suelta <= tl < t_suelta + 0.5:
            _aro(f, gx, gy + 30, (tl - t_suelta) / 0.5)
        FOCO["p"] = (cx, cy)
    elif ult:
        cx, cy = _ruta([(0.3, vx1 - 100, vy0 + 200), (t_arbol + 0.35 * max(len(arbol) - 1, 0) + 0.3, ult[0] + 24, ult[1] + 8)], tl)
        _cursor(f, cx, cy)
        FOCO["p"] = (cx, cy)


# ---- navegador: dónde buscarlo --------------------------------------------------------------------
def _t_nav(e, dur):
    url = str(e.get("url") or "")
    t_url = max(0.9, min(dur * 0.35, 0.06 * len(url)))
    return t_url, max(0.5 + t_url + 0.7, dur * 0.7)


def navegador(f, e, tl, dur):
    """Una página web: la dirección se escribe, el botón que hay que pulsar se resalta con una flecha y se hace clic."""
    _titular(f, e, tl)
    url = str(e.get("url") or "")[:40]
    sitio = str(e.get("sitio") or "")[:22]
    boton = str(e.get("boton") or "Descargar")[:22]
    lineas = [str(x)[:34] for x in (e.get("lineas") or [])][:3]
    y0 = 520
    caja = (X0, y0, X1, y0 + 760)
    p = suave(tl / 0.4)
    dy = int((1 - p) * 90)
    caja = (caja[0], caja[1] + dy, caja[2], caja[3] + dy)
    d = _marco(f, caja, "")
    t_url, t_clic = _t_nav(e, dur)
    # barra de dirección con candado
    d.rounded_rectangle((caja[0] + 130, caja[1] + 10, caja[2] - 30, caja[1] + 50), radius=20, fill=(18, 22, 28), outline=LINEA, width=2)
    d.rounded_rectangle((caja[0] + 148, caja[1] + 24, caja[0] + 166, caja[1] + 40), radius=3, fill=(110, 200, 130))
    fm = fuente_mono(26)
    n = int(max(0, min(len(url), (tl - 0.5) / t_url * len(url))))
    d.text((caja[0] + 182, caja[1] + 14), url[:n], font=fm, fill=BLANCO)
    if n < len(url) and int(tl * 3) % 2 == 0:
        xc = caja[0] + 182 + _med.textlength(url[:n], font=fm) + 2
        d.rectangle((xc, caja[1] + 16, xc + 3, caja[1] + 44), fill=NARANJA)
    # página
    px0, py0, px1, py1 = caja[0] + 14, caja[1] + 70, caja[2] - 14, caja[3] - 14
    d.rounded_rectangle((px0, py0, px1, py1), radius=12, fill=(30, 36, 46))
    visible = tl > 0.5 + t_url * 0.8
    a = suave((tl - 0.5 - t_url * 0.8) / 0.4)
    if visible:
        ft = fuente_titulo(78)
        w = _med.textlength(sitio.upper(), font=ft)
        d.text(((px0 + px1) / 2 - w / 2, py0 + 40 - (1 - a) * 20), sitio.upper(), font=ft, fill=BLANCO)
        for k, ln in enumerate(lineas):
            fl = fuente(32)
            w = _med.textlength(ln, font=fl)
            d.text(((px0 + px1) / 2 - w / 2, py0 + 150 + k * 50), ln, font=fl, fill=GRIS)
        # botón principal (resaltado) y fila de botones secundarios
        bw, bh = 520, 100
        bx0, by0 = (px0 + px1) / 2 - bw / 2, py0 + 150 + len(lineas) * 50 + 50
        pulso = 1 + 0.04 * math.sin(tl * 6)
        apretado = t_clic <= tl < t_clic + 0.18
        r = (bx0 - (pulso - 1) * 100, by0 - (pulso - 1) * 30, bx0 + bw + (pulso - 1) * 100, by0 + bh + (pulso - 1) * 30)
        d.rounded_rectangle((r[0] - 10, r[1] - 10, r[2] + 10, r[3] + 10), radius=26, outline=(255, 170, 100), width=3)
        d.rounded_rectangle(r, radius=22, fill=(200, 90, 20) if apretado else (255, 130, 40))
        fb = fuente_titulo(54)
        w = _med.textlength(boton.upper(), font=fb)
        d.text(((r[0] + r[2]) / 2 - w / 2, r[1] + 20), boton.upper(), font=fb, fill=(255, 255, 255))
        for k, sec_ in enumerate(("Documentación", "Comunidad")):
            rr = (px0 + 70 + k * 400, by0 + bh + 40, px0 + 70 + k * 400 + 360, by0 + bh + 100)
            d.rounded_rectangle(rr, radius=14, fill=(48, 54, 66))
            fo = fuente(26)
            w = _med.textlength(sec_, font=fo)
            d.text(((rr[0] + rr[2]) / 2 - w / 2, rr[1] + 15), sec_, font=fo, fill=GRIS)
        # flecha «AQUÍ» que rebota hacia el botón
        if tl > 0.5 + t_url:
            ax = r[2] + 20 + 14 * math.sin(tl * 7)
            ay = (r[1] + r[3]) / 2
            d.polygon([(ax, ay), (ax + 40, ay - 26), (ax + 40, ay + 26)], fill=(255, 220, 120))
            fa = fuente_titulo(38)
            d.text((ax + 52, ay - 26), "AQUÍ", font=fa, fill=(255, 220, 120))
        if tl > 0.3:
            cx, cy = _ruta([(0.4, px1 - 60, py0 + 40), (0.5 + t_url + 0.7, (r[0] + r[2]) / 2 + 60, (r[1] + r[3]) / 2 + 20),
                            (t_clic, (r[0] + r[2]) / 2 + 60, (r[1] + r[3]) / 2 + 20)], tl)
            _cursor(f, cx, cy, apretado)
            _aro(f, (r[0] + r[2]) / 2 + 60, (r[1] + r[3]) / 2 + 20, (tl - t_clic) / 0.5)
            FOCO["p"] = (cx, cy)
        if tl > t_clic + 0.25:                             # barra de descarga que se llena
            u = min(1.0, (tl - t_clic - 0.25) / 1.0)
            by = r[3] + 40 + 160
            d.rounded_rectangle((px0 + 70, by, px1 - 70, by + 26), radius=13, fill=(48, 54, 66))
            d.rounded_rectangle((px0 + 70, by, px0 + 70 + (px1 - px0 - 140) * u, by + 26), radius=13, fill=(90, 210, 120))


def momentos_sfx(e, dur):
    """Instantes (desde el inicio de la escena) en que ocurre un clic o un golpe visible: el sonido se pega a ellos."""
    tipo = e.get("tipo")
    if tipo == "navegador":
        return [(_t_nav(e, dur)[1], "pop")]
    if tipo == "ventana":
        campos = [c for c in (e.get("campos") or []) if isinstance(c, dict)][:4]
        car = sum(len(str(c.get("valor", ""))) for c in campos) or 1
        t_esc = max(0.8, min(dur * 0.45, 0.07 * car))
        return [(max(0.55 + t_esc + 0.9, dur * 0.72), "pop")] if e.get("botones") else []
    if tipo == "editor" and e.get("arrastrar"):
        n = len(e.get("arbol") or [])
        return [(max(0.5 + 0.35 * n + 0.5, dur * 0.42) + 0.9, "impacto")]
    if tipo == "tecla":
        return [(min(1.0, dur * 0.35), "golpe")]
    if tipo == "resultado" and e.get("sello"):
        return [(1.2, "impacto")]
    return []
