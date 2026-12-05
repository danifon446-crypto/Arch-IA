"""Piezas dibujadas de verdad (rueda, motor, batería, chip, sensor, red neuronal…) para armar cualquier aparato.

Groq ya no dibuja polígonos sueltos (salían feos): elige piezas de esta biblioteca, dice dónde van, de qué tamaño y qué
etiqueta llevan, y aquí se convierten en las formas que entiende ilustra.py. Una pieza se define en una caja de 0 a 100.
Formato de un armado:
  {"objeto":"robot","piezas":[{"p":"rueda","x":30,"y":80,"s":24,"c":"naranja","etiqueta":"Ruedas"},
                             {"p":"barra","x1":40,"y1":50,"x2":30,"y2":72,"c":"gris_claro","g":5}],
   "enlaces":[{"de":0,"a":1,"c":"ambar"}]}
"""
import math

PIEZAS = {}


def pieza(nombre):
    def deco(fn):
        PIEZAS[nombre] = fn
        return fn
    return deco


def _rr(x, y, w, h, r, c, **k):
    return dict(t="rr", x=x, y=y, w=w, h=h, r=r, c=c, **k)


def _o(x, y, rx, c, ry=None, **k):
    return dict(t="o", x=x, y=y, rx=rx, ry=rx if ry is None else ry, c=c, **k)


def _l(x1, y1, x2, y2, c, g=1.6, **k):
    return dict(t="l", x1=x1, y1=y1, x2=x2, y2=y2, c=c, g=g, **k)


def _p(pts, c, **k):
    return dict(t="p", pts=[list(p) for p in pts], c=c, **k)


def _txt(x, y, s, v, c="blanco"):
    return dict(t="txt", x=x, y=y, s=s, v=v, c=c)


# ---- piezas (coordenadas locales 0-100; "c" es el color principal) ---------------------------------------------
@pieza("rueda")
def _rueda(c):
    f = [_o(50, 50, 48, "negro"), _o(50, 50, 40, "gris_osc"), _o(50, 50, 30, c)]
    for i in range(6):
        a = math.radians(i * 60 + 15)
        f.append(_l(50 + 8 * math.cos(a), 50 + 8 * math.sin(a), 50 + 29 * math.cos(a), 50 + 29 * math.sin(a), "gris_osc", 4, b=None))
    f += [_o(50, 50, 10, "gris_claro"), _o(50, 50, 4, "negro")]
    return f


@pieza("engranaje")
def _engranaje(c):
    pts = []
    for i in range(10):                                  # 10 dientes trapezoidales
        a0 = i * 36
        for da, r in ((0, 38), (6, 49), (18, 49), (24, 38)):
            a = math.radians(a0 + da - 12)
            pts.append((50 + r * math.cos(a), 50 + r * math.sin(a)))
    return [_p(pts, c), _o(50, 50, 28, "gris_osc", al=0.35), _o(50, 50, 12, "negro"), _o(50, 50, 5, "gris_claro")]


@pieza("motor")
def _motor(c):
    f = [_rr(6, 24, 62, 52, 8, c), _rr(68, 34, 12, 32, 3, "gris_claro"), _l(80, 50, 98, 50, "gris_claro", 5, b=None)]
    for x in (16, 26, 36, 46, 56):
        f.append(_l(x, 30, x, 70, "negro", 1.2, b=None, al=0.45))
    f.append(_txt(34, 50, 14, "M", "blanco"))
    return f


@pieza("servo")
def _servo(c):
    return [_rr(10, 30, 66, 42, 5, c), _rr(2, 44, 10, 14, 2, "gris_osc"), _rr(74, 44, 10, 14, 2, "gris_osc"),
            _o(60, 51, 14, "gris_claro"), _o(60, 51, 5, "negro"), _rr(20, 38, 24, 10, 2, "negro", al=0.5),
            _l(10, 64, 0, 82, "rojo", 2.4, b=None), _l(14, 66, 8, 86, "ambar", 2.4, b=None), _l(18, 66, 16, 88, "gris_osc", 2.4, b=None)]


@pieza("bateria")
def _bateria(c):
    return [_rr(6, 26, 80, 48, 6, c), _rr(86, 40, 9, 20, 2, "gris_claro"), _rr(12, 32, 68, 36, 3, "negro", al=0.35),
            _p([(48, 34), (36, 52), (46, 52), (40, 68), (60, 46), (49, 46), (56, 34)], "ambar"),
            _txt(70, 50, 8, "+", "blanco")]


@pieza("chip")
def _chip(c):
    f = []
    for i in range(5):
        p = 28 + i * 11
        f += [_l(p, 10, p, 24, "gris_claro", 3, b=None), _l(p, 76, p, 90, "gris_claro", 3, b=None),
              _l(10, p, 24, p, "gris_claro", 3, b=None), _l(76, p, 90, p, "gris_claro", 3, b=None)]
    f += [_rr(20, 20, 60, 60, 6, "negro"), _rr(28, 28, 44, 44, 3, c), _o(34, 34, 2.2, "blanco")]
    return f


@pieza("sensor")
def _sensor(c):
    f = [_o(50, 50, 46, "gris_osc"), _o(50, 50, 34, "negro"), _o(50, 50, 22, c), _o(50, 50, 10, "negro"), _o(42, 42, 4, "blanco", al=0.8)]
    f += [dict(t="a", x=50, y=50, rx=r, ry=r, a0=-50, a1=50, g=2.2, c=c) for r in (50, 58)]
    return f


@pieza("camara")
def _camara(c):
    return [_rr(10, 30, 80, 52, 8, "gris_osc"), _rr(20, 22, 18, 10, 3, c), _o(50, 56, 20, "negro"), _o(50, 56, 14, "vidrio"),
            _o(50, 56, 6, "negro"), _o(45, 51, 3, "blanco", al=0.8), _o(80, 40, 3.5, "rojo")]


@pieza("pantalla")
def _pantalla(c):
    return [_rr(6, 14, 88, 58, 5, "gris_osc"), _rr(11, 19, 78, 48, 3, "pantalla"), _rr(42, 72, 16, 12, 2, "gris"),
            _rr(28, 84, 44, 6, 3, "gris_claro"),
            _l(16, 56, 32, 40, c, 2.2, b=None), _l(32, 40, 46, 50, c, 2.2, b=None), _l(46, 50, 62, 28, c, 2.2, b=None), _l(62, 28, 80, 38, c, 2.2, b=None)]


@pieza("grafica")
def _grafica(c):
    return [_rr(4, 8, 92, 84, 5, "pantalla"), _l(14, 80, 14, 16, "gris_claro", 1.4, b=None), _l(14, 80, 90, 80, "gris_claro", 1.4, b=None),
            _l(14, 70, 30, 52, c, 2.6, b=None), _l(30, 52, 44, 60, c, 2.6, b=None), _l(44, 60, 60, 30, c, 2.6, b=None), _l(60, 30, 76, 38, c, 2.6, b=None),
            _l(76, 38, 88, 22, c, 2.6, b=None), _o(88, 22, 3, "blanco")]


@pieza("pista")
def _pista(c):
    return [_rr(2, 40, 96, 22, 4, "gris_osc"), _l(2, 51, 98, 51, c, 3.0, b=None), _l(2, 43, 98, 43, "gris_claro", 1.0, b=None),
            _l(2, 59, 98, 59, "gris_claro", 1.0, b=None)]


@pieza("onda")
def _onda(c):
    pts = [(4 + i * 4, 50 + 30 * math.sin(i * 0.55) * (1 - abs(i - 12) / 16.0)) for i in range(25)]
    return [_l(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], c, 3.0, b=None) for i in range(24)] + [_l(2, 50, 98, 50, "gris_osc", 1.0, b=None)]


@pieza("codigo")
def _codigo(c):
    f = [_rr(4, 8, 92, 84, 6, "negro"), _rr(4, 8, 92, 12, 6, "gris_osc"), _o(12, 14, 2.4, "rojo"), _o(20, 14, 2.4, "ambar"), _o(28, 14, 2.4, "verde")]
    for i, (x, w) in enumerate(((10, 40), (18, 56), (18, 34), (10, 48), (18, 62), (10, 28))):
        f.append(_rr(x, 28 + i * 11, w, 5, 2, c if i % 2 == 0 else "gris_claro", al=0.9))
    return f


@pieza("barras")
def _barras(c):
    f = [_rr(4, 8, 92, 84, 5, "pantalla")]
    for i, h in enumerate((22, 40, 32, 58, 70)):
        f.append(_rr(12 + i * 16, 84 - h, 11, h, 2, c))
    return f


@pieza("mundo")
def _mundo(c):
    f = [_o(50, 50, 46, "gris_osc"), _o(50, 50, 46, c, al=0.25), _l(4, 50, 96, 50, c, 1.2, b=None), _l(50, 4, 50, 96, c, 1.2, b=None)]
    f.append(_o(50, 50, 20, "negro", ry=46, al=0.0))
    return f


@pieza("candado")
def _candado(c):
    return [_rr(18, 44, 64, 46, 8, c), _o(50, 28, 20, "gris_claro", ry=22), _o(50, 28, 12, "negro", ry=14), _rr(18, 44, 64, 46, 8, c), _o(50, 64, 6, "negro"), _rr(47, 64, 6, 16, 2, "negro")]


@pieza("torso")
def _torso(c):
    f = [_p([(18, 10), (82, 10), (90, 30), (80, 94), (20, 94), (10, 30)], "gris_osc"),
         _p([(22, 14), (78, 14), (85, 31), (76, 90), (24, 90), (15, 31)], c),
         _rr(28, 24, 44, 40, 6, "negro", al=0.55), _rr(30, 26, 40, 36, 5, "gris_osc", al=0.5)]
    for i in range(4):
        f.append(_rr(34, 72 + i * 4.5, 32, 2.2, 1, "negro", al=0.55))
    f += [_o(8, 18, 9, "gris_osc"), _o(8, 18, 5, "gris_claro"), _o(92, 18, 9, "gris_osc"), _o(92, 18, 5, "gris_claro"),
          _o(24, 20, 1.6, "negro", al=0.6), _o(76, 20, 1.6, "negro", al=0.6), _l(50, 14, 50, 22, "negro", 1.0, b=None, al=0.4)]
    return f


@pieza("cabeza")
def _cabeza(c):
    return [_l(50, 24, 50, 6, "gris_claro", 2.2, b=None), _o(50, 6, 4.5, c), _o(50, 6, 2, "blanco", al=0.8),
            _rr(10, 24, 80, 62, 20, "gris_osc"), _rr(14, 28, 72, 54, 17, "gris"), _rr(20, 40, 60, 30, 13, "negro"),
            _o(50, 55, 11, "vidrio"), _o(50, 55, 7, c), _o(50, 55, 3, "negro"), _o(46, 51, 2, "blanco", al=0.85),
            _rr(4, 46, 8, 20, 3, "gris_osc"), _rr(88, 46, 8, 20, 3, "gris_osc")]


@pieza("compuerta")
def _compuerta(c):
    """Símbolo de compuerta lógica (cuerpo en D, dos entradas y una salida). Escribe su nombre con "texto":"AND"."""
    arco = [(40 + 38 * math.sin(math.radians(a)), 50 - 38 * math.cos(math.radians(a))) for a in range(0, 181, 15)]
    cuerpo = [(10, 12)] + [(x, y) for x, y in arco] + [(10, 88)]
    return [_l(0, 32, 14, 32, "gris_claro", 3, b=None), _l(0, 68, 14, 68, "gris_claro", 3, b=None), _l(78, 50, 100, 50, "gris_claro", 3, b=None),
            _p(cuerpo, "negro"), _p([(13, 16)] + [(40 + 34 * math.sin(math.radians(a)), 50 - 34 * math.cos(math.radians(a))) for a in range(0, 181, 15)] + [(13, 84)], c)]


@pieza("tabla")
def _tabla(c):
    """Cuadrícula de 3 columnas x 5 filas con el encabezado resaltado. Con "textos":[15 textos cortos] se rellena por filas."""
    f = [_rr(2, 4, 96, 92, 4, "negro"), _rr(2, 4, 96, 18, 4, c)]
    for i in range(1, 5):
        f.append(_l(2, 4 + i * 18.4, 98, 4 + i * 18.4, "gris_osc", 1.2, b=None))
    for j in (1, 2):
        f.append(_l(2 + j * 32, 4, 2 + j * 32, 96, "gris_osc", 1.2, b=None))
    return f


@pieza("caja")
def _caja(c):
    return [_rr(4, 10, 92, 80, 10, c), _rr(10, 16, 80, 68, 6, "negro", al=0.18), _l(10, 36, 90, 36, "negro", 1.0, b=None, al=0.35),
            _o(14, 22, 2, "negro", al=0.6), _o(86, 22, 2, "negro", al=0.6), _o(14, 78, 2, "negro", al=0.6), _o(86, 78, 2, "negro", al=0.6)]


@pieza("articulacion")
def _articulacion(c):
    return [_o(50, 50, 46, "gris_osc"), _o(50, 50, 34, c), _o(50, 50, 18, "gris_claro"), _o(50, 50, 7, "negro")]


@pieza("resorte")
def _resorte(c):
    pts = [(50, 6)]
    for i in range(8):
        pts += [(26 if i % 2 == 0 else 74, 14 + i * 10)]
    pts.append((50, 94))
    return [_l(*pts[i], *pts[i + 1], c, 3.2) for i in range(len(pts) - 1)]


@pieza("antena")
def _antena(c):
    f = [_l(50, 90, 50, 30, "gris_claro", 4), _o(50, 26, 6, c)]
    f += [dict(t="a", x=50, y=26, rx=r, ry=r, a0=200, a1=340, g=2.4, c=c) for r in (14, 24, 34)]
    return f


@pieza("bombilla")
def _bombilla(c):
    return [_o(50, 38, 28, c), _rr(38, 62, 24, 14, 3, "gris_claro"), _rr(41, 76, 18, 8, 3, "gris"),
            _l(44, 58, 44, 40, "blanco", 1.6, b=None), _l(56, 58, 56, 40, "blanco", 1.6, b=None), _l(44, 40, 56, 40, "blanco", 1.6, b=None)]


@pieza("interruptor")
def _interruptor(c):
    return [_rr(14, 30, 72, 40, 8, "gris_osc"), _rr(20, 36, 60, 28, 6, "negro"), _rr(50, 38, 26, 24, 5, c), _txt(30, 50, 8, "ON", "verde")]


@pieza("servidor")
def _servidor(c):
    f = []
    for i in range(3):
        y = 12 + i * 27
        f += [_rr(10, y, 80, 22, 4, "gris_osc"), _o(22, y + 11, 2.6, c), _o(30, y + 11, 2.6, "verde"), _rr(52, y + 7, 32, 8, 2, "negro")]
    return f


@pieza("documento")
def _documento(c):
    f = [_rr(20, 6, 60, 88, 4, "blanco"), _p([(62, 6), (80, 24), (62, 24)], "gris_claro")]
    f += [_l(28, y, 72, y, c if i == 0 else "gris", 2.2, b=None) for i, y in enumerate((40, 52, 64, 76))]
    return f


@pieza("flecha")
def _flecha(c):
    return [_p([(8, 38), (62, 38), (62, 22), (94, 50), (62, 78), (62, 62), (8, 62)], c)]


@pieza("persona")
def _persona(c):
    return [_o(50, 24, 14, "piel"), _rr(26, 42, 48, 50, 18, c)]


@pieza("nube")
def _nube(c):
    return [_o(34, 58, 22, c), _o(56, 46, 26, c), _o(76, 60, 18, c), _rr(30, 58, 52, 20, 10, c)]


@pieza("cohete")
def _cohete(c):
    return [_p([(50, 4), (66, 30), (66, 70), (34, 70), (34, 30)], "blanco"), _o(50, 38, 8, "vidrio"),
            _p([(34, 52), (18, 76), (34, 70)], c), _p([(66, 52), (82, 76), (66, 70)], c), _p([(40, 70), (60, 70), (50, 94)], "ambar")]


@pieza("red_neuronal")
def _red(c, capas=(3, 4, 3)):
    cols = len(capas)
    xs = [14 + i * (72 / max(1, cols - 1)) for i in range(cols)]
    pos = []
    for i, n in enumerate(capas):
        alto = 70
        pos.append([(xs[i], 50 + (j - (n - 1) / 2) * (alto / max(1, max(capas) - 1))) for j in range(n)])
    f = []
    for a, b in zip(pos, pos[1:]):
        for (x1, y1) in a:
            for (x2, y2) in b:
                f.append(_l(x1, y1, x2, y2, "gris", 0.9, b=None, al=0.7))
    for i, capa in enumerate(pos):
        col = "verde" if i == 0 else ("ambar" if i == cols - 1 else c)
        for (x, y) in capa:
            f.append(_o(x, y, 6.5, col))
    return f


# ---- armado ------------------------------------------------------------------------------------------------
def _rot(x, y, cx, cy, a):
    ca, sa = math.cos(a), math.sin(a)
    return cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca


def _num(v, d):
    try:
        return float(v)
    except (TypeError, ValueError):
        return d


def _poner(f, cx, cy, s, rot):
    """Lleva una forma de la caja local 0-100 al sitio (cx, cy) con tamaño s y giro rot (grados)."""
    k = s / 100.0
    a = math.radians(rot)

    def pt(x, y):
        x, y = cx + (x - 50) * k, cy + (y - 50) * k
        return _rot(x, y, cx, cy, a) if rot else (x, y)

    g = dict(f)
    t = f["t"]
    if t == "rr":
        if rot:
            x, y, w, h = f["x"], f["y"], f["w"], f["h"]
            g = dict(f, t="p", pts=[list(pt(*q)) for q in ((x, y), (x + w, y), (x + w, y + h), (x, y + h))])
            for q in ("x", "y", "w", "h", "r"):
                g.pop(q, None)
        else:
            g.update(x=cx + (f["x"] - 50) * k, y=cy + (f["y"] - 50) * k, w=f["w"] * k, h=f["h"] * k, r=f["r"] * k)
    elif t == "o":
        x, y = pt(f["x"], f["y"])
        g.update(x=x, y=y, rx=f["rx"] * k, ry=f["ry"] * k)
    elif t == "l":
        x1, y1 = pt(f["x1"], f["y1"])
        x2, y2 = pt(f["x2"], f["y2"])
        g.update(x1=x1, y1=y1, x2=x2, y2=y2, g=max(0.5, f["g"] * math.sqrt(k) * 1.0))
    elif t == "p":
        g["pts"] = [list(pt(*q)) for q in f["pts"]]
    elif t == "a":
        x, y = pt(f["x"], f["y"])
        g.update(x=x, y=y, rx=f["rx"] * k, ry=f["ry"] * k, a0=f["a0"] + rot, a1=f["a1"] + rot, g=max(0.5, f["g"] * math.sqrt(k)))
    elif t == "txt":
        x, y = pt(f["x"], f["y"])
        g.update(x=x, y=y, s=max(1.5, f["s"] * k))
    return g


def _barra(x1, y1, x2, y2, c, grosor):
    """Un tubo entre dos puntos con tornillo en cada extremo (piernas, brazos, soportes)."""
    dx, dy = x2 - x1, y2 - y1
    L = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / L * grosor / 2, dx / L * grosor / 2
    return [_p([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], c),
            _o(x1, y1, grosor * 0.62, c), _o(x2, y2, grosor * 0.62, c),
            _o(x1, y1, grosor * 0.25, "negro"), _o(x2, y2, grosor * 0.25, "negro")]


def armar(spec):
    """Convierte {"piezas":[...]} en {"formas":[...], "etiquetas":[...]} (None si no hay piezas válidas)."""
    if not isinstance(spec, dict) or not isinstance(spec.get("piezas"), list):
        return None
    formas, etiquetas, centros = [], [], []
    for it in spec["piezas"][:40]:
        if not isinstance(it, dict):
            centros.append(None)
            continue
        nom = str(it.get("p", "")).strip().lower().replace(" ", "_")
        c = it.get("c") or "naranja"
        if nom == "barra":
            x1, y1, x2, y2 = (_num(it.get(k), 50) for k in ("x1", "y1", "x2", "y2"))
            formas_p = _barra(x1, y1, x2, y2, c, _num(it.get("g"), 4.0))
            cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        elif nom in PIEZAS:
            cx, cy, s = _num(it.get("x"), 50), _num(it.get("y"), 50), min(max(_num(it.get("s"), 20), 4), 120)
            if nom == "red_neuronal" and isinstance(it.get("capas"), list):
                capas = tuple(int(min(max(_num(n, 3), 1), 6)) for n in it["capas"][:5]) or (3, 4, 3)
                base = _red(c, capas)
            else:
                base = PIEZAS[nom](c)
            formas_p = [_poner(f, cx, cy, s, _num(it.get("rot"), 0)) for f in base]
            if nom in ("rueda", "engranaje") and not it.get("fija"):
                for f in formas_p:                               # estas piezas giran en las escenas con movimiento
                    f.update(an="gira", pid=len(centros), gx=cx, gy=cy, gr=s * 0.48, sg=(-1 if nom == "engranaje" and len(centros) % 2 else 1))
        else:
            centros.append(None)
            continue
        if nom != "barra" and nom in PIEZAS:
            if str(it.get("texto", "")).strip():                   # rótulo escrito sobre la pieza (p. ej. «7408» en un chip, «AND» en una compuerta)
                formas_p.append(_poner(_txt(50 if nom != "compuerta" else 40, 50, 24 if nom != "chip" else 15, str(it["texto"])[:8], "blanco"), cx, cy, s, 0))
            if nom == "tabla" and isinstance(it.get("textos"), list):
                for k, t in enumerate(it["textos"][:15]):
                    formas_p.append(_poner(_txt(18 + (k % 3) * 32, 13 + (k // 3) * 18.4, 11, str(t)[:6], "blanco" if k < 3 else "verde"), cx, cy, s, 0))
        centros.append((cx, cy))
        formas.extend(formas_p)
        if str(it.get("etiqueta", "")).strip():
            etiquetas.append({"texto": str(it["etiqueta"])[:30], "x": cx, "y": cy})
    cables = []
    for e in (spec.get("enlaces") or [])[:20]:
        try:
            a, b = centros[int(e["de"])], centros[int(e["a"])]
        except (KeyError, IndexError, TypeError, ValueError):
            continue
        if a and b:
            cables.append(_l(a[0], a[1], b[0], b[1], e.get("c") or "ambar", 1.6, b=None, al=0.9))
    if len([f for f in formas]) < 5:
        return None
    # los cables van DETRÁS de las piezas
    res = {"objeto": str(spec.get("objeto", ""))[:40], "formas": cables + formas, "etiquetas": etiquetas}
    for k in ("alias", "movimiento", "suelo"):
        if k in spec:
            res[k] = spec[k]
    return res
