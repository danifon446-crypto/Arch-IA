"""Voz: una sola voz natural y constante, generada online (sin GPU).

Motores:
  edge   -> voces neuronales de Microsoft Edge (librería edge-tts). Es la voz natural.
  sapi   -> voz de Windows (sin internet). Plan B si edge falla.
  prueba -> sonido sintético que NO es voz humana; solo para pruebas del sistema.
Cada sección (gancho, dato, usalo, cierre) se genera por separado: así se sabe exactamente
cuándo empieza cada una y se pueden dibujar los subtítulos palabra por palabra.
"""
import asyncio
import math
import os
import re
import sys
import tempfile
import threading
import time
import wave
from pathlib import Path

import numpy as np

from . import config
from .util import correr, ffmpeg_ruta

SR = 24000


class ErrorVoz(Exception):
    pass


def normalizar_para_voz(t):
    t = re.sub(r"\d+(?:-\d+){2,}", lambda m: ", ".join(m.group(0).split("-")), t)   # 20-20-20 -> veinte, veinte, veinte
    t = re.sub(r"(\d)\s*[–—-]\s*(\d)", r"\1 a \2", t)                                 # 150–300 -> 150 a 300
    t = re.sub(r"(\d)\s*%", r"\1 por ciento", t)
    t = re.sub(r"(\d)\s*[x×]\s*(\d)", r"\1 por \2", t)
    t = re.sub(r"\bkWh\b", "kilovatios hora", t, flags=re.I)
    t = re.sub(r"km/h", "kilómetros por hora", t, flags=re.I)
    t = t.replace("°C", " grados").replace("&", " y ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


# ---- utilidades de audio ----------------------------------------------------
def leer_wav(ruta):
    with wave.open(str(ruta), "rb") as w:
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        x = np.frombuffer(w.readframes(n), dtype=np.int16).astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return x, sr


def escribir_wav(ruta, x, sr=SR):
    y = (np.clip(x, -1, 1) * 32767).astype(np.int16)
    with wave.open(str(ruta), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(y.tobytes())


def _recortar(x, palabras, margen=0.03):
    """Quita el silencio de las puntas y ajusta los tiempos de las palabras."""
    activo = np.where(np.abs(x) > 0.012)[0]
    if len(activo) == 0:
        return x, palabras
    a = max(0, activo[0] - int(margen * SR))
    b = min(len(x), activo[-1] + int(margen * SR))
    off = a / SR
    dur = (b - a) / SR
    return x[a:b], [(w, min(max(t0 - off, 0), dur), min(max(t1 - off, 0), dur)) for w, t0, t1 in palabras]


def _estimar(texto, dur):
    toks = texto.split()
    pesos = [len(t) + (3 if re.search(r"[.,;:?!]$", t) else 0) for t in toks]
    tot = sum(pesos) or 1
    t, salida = 0.0, []
    for tok, p in zip(toks, pesos):
        d = dur * p / tot
        salida.append((tok, t, t + d * 0.92))
        t += d
    return salida


# ---- motor edge -------------------------------------------------------------
def _en_hilo(fn):
    """Corre una función async en su propio hilo (así funciona aunque Arché ya tenga un bucle de eventos)."""
    caja = {}

    def correr_():
        try:
            caja["v"] = asyncio.run(fn())
        except Exception as e:        # noqa
            caja["e"] = e

    h = threading.Thread(target=correr_)
    h.start()
    h.join(120)
    if "e" in caja:
        raise caja["e"]
    if "v" not in caja:
        raise ErrorVoz("La voz online tardó demasiado.")
    return caja["v"]


def _trozo_edge(texto, ritmo, tono_hz=0):
    import edge_tts
    tmp = Path(tempfile.mkdtemp(prefix="canal_voz_"))
    mp3, wav = tmp / "t.mp3", tmp / "t.wav"
    rate = "%+d%%" % int(ritmo)
    tono = "%+dHz" % int(tono_hz)

    async def pedir():
        try:
            com = edge_tts.Communicate(texto, config.VOZ_EDGE, rate=rate, pitch=tono, boundary="WordBoundary")
        except TypeError:
            try:
                com = edge_tts.Communicate(texto, config.VOZ_EDGE, rate=rate, pitch=tono)
            except TypeError:
                com = edge_tts.Communicate(texto, config.VOZ_EDGE, rate=rate)
        eventos = []
        with open(mp3, "wb") as f:
            async for ev in com.stream():
                if ev["type"] == "audio":
                    f.write(ev["data"])
                elif ev["type"] == "WordBoundary":
                    eventos.append((ev["text"], ev["offset"] / 1e7, (ev["offset"] + ev["duration"]) / 1e7))
        return eventos

    eventos = None
    for intento in range(5):                            # el DNS/red de algunas casas falla a ratos
        try:
            eventos = _en_hilo(pedir)
            break
        except Exception as e:
            txt = (type(e).__name__ + str(e)).lower()
            if intento == 4 or not any(k in txt for k in ("getaddrinfo", "connect", "timeout", "dns", "reset")):
                raise
            time.sleep(2 * (intento + 1))
    if not mp3.exists() or mp3.stat().st_size < 500:
        raise ErrorVoz("edge-tts no devolvió audio.")
    cod, out = correr([ffmpeg_ruta(), "-y", "-loglevel", "error", "-i", str(mp3), "-ar", str(SR), "-ac", "1", str(wav)], timeout=120)
    if cod != 0:
        raise ErrorVoz("FFmpeg no pudo leer la voz: " + out[-200:])
    x, _ = leer_wav(wav)
    toks = texto.split()
    if len(eventos) == len(toks):
        pals = [(tok, e[1], e[2]) for tok, e in zip(toks, eventos)]
    else:
        pals = _estimar(texto, len(x) / SR)
    return x, pals


# ---- motor sapi (Windows) ---------------------------------------------------
def _trozo_sapi(texto, ritmo):
    if not sys.platform.startswith("win"):
        raise ErrorVoz("La voz de Windows solo existe en Windows.")
    tmp = Path(tempfile.mkdtemp(prefix="canal_sapi_"))
    txt, wav = tmp / "t.txt", tmp / "t.wav"
    txt.write_text(texto, encoding="utf-8")
    ps = ("Add-Type -AssemblyName System.Speech;$s=New-Object System.Speech.Synthesis.SpeechSynthesizer;"
          "$v=$s.GetInstalledVoices()|Where-Object{$_.VoiceInfo.Culture.Name -like 'es*'}|Select-Object -First 1;"
          "if($v){$s.SelectVoice($v.VoiceInfo.Name)};$s.Rate=%d;$s.SetOutputToWaveFile('%s');"
          "$s.Speak([IO.File]::ReadAllText('%s',[Text.Encoding]::UTF8));$s.Dispose()") % (
        max(-10, min(10, int(ritmo / 2))), str(wav).replace("'", "''"), str(txt).replace("'", "''"))
    cod, out = correr(["powershell", "-NoProfile", "-Command", ps], timeout=120)
    if cod != 0 or not wav.exists():
        raise ErrorVoz("La voz de Windows falló: " + out[-200:])
    cod, out = correr([ffmpeg_ruta(), "-y", "-loglevel", "error", "-i", str(wav), "-ar", str(SR), "-ac", "1", str(tmp / "n.wav")], timeout=120)
    x, _ = leer_wav(tmp / "n.wav")
    return x, _estimar(texto, len(x) / SR)


# ---- motor de prueba --------------------------------------------------------
def _trozo_prueba(texto, ritmo):
    esc = 1.0 / (1 + ritmo / 100.0)
    rng = np.random.default_rng(len(texto))
    partes, pals, cursor = [], [], 0.0
    for w in texto.split():
        dur = (0.10 + 0.055 * len(w)) * esc
        n = int(dur * SR)
        t = np.arange(n) / SR
        f0 = 115 + 18 * np.sin(2 * np.pi * 0.6 * (cursor + t)) + rng.random() * 8
        ph = 2 * np.pi * np.cumsum(f0) / SR
        sig = np.zeros(n)
        for k in range(1, 22):
            fk = k * f0
            sig += np.sin(k * ph) / k * (np.exp(-((fk - 700) / 450) ** 2) + 0.6 * np.exp(-((fk - 1500) / 700) ** 2) + 0.04)
        env = np.sin(np.pi * np.clip(t / dur, 0, 1)) ** 0.7 * (0.6 + 0.4 * np.sin(2 * np.pi * 4.0 * t) ** 2)
        seg = (sig * env * 0.35).astype(np.float32)
        partes.append(seg)
        pals.append((w, cursor, cursor + dur))
        cursor += dur
        pausa = (0.30 if re.search(r"[.?!]$", w) else 0.15 if re.search(r"[,;:]$", w) else 0.06) * esc
        partes.append(np.zeros(int(pausa * SR), np.float32))
        cursor += pausa
    x = np.concatenate(partes) if partes else np.zeros(SR // 10, np.float32)
    pk = np.abs(x).max() or 1
    return (x / pk * 0.6).astype(np.float32), pals


def elegir_backend():
    forzado = os.environ.get("ARCHE_CANAL_VOZ", "").strip().lower()
    if forzado in ("edge", "sapi", "prueba"):
        return forzado
    try:
        import edge_tts  # noqa
        return "edge"
    except ImportError:
        return "sapi" if sys.platform.startswith("win") else "edge"


def _trozo(backend, texto, ritmo, tono=0):
    if backend == "prueba":
        return _trozo_prueba(texto, ritmo)
    if backend == "sapi":
        return _trozo_sapi(texto, ritmo)
    try:
        return _trozo_edge(texto, ritmo, tono)
    except ImportError:
        raise ErrorVoz("Falta instalar edge-tts:  pip install edge-tts")
    except ErrorVoz:
        raise
    except Exception as e:
        # NUNCA se cambia en silencio a la voz robótica de Windows: se dice el error real.
        if getattr(config, "VOZ_PLAN_B", False) and sys.platform.startswith("win"):
            return _trozo_sapi(texto, ritmo)           # solo si Daniel lo activa a propósito
        raise ErrorVoz(explicar_error(e))


def explicar_error(e):
    msg = "%s: %s" % (type(e).__name__, str(e)[:200])
    bajo = msg.lower()
    if "403" in bajo or "invalid response status" in bajo or "handshake" in bajo:
        pista = "Microsoft rechazó la conexión: casi seguro tu edge-tts es viejo. Actualízalo:  pip install -U edge-tts"
    elif "noaudio" in bajo.replace(" ", ""):
        pista = "Microsoft no devolvió audio para esa voz o ese texto. Prueba otra voz con --voz."
    elif any(x in bajo for x in ("connect", "dns", "name or service", "getaddrinfo", "timeout", "timed out")):
        pista = "No hay conexión con el servicio de voz (internet, firewall, antivirus o VPN)."
    elif "ssl" in bajo or "certificate" in bajo:
        pista = "Problema de certificados SSL (antivirus o red de la empresa que intercepta HTTPS)."
    else:
        pista = "Error desconocido de edge-tts."
    return "No pude generar la voz de Microsoft. %s  [%s]" % (pista, msg)


def probar_edge():
    """Prueba real de edge-tts. Devuelve (ok, texto) con la versión y, si falla, la causa."""
    try:
        import importlib.metadata as md
        ver = md.version("edge-tts")
    except Exception:
        ver = "?"
    try:
        x, _ = _trozo_edge("Hola, prueba de voz.", 0)
        return True, "edge-tts %s funciona (%.1f s de audio)" % (ver, len(x) / SR)
    except ImportError:
        return False, "no está instalado:  pip install edge-tts"
    except Exception as e:
        return False, "edge-tts %s falla. %s" % (ver, explicar_error(e))


def _unir(frases, tope=15):
    """Une frases vecinas en un solo trozo (hasta ~15 palabras): la voz fluye sin cortes entre frases cortas."""
    sal = []
    for f in frases:
        if sal and len((sal[-1] + " " + f).split()) <= tope and not sal[-1].rstrip().endswith("?"):
            sal[-1] += " " + f
        else:
            sal.append(f)
    return sal


def _frases(texto):
    """Parte un texto en frases; las muy cortas se pegan a la siguiente para no sonar entrecortado."""
    partes = [p.strip() for p in re.split(r"(?<=[.!?…])\s+", texto) if p.strip()]
    salida = []
    for p in partes:
        if salida and len(salida[-1].split()) < 4:
            salida[-1] += " " + p
        else:
            salida.append(p)
    return salida or [texto]


def _agrupar(frases, primera_aparte=False, tope=22):
    """Junta frases vecinas en tandas de hasta ~22 palabras: la voz las dice de corrido (entonación continua, sin cortes
    a cada punto). La primera frase del gancho se queda sola para entrar con fuerza."""
    salida = []
    for i, fr in enumerate(frases):
        n = len(fr.split())
        if salida and not (primera_aparte and len(salida) == 1 and i == 1) and len(salida[-1].split()) + n <= tope \
                and not salida[-1].rstrip().endswith("?"):
            salida[-1] += " " + fr
        else:
            salida.append(fr)
    return salida


def sintetizar(secciones, carpeta, backend=None, ritmo=None, inicio=None):
    """secciones: dict ordenado {'gancho': texto, ...}. Cada FRASE se sintetiza aparte y se une con un respiro:
    así la voz respira como una persona y se conocen los tiempos exactos para subtítulos e imágenes."""
    backend = backend or elegir_backend()
    ritmo = config.VOZ_RITMO_BASE if ritmo is None else ritmo
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    p0 = config.PAUSA_INICIO if inicio is None else max(inicio, config.PAUSA_INICIO)      # «imagen sin voz»: silencio inicial a propósito
    pedazos = [np.zeros(int(p0 * SR), np.float32)]
    t_actual = p0
    info_secs, palabras, marcas_frases = {}, [], []
    for sec, texto in secciones.items():
        t0 = t_actual
        if isinstance(texto, (list, tuple)):             # frases ya separadas; un número = silencio de esa duración (pausa dramática)
            frases = [x if isinstance(x, (int, float)) else normalizar_para_voz(str(x)) for x in texto]
        else:
            frases = _frases(normalizar_para_voz(texto))
            if sec != "gancho":
                frases = _unir(frases)
        reales = [k for k, x in enumerate(frases) if not isinstance(x, (int, float))]
        nf = 0
        for i, frase in enumerate(frases):
            if isinstance(frase, (int, float)):
                pedazos.append(np.zeros(int(frase * SR), np.float32))
                t_actual += frase
                continue
            d_rit, d_ton = config.VOZ_PERFIL.get(sec, (0, 0))
            if sec == "gancho" and nf == 0:
                d_rit += 4                                   # la primera frase del video entra con fuerza
            if frase.rstrip().endswith("?") or frase.lstrip().startswith("¿"):
                d_ton += config.VOZ_TONO_PREGUNTA            # las preguntas suben el tono
            x, pals = _recortar(*_trozo(backend, frase, ritmo + d_rit, d_ton))
            pedazos.append(x.astype(np.float32))
            for w, a_, b_ in pals:
                palabras.append({"w": w, "t0": t_actual + a_, "t1": t_actual + b_, "sec": sec})
            marcas_frases.append({"sec": sec, "i": nf, "t0": t_actual, "t1": t_actual + len(x) / SR})
            nf += 1
            t_actual += len(x) / SR
            if i < len(frases) - 1 and not isinstance(frases[i + 1], (int, float)):
                pedazos.append(np.zeros(int(config.PAUSA_FRASE * SR), np.float32))
                t_actual += config.PAUSA_FRASE
        info_secs[sec] = [t0, t_actual]
        pausa = config.PAUSAS.get(sec, 0.0)
        pedazos.append(np.zeros(int(pausa * SR), np.float32))
        t_actual += pausa
    pedazos.append(np.zeros(int(0.5 * SR), np.float32))      # colita final
    audio = np.concatenate(pedazos)
    ruta = carpeta / "voz.wav"
    escribir_wav(ruta, audio)
    return {"audio": str(ruta), "duracion": len(audio) / SR, "secciones": info_secs,
            "palabras": palabras, "frases": marcas_frases, "backend": backend, "ritmo": ritmo}


def sintetizar_ajustada(secciones, carpeta, backend=None, inicio=None):
    """Genera la voz y, si no cae entre 45 y 60 s, ajusta el ritmo (dentro de un margen natural)."""
    base = config.VOZ_RITMO_BASE
    ritmo = base
    info = sintetizar(secciones, carpeta, backend, ritmo, inicio)
    for _ in range(2):
        d = info["duracion"]
        if config.DUR_MIN <= d <= config.DUR_MAX:
            break
        nuevo = ritmo + round((d / config.DUR_OBJETIVO - 1) * 100)
        nuevo = max(base - config.VOZ_RITMO_MENOS, min(base + config.VOZ_RITMO_MAS, nuevo))
        if nuevo == ritmo:
            break
        ritmo = nuevo
        info = sintetizar(secciones, carpeta, backend, ritmo, inicio)
    info["en_rango"] = config.DUR_MIN <= info["duracion"] <= config.DUR_MAX
    return info


def silencios(wav_ruta, umbral=0.012, minimo=0.12):
    """Mide los silencios de una voz: (cantidad, segundos totales, el más largo). Sirve para comparar ajustes."""
    x, sr = leer_wav(wav_ruta)
    ventana = int(0.02 * sr)
    n = len(x) // ventana
    rms = np.sqrt(np.mean(np.asarray(x[:n * ventana], np.float32).reshape(n, ventana) ** 2, axis=1))
    mudo, cuenta, total, mayor, racha = rms < umbral, 0, 0.0, 0.0, 0
    for m in list(mudo) + [False]:
        if m:
            racha += 1
        else:
            d = racha * 0.02
            if d >= minimo:
                cuenta, total, mayor = cuenta + 1, total + d, max(mayor, d)
            racha = 0
    return cuenta, total, mayor


def comparar(texto, carpeta, backend=None):
    """Genera el mismo texto con 3 ajustes y devuelve las medidas de continuidad (menos silencios = más fluido)."""
    base = dict(PAUSA_FRASE=config.PAUSA_FRASE, PAUSAS=dict(config.PAUSAS), VOZ_TANDAS=config.VOZ_TANDAS)
    ajustes = [("A frase a frase (versión anterior)", 0.20, 0.35, False), ("B tandas + pausas mínimas (actual)", 0.08, 0.12, True),
               ("C tandas sin pausas", 0.02, 0.04, True)]
    filas = []
    try:
        for nombre, pf, ps, tandas in ajustes:
            config.PAUSA_FRASE, config.VOZ_TANDAS = pf, tandas
            config.PAUSAS = {k: ps for k in base["PAUSAS"]}
            info = sintetizar({"dato": texto}, Path(carpeta) / nombre[0], backend)
            c, tot, may = silencios(info["audio"])
            filas.append((nombre, info["duracion"], c, tot, may, info["audio"]))
    finally:
        config.PAUSA_FRASE, config.PAUSAS, config.VOZ_TANDAS = base["PAUSA_FRASE"], base["PAUSAS"], base["VOZ_TANDAS"]
    return filas
