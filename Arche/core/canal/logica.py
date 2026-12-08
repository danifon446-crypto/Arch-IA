"""Lógica digital: compuertas (AND, OR, NOT, NAND, NOR, XOR) y los chips 74xx que las traen.

Cuando el tema es una compuerta o un chip lógico, Arché ya no deja que Groq «dibuje» el chip: usa escenas HECHAS A MANO
con datos exactos (patas reales del chip, tabla de verdad calculada, circuito que responde a cada caso):

  logica_chip      — el chip DIP-14 visto desde arriba con sus patas rotuladas (modos: todo · compuerta · energia)
  logica_simbolo   — el símbolo de la compuerta, su fórmula y la tabla de verdad que se llena sola
  logica_circuito  — interruptores → compuerta → LED, probando cada caso de la tabla
  logica_montaje   — cómo armarlo de verdad: chip, interruptores, LED, +5 V y tierra

Además entrega un «paquete de conocimiento» (texto verificado a mano) que se agrega como fuente al guion, para que
la voz diga lo mismo que muestran las escenas. Todo se dibuja a partir del tiempo de la escena: no depende de internet.
"""
import math
import re

from PIL import Image, ImageDraw

from .escenas import CX, FOCO, W, _caches, brillo, capa_texto, pegar, suave
from .util import fuente, fuente_mono, fuente_titulo, normalizar

# ------------------------------------------------------------------------------------------------ datos
GATES = {
    "AND": dict(n=2, f=lambda a, b: a & b, sym="Y = A · B", plural="compuertas AND",
                regla="La salida vale 1 solo cuando A y B valen 1 a la vez; en cualquier otro caso vale 0."),
    "OR": dict(n=2, f=lambda a, b: a | b, sym="Y = A + B", plural="compuertas OR",
               regla="La salida vale 1 cuando A, B o las dos valen 1; solo vale 0 si las dos valen 0."),
    "NAND": dict(n=2, f=lambda a, b: 1 - (a & b), sym="Y = NO (A · B)", plural="compuertas NAND",
                 regla="Es lo contrario de la AND: la salida vale 0 solo cuando A y B valen 1."),
    "NOR": dict(n=2, f=lambda a, b: 1 - (a | b), sym="Y = NO (A + B)", plural="compuertas NOR",
                regla="Es lo contrario de la OR: la salida vale 1 solo cuando A y B valen 0."),
    "XOR": dict(n=2, f=lambda a, b: a ^ b, sym="Y = A XOR B", plural="compuertas XOR",
                regla="La salida vale 1 cuando A y B son distintas; vale 0 cuando son iguales."),
    "NOT": dict(n=1, f=lambda a, b=0: 1 - a, sym="Y = NO A", plural="inversores",
                regla="Tiene una entrada y una salida: invierte la señal; si entra 0 sale 1 y si entra 1 sale 0."),
}
NOMBRE = {"AND": "AND (Y)", "OR": "OR (O)", "NAND": "NAND", "NOR": "NOR", "XOR": "XOR (O exclusiva)", "NOT": "NOT (inversora)"}

# compuerta k → (entrada A, entrada B, salida Y). Fuente: hojas de datos SN7400/02/04/08/32/86 (Texas Instruments).
PINES_STD = [(1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11)]       # 7400, 7408, 7432, 7486
PINES_NOR = [(2, 3, 1), (5, 6, 4), (8, 9, 10), (11, 12, 13)]       # 7402
PINES_NOT = [(1, None, 2), (3, None, 4), (5, None, 6), (9, None, 8), (11, None, 10), (13, None, 12)]   # 7404
CHIPS = {"7400": ("NAND", PINES_STD), "7402": ("NOR", PINES_NOR), "7404": ("NOT", PINES_NOT),
         "7408": ("AND", PINES_STD), "7432": ("OR", PINES_STD), "7486": ("XOR", PINES_STD)}
CHIP_DE = {g: c for c, (g, _) in CHIPS.items()}
VCC, GND = 14, 7

RX_CHIP = re.compile(r"\b(?:sn)?74(?:ls|hc|hct|f|s)?(00|02|04|08|32|86)\b", re.I)
RX_GATE = re.compile(r"\b(nand|nor|xor|and|or|not|inversor(?:a)?)\b", re.I)
RX_CTX = re.compile(r"compuerta|puerta l[oó]gica|logic gate|chip|circuito integrado|tabla de verdad", re.I)


def detectar(tema):
    """{'g': 'AND', 'chip': '7408', 'pines': [...]} si el tema es una compuerta o un chip lógico; si no, None."""
    t = str(tema or "")
    m = RX_CHIP.search(t)
    chip = "74" + m.group(1) if m else None
    g = None
    if chip:
        g = CHIPS[chip][0]
    else:
        for w in RX_GATE.findall(t) if RX_CTX.search(t) else []:
            w = w.upper()
            g = "NOT" if w.startswith("INVERSOR") else w
            break
        if g is None:
            return None
        chip = CHIP_DE[g]
    return {"g": g, "chip": chip, "pines": CHIPS[chip][1], "con_chip": bool(m)}


def tabla(g):
    """[(a, b, y)] o [(a, y)] calculado, no escrito a mano."""
    G = GATES[g]
    if G["n"] == 1:
        return [(a, G["f"](a)) for a in (0, 1)]
    return [(a, b, G["f"](a, b)) for a in (0, 1) for b in (0, 1)]


def etiquetas_pines(chip):
    """{n_pata: «1A»}: nombres oficiales de cada pata."""
    g, pines = CHIPS[chip]
    et = {VCC: "VCC", GND: "GND"}
    for k, tri in enumerate(pines, 1):
        for p, s in zip(tri, "ABY"):
            if p:
                et[p] = "%d%s" % (k, s)
    return et


def paquete_conocimiento(info):
    """Texto verificado que se agrega como fuente local al guion (la voz y las escenas dicen lo mismo)."""
    g, chip, pines = info["g"], info["chip"], info["pines"]
    G, n = GATES[g], GATES[g]["n"]
    L = ["Compuerta lógica %s: es un circuito digital con %s y una salida. %s" % (
        g, "dos entradas (A y B)" if n == 2 else "una entrada (A)", G["regla"])]
    t = tabla(g)
    casos = []
    for fila in t:
        if n == 2:
            casos.append("A=%d y B=%d da Y=%d" % fila)
        else:
            casos.append("A=%d da Y=%d" % fila)
    L.append("Tabla de verdad de la compuerta %s: %s." % (g, "; ".join(casos)))
    ng = len(pines)
    CG = CHIPS[chip][0]
    L.append("El chip %s es un circuito integrado de 14 patas que contiene %d %s independientes." % (chip, ng, GATES[CG]["plural"]))
    dd = []
    for k, (a, b, y) in enumerate(pines, 1):
        dd.append("La compuerta %d usa %s como %s y la pata %d como salida." % (
            k, ("las patas %d y %d" % (a, b)) if b else ("la pata %d" % a), "entradas" if b else "entrada", y))
    L += dd
    L.append("El chip %s se alimenta con 5 voltios en la pata %d (VCC) y la pata %d va a tierra (GND)." % (chip, VCC, GND))
    a, b, y = pines[0]
    L.append("Para probarlo: conecta un interruptor a la pata %d%s y un LED con su resistencia a la pata %d. "
             "El LED se enciende cuando la salida vale 1." % (a, (" y otro a la pata %d" % b) if b else "", y))
    return {"url": "arche://base-logica-digital", "texto": "\n".join(L), "fuerza": "debil"}


# ------------------------------------------------------------------------------------------------ colores
AMBAR = (255, 176, 60)
GRIS = (112, 122, 140)
CLARO = (232, 236, 244)
PANEL = (30, 35, 45)
OSC = (16, 18, 23)
VERDE = (84, 220, 140)
ROJO = (236, 84, 72)
AZUL = (110, 170, 255)
_med = ImageDraw.Draw(Image.new("RGB", (1, 1)))


def _t(d, xy, s, tam, col=CLARO, anchor="mm", stroke=0, mono=False, titulo=False):
    ft = fuente_titulo(tam) if titulo else fuente_mono(tam) if mono else fuente(tam)
    d.text(xy, s, font=ft, fill=col, anchor=anchor, stroke_width=stroke, stroke_fill=(0, 0, 0))


def _nivel(v):
    return AMBAR if v else GRIS


def _cable(f, pts, v, g=9):
    d = ImageDraw.Draw(f)
    if v:
        d.line(pts, fill=(120, 74, 18), width=g + 10, joint="curve")
    d.line(pts, fill=_nivel(v), width=g, joint="curve")
    for p in (pts[0], pts[-1]):
        d.ellipse((p[0] - g / 2, p[1] - g / 2, p[0] + g / 2, p[1] + g / 2), fill=_nivel(v))


def _titulo(f, e, tl):
    from . import escenas4
    escenas4._titular(f, {"titulo": e.get("titulo", "")}, tl, 330)
    if e.get("detalle"):
        pegar(f, capa_texto(str(e["detalle"]), 46, (205, 210, 220), 900, 2, 32, 4), CX, 478, suave((tl - 0.3) / 0.35))


def _estado(tl, dur, n, t0=0.9):
    """Índice del caso (0..n-1) que se muestra: recorre toda la tabla repartida en la escena y termina en el último."""
    ut = max(dur - t0 - 0.5, 0.8)
    return min(n - 1, max(0, int((tl - t0) / ut * n)))


# ------------------------------------------------------------------------------------------------ símbolo de la compuerta
def _contorno(g, bw, h, S):
    """Polígono del cuerpo, curvas extra y burbuja, en coordenadas locales (0,0 = esquina sup. izq.) por la escala S."""
    pts, extra, burbuja = [], [], None
    r = 15 * S
    if g in ("NAND", "NOR", "NOT"):
        bw -= 2 * 15
    bw, h = bw * S, h * S
    if g in ("AND", "NAND"):
        xm = bw - h / 2
        pts = [(0, 0), (xm, 0)]
        pts += [(xm + h / 2 * math.sin(math.radians(a)), h / 2 - h / 2 * math.cos(math.radians(a))) for a in range(0, 181, 6)]
        pts += [(0, h)]
    elif g in ("OR", "NOR", "XOR"):
        def q(p0, c, p1, k):
            u = k / 24.0
            return ((1 - u) ** 2 * p0[0] + 2 * u * (1 - u) * c[0] + u * u * p1[0], (1 - u) ** 2 * p0[1] + 2 * u * (1 - u) * c[1] + u * u * p1[1])
        up = [q((0, 0), (0.55 * bw, 0), (bw, h / 2), k) for k in range(25)]
        lo = [q((bw, h / 2), (0.55 * bw, h), (0, h), k) for k in range(25)]
        le = [q((0, h), (0.30 * bw, h / 2), (0, 0), k) for k in range(25)]
        pts = up + lo[1:] + le[1:]
        if g == "XOR":
            sh = 0.09 * bw
            extra.append([(x - sh, y) for x, y in le])
    elif g == "NOT":
        pts = [(0, 0), (bw, h / 2), (0, h)]
    if g in ("NAND", "NOR", "NOT"):
        burbuja = (bw + r, h / 2, r)
    return pts, extra, burbuja


def _img_compuerta(g, w, h, lit):
    clave = ("lg", g, w, h, lit)
    im = _caches["img"].get(clave)
    if im is not None:
        return im
    S, pad = 3, 24
    im = Image.new("RGBA", ((w + 2 * pad) * S, (h + 2 * pad) * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    col = AMBAR if lit else (170, 180, 198)
    pts, extra, bur = _contorno(g, w, h, S)
    pts = [(x + pad * S, y + pad * S) for x, y in pts]
    d.polygon(pts, fill=PANEL + (255,))
    d.line(pts + [pts[0]], fill=col + (255,), width=9 * S, joint="curve")
    for ex in extra:
        d.line([(x + pad * S, y + pad * S) for x, y in ex], fill=col + (255,), width=9 * S, joint="curve")
    if bur:
        cx, cy, r = bur[0] + pad * S, bur[1] + pad * S, bur[2]
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill=PANEL + (255,), outline=col + (255,), width=9 * S)
    im = im.resize((im.width // S, im.height // S), Image.LANCZOS)
    _caches["img"][clave] = im
    return im


def _compuerta(f, g, cx, cy, w, h, lit):
    im = _img_compuerta(g, w, h, lit)
    f.paste(im, (int(cx - w / 2 - 24), int(cy - h / 2 - 24)), im)
    d = ImageDraw.Draw(f)
    _t(d, (cx - (6 if g in ("NAND", "NOR", "NOT") else 0), cy), g, int(h * 0.30), (200, 206, 218) if not lit else (255, 220, 160), mono=True)


def _puntos_gate(g, cx, cy, w, h):
    x0, x1 = cx - w / 2, cx + w / 2
    if GATES[g]["n"] == 1:
        return [(x0, cy)], (x1, cy)
    return [(x0, cy - h * 0.25), (x0, cy + h * 0.25)], (x1, cy)


# ------------------------------------------------------------------------------------------------ escena: símbolo / tabla de verdad
def _gate_y_cables(f, g, cx, cy, gw, gh, ent, y, tl):
    """La compuerta con sus cables de entrada y salida coloreados según el nivel, y las pastillas 0/1."""
    n = GATES[g]["n"]
    ins, out = _puntos_gate(g, cx, cy, gw, gh)
    lx = cx - gw / 2 - 150
    for i, (px, py) in enumerate(ins):
        _cable(f, [(lx, py), (px + gw * 0.16, py)], ent[i])
    _cable(f, [(cx + gw / 2, cy), (cx + gw / 2 + 140, cy)], y)
    if y:
        brillo(f, cx, cy, gw, 0.30, "")
    _compuerta(f, g, cx, cy, gw, gh, bool(y))
    d = ImageDraw.Draw(f)
    for i, (px, py) in enumerate(ins):
        _t(d, (lx - 40, py), "AB"[i], 56, CLARO, stroke=3)
        _badge(d, lx + 20, py, ent[i])
    _t(d, (cx + gw / 2 + 176, cy), "Y", 56, CLARO, stroke=3)
    _badge(d, cx + gw / 2 + 110, cy, y)


def simbolo(f, e, tl, dur):
    """modo «simbolo»: la compuerta grande con su regla; modo «tabla»: compuerta + tabla de verdad que se llena sola."""
    g = e["gate"]
    G, n = GATES[g], GATES[g]["n"]
    t = tabla(g)
    filas = len(t)
    _titulo(f, e, tl)
    if e.get("modo") == "simbolo":
        k = _estado(tl, dur, filas, 0.8)
        fila = t[k]
        cx, cy = CX + 20, 760
        _gate_y_cables(f, g, cx, cy, 420, 270, fila[:-1], fila[-1], tl)
        d = ImageDraw.Draw(f)
        _t(d, (CX, 985), G["sym"], 56, (200, 208, 222))
        pegar(f, capa_texto(G["regla"], 48, (225, 229, 238), 900, 3, 32, 4), CX, 1150, suave((tl - 0.3) / 0.4))
        FOCO["p"] = (cx + 210, cy + 140)
        return
    t_rev = 0.9 + 0.4 * filas
    k = _estado(tl, dur, filas, t_rev) if tl > t_rev else min(filas - 1, max(0, int((tl - 0.9) / 0.4)))
    fila = t[k]
    _gate_y_cables(f, g, CX + 20, 700, 360, 230, fila[:-1], fila[-1], tl)
    d = ImageDraw.Draw(f)
    _t(d, (CX, 860), G["sym"], 48, (190, 198, 212))
    # tabla de verdad
    cols = ["A", "B", "Y"] if n == 2 else ["A", "Y"]
    cw, rh, hh = (210, 80, 70) if n == 2 else (250, 80, 70)
    x0 = CX - cw * len(cols) / 2
    top = 925
    bot = top + hh + rh * filas + 14
    caja = Image.new("RGBA", (int(cw * len(cols)) + 40, int(bot - top) + 20), (0, 0, 0, 0))
    ImageDraw.Draw(caja).rounded_rectangle((0, 0, caja.width - 1, caja.height - 1), radius=26, fill=(14, 17, 22, 215), outline=(70, 78, 94, 255), width=3)
    pegar(f, caja, CX, (top + bot) / 2, suave(tl / 0.5))
    d = ImageDraw.Draw(f)
    for j, c in enumerate(cols):
        _t(d, (x0 + cw * (j + 0.5), top + hh / 2), c, 46, AMBAR if c == "Y" else (170, 178, 194), titulo=True)
    d.line((x0 + 14, top + hh, x0 + cw * len(cols) - 14, top + hh), fill=(70, 78, 94), width=3)
    for i, fl in enumerate(t):
        al = suave((tl - (0.5 + 0.4 * i)) / 0.3)
        if al <= 0.01:
            continue
        ry = top + hh + rh * i + rh / 2
        if i == k and tl > 0.5 + 0.4 * i:
            d.rounded_rectangle((x0 + 6, ry - rh / 2 + 6, x0 + cw * len(cols) - 6, ry + rh / 2 - 6), radius=16, fill=(86, 58, 20), outline=AMBAR, width=3)
        for j, v in enumerate(fl):
            col = AMBAR if v else (140, 148, 164)
            if al < 0.99:
                col = tuple(int(c * al + 30 * (1 - al)) for c in col)
            _t(d, (x0 + cw * (j + 0.5), ry), str(v), 56, col, mono=True)
    FOCO["p"] = (x0 + cw * len(cols) + 10, top + hh + rh * k + rh / 2)


def _badge(d, x, y, v):
    """Pastilla con el nivel (0/1) pegada a un cable."""
    r = 30
    d.ellipse((x - r, y - r - 54, x + r, y + r - 54), fill=(86, 58, 20) if v else (36, 42, 54), outline=_nivel(v), width=4)
    _t(d, (x, y - 54), str(v), 40, _nivel(v), mono=True)


# ------------------------------------------------------------------------------------------------ escena: circuito
def _interruptor(f, x, y, v, nombre):
    d = ImageDraw.Draw(f)
    d.rounded_rectangle((x - 62, y - 40, x + 62, y + 40), radius=18, fill=(22, 26, 34), outline=(70, 78, 94), width=3)
    d.ellipse((x - 48, y + 8, x - 34, y + 22), fill=(150, 158, 172))
    d.ellipse((x + 36, y + 8, x + 50, y + 22), fill=(150, 158, 172))
    ang = 0 if v else -32
    L = 84
    px, py = x - 41, y + 15
    ex, ey = px + L * math.cos(math.radians(ang)), py + L * math.sin(math.radians(ang))
    d.line((px, py, ex, ey), fill=_nivel(v) if v else (190, 196, 208), width=9)
    d.ellipse((ex - 7, ey - 7, ex + 7, ey + 7), fill=_nivel(v) if v else (190, 196, 208))
    _t(d, (x - 98, y), nombre, 52, CLARO, stroke=3)


def _led(f, x, y, lit, tl, rotulo="LED"):
    d = ImageDraw.Draw(f)
    if lit:
        brillo(f, x, y, 190, 0.75 + 0.1 * math.sin(tl * 8), "")
        d = ImageDraw.Draw(f)
        for i in range(8):
            a = math.radians(i * 45 + 22)
            d.line((x + 76 * math.cos(a), y + 76 * math.sin(a), x + 104 * math.cos(a), y + 104 * math.sin(a)), fill=(255, 214, 140), width=6)
    d.ellipse((x - 56, y - 56, x + 56, y + 56), fill=(255, 196, 96) if lit else (44, 50, 62), outline=(255, 232, 190) if lit else (120, 130, 148), width=6)
    d.rectangle((x - 40, y + 50, x + 40, y + 78), fill=(70, 76, 90), outline=(120, 130, 148), width=3)
    _t(d, (x, y + 112), rotulo, 40, CLARO, stroke=3)


def circuito(f, e, tl, dur):
    g = e["gate"]
    G, n = GATES[g], GATES[g]["n"]
    t = tabla(g)
    _titulo(f, e, tl)
    k = _estado(tl, dur, len(t), 0.8)
    fila = t[k]
    ent, y = fila[:-1], fila[-1]
    cx, cy, gw, gh = 570, 800, 330, 240
    ins, out = _puntos_gate(g, cx, cy, gw, gh)
    ys = [p[1] for p in ins]
    for i, (px, py) in enumerate(ins):
        _interruptor(f, 205, py if n == 2 else py, ent[i], "AB"[i])
        _cable(f, [(272, py), (px + gw * 0.16, py)], ent[i])
    ledx = 925
    _cable(f, [(cx + gw / 2, cy), (ledx - 60, cy)], y)
    if y:
        brillo(f, cx, cy, 330, 0.28, "")
    _compuerta(f, g, cx, cy, gw, gh, bool(y))
    _led(f, ledx, cy, bool(y), tl)
    d = ImageDraw.Draw(f)
    txt = ("A=%d   B=%d   →   Y=%d" % (ent[0], ent[1], y)) if n == 2 else ("A=%d   →   Y=%d" % (ent[0], y))
    _t(d, (CX, 1080), txt.replace("→", ">"), 64, AMBAR if y else (200, 206, 218), mono=True, stroke=3)
    pegar(f, capa_texto(G["regla"], 44, (205, 210, 220), 900, 3, 30, 4), CX, 1215, suave((tl - 0.4) / 0.4))
    FOCO["p"] = (cx, cy + gh / 2 + 10)


# ------------------------------------------------------------------------------------------------ escena: chip DIP-14
BX0, BX1, BY0, BY1 = 368, 712, 510, 1270      # cuerpo del chip
PASO = (BY1 - BY0) / 7.0


def _py(p):
    """Centro vertical de la pata p (1–7 bajan por la izquierda; 14–8 por la derecha, de arriba abajo)."""
    i = p - 1 if p <= 7 else 14 - p
    return BY0 + PASO * (i + 0.5)


def _lado(p):
    return "i" if p <= 7 else "d"


def _estatico_chip(chip, rotulos=True):
    clave = ("chipdip", chip, rotulos)
    im = _caches["img"].get(clave)
    if im is not None:
        return im
    S = 2
    im = Image.new("RGBA", (W * S, 1000 * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    oy = 480

    def R(x0, y0, x1, y1, **k):
        d.rounded_rectangle((x0 * S, (y0 - oy) * S, x1 * S, (y1 - oy) * S), **{**k, "radius": k.get("radius", 0) * S, "width": k.get("width", 0) * S})

    for p in range(1, 15):
        yy = _py(p)
        if _lado(p) == "i":
            R(BX0 - 58, yy - 17, BX0 + 2, yy + 17, radius=6, fill=(170, 176, 188, 255), outline=(60, 64, 72, 255), width=2)
        else:
            R(BX1 - 2, yy - 17, BX1 + 58, yy + 17, radius=6, fill=(170, 176, 188, 255), outline=(60, 64, 72, 255), width=2)
    R(BX0 - 6, BY0 - 6, BX1 + 6, BY1 + 6, radius=26, fill=(8, 9, 11, 255))
    R(BX0, BY0, BX1, BY1, radius=22, fill=(26, 28, 33, 255), outline=(82, 88, 102, 255), width=4)
    d.pieslice(((CX - 38) * S, (BY0 - 38 - oy) * S, (CX + 38) * S, (BY0 + 38 - oy) * S), 0, 180, fill=(8, 9, 11, 255), outline=(82, 88, 102, 255), width=4 * S)
    d.ellipse(((BX0 + 26 - 11) * S, (BY0 + 56 - 11 - oy) * S, (BX0 + 26 + 11) * S, (BY0 + 56 + 11 - oy) * S), fill=(60, 64, 74, 255))
    et = etiquetas_pines(chip)
    ft_n, ft_e = fuente_mono(30 * S), fuente(40 * S)
    for p in range(1, 15):
        yy = (_py(p) - oy) * S
        if _lado(p) == "i":
            d.text(((BX0 + 16) * S, yy), str(p), font=ft_n, fill=(130, 138, 154, 255), anchor="lm")
            if rotulos:
                d.text(((BX0 - 76) * S, yy), et[p], font=ft_e, fill=(214, 220, 232, 255), anchor="rm")
        else:
            d.text(((BX1 - 16) * S, yy), str(p), font=ft_n, fill=(130, 138, 154, 255), anchor="rm")
            if rotulos:
                d.text(((BX1 + 76) * S, yy), et[p], font=ft_e, fill=(214, 220, 232, 255), anchor="lm")
    im = im.resize((W, 1000), Image.LANCZOS)
    _caches["img"][clave] = im
    return im


def _resaltar(f, p, col, pulso=0.0, rotulo=None):
    """Pinta una pata y su rótulo con un color."""
    d = ImageDraw.Draw(f)
    yy = _py(p)
    x0, x1 = (BX0 - 58, BX0 + 2) if _lado(p) == "i" else (BX1 - 2, BX1 + 58)
    g = int(5 + 5 * pulso)
    d.rounded_rectangle((x0 - g, yy - 17 - g, x1 + g, yy + 17 + g), radius=10, outline=col, width=4)
    d.rounded_rectangle((x0, yy - 17, x1, yy + 17), radius=6, fill=col)
    if rotulo:
        xr = (BX0 - 76) if _lado(p) == "i" else (BX1 + 76)
        _t(d, (xr, yy), rotulo, 40, col if col != GRIS else (200, 206, 218), anchor="rm" if _lado(p) == "i" else "lm", stroke=3)


def _cuerpo_chip(f, e, tl, rotulos=True, y_num=890):
    im = _estatico_chip(e["chip"], rotulos)
    f.paste(im, (0, 480), im)
    d = ImageDraw.Draw(f)
    _t(d, (CX, y_num), e["chip"], 100, (236, 240, 248), titulo=True)
    CG = CHIPS[e["chip"]][0]
    _t(d, (CX, y_num + 72), "%d × %s" % (len(CHIPS[e["chip"]][1]), CG), 46, AMBAR)


def chip(f, e, tl, dur):
    modo, ch = e.get("modo", "todo"), e["chip"]
    g, pines = CHIPS[ch]
    _titulo(f, e, tl)
    a = suave((tl - 0.1) / 0.5)
    if modo == "todo":
        _cuerpo_chip(f, e, tl)
        k = int(tl / 1.1) % len(pines)
        pa, pb, py_ = pines[k]
        for p, col in ((pa, AMBAR), (pb, AMBAR), (py_, VERDE)):
            if p:
                _resaltar(f, p, col, 0.5 + 0.5 * math.sin(tl * 6))
        FOCO["p"] = (BX0 - 60 if _lado(py_) == "i" else BX1 + 60, _py(py_))
        d = ImageDraw.Draw(f)
        _t(d, (CX, BY1 + 52), "COMPUERTA %d DE %d" % (k + 1, len(pines)), 40, (205, 210, 220))
        return
    if modo == "energia":
        _cuerpo_chip(f, e, tl)
        _resaltar(f, VCC, ROJO, 0.5 + 0.5 * math.sin(tl * 6))
        _resaltar(f, GND, AZUL, 0.5 + 0.5 * math.sin(tl * 6))
        d = ImageDraw.Draw(f)
        _t(d, (BX1 + 190, _py(VCC) - 46), "+5 V", 54, ROJO, stroke=3)
        _t(d, (BX0 - 190, _py(GND) + 46), "TIERRA", 54, AZUL, stroke=3)
        FOCO["p"] = (BX1 + 60, _py(VCC))
        return
    # modo «compuerta»: la compuerta 1 por dentro, con sus señales
    _cuerpo_chip(f, e, tl, y_num=1120)
    ka = int(e.get("n", 1)) - 1
    pa, pb, py_ = pines[ka]
    t = tabla(g)
    k = _estado(tl, dur, len(t), 1.0)
    fila = t[k]
    ent, yv = fila[:-1], fila[-1]
    gcx, gcy, gw, gh = 560, (_py(pa) + (_py(pb) if pb else _py(pa))) / 2, 190, 124
    ins, out = _puntos_gate(g, gcx, gcy, gw, gh)
    xin = BX0 + 40
    for i, p in enumerate([x for x in (pa, pb) if x]):
        _cable(f, [(xin, _py(p)), (xin + 40, _py(p)), (xin + 40, ins[i][1]), (ins[i][0] + gw * 0.16, ins[i][1])], ent[i], 7)
    _cable(f, [(gcx + gw / 2, gcy), (BX1 - 70, gcy), (BX1 - 70, _py(py_)), (xin, _py(py_))], yv, 7)
    _compuerta(f, g, gcx, gcy, gw, gh, bool(yv))
    for i, p in enumerate([x for x in (pa, pb) if x]):
        _resaltar(f, p, AMBAR if ent[i] else GRIS, 0.0, et_pin(ch, p))
    _resaltar(f, py_, VERDE if yv else GRIS, 0.0, et_pin(ch, py_))
    d = ImageDraw.Draw(f)
    txt = ("A=%d  B=%d  >  Y=%d" % (ent[0], ent[1], yv)) if len(ent) == 2 else ("A=%d  >  Y=%d" % (ent[0], yv))
    _t(d, (CX, BY1 + 52), txt, 48, AMBAR if yv else (200, 206, 218), mono=True)
    FOCO["p"] = (BX1 + 60, _py(py_))


def et_pin(chip, p):
    return etiquetas_pines(chip)[p]


# ------------------------------------------------------------------------------------------------ escena: montaje
def montaje(f, e, tl, dur):
    ch = e["chip"]
    g, pines = CHIPS[ch]
    n = GATES[g]["n"]
    t = tabla(g)
    _titulo(f, e, tl)
    k = _estado(tl, dur, len(t), 1.0)
    fila = t[k]
    ent, yv = fila[:-1], fila[-1]
    _cuerpo_chip(f, e, tl, rotulos=False, y_num=1130)
    pa, pb, py_ = pines[0]
    d = ImageDraw.Draw(f)
    # alimentación: +5 V a la pata 14 y tierra a la pata 7
    _cable(f, [(BX1 + 58, _py(VCC)), (BX1 + 130, _py(VCC))], 1, 8)
    d.rounded_rectangle((BX1 + 130, _py(VCC) - 34, BX1 + 300, _py(VCC) + 34), radius=14, fill=(92, 30, 28), outline=ROJO, width=4)
    _t(d, (BX1 + 215, _py(VCC)), "+5 V", 46, (255, 200, 196), stroke=0)
    _cable(f, [(BX0 - 58, _py(GND)), (BX0 - 130, _py(GND))], 0, 8)
    d.rounded_rectangle((BX0 - 300, _py(GND) - 34, BX0 - 130, _py(GND) + 34), radius=14, fill=(24, 44, 84), outline=AZUL, width=4)
    _t(d, (BX0 - 215, _py(GND)), "TIERRA", 40, (190, 214, 255))
    # entradas: un interruptor por pata
    for i, p in enumerate([x for x in (pa, pb) if x]):
        _cable(f, [(BX0 - 58, _py(p)), (BX0 - 140, _py(p))], ent[i], 8)
        _interruptor_mini(f, BX0 - 210, _py(p), ent[i], "AB"[i])
    # salida: LED con resistencia
    _cable(f, [(BX0 - 58, _py(py_)), (BX0 - 140, _py(py_))], yv, 8)
    lx, ly = BX0 - 210, _py(py_)
    if yv:
        brillo(f, lx, ly, 130, 0.7, "")
    d = ImageDraw.Draw(f)
    d.ellipse((lx - 38, ly - 38, lx + 38, ly + 38), fill=(255, 196, 96) if yv else (44, 50, 62), outline=(255, 232, 190) if yv else (120, 130, 148), width=5)
    _t(d, (lx, ly), "LED", 26, (60, 40, 10) if yv else (170, 178, 194), mono=True)
    _t(d, (lx, ly + 56), "+ resist.", 26, (190, 198, 212))
    txt = ("A=%d  B=%d  >  LED %s" % (ent[0], ent[1], "ENCENDIDO" if yv else "apagado")) if n == 2 else ("A=%d  >  LED %s" % (ent[0], "ENCENDIDO" if yv else "apagado"))
    _t(d, (CX, BY1 + 56), txt, 44, AMBAR if yv else (200, 206, 218), mono=True)
    FOCO["p"] = (lx + 40, ly)


def _interruptor_mini(f, x, y, v, nombre):
    d = ImageDraw.Draw(f)
    d.rounded_rectangle((x - 70, y - 33, x + 70, y + 33), radius=14, fill=(22, 26, 34), outline=(70, 78, 94), width=3)
    _t(d, (x - 46, y), nombre, 36, CLARO, stroke=2)
    ang = -30 if v else 30
    px, py = x - 14, y
    ex, ey = px + 60 * math.cos(math.radians(ang)), py + 60 * math.sin(math.radians(ang))
    col = _nivel(v) if v else (190, 196, 208)
    d.line((px, py, ex, ey), fill=col, width=8)
    d.ellipse((ex - 7, ey - 7, ex + 7, ey + 7), fill=col)
    d.ellipse((px - 6, py - 6, px + 6, py + 6), fill=(150, 158, 172))


# ------------------------------------------------------------------------------------------------ despacho
def dibujar(tipo, f, e, tl, dur):
    {"logica_simbolo": simbolo, "logica_circuito": circuito, "logica_chip": chip, "logica_montaje": montaje}[tipo](f, e, tl, dur)


TIPOS = ("logica_simbolo", "logica_circuito", "logica_chip", "logica_montaje")


# ------------------------------------------------------------------------------------------------ plan de escenas del video
def _donde(texto, claves):
    """(posición relativa 0-1, 2 palabras seguidas) de la primera palabra del texto hablado que empieza por alguna clave; (None, '') si no está."""
    pal = [normalizar(w) for w in str(texto).split()]
    for j, w in enumerate(pal):
        if " " in w or not w.isalpha() or len(w) < 3:
            continue
        if any(w.startswith(c) for c in claves):
            sig = pal[j + 1] if j + 1 < len(pal) and pal[j + 1].isalpha() and " " not in pal[j + 1] else ""
            return j / max(len(pal), 1), (w + " " + sig).strip()
    return None, ""


def mejorar_escenas(escenas, g, tema):
    """Si el tema es una compuerta o un chip lógico, cambia las escenas de Groq por las exactas de este módulo.
    Cada escena entra cuando la voz nombra lo que muestra: se ordenan según dónde aparece cada cosa en el texto."""
    info = detectar(tema)
    if not info:
        return escenas
    gate, chip_ = info["g"], info["chip"]
    pines = info["pines"]
    G = GATES[gate]
    a, b, y = pines[0]
    base = dict(gate=gate, chip=chip_, icono="", detalle="", items=[], busqueda="", efecto="")
    dato = str(g.get("dato", ""))
    cg = CHIPS[chip_][0]
    gancho = dict(base, sec="gancho", ancla="", tipo="logica_chip", modo="todo", titulo="CHIP " + chip_,
                  detalle="%d %s en un solo chip" % (len(pines), GATES[cg]["plural"]))
    cand = [  # (clave de orden por defecto, palabras que anuncian la escena, escena)
        (0.0, (), dict(base, sec="dato", tipo="logica_simbolo", modo="simbolo", titulo="COMPUERTA " + gate)),
        (0.30, ("interrup", "encend", "luz", "led", "bombill", "apag", "ambas", "ambos"),
         dict(base, sec="dato", tipo="logica_circuito", titulo="ENTRADAS Y SALIDA")),
        (0.55, ("tabla", "verdad", "combinacion", "cero", "casos"),
         dict(base, sec="dato", tipo="logica_simbolo", modo="tabla", titulo="TABLA DE VERDAD")),
        (0.80, ("chip", "pata", "pin", "pastilla", "integrado", "cuatro", "trae", "contiene"),
         dict(base, sec="dato", tipo="logica_chip", modo="compuerta", n=1,
              titulo=("PATAS %d, %d Y %d" % (a, b, y)) if b else ("PATAS %d Y %d" % (a, y)))),
    ]
    ordenadas = []
    for k, (por_defecto, claves, esc) in enumerate(cand):
        if k == 0:
            ordenadas.append((-1.0, dict(esc, ancla="")))
            continue
        pos, anc = _donde(dato, claves)
        ordenadas.append((pos if pos is not None else por_defecto, dict(esc, ancla=anc if pos is not None else "")))
    ordenadas.sort(key=lambda x: x[0])
    out = [gancho] + [e for _, e in ordenadas]
    out.append(dict(base, sec="usalo", ancla="", tipo="logica_montaje", titulo="ARMA LA PRUEBA"))
    return out
