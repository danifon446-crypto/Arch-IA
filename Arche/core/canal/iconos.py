"""Biblioteca de iconos del canal: línea geométrica en la paleta (naranja, rojo oscuro, negro) sobre fondo oscuro.

Cada icono se dibuja una vez (512×512, con fondo transparente) y se reutiliza con zoom/alfa en las animaciones.
Para pedir un icono nuevo basta agregar una función `_nombre` y listarla en ICONOS.
"""
import math

from PIL import Image, ImageChops, ImageDraw

from . import config
from .util import fuente

P = config.PALETA
NARANJA, ROJO, TEXTO, OSCURO = P["naranja"], P["rojo"], P["texto"], (34, 30, 29)
S = 1024                 # lienzo de dibujo (se reduce a 512)
K = S / 100.0            # unidades 0–100 -> píxeles
LW = 4.2                 # grosor de línea en unidades


def _u(v):
    return v * K


class _L:
    """Pincel en unidades 0–100."""

    def __init__(self):
        self.img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.img)

    def poly(self, pts, fill=OSCURO, borde=NARANJA, lw=LW):
        pts = [(_u(x), _u(y)) for x, y in pts]
        if fill is not None:
            self.d.polygon(pts, fill=fill)
        if borde is not None:
            self.d.line(pts + [pts[0]], fill=borde, width=int(_u(lw)), joint="curve")
            for x, y in pts:
                r = _u(lw) / 2
                self.d.ellipse((x - r, y - r, x + r, y + r), fill=borde)

    def rr(self, x0, y0, x1, y1, r=5, fill=OSCURO, borde=NARANJA, lw=LW):
        self.d.rounded_rectangle((_u(x0), _u(y0), _u(x1), _u(y1)), radius=_u(r), fill=fill,
                                 outline=borde, width=int(_u(lw)) if borde else 0)

    def circ(self, cx, cy, r, fill=OSCURO, borde=NARANJA, lw=LW):
        self.d.ellipse((_u(cx - r), _u(cy - r), _u(cx + r), _u(cy + r)), fill=fill, outline=borde,
                       width=int(_u(lw)) if borde else 0)

    def line(self, pts, col=NARANJA, lw=LW):
        pts = [(_u(x), _u(y)) for x, y in pts]
        self.d.line(pts, fill=col, width=int(_u(lw)), joint="curve")
        r = _u(lw) / 2
        for x, y in (pts[0], pts[-1]):
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=col)

    def arc(self, cx, cy, r, a0, a1, col=NARANJA, lw=LW):
        self.d.arc((_u(cx - r), _u(cy - r), _u(cx + r), _u(cy + r)), a0, a1, fill=col, width=int(_u(lw)))

    def texto(self, cx, cy, s, tam, col=NARANJA):
        f = fuente(int(_u(tam)))
        self.d.text((_u(cx), _u(cy)), s, font=f, fill=col, anchor="mm")

    def union(self, formas, fill=OSCURO, borde=NARANJA, lw=LW):
        """Silueta única (nube, corazón…): primero las formas agrandadas en el color del borde, luego el relleno."""
        for tipo, *a in formas:
            self._forma(tipo, a, borde, lw * 2)
        for tipo, *a in formas:
            self._forma(tipo, a, fill, 0)

    def _forma(self, tipo, a, col, extra):
        if tipo == "c":
            cx, cy, r = a
            r += extra / 2
            self.d.ellipse((_u(cx - r), _u(cy - r), _u(cx + r), _u(cy + r)), fill=col)
        elif tipo == "r":
            x0, y0, x1, y1 = a
            e = extra / 2
            self.d.rectangle((_u(x0 - e), _u(y0 - e), _u(x1 + e), _u(y1 + e)), fill=col)
        elif tipo == "p":
            pts = a[0]
            cx = sum(x for x, _ in pts) / len(pts)
            cy = sum(y for _, y in pts) / len(pts)
            e = extra / 2
            exp = []
            for x, y in pts:
                dx, dy = x - cx, y - cy
                n = math.hypot(dx, dy) or 1
                exp.append((_u(x + dx / n * e), _u(y + dy / n * e)))
            self.d.polygon(exp, fill=col)

    def fin(self):
        return self.img.resize((512, 512), Image.LANCZOS)


def _rot(pts, ang, c=(50, 50)):
    a = math.radians(ang)
    return [(c[0] + (x - c[0]) * math.cos(a) - (y - c[1]) * math.sin(a),
             c[1] + (x - c[0]) * math.sin(a) + (y - c[1]) * math.cos(a)) for x, y in pts]


# ---------------------------------------------------------------- iconos
def _telefono(l):
    l.rr(30, 6, 70, 94, 7)
    l.rr(34, 16, 66, 80, 2, fill=(22, 22, 24), borde=None)
    l.line([(44, 11), (56, 11)])
    l.circ(50, 87, 2.6, fill=NARANJA, borde=None)
    l.line([(40, 30), (60, 30)], ROJO)
    l.line([(40, 44), (56, 44)], ROJO)


def _wifi(l):
    for r in (16, 30, 44):
        l.arc(50, 76, r, 228, 312)
    l.circ(50, 76, 5, fill=NARANJA, borde=None)


def _bateria(l):
    l.rr(14, 30, 80, 70, 6)
    l.rr(80, 43, 89, 57, 2, fill=NARANJA, borde=None)
    for x in (21, 38, 55):
        l.rr(x, 38, x + 13, 62, 2, fill=NARANJA, borde=None)


def _chip(l):
    for t in (36, 46, 56, 66):
        l.line([(t, 18), (t, 30)])
        l.line([(t, 70), (t, 82)])
        l.line([(18, t), (30, t)])
        l.line([(70, t), (82, t)])
    l.rr(28, 28, 72, 72, 4)
    l.rr(40, 40, 60, 60, 2, fill=ROJO, borde=None)


def _candado(l):
    l.arc(50, 38, 20, 180, 360, lw=LW + 1)
    l.line([(30, 38), (30, 50)], lw=LW + 1)
    l.line([(70, 38), (70, 50)], lw=LW + 1)
    l.rr(22, 46, 78, 92, 7)
    l.circ(50, 66, 6, fill=ROJO, borde=None)
    l.line([(50, 70), (50, 80)], ROJO)


def _escudo(l):
    l.poly([(50, 7), (86, 20), (82, 58), (50, 93), (18, 58), (14, 20)])
    l.line([(34, 48), (45, 60), (67, 36)], TEXTO, lw=LW + 1)


def _moneda(l):
    l.circ(50, 50, 40)
    l.circ(50, 50, 30, fill=None, borde=ROJO, lw=2)
    l.texto(50, 52, "$", 38)


def _billete(l):
    l.rr(8, 26, 92, 74, 5)
    l.circ(50, 50, 13, fill=None, borde=ROJO, lw=3)
    l.circ(21, 50, 3, fill=NARANJA, borde=None)
    l.circ(79, 50, 3, fill=NARANJA, borde=None)


def _tarjeta(l):
    l.rr(8, 22, 92, 78, 6)
    l.rr(8, 34, 92, 46, 0, fill=NARANJA, borde=None)
    l.line([(18, 62), (42, 62)], TEXTO, lw=3.2)
    l.rr(68, 58, 82, 68, 2, fill=ROJO, borde=None)


def _banco(l):
    l.poly([(50, 10), (92, 34), (8, 34)])
    for x in (16, 36, 56, 76):
        l.rr(x, 42, x + 10, 78, 1)
    l.rr(8, 82, 92, 90, 2, fill=NARANJA, borde=None)


def _porcentaje(l):
    l.circ(30, 30, 11)
    l.circ(70, 70, 11)
    l.line([(76, 22), (24, 78)], lw=LW + 1.5)


def _documento(l):
    l.poly([(22, 7), (62, 7), (80, 25), (80, 93), (22, 93)])
    l.poly([(62, 7), (62, 25), (80, 25)], fill=ROJO)
    for y in (42, 56, 70):
        l.line([(33, y), (68, y)], TEXTO, lw=3)


def _calendario(l):
    l.rr(12, 18, 88, 90, 6)
    l.rr(12, 18, 88, 38, 6, fill=ROJO)
    l.line([(32, 8), (32, 26)], lw=LW + 1)
    l.line([(68, 8), (68, 26)], lw=LW + 1)
    for fila in range(2):
        for col in range(4):
            x, y = 22 + col * 16, 50 + fila * 18
            l.rr(x, y, x + 9, y + 11, 1, fill=NARANJA if (fila, col) == (1, 2) else TEXTO, borde=None)


def _reloj(l):
    l.circ(50, 50, 40)
    l.line([(50, 50), (50, 24)], TEXTO, lw=LW + 1)
    l.line([(50, 50), (68, 60)], NARANJA, lw=LW + 1)
    l.circ(50, 50, 4, fill=ROJO, borde=None)
    for a in range(0, 360, 90):
        x, y = 50 + 33 * math.sin(math.radians(a)), 50 - 33 * math.cos(math.radians(a))
        l.circ(x, y, 1.8, fill=NARANJA, borde=None)


def _corazon(l):
    l.union([("c", 35, 36, 17), ("c", 65, 36, 17), ("p", [(19, 44), (81, 44), (50, 90)])], fill=ROJO)


def _gota(l):
    l.union([("c", 50, 62, 26), ("p", [(50, 8), (25, 58), (75, 58)])])
    l.arc(50, 62, 15, 100, 170, TEXTO, lw=3)


def _sol(l):
    l.circ(50, 50, 18, fill=NARANJA, borde=None)
    for i in range(8):
        a = math.radians(i * 45)
        l.line([(50 + 28 * math.cos(a), 50 + 28 * math.sin(a)), (50 + 42 * math.cos(a), 50 + 42 * math.sin(a))])


def _luna(l):
    m = Image.new("L", (S, S), 0)
    d = ImageDraw.Draw(m)
    d.ellipse((_u(18), _u(14), _u(82), _u(78)), fill=255)
    d.ellipse((_u(40), _u(6), _u(100), _u(66)), fill=0)
    l.img.paste(Image.new("RGBA", (S, S), NARANJA + (255,)), (0, 0), m)
    for x, y, r in ((74, 76, 2.4), (86, 56, 1.8), (62, 88, 1.6)):
        l.circ(x, y, r, fill=TEXTO, borde=None)


def _ojo(l):
    arriba = [(10 + 80 * t / 20, 50 - 26 * math.sin(math.pi * t / 20)) for t in range(21)]
    abajo = [(10 + 80 * t / 20, 50 + 26 * math.sin(math.pi * t / 20)) for t in range(20, -1, -1)]
    l.poly(arriba + abajo)
    l.circ(50, 50, 14, fill=NARANJA, borde=None)
    l.circ(50, 50, 6, fill=(20, 20, 20), borde=None)


def _lupa(l):
    l.line([(64, 64), (90, 90)], lw=LW + 3)
    l.circ(42, 42, 28, fill=(40, 28, 22))


def _check(l):
    l.circ(50, 50, 40)
    l.line([(29, 52), (44, 67), (72, 34)], TEXTO, lw=LW + 2)


def _cruz(l):
    l.circ(50, 50, 40, borde=ROJO)
    l.line([(34, 34), (66, 66)], ROJO, lw=LW + 2)
    l.line([(66, 34), (34, 66)], ROJO, lw=LW + 2)


def _alerta(l):
    l.poly([(50, 9), (93, 85), (7, 85)], borde=ROJO, lw=LW + 1)
    l.line([(50, 38), (50, 62)], TEXTO, lw=LW + 1)
    l.circ(50, 74, 3.2, fill=TEXTO, borde=None)


def _sobre(l):
    l.rr(8, 24, 92, 78, 5)
    l.line([(9, 26), (50, 56), (91, 26)])


def _nube(l):
    l.union([("c", 34, 58, 18), ("c", 54, 46, 22), ("c", 72, 60, 15), ("r", 34, 58, 72, 75)])


def _engranaje(l):
    formas = [("c", 50, 50, 28)]
    for i in range(8):
        a = i * 45
        formas.append(("p", _rot([(44, 14), (56, 14), (55, 26), (45, 26)], a)))
    l.union(formas)
    l.circ(50, 50, 11, fill=(22, 22, 24), borde=ROJO, lw=3)


def _casa(l):
    l.poly([(50, 10), (94, 48), (6, 48)], fill=ROJO)
    l.rr(18, 48, 82, 90, 2)
    l.rr(42, 62, 58, 90, 1, fill=NARANJA, borde=None)


def _carrito(l):
    l.line([(6, 14), (20, 14), (32, 62), (80, 62), (90, 30), (24, 30)], lw=LW + 0.5)
    l.circ(42, 79, 6.5, fill=NARANJA, borde=None)
    l.circ(72, 79, 6.5, fill=NARANJA, borde=None)


def _bombilla(l):
    l.union([("c", 50, 38, 26), ("p", [(36, 52), (64, 52), (58, 68), (42, 68)])])
    l.rr(40, 70, 60, 76, 2, fill=NARANJA, borde=None)
    l.rr(43, 80, 57, 86, 2, fill=NARANJA, borde=None)
    l.line([(42, 36), (50, 48), (58, 36)], TEXTO, lw=3)


def _rayo(l):
    l.poly([(58, 5), (24, 54), (46, 54), (40, 95), (78, 42), (55, 42)], fill=NARANJA, borde=ROJO)


def _manzana(l):
    l.union([("c", 37, 58, 24), ("c", 63, 58, 24), ("c", 50, 62, 22)], fill=ROJO)
    l.line([(50, 36), (54, 14)], TEXTO, lw=3.6)
    l.poly([(55, 20), (74, 12), (68, 30)], fill=NARANJA, borde=None)


def _termometro(l):
    l.rr(40, 6, 60, 66, 10)
    l.union([("c", 50, 76, 16)], fill=ROJO)
    l.rr(46, 28, 54, 70, 3, fill=ROJO, borde=None)
    for y in (18, 28, 38):
        l.line([(64, y), (72, y)], TEXTO, lw=2.6)


def _libro(l):
    l.poly([(8, 20), (48, 30), (48, 86), (8, 76)])
    l.poly([(92, 20), (52, 30), (52, 86), (92, 76)])
    for y in (42, 54, 66):
        l.line([(16, y - 5), (40, y)], TEXTO, lw=2.4)
        l.line([(84, y - 5), (60, y)], TEXTO, lw=2.4)


def _pantalla(l):
    l.rr(16, 18, 84, 64, 4)
    l.rr(22, 24, 78, 58, 1, fill=(22, 22, 24), borde=None)
    l.poly([(6, 68), (94, 68), (86, 80), (14, 80)])
    l.line([(30, 36), (56, 36)], ROJO, lw=3)
    l.line([(30, 46), (68, 46)], ROJO, lw=3)


def _pin(l):
    l.union([("c", 50, 36, 26), ("p", [(26, 46), (74, 46), (50, 92)])])
    l.circ(50, 36, 9, fill=NARANJA, borde=None)


def _balanza(l):
    l.line([(50, 12), (50, 86)])
    l.line([(30, 90), (70, 90)])
    l.line([(12, 26), (88, 26)])
    for cx in (20, 80):
        l.line([(cx, 26), (cx - 11, 56)], lw=2.6)
        l.line([(cx, 26), (cx + 11, 56)], lw=2.6)
        l.poly([(cx - 17, 56), (cx + 17, 56), (cx, 70)], fill=ROJO)


def _flecha(l):
    l.line([(10, 50), (84, 50)], lw=LW + 2)
    l.line([(62, 26), (88, 50), (62, 74)], lw=LW + 2)


def _grafico(l):
    l.line([(12, 10), (12, 88), (92, 88)])
    l.line([(22, 74), (40, 54), (54, 62), (86, 22)], ROJO, lw=LW + 1)
    l.line([(70, 22), (86, 22), (86, 38)], ROJO, lw=LW + 1)


def _pastilla(l):
    capa = _L()
    capa.rr(30, 8, 70, 92, 20)
    capa.rr(30, 50, 70, 92, 20, fill=ROJO)
    capa.line([(31, 50), (69, 50)])
    img = capa.img.rotate(-40, resample=Image.BICUBIC)
    l.img.alpha_composite(img)


def _hexagono(l):
    for r, col, ang in ((44, (30, 30, 30), 16), (33, NARANJA, 43), (21, ROJO, 17)):
        l.poly([(50 + r * math.cos(math.radians(ang + 60 * k)), 50 + r * math.sin(math.radians(ang + 60 * k)))
                for k in range(6)], fill=None, borde=col if col != (30, 30, 30) else (90, 90, 90), lw=LW)


def _persona(l):
    l.circ(50, 28, 15)
    l.rr(20, 52, 80, 104, 24)


def _edificio(l):
    l.rr(22, 10, 78, 92, 2)
    for fila in range(4):
        for col in range(3):
            l.rr(30 + col * 15, 20 + fila * 15, 38 + col * 15, 28 + fila * 15, 1, fill=NARANJA if (fila + col) % 3 == 0 else TEXTO, borde=None)
    l.rr(44, 76, 56, 92, 1, fill=ROJO, borde=None)


def _paquete(l):
    l.poly([(12, 30), (50, 48), (50, 90), (12, 72)])
    l.poly([(88, 30), (50, 48), (50, 90), (88, 72)])
    l.poly([(50, 12), (88, 30), (50, 48), (12, 30)], fill=(52, 36, 28))
    l.line([(31, 21), (69, 39)], ROJO, lw=3.4)
    l.line([(69, 39), (69, 62)], ROJO, lw=3.4)


def _carpeta(l):
    l.poly([(8, 22), (38, 22), (46, 33), (92, 33), (92, 84), (8, 84)])
    l.line([(8, 44), (92, 44)], ROJO, lw=3)


def _pluma(l):
    l.poly([(68, 8), (92, 32), (40, 84), (12, 90), (16, 60)])
    l.line([(60, 16), (84, 40)], ROJO, lw=3)
    l.line([(14, 90), (40, 64)], TEXTO, lw=3)


def _campana(l):
    l.union([("c", 50, 42, 25), ("r", 25, 42, 75, 72), ("r", 14, 70, 86, 78)])
    l.circ(50, 86, 6, fill=NARANJA, borde=None)
    l.line([(50, 10), (50, 18)])


def _router(l):
    l.rr(8, 58, 92, 84, 5)
    for x, y in ((26, 58), (50, 58), (74, 58)):
        l.line([(x, y), (x + (x - 50) * 0.35, 20)], lw=3.6)
    for i, x in enumerate((22, 34, 46)):
        l.circ(x, 71, 3, fill=NARANJA if i != 1 else ROJO, borde=None)
    l.line([(62, 71), (84, 71)], TEXTO, lw=2.6)


def _servidor(l):
    for y in (12, 38, 64):
        l.rr(14, y, 86, y + 24, 4)
        l.circ(74, y + 12, 3, fill=NARANJA, borde=None)
        l.circ(64, y + 12, 3, fill=ROJO, borde=None)
        l.line([(24, y + 12), (48, y + 12)], TEXTO, lw=2.6)


def _pregunta(l):
    l.circ(50, 50, 40)
    l.texto(50, 53, "?", 56)


def _torta(l):
    l.circ(50, 50, 38)
    l.d.pieslice((_u(12), _u(12), _u(88), _u(88)), -90, 30, fill=ROJO, outline=NARANJA, width=int(_u(LW)))


ICONOS = {n[1:]: f for n, f in list(globals().items()) if n.startswith("_") and callable(f) and n not in
          ("_u", "_rot", "_L")}
NOMBRES = sorted(ICONOS)
_cache = {}


def nombre_valido(n):
    n = (n or "").strip().lower()
    return n if n in ICONOS else "hexagono"


# el naranja de la marca tiene tono ~17 (de 255); estos giros lo llevan al color con significado
_TONOS = {"verde": 79, "ambar": 15, "rojo": -21, "azul": 130}
COLORES = ("verde", "ambar", "rojo", "azul")


def icono(nombre, tono=""):
    """Imagen RGBA 512×512 del icono (con caché). Un nombre desconocido da el hexágono de la marca.
    `tono` (verde, ambar, rojo, azul) lo tiñe: un candado seguro debe verse verde, no naranja."""
    nombre = nombre_valido(nombre)
    if nombre not in _cache:
        l = _L()
        ICONOS[nombre](l)
        _cache[nombre] = l.fin()
    if tono in _TONOS:
        clave = (nombre, tono)
        if clave not in _cache:
            import numpy as np
            from PIL import Image
            base = _cache[nombre]
            hsv = np.array(base.convert("RGB").convert("HSV"))
            m = hsv[..., 1] > 60
            hsv[..., 0] = np.where(m, (hsv[..., 0].astype(int) + _TONOS[tono]) % 256, hsv[..., 0]).astype(np.uint8)
            if tono == "verde":
                hsv[..., 1] = np.where(m, np.minimum(255, hsv[..., 1].astype(int) + 25), hsv[..., 1]).astype(np.uint8)
            out = Image.fromarray(hsv, "HSV").convert("RGB")
            out.putalpha(base.getchannel("A"))
            _cache[clave] = out
        return _cache[clave]
    return _cache[nombre]
