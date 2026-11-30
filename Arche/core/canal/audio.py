"""Audio: envolvente de la voz (para que el orbe pulse), música propia sintetizada y mezcla."""
import wave

import numpy as np

from . import config
from .util import correr, ffmpeg_ruta


def envolvente(x, sr, fps, n_frames):
    """Nivel 0..1 de la voz en cada cuadro del video (suavizado para que pulse, no tiemble)."""
    x = x.astype(np.float64)
    hop = sr / fps
    win = int(sr * 0.06)
    c = np.concatenate([[0.0], np.cumsum(x * x)])
    centros = (np.arange(n_frames) + 0.5) * hop
    a = np.clip((centros - win / 2).astype(int), 0, len(x))
    b = np.clip((centros + win / 2).astype(int), 0, len(x))
    rms = np.sqrt((c[b] - c[a]) / np.maximum(b - a, 1))
    activos = rms[rms > 1e-4]
    ref = np.percentile(activos, 90) if len(activos) else 1.0
    nivel = np.clip(rms / max(ref, 1e-6), 0, 1.0) ** 0.8
    y = np.zeros_like(nivel)
    for i in range(1, len(nivel)):
        k = 0.6 if nivel[i] > y[i - 1] else 0.2          # sube rápido, baja lento
        y[i] = y[i - 1] + (nivel[i] - y[i - 1]) * k
    return y


def generar_musica(dur, semilla, salida, sr=44100):
    """Fondo ambiental casi imperceptible: un colchón grave y lento (sin melodía, sin notas sueltas, sin eco).
    Propio, sin derechos de autor; cada semilla cambia la nota base."""
    rng = np.random.default_rng(semilla)
    n = int((dur + 2.0) * sr)
    t = np.arange(n) / sr
    raiz = float(rng.choice([55.0, 58.27, 61.74, 65.41, 73.42]))          # La1…Re2
    senal = np.zeros(n)
    for f, g in ((raiz, 1.0), (raiz * 1.5, 0.55), (raiz * 2.0, 0.35)):
        for cents in (-6, 6):
            fr = f * 2 ** (cents / 1200)
            lfo = 1 + 0.18 * np.sin(2 * np.pi * t / (11 + rng.random() * 6) + rng.random() * 6.28)
            senal += g * lfo * np.sin(2 * np.pi * fr * t + rng.random() * 6.28)
    senal /= np.abs(senal).max() or 1
    ini, fin = int(2.0 * sr), int(2.0 * sr)
    senal[:ini] *= np.linspace(0, 1, ini)
    senal[-fin:] *= np.linspace(1, 0, fin)
    y = (np.tile(senal * 0.6, (2, 1)).T.reshape(-1) * 32767).astype(np.int16)
    with wave.open(str(salida), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(y.tobytes())
    return str(salida)


ROBOT = {
    "suave": "highpass=f=100,aecho=0.85:0.5:3:0.14,equalizer=f=3200:width_type=q:w=1.1:g=3,alimiter=limit=0.92",
    "medio": ("highpass=f=110,aecho=0.8:0.55:4:0.2,tremolo=f=55:d=0.12,acrusher=bits=12:mix=0.12:mode=lin:aa=1,"
              "equalizer=f=3000:width_type=q:w=1.2:g=4,alimiter=limit=0.92"),
    "fuerte": ("highpass=f=120,aecho=0.7:0.6:4|8|13:0.4|0.3|0.2,tremolo=f=75:d=0.4,acrusher=bits=8:mix=0.35:mode=lin:aa=1,"
               "equalizer=f=2400:width_type=q:w=1.2:g=5,alimiter=limit=0.92"),
}


def robotizar(voz_wav, salida_wav, nivel="medio"):
    """Voz de robot moderno: el mismo audio (misma duración y tiempos) con resonancia metálica y un toque digital."""
    filtro = ROBOT.get(nivel)
    if not filtro:
        return str(voz_wav)
    cod, out = correr([ffmpeg_ruta(), "-y", "-loglevel", "error", "-i", str(voz_wav), "-af", filtro,
                       "-ar", "44100", "-ac", "1", str(salida_wav)], timeout=300)
    if cod != 0:
        return str(voz_wav)                              # si el filtro no existe en tu FFmpeg, sigue con la voz sin efecto
    return str(salida_wav)


def _ruido_banda(rng, L, corto=24, largo=200):
    r = rng.standard_normal(L)
    return np.convolve(r, np.ones(corto) / corto, "same") - np.convolve(r, np.ones(largo) / largo, "same")


def _sonido(tipo, sr, rng, largo=0.0):
    """Cada tipo de evento tiene su sonido sintetizado (sin archivos ni derechos de autor)."""
    def tt_(d):
        L = int(d * sr)
        return L, np.arange(L) / sr
    if tipo == "golpe":                                  # primer cuadro: golpe grave que frena el dedo
        L, tt = tt_(0.5)
        s = np.sin(2 * np.pi * (75 - 35 * tt / 0.5) * tt) * np.exp(-tt * 6.5)
        return s + _ruido_banda(rng, L, 30, 260) * np.sin(np.pi * np.clip(tt / 0.5, 0, 1)) ** 2 * 0.8
    if tipo == "alarma":                                 # dos tonos de aviso, firmes pero no chillones
        L, tt = tt_(0.62)
        f = np.where((tt // 0.155) % 2 == 0, 880.0, 660.0)
        fase = 2 * np.pi * np.cumsum(f) / sr
        s = (np.sin(fase) + 0.35 * np.sin(2 * fase)) * np.clip(1 - tt / 0.62, 0, 1) ** 0.6
        return s * 0.55 * np.clip(tt / 0.01, 0, 1)
    if tipo == "impacto":                                # cifra o dato grande que cae
        L, tt = tt_(0.65)
        s = np.sin(2 * np.pi * (58 - 22 * tt / 0.65) * tt) * np.exp(-tt * 5.0)
        return s + _ruido_banda(rng, L, 10, 90) * np.exp(-tt * 14) * 0.7
    if tipo == "micro":                                  # tic suave en cada micro-corte
        L, tt = tt_(0.07)
        return (np.sin(2 * np.pi * 1500 * tt) * np.exp(-tt * 70) + rng.standard_normal(L) * np.exp(-tt * 120) * 0.2) * 0.30
    if tipo == "opcion":                                 # pop al aparecer cada opción del quiz
        L, tt = tt_(0.14)
        return np.sin(2 * np.pi * (480 + 520 * np.clip(tt / 0.1, 0, 1)) * tt) * np.exp(-tt * 26) * 0.7
    if tipo == "cuenta":                                 # tic de la cuenta atrás
        L, tt = tt_(0.12)
        return (np.sin(2 * np.pi * 1050 * tt) * np.exp(-tt * 45) + np.sin(2 * np.pi * 160 * tt) * np.exp(-tt * 30) * 0.8) * 0.75
    if tipo == "riser":                                  # tensión que sube justo antes de la revelación
        L, tt = tt_(max(largo, 0.4))
        u = tt / tt[-1]
        s = np.sin(2 * np.pi * np.cumsum(180 + 1500 * u ** 2) / sr) * 0.35
        s += _ruido_banda(rng, L, 6, 40) * 0.5
        return s * (u ** 2.2) * 0.9
    if tipo == "ding":                                   # acierto: campanita limpia
        L, tt = tt_(1.0)
        s = sum(np.sin(2 * np.pi * fr * tt) * a * np.exp(-tt * d)
                for fr, a, d in ((1318.5, 1.0, 4.5), (1976.0, 0.45, 6.0), (2637.0, 0.22, 8.0)))
        return s * 0.75
    if tipo == "swipe":                                  # tachón rápido (mito → realidad)
        L, tt = tt_(0.2)
        r = rng.standard_normal(L)
        return (r - np.convolve(r, np.ones(14) / 14, "same")) * np.sin(np.pi * np.clip(tt / 0.2, 0, 1)) * 0.55
    if tipo == "pop":
        L, tt = tt_(0.12)
        return np.sin(2 * np.pi * (700 + 300 * np.clip(tt / 0.06, 0, 1)) * tt) * np.exp(-tt * 30) * 0.5
    L, tt = tt_(0.30)                                    # "whoosh": cambio de escena
    w = _ruido_banda(rng, L)
    s = w * np.sin(np.pi * np.clip(tt / 0.30, 0, 1)) ** 2 * 0.9
    return s + np.sin(2 * np.pi * (900 - 520 * np.clip(tt / 0.09, 0, 1)) * tt) * np.exp(-tt * 38) * 0.25


def generar_sfx(eventos, dur, salida, sr=44100):
    """Mezcla de efectos sincronizados. `eventos`: lista de (segundo, tipo[, duración]) — o solo segundos
    (el primero es un golpe y el resto whooshes, como antes). Tipos: golpe, alarma, whoosh, impacto, micro, opcion,
    cuenta, riser, ding, swipe, pop."""
    rng = np.random.default_rng(3)
    n = int((dur + 1.5) * sr)
    y = np.zeros(n)
    for k, ev in enumerate(eventos):
        if not isinstance(ev, (tuple, list)):
            ev = (ev, "golpe" if k == 0 else "whoosh")
        t0, tipo = ev[0], ev[1]
        s = _sonido(tipo, sr, rng, ev[2] if len(ev) > 2 else 0.0)
        # el riser termina en t0 + duración (sube hacia el momento de la revelación); el resto arranca un pelín antes
        i0 = int(max(t0 - (0.05 if tipo in ("golpe", "whoosh") else 0.0), 0) * sr)
        fin = min(i0 + len(s), n)
        y[i0:fin] += s[:fin - i0]
    y = y / (np.abs(y).max() or 1) * 0.6
    st = (np.tile(y, (2, 1)).T.reshape(-1) * 32767).astype(np.int16)
    with wave.open(str(salida), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(st.tobytes())
    return str(salida)


def mezclar(voz_wav, musica_wav, salida_wav, sfx_wav=None):
    """La música baja sola cuando habla la voz (sidechain); los sonidos de transición van encima; todo a volumen de redes (~-14 LUFS)."""
    usa_sfx = bool(sfx_wav) and config.SFX
    entradas = ["-i", str(voz_wav)] + (["-i", str(musica_wav)] if config.MUSICA else []) + (["-i", str(sfx_wav)] if usa_sfx else [])
    idx_sfx = 2 if config.MUSICA else 1
    ramas = ["[0:a]aresample=44100,pan=stereo|c0=c0|c1=c0" + (",asplit=2[v1][v2]" if config.MUSICA else "[v2]")]
    mezcla = ["[v2]"]
    if config.MUSICA:
        ramas.append("[1:a]volume=@VOL@[m]")
        ramas.append("[m][v1]sidechaincompress=threshold=0.02:ratio=10:attack=15:release=500[md]")
        mezcla.append("[md]")
    if usa_sfx:
        ramas.append("[%d:a]aresample=44100,volume=%s[s]" % (idx_sfx, config.SFX_VOL))
        mezcla.append("[s]")
    if len(mezcla) == 1:
        grafo = ";".join(ramas) + ";[v2]loudnorm=I=-14:TP=-1.5:LRA=9[out]"
        variantes = [grafo]
    else:
        base = ";".join(ramas) + ";" + "".join(mezcla) + "amix=inputs=%d:duration=first%%s[mix];[mix]loudnorm=I=-14:TP=-1.5:LRA=9[out]" % len(mezcla)
        variantes = [base % ":normalize=0", base % ""]
    out = ""
    for grafo in variantes:
        cod, out = correr([ffmpeg_ruta(), "-y", "-loglevel", "error"] + entradas + [
            "-filter_complex", grafo.replace("@VOL@", str(config.MUSICA_VOL)), "-map", "[out]", "-ar", "44100", "-ac", "2",
            str(salida_wav)], timeout=300)
        if cod == 0:
            return str(salida_wav)
    raise RuntimeError("FFmpeg no pudo mezclar el audio: " + out[-300:])
