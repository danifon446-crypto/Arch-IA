"""Escenas de ATENCIÓN: la alerta que abre el video y la pregunta tipo quiz.

alerta   — pantalla completa: ⚠ que golpea, «¡CUIDADO!» enorme, la frase y «mira esto ↓». Reemplaza a la tarjeta de título.
pregunta — pregunta con opciones A-D que aparecen al ritmo de la voz, cuenta atrás mientras piensas y revelación
           con la respuesta correcta en verde. Los tiempos salen de la voz (e["marcas"], relativos al inicio de la escena).
"""
import math

import numpy as np
from PIL import Image, ImageDraw

from .escenas import (APAGADO, CX, COL_TONO, FOCO, H, NARANJA, TEXTO, W, _caches, brillo, capa_texto, ondas, pegar,
                      pegar_icono, rebote, suave)
from .util import fuente

VERDE = COL_TONO["verde"]
NIVELES = {"cuidado": ("rojo", "¡CUIDADO!"), "atencion": ("ambar", "¡ATENCIÓN!")}


# ---- alerta ------------------------------------------------------------------------------
def _franja(f, y, tl, col, sentido=1):
    """Franja diagonal de «peligro» que se desplaza."""
    clave = ("franja", col)
    fr = _caches["img"].get(clave)
    if fr is None:
        h, per = 64, 96
        yy, xx = np.mgrid[0:h, 0:W + per * 2]
        m = ((xx + yy) % per) < per // 2
        arr = np.zeros((h, W + per * 2, 4), np.uint8)
        arr[m] = col + (235,)
        arr[~m] = (20, 20, 20, 235)
        fr = _caches["img"][clave] = Image.fromarray(arr, "RGBA")
    off = int(tl * 130 * sentido) % 96
    f.paste(fr.crop((off, 0, off + W, 64)), (0, y), fr.crop((off, 0, off + W, 64)))


def _borde_luz(f, col, fuerza):
    """Resplandor de color en los bordes de la pantalla (palpita como una luz de emergencia)."""
    clave = ("borde", col)
    b = _caches["img"].get(clave)
    if b is None:
        yy, xx = np.mgrid[0:H, 0:W]
        d = np.clip(np.hypot((xx - CX) / 560.0, (yy - 900) / 1000.0), 0, 1.3)
        a = np.clip(d - 0.55, 0, 1) ** 1.4
        arr = np.zeros((H, W, 4), np.uint8)
        arr[..., 0], arr[..., 1], arr[..., 2] = col
        arr[..., 3] = (np.clip(a, 0, 1) * 255).astype(np.uint8)
        b = _caches["img"][clave] = Image.fromarray(arr, "RGBA")
    pegar(f, b, CX, H / 2, fuerza)


def alerta(f, e, tl):
    tono, rot = NIVELES.get(e.get("nivel"), NIVELES["cuidado"])
    col = COL_TONO[tono]
    titulo = (e.get("titulo") or rot).upper()
    pulso = 0.5 + 0.5 * math.sin(tl * 9.0)
    _borde_luz(f, col, 0.55 + 0.35 * pulso)
    _franja(f, 0, tl, COL_TONO["ambar"], 1)
    _franja(f, H - 64, tl, COL_TONO["ambar"], -1)
    # ⚠ que golpea la pantalla y luego late
    a = suave(tl / 0.12)
    k = 1.0 + 1.5 * (1 - suave(tl / 0.30)) if tl < 0.3 else 1.0 + 0.045 * math.sin(tl * 8.0)
    tem = 14 * math.exp(-tl * 5) * math.sin(tl * 70)
    brillo(f, CX, 560, 520, 0.55 + 0.25 * pulso, tono)
    ondas(f, CX, 560, tl, 240, 560, tono)
    pegar_icono(f, "alerta", CX + tem, 560, 520, a, k, tono)
    # titular enorme que cae con rebote
    ta = suave((tl - 0.22) / 0.14)
    pegar(f, capa_texto(titulo, 170, col, 960, 1, 90, 12), CX + tem * 0.5, 925, ta, 1.0 + 0.7 * (1 - suave((tl - 0.22) / 0.22)))
    if e.get("frase"):
        pegar(f, capa_texto(e["frase"], 66, TEXTO, 820, 3, 40, 7), CX, 1085 - (1 - suave((tl - 0.6) / 0.35)) * 24,
              suave((tl - 0.6) / 0.35))
    # «mira esto» con flecha que rebota hacia abajo
    c = suave((tl - 1.2) / 0.3)
    if c > 0:
        rebote_y = 10 * abs(math.sin(tl * 5.0))
        ch = Image.new("RGBA", (470, 96), (0, 0, 0, 0))
        d = ImageDraw.Draw(ch)
        d.rounded_rectangle((0, 0, 469, 95), radius=48, fill=col + (255,))
        d.text((46, 48), "COMPRUÉBALO", font=fuente(44), fill=(255, 255, 255), anchor="lm")
        d.polygon([(412, 36), (442, 36), (427, 62)], fill=(255, 255, 255))
        pegar(f, ch, CX, 1265 + rebote_y, c, 0.9 + 0.1 * c)
    FOCO["lado"] = "der"


# ---- pregunta (quiz) -------------------------------------------------------------------------
LETRAS = "ABCD"
YS = (730, 895, 1060)
ALTO, ANCHO = 130, 920


def _marcas(e, dur):
    """Tiempos (relativos a la escena) de cada parte de la pregunta; si no hay voz medida, se reparten en proporción."""
    m = e.get("marcas")
    if m and m.get("opt") and len(m["opt"]) >= len(e.get("opciones", [])):
        return m
    n = max(1, len(e.get("opciones", [])))
    u = dur / (4.0 + n * 1.1 + 4.5)
    pre = 0.1
    opt = [3.2 * u + i * 1.1 * u for i in range(n)]
    pien = 3.2 * u + n * 1.1 * u
    return {"pre": [pre, 3.0 * u], "opt": opt, "pien": pien, "cuenta": [pien + 0.6 * u, pien + 2.0 * u], "resp": pien + 2.0 * u}


def _tarjeta(letra, texto, estado, k):
    """estado: 'normal' | 'leida' | 'correcta' | 'otra'. k = progreso de entrada 0-1."""
    clave = ("optq", letra, texto, estado)
    c = _caches["img"].get(clave)
    if c is None:
        c = Image.new("RGBA", (ANCHO + 40, ALTO + 40), (0, 0, 0, 0))
        d = ImageDraw.Draw(c)
        x0, y0 = 20, 20
        if estado == "correcta":
            borde, relleno, circ = VERDE, (32, 74, 50, 255), VERDE
        elif estado == "otra":
            borde, relleno, circ = (90, 80, 76), (30, 27, 26, 255), (90, 80, 76)
        elif estado == "leida":
            borde, relleno, circ = NARANJA, (58, 40, 28, 255), NARANJA
        else:
            borde, relleno, circ = (110, 96, 88), (36, 32, 31, 255), (150, 110, 80)
        d.rounded_rectangle((x0, y0, x0 + ANCHO, y0 + ALTO), radius=40, fill=relleno, outline=borde, width=6)
        d.ellipse((x0 + 22, y0 + 21, x0 + 22 + 80, y0 + 21 + 80), fill=circ)
        d.text((x0 + 62, y0 + 61), letra, font=fuente(52), fill=(255, 255, 255), anchor="mm")
        col = (110, 104, 98) if estado == "otra" else TEXTO
        t = capa_texto(texto, 52, col, ANCHO - 230, 2, 34, 0, "izq")
        c.paste(t, (x0 + 125, y0 + ALTO // 2 - t.height // 2), t)
        if estado == "correcta":
            d.line((x0 + ANCHO - 100, y0 + 62, x0 + ANCHO - 76, y0 + 88, x0 + ANCHO - 32, y0 + 36), fill=VERDE, width=14, joint="curve")
        _caches["img"][clave] = c
    return c


def pregunta(f, e, tl, dur):
    ops = [str(o) for o in e.get("opciones", [])][:3]
    ok = int(e.get("correcta", 0)) if str(e.get("correcta", "0")).lstrip("-").isdigit() else 0
    m = _marcas(e, dur)
    resp = m["resp"]
    revelada = tl >= resp
    brillo(f, CX, 880, 700, 0.30, "verde" if revelada else "")
    # etiqueta + cuenta atrás
    pegar(f, capa_texto("PREGUNTA RÁPIDA", 44, NARANJA, 700, 1, 30, 4), CX - 150, 330, suave(tl / 0.3))
    if m["pien"] <= tl < resp:
        c0, c1 = m.get("cuenta") or (m["pien"], resp)
        L = max(c1 - c0, 0.1)
        rest = min(1.0, max(0.0, (resp - tl) / L))
        n = max(1, math.ceil(rest * 3 - 1e-6))
        cx, cy, r = W - 140, 345, 62
        ov = Image.new("RGBA", (2 * r + 30, 2 * r + 30), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        d.ellipse((15, 15, 15 + 2 * r, 15 + 2 * r), outline=(80, 70, 64, 255), width=10)
        d.arc((15, 15, 15 + 2 * r, 15 + 2 * r), -90, -90 + 360 * rest, fill=NARANJA + (255,), width=12)
        d.text((r + 15, r + 15), str(n), font=fuente(70), fill=(255, 255, 255), anchor="mm")
        pegar(f, ov, cx, cy, 1.0, 1.0 + 0.12 * max(0.0, 1 - ((rest * 3) % 1) * 5))
    # la pregunta
    a = suave((tl - m["pre"][0]) / 0.35)
    pegar(f, capa_texto(e.get("pregunta", ""), 62, TEXTO, 940, 3, 44, 7), CX, 490 - (1 - a) * 28, a, 0.94 + 0.06 * a)
    # opciones: cada una entra cuando la voz la nombra
    for i, o in enumerate(ops):
        t_in = m["opt"][i] - 0.12
        if tl < t_in:
            continue
        k = suave((tl - t_in) / 0.28)
        sig = m["opt"][i + 1] if i + 1 < len(ops) else m["pien"]
        if revelada:
            est = "correcta" if i == ok else "otra"
        else:
            est = "leida" if m["opt"][i] - 0.05 <= tl < sig - 0.05 else "normal"
        esc = 1.0
        if revelada and i == ok:
            esc = 1.0 + 0.07 * max(0.0, 1 - (tl - resp) * 3.5) + 0.02
        elif not revelada:
            esc = 0.92 + 0.08 * rebote((tl - t_in) / 0.4)
        pegar(f, _tarjeta(LETRAS[i], o, est, 1.0), CX + (1 - k) * 160, YS[i], k, esc)
    if revelada and 0 <= ok < len(ops):
        p = (tl - resp) / 0.7
        if p < 1:
            ov = Image.new("RGBA", (1100, 400), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            rr = 80 + 520 * suave(p)
            d.ellipse((550 - rr, 200 - rr * 0.35, 550 + rr, 200 + rr * 0.35), outline=VERDE + (int(255 * (1 - p)),), width=9)
            f.paste(ov, (int(CX - 550), int(YS[ok] - 200)), ov)
        FOCO["p"] = (CX, YS[ok])
    FOCO["lado"] = "izq"


# ---- viñeta: una situación cotidiana en 2-3 cuadros (como un cómic) ---------------------------------
_REAC_COL = {"alerta": COL_TONO["rojo"], "ok": COL_TONO["verde"], "duda": COL_TONO["ambar"]}


def vineta(f, e, tl, dur):
    """«Imagina que…»: la misma persona en 2 o 3 momentos seguidos (qué le llega, qué hace, qué pasa), cada cuadro
    con su objeto grande y una frase corta. Aparecen uno tras otro, así se cuenta una historia en pocos segundos."""
    from .escenas2 import _personaje
    items = [it for it in e.get("items", []) if isinstance(it, dict)][:3]
    if not items:
        return
    nombre = str(e.get("personaje") or "Ana")[:16]
    n = len(items)
    alto = 285 if n == 3 else 330
    gap = 28
    y0 = 470 if n == 3 else 520
    if e.get("titulo"):
        pegar(f, capa_texto(e["titulo"], 50, APAGADO, 900, 1, 34, 4), CX, 385, suave(tl / 0.3))
    paso = max(0.7, min(1.3, (dur - 0.5) / n))
    actual = 0
    for k, it in enumerate(items):
        t_in = 0.25 + k * paso
        if tl < t_in:
            break
        actual = k
        p = suave((tl - t_in) / 0.28)
        cy = y0 + k * (alto + gap) + alto / 2
        reac = it.get("reaccion") if it.get("reaccion") in ("duda", "alerta", "ok") else ("alerta" if k == 0 else "ok" if k == n - 1 else "duda")
        col = _REAC_COL[reac]
        clave = ("vineta", alto, col)
        tarjeta = _caches["img"].get(clave)
        if tarjeta is None:
            tarjeta = Image.new("RGBA", (940, alto), (0, 0, 0, 0))
            d = ImageDraw.Draw(tarjeta)
            d.rounded_rectangle((4, 4, 935, alto - 4), radius=44, fill=(34, 30, 29, 235), outline=col + (255,), width=6)
            _caches["img"][clave] = tarjeta
        ent = rebote((tl - t_in) / 0.45)
        pegar(f, tarjeta, CX, cy + (1 - p) * 60, p, 0.9 + 0.1 * ent)
        pegar(f, _personaje(nombre, reac, int(alto * 0.78)), 200, cy + 6 * math.sin(tl * 2 + k), p, 0.9 + 0.1 * ent)
        pegar(f, capa_texto(str(it.get("texto", "")), 46, TEXTO, 400, 3, 30, 0), 565, cy, suave((tl - t_in - 0.12) / 0.3))
        ic = it.get("icono") or "telefono"
        if reac == "alerta":
            ondas(f, 870, cy, tl, 40, 150, "rojo")
        pegar_icono(f, ic, 870, cy + 6 * math.sin(tl * 1.8 + 1), int(alto * 0.62), p, 0.85 + 0.15 * ent,
                    {"alerta": "rojo", "ok": "verde"}.get(reac, ""))
        if k < n - 1 and tl > t_in + paso * 0.6:                 # flecha hacia el siguiente cuadro
            a = suave((tl - t_in - paso * 0.6) / 0.2)
            ay = cy + alto / 2 + gap / 2
            pegar(f, capa_texto("▼", 34, NARANJA, 80, 1, 30, 0), CX, ay, a)
    cy = y0 + actual * (alto + gap) + alto / 2
    FOCO["p"] = (200, cy)
    FOCO["lado"] = "der"
