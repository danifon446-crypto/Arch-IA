"""El orbe del canal: tres hexágonos anidados (negro, naranja, rojo oscuro) sobre fondo oscuro.

La geometría sale de tu captura: radios 1.00 / 0.76 / 0.49, el naranja girado ~27° respecto a los otros
dos, y vértices con una leve irregularidad. Gira lento y pulsa con la voz.
"""
import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from . import config

P = config.PALETA
SS = 2          # supersampling para bordes suaves


def mezcla(a, b, k):
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b))


class Orbe:
    def __init__(self, semilla=0, tam=900):
        rnd = random.Random(semilla)
        self.tam = tam
        s0 = rnd.choice([-1, 1])
        base = [  # radio, fase°, vel °/s, color, grosor, cuánto pulsa
            (1.00, 16, 3.5 * s0, P["negro"], 1.3, 0.07),
            (0.76, 43, -5.5 * s0, P["naranja"], 1.0, 0.12),
            (0.49, 17, 8.0 * s0, P["rojo"], 1.0, 0.18),
        ]
        self.capas = []
        for r, fase, vel, col, gr, pul in base:
            self.capas.append(dict(r=r, fase=fase + rnd.uniform(-6, 6), vel=vel * rnd.uniform(0.85, 1.2), col=col,
                                   gr=gr, pul=pul, ph=[rnd.uniform(0, 6.28) for _ in range(6)],
                                   fr=[rnd.uniform(0.4, 0.9) for _ in range(6)]))
        self.chispas = []
        for _ in range(18):
            self.chispas.append(dict(x=rnd.uniform(30, config.W - 30), y=rnd.uniform(60, config.H - 60),
                                     r=rnd.uniform(3, 7), vy=rnd.uniform(5, 20), ph=rnd.uniform(0, 6.28),
                                     naranja=rnd.random() < 0.7, sw=rnd.uniform(6, 18)))

    def _poligono(self, cp, t, nivel, c, rmax, idx):
        esc = 1 + cp["pul"] * nivel + 0.012 * math.sin(1.5 * t + idx)
        pts = []
        for k in range(6):
            ang = math.radians(cp["fase"] + cp["vel"] * t + 60 * k)
            rad = rmax * cp["r"] * esc * (1 + 0.035 * math.sin(cp["fr"][k] * t + cp["ph"][k]))
            pts.append((c + rad * math.cos(ang), c + rad * math.sin(ang)))
        return pts

    def dibujar(self, t, nivel, ondas=(), fondo=None):
        """Devuelve la imagen cuadrada del orbe (RGB, fondo igual al del video)."""
        tam = self.tam
        S = tam * SS
        c = S / 2
        bg = P["fondo"]
        lienzo = fondo.resize((S, S), Image.BILINEAR) if fondo is not None else Image.new("RGB", (S, S), bg)
        d = ImageDraw.Draw(lienzo)
        rmax = S * 0.5 * 0.78
        polys = [self._poligono(cp, t, nivel, c, rmax, i) for i, cp in enumerate(self.capas)]
        d.polygon(polys[2], fill=mezcla(bg, P["rojo"], 0.08 + 0.30 * nivel))      # el corazón se enciende al hablar
        for t0 in ondas:                                                           # anillos que nacen en cada sección
            a = (t - t0) / 1.1
            if 0 <= a < 1:
                col = mezcla(bg, P["naranja"], (1 - a) ** 1.5 * 0.85)
                cp = self.capas[1]
                pts = []
                for k in range(6):
                    ang = math.radians(cp["fase"] + cp["vel"] * t + 60 * k)
                    rad = rmax * (0.5 + 0.95 * a)
                    pts.append((c + rad * math.cos(ang), c + rad * math.sin(ang)))
                d.line(pts + [pts[0]], fill=col, width=int((3 + 5 * (1 - a)) * SS), joint="curve")
        for cp, pts in zip(self.capas, polys):
            w = max(2, int(tam * 0.0085 * cp["gr"] * (1 + 0.6 * nivel) * SS))
            d.line(pts + [pts[0]], fill=cp["col"], width=w, joint="curve")
        img = lienzo.reduce(SS)
        if nivel > 0.08:                                                           # resplandor naranja al hablar fuerte
            g = Image.new("RGB", (tam // 2, tam // 2), (0, 0, 0))
            gd = ImageDraw.Draw(g)
            pts = [(x / (SS * 2), y / (SS * 2)) for x, y in polys[1]]
            gd.line(pts + [pts[0]], fill=tuple(int(v * min(1, nivel * 0.9)) for v in P["naranja"]),
                    width=int(10 * nivel) + 2)
            g = g.filter(ImageFilter.GaussianBlur(9)).resize((tam, tam), Image.BILINEAR)
            img = ImageChops.add(img, g)
        return img

    def dibujar_chispas(self, frame, t, nivel):
        d = ImageDraw.Draw(frame)
        bg = P["fondo"]
        for s in self.chispas:
            y = (s["y"] - s["vy"] * t) % (config.H - 80) + 40
            x = s["x"] + s["sw"] * math.sin(0.5 * t + s["ph"])
            brillo = 0.45 + 0.4 * math.sin(1.3 * t + s["ph"]) ** 2 + 0.3 * nivel
            base = P["naranja"] if s["naranja"] else (12, 12, 12)
            col = mezcla(bg, base, min(1.0, brillo))
            r = s["r"] * (1 + 0.35 * nivel)
            d.ellipse((x - r, y - r, x + r, y + r), fill=col)
