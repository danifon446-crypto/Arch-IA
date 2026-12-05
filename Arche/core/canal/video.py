"""Montaje del video: dibuja cada cuadro con Pillow/numpy y se lo pasa a FFmpeg (sin GPU).

Disposición (vertical 1080×1920):
  escena a pantalla completa (ilustración animada o foto)  ·  orbe de la marca arriba, pulsando con la voz
  ·  rótulo de sección  ·  subtítulos grandes palabra por palabra  ·  fuente / aviso
"""
import math
import re

from PIL import Image, ImageDraw

from . import audio, config, escenas, subs, voz
from .orbe import Orbe
from .util import abrir_proceso, ffmpeg_ruta, normalizar

W, H, FPS = config.W, config.H, config.FPS
ORDEN = ["gancho", "quiz", "dato", "usalo", "cierre"]
ORBE_TAM, ORBE_Y = config.ORBE_TAM, config.ORBE_Y
TRANSICION = 0.26        # segundos de fundido entre escenas
MIN_ESCENA = 2.0
MICRO = 1.8              # cada cuántos segundos la cámara da un golpe de zoom dentro de una escena larga
Y_MARCA, Y_CHIP, Y_SUBS, Y_NOTA = 165, 232, 1395, 1790


def _limites(info):
    """Cada sección dura desde que empieza hasta que empieza la siguiente."""
    secs = info["secciones"]
    claves = [s for s in ORDEN if s in secs]
    lim = {}
    for i, s in enumerate(claves):
        fin = secs[claves[i + 1]][0] if i + 1 < len(claves) else info["duracion"] + 1
        lim[s] = (secs[s][0] if i else 0.0, fin)
    return lim


def planificar_escenas(lista, info):
    """Asigna a cada escena su inicio y fin. Usa el «ancla» (palabras del texto hablado) para que la imagen aparezca
    justo cuando se nombra lo que ilustra; si no la encuentra, reparte la sección en partes iguales."""
    lim = _limites(info)
    pal = info["palabras"]
    plan = []
    for sec, (a, b) in lim.items():
        mias = [e for e in lista if e.get("sec") == sec]
        if not mias:
            continue
        b = min(b, info["duracion"])
        if mias and mias[0].get("hook"):                  # tarjeta de gancho: dura lo que la primera frase
            hook = mias.pop(0)
            fin1 = next((p["t1"] for p in pal if p["sec"] == sec and re.search(r"[.?!…]$", p["w"])), a + 2.5)
            th = min(max(fin1 + 0.25, 2.2), 4.2)
            if mias:
                th = min(th, b - 2 * MIN_ESCENA)
            plan.append(dict(hook, t0=a, t1=th if mias else b))
            a = th
            if not mias:
                continue
        n = len(mias)
        sp = [p for p in pal if p["sec"] == sec]
        toks = [normalizar(p["w"]) for p in sp]
        parejo = [a + (b - a) * i / n for i in range(n)]
        starts, pos = [], 0
        for i, e in enumerate(mias):
            t = a if i == 0 else None
            anc = normalizar(e.get("ancla", "")).split()
            if t is None and anc:
                for j in range(pos, len(toks) - len(anc) + 1):
                    if toks[j:j + len(anc)] == anc:
                        t, pos = max(a, sp[j]["t0"] - 0.5), j + 1       # la imagen sale un poco ANTES de que la voz la nombre
                        break
            starts.append(parejo[i] if t is None else t)
        buenos = all(starts[i + 1] - starts[i] >= MIN_ESCENA for i in range(n - 1)) and b - starts[-1] >= MIN_ESCENA
        if not buenos:
            starts = parejo
        for i, e in enumerate(mias):
            esc = dict(e, t0=starts[i], t1=starts[i + 1] if i + 1 < n else b)
            if e.get("tipo") == "pregunta":
                esc["marcas"] = _marcas_pregunta(e, info, sec, esc["t0"])
            elif e.get("tipo") == "ilustracion":
                esc["marcas_et"] = _marcas_etiquetas(e, sp, esc["t0"])
            plan.append(esc)
    return plan


_VACIAS = {"de", "del", "la", "el", "los", "las", "con", "que", "una", "uno", "por", "para"}


def _marcas_etiquetas(e, palabras, t0):
    """Cuándo dice la voz el nombre de cada parte rotulada (relativo a la escena); None si no la nombra."""
    ets = ((e.get("dibujo") or {}).get("etiquetas") or [])[:5]
    toks = [normalizar(p["w"]) for p in palabras]
    res, pos = [], 0
    for et in ets:
        claves = [normalizar(w) for w in re.split(r"[\s()/+\-−]+", et.get("texto", "")) if len(w) >= 4 and normalizar(w) not in _VACIAS]
        hallado = None
        for j in range(pos, len(toks)):
            if palabras[j]["t0"] < t0 - 0.3:
                continue
            if any(toks[j].startswith(c[:5]) or c.startswith(toks[j][:5]) and len(toks[j]) >= 5 for c in claves):
                hallado, pos = j, j + 1
                break
        res.append(None if hallado is None else max(0.5, palabras[hallado]["t0"] - t0 - 0.12))
    return res


def _marcas_pregunta(e, info, sec, t0):
    """Cuándo dice la voz la pregunta, cada opción, el «piénsalo» y la respuesta (relativo al inicio de la escena)."""
    fr = [x for x in info.get("frases", []) if x["sec"] == sec]
    no = len(e.get("opciones", []))
    if len(fr) < no + 3:
        return None
    r = lambda t: t - t0
    pien, resp = fr[no + 1], fr[no + 2]
    return {"pre": [r(fr[0]["t0"]), r(fr[0]["t1"])], "opt": [r(fr[1 + i]["t0"]) for i in range(no)],
            "pien": r(pien["t0"]), "cuenta": [r(pien["t1"]), r(resp["t0"])], "resp": r(resp["t0"])}


def tiempos_escenas(lista, info):
    """Segundo en que empieza cada escena (para los sonidos de transición)."""
    t = []
    for e in planificar_escenas(lista, info):
        t.append(e["t0"])
        k = 1
        while e["t0"] + k * MICRO < e["t1"] - 0.6:       # un golpe de sonido también en cada micro-corte
            t.append(e["t0"] + k * MICRO)
            k += 1
    return t


def eventos_sfx(lista, info):
    """Lista de (segundo, tipo[, duración]) con TODOS los sonidos del video, pegados a lo que pasa en pantalla:
    golpe/alarma al abrir, whoosh en cada corte, impacto en las cifras, tachón en los mitos, y en el quiz:
    pop por opción, cuenta atrás, subida de tensión y campanita al revelar."""
    ev = []
    for k, e in enumerate(planificar_escenas(lista, info)):
        t0, t1, tipo = e["t0"], e["t1"], e.get("tipo")
        if tipo == "alerta":
            ev += [(t0, "golpe"), (t0 + 0.04, "alarma")]
        else:
            ev.append((t0, "golpe" if k == 0 else "whoosh"))
        from . import escenas4
        ev += [(t0 + t, k_) for t, k_ in escenas4.momentos_sfx(e, t1 - t0)]
        if tipo == "cifra":
            ev.append((t0 + 0.10, "impacto"))
        elif tipo == "comparar":
            ev += [(t0 + 1.45, "swipe"), (t0 + 1.9, "pop")]
        elif tipo == "pregunta":
            m = e.get("marcas")
            if m:
                ev += [(t0 + o - 0.12, "opcion") for o in m["opt"]]
                c0, c1 = m["cuenta"]
                if c1 - c0 > 0.5:
                    ev.append((t0 + c0, "riser", c1 - c0))
                    ev += [(t0 + c0 + j * (c1 - c0) / 3.0, "cuenta") for j in range(3)]
                ev.append((t0 + m["resp"], "ding"))
            continue
        if tipo == "alerta":
            continue
        j = 1
        while t0 + j * MICRO < t1 - 0.6:                 # un tic suave también en cada micro-corte
            ev.append((t0 + j * MICRO, "micro"))
            j += 1
    return ev


def _pegar(frame, capa, cx, cy):
    frame.paste(capa, (int(cx - capa.width / 2), int(cy - capa.height / 2)), capa)


class Montador:
    def __init__(self, guion, info, semilla, lista=None):
        """lista: escenas ya preparadas (con 'archivo' si son fotos)."""
        self.guion, self.info = guion, info
        self.orbe = Orbe(semilla, ORBE_TAM)
        self.grupos = subs.agrupar([dict(p) for p in info["palabras"]])
        self.lim = _limites(info)
        self.marca = subs.capa_marca()
        self.chips = {s: subs.capa_chip(config.ROTULOS[s]) for s in ORDEN if config.ROTULOS.get(s)}
        fuente_txt = ("FUENTE · " + guion["fuente_corta"]) if guion.get("fuente_corta") else ""
        self.nota_dato = subs.capa_nota(fuente_txt) if fuente_txt else None
        self.nota_aviso = subs.capa_nota(guion["aviso"]) if guion.get("aviso") and config.AVISO_EN_VIDEO else None
        self.tutorial = guion.get("estilo") == "tutorial"
        self.etiqueta_aviso = subs.capa_aviso(guion["aviso_corto"]) if guion.get("aviso_corto") else None
        self.ondas = [self.lim[s][0] for s in self.lim]
        self.plan = planificar_escenas(lista or [], info)
        self._cache = (None, None)
        self.opos = None                                 # posición del orbe-guía (se desplaza suavemente)

    def seccion(self, t):
        for s, (a, b) in self.lim.items():
            if a <= t < b:
                return s, a
        s = list(self.lim)[-1]
        return s, self.lim[s][0]

    def _indice(self, t):
        for n, e in enumerate(self.plan):
            if e["t0"] <= t < e["t1"]:
                return n
        return len(self.plan) - 1 if self.plan and t >= self.plan[-1]["t0"] else 0

    def _pintar(self, i, t, nivel):
        fondo = escenas.fondo_base().copy()
        if not self.plan:
            return fondo
        e = self.plan[i]
        if e.get("tipo") not in ("foto", "ia"):
            self.orbe.dibujar_chispas(fondo, t, nivel)
        return escenas.dibujar(e, t - e["t0"], fondo, nivel, e["t1"] - e["t0"], i)

    def _camara(self, f, i, t):
        """Zoom lento durante toda la escena, y un golpe de zoom al entrar (más fuerte en la primera: engancha)."""
        e = self.plan[i]
        if e.get("tipo") in ("foto", "ia"):
            return f
        tl, dur = t - e["t0"], max(e["t1"] - e["t0"], 0.1)
        fija = e.get("tipo") in ("pregunta", "alerta") or (self.tutorial and e.get("tipo") not in ("resultado",) or (self.tutorial and i > 0))   # el quiz y la alerta no se agrandan: se leen enteros
        z = 1.0 + (0.0 if fija else 0.05 * min(tl / dur, 1.0))
        z += (0.24 * (1 - escenas.suave(tl / 0.40))) if i == 0 else (0.0 if fija else 0.05 * (1 - escenas.suave(tl / 0.25)))
        if tl >= MICRO and not fija:                                  # micro-corte: ninguna escena se queda quieta más de ~2 s
            z += 0.045 * (1 - escenas.suave((tl % MICRO) / 0.2))
        if z > 1.001:
            cw, ch = W / z, H / z
            y0 = min(max(900 - ch / 2, 0), H - ch)
            pan = (1 if i % 2 else -1) * (min(tl / dur, 1.0) * 2 - 1) * 0.75 * (W - cw) / 2       # la cámara también se desplaza de lado
            f = f.resize((W, H), Image.BILINEAR, box=((W - cw) / 2 + pan, y0, (W + cw) / 2 + pan, y0 + ch))
        if i == 0 and tl < 0.14:                         # destello blanco en el primer cuadro: corta el scroll
            f = Image.blend(f, Image.new("RGB", (W, H), (255, 244, 230)), 0.4 * (1 - tl / 0.14))
        return f

    def _guia(self, f, i, t, nivel):
        """El orbe se desplaza al lado contrario de lo que se señala, lo mira con un haz y pulsa con la voz."""
        foco = escenas.FOCO["p"]
        lado = escenas.FOCO.get("lado")
        a_la_der = (lado == "der") if lado else ((foco[0] < W / 2) if foco else (i % 2 == 0))
        tx, ty = (W - 160 if a_la_der else 160), ORBE_Y
        if self.opos is None:
            self.opos = [tx, ty]
        self.opos[0] += (tx - self.opos[0]) * 0.11
        self.opos[1] += (ty - self.opos[1]) * 0.11
        e_act = self.plan[i] if self.plan else {}
        tl_e = t - e_act.get("t0", 0.0)
        hop = max(0.0, 1 - tl_e / 0.45) ** 2 * 46 * abs(math.cos(tl_e * 11))             # salta al entrar cada escena, como quien presenta
        fest = e_act.get("tipo") == "resultado"                                           # celebra cuando funciona
        ox = self.opos[0] + (10 * math.sin(t * 2.2) if fest else 0)
        oy = self.opos[1] + 14 * math.sin(t * 2.0) - hop - (22 * abs(math.sin(t * 5)) if fest else 0)
        if foco:                                                                          # se inclina hacia lo que explica cuando habla fuerte
            dx0, dy0 = foco[0] - ox, foco[1] - oy
            L0 = max(math.hypot(dx0, dy0), 1.0)
            inc = 26 * min(1.0, nivel * 1.5)
            ox, oy = ox + dx0 / L0 * inc, oy + dy0 / L0 * inc
        if foco:
            dx, dy = foco[0] - ox, foco[1] - oy
            L = math.hypot(dx, dy)
            if L > ORBE_TAM * 0.7:
                ux, uy = dx / L, dy / L
                d = ImageDraw.Draw(f)
                s0, s1 = ORBE_TAM * 0.46, L - 46
                off = (t * 150) % 44
                p = s0 + off - 44
                while p < s1:
                    a0, a1 = max(p, s0), min(p + 26, s1)
                    if a1 > a0:
                        d.line((ox + ux * a0, oy + uy * a0, ox + ux * a1, oy + uy * a1), fill=config.PALETA["naranja"], width=7)
                    p += 44
                px, py = ox + ux * (s1 + 30), oy + uy * (s1 + 30)
                d.polygon([(px, py), (px - ux * 44 - uy * 20, py - uy * 44 + ux * 20), (px - ux * 44 + uy * 20, py - uy * 44 - ux * 20)],
                          fill=config.PALETA["naranja"])
        x0 = int(min(max(ox - ORBE_TAM / 2, 0), W - ORBE_TAM))
        y0 = int(min(max(oy - ORBE_TAM / 2, 0), H - ORBE_TAM))
        img_o = self.orbe.dibujar(t, nivel, self.ondas, fondo=f.crop((x0, y0, x0 + ORBE_TAM, y0 + ORBE_TAM)))
        f.paste(img_o, (x0, y0))
        if fest and tl_e < 2.5:                                                           # chispas de celebración
            dd = ImageDraw.Draw(f)
            for k in range(10):
                ang = k * 0.628 + tl_e * 2
                r = 90 + 160 * min(1.0, tl_e / 0.9) * (0.6 + 0.4 * ((k * 7) % 5) / 4)
                dd.ellipse((ox + math.cos(ang) * r - 7, oy + math.sin(ang) * r - 7, ox + math.cos(ang) * r + 7, oy + math.sin(ang) * r + 7),
                           fill=(255, 190, 90) if k % 2 else (255, 120, 50))

    def cuadro(self, t, nivel):
        i = self._indice(t)
        previo = None
        if self.plan and i > 0 and t - self.plan[i]["t0"] < TRANSICION:
            previo = self._pintar(i - 1, t, nivel)
        f = self._pintar(i, t, nivel)                    # (el foco que queda es el de la escena actual)
        if previo is not None:
            u = escenas.suave((t - self.plan[i]["t0"]) / TRANSICION)
            modo = i % 3                                  # la escena nueva entra empujando: izquierda, derecha o desde abajo
            lienzo = Image.new("RGB", (W, H))
            if modo == 2:
                lienzo.paste(previo, (0, int(-u * H * 0.3)))
                lienzo.paste(f, (0, int((1 - u) * H)))
            else:
                sg = 1 if modo == 0 else -1
                lienzo.paste(previo, (int(-sg * u * W * 0.35), 0))
                lienzo.paste(f, (int(sg * (1 - u) * W), 0))
            f = lienzo
        if self.plan:
            f = self._camara(f, i, t)
        # --- encima de la escena ---
        sec, ini = self.seccion(t)
        k = min(1.0, (t - ini) / 0.25)
        _pegar(f, self.marca, W / 2, Y_MARCA)
        d = ImageDraw.Draw(f)                             # barra de avance: da una razón para llegar hasta el final
        bx0, bx1, by = W / 2 - 260, W / 2 + 260, 92
        d.rounded_rectangle((bx0, by, bx1, by + 8), radius=4, fill=(56, 50, 47))
        xf = bx0 + (bx1 - bx0) * min(1.0, t / max(self.info["duracion"], 1))
        d.rounded_rectangle((bx0, by, max(bx0 + 8, xf), by + 8), radius=4, fill=config.PALETA["naranja"])
        d.ellipse((xf - 9, by - 5, xf + 9, by + 13), fill=(255, 220, 190))
        if self.plan and self.plan[i].get("paso"):          # barra de pasos: va encima, sin el zoom de la cámara
            from . import escenas4
            escenas4.pasos_marca(f, self.plan[i], t - self.plan[i]["t0"])
        rot = (self.plan[i].get("rotulo") if self.plan else "") or ""
        if rot:                                           # rótulo propio de la escena (p. ej. «PASO 2 DE 4»)
            if rot not in self.chips:
                self.chips[rot] = subs.capa_chip(rot)
            _pegar(f, subs.con_alfa(self.chips[rot], k), W / 2, Y_CHIP)
        elif sec in self.chips:
            _pegar(f, subs.con_alfa(self.chips[sec], k), W / 2, Y_CHIP)
        self._guia(f, i, t, nivel)
        g = subs.grupo_en(self.grupos, t)
        if g:
            activo = max([n for n, p in enumerate(g) if p["t0"] <= t] or [0])
            clave = (id(g), activo)
            if self._cache[0] != clave:
                self._cache = (clave, subs.capa_subtitulo(g, activo))
            capa = self._cache[1]
            dt = t - g[0]["_g0"]
            if dt < 0.14:                                 # cada grupo de palabras «salta» al entrar: movimiento constante
                k = 1.0 + 0.16 * (1 - escenas.suave(dt / 0.14))
                capa = capa.resize((int(capa.width * k), int(capa.height * k)), Image.BILINEAR)
            _pegar(f, capa, W / 2, Y_SUBS + self._cache[1].height / 2)
        if self.etiqueta_aviso is not None and sec == "cierre":      # aviso de temas sensibles: discreto y solo al final
            _pegar(f, subs.con_alfa(self.etiqueta_aviso, 0.55 * escenas.suave((t - ini - 0.3) / 0.5)), W / 2, 1850)
        nota = self.nota_dato if sec == "dato" else self.nota_aviso if sec in ("usalo", "cierre") else None
        if nota is not None:
            _pegar(f, nota, W / 2, Y_NOTA)
        return f


def renderizar(guion, info, mezcla_wav, salida, semilla=0, progreso=None, calidad=None, escenas=None):
    """Genera el mp4 final. Devuelve la ruta. Tarda unos minutos según el PC (usa prioridad baja)."""
    x, sr = voz.leer_wav(info["audio"])
    n = int(math.ceil(info["duracion"] * FPS))
    env = audio.envolvente(x, sr, FPS, n)
    mont = Montador(guion, info, semilla, escenas)
    calidad = calidad or config.CALIDAD
    cmd = [ffmpeg_ruta(), "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", "%dx%d" % (W, H), "-r", str(FPS), "-i", "-", "-i", str(mezcla_wav)]
    if calidad == "720":
        cmd += ["-vf", "scale=720:1280:flags=lanczos"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(config.CRF), "-pix_fmt", "yuv420p",
            "-threads", str(config.HILOS), "-c:a", "aac", "-b:a", "160k", "-shortest",
            "-movflags", "+faststart", str(salida)]
    p = abrir_proceso(cmd)
    try:
        for i in range(n):
            p.stdin.write(mont.cuadro(i / FPS, float(env[i])).tobytes())
            if progreso and i % 150 == 0:
                progreso(int(100 * i / n))
        p.stdin.close()
    except BrokenPipeError:
        pass
    err = p.stderr.read().decode("utf-8", "replace")
    if p.wait() != 0:
        raise RuntimeError("FFmpeg falló al armar el video: " + err[-400:])
    return str(salida)


def portada(guion, info, salida_png, semilla=0, escenas=None):
    """Imagen de portada: la primera escena + el orbe + el subtítulo del gancho."""
    mont = Montador(guion, info, semilla, escenas)
    t = info["secciones"]["gancho"][0] + 1.3
    mont.cuadro(t, 0.55).save(salida_png)
    return str(salida_png)
