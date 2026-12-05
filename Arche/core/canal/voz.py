"""Voz: una sola voz natural y constante, generada online (sin GPU).

Motores:
  eleven -> voz de ElevenLabs (de pago, con tiempos por palabra). Se usa sola si hay clave; ver config.VOZ_BACKEND.
  edge   -> voces neuronales de Microsoft Edge (librería edge-tts). Es la voz natural.
  sapi   -> voz de Windows (sin internet). Plan B si edge falla.
  prueba -> sonido sintético que NO es voz humana; solo para pruebas del sistema.
Cada sección (gancho, dato, usalo, cierre) se genera por separado: así se sabe exactamente
cuándo empieza cada una y se pueden dibujar los subtítulos palabra por palabra.
"""
import asyncio
import base64
import json
import math
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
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


# ---- motor ElevenLabs -------------------------------------------------------
class ErrorEleven(ErrorVoz):
    """Error de ElevenLabs. recuperable=True (red, cuota, servidor) permite caer a edge en la primera frase."""
    def __init__(self, msg, status=0, recuperable=False):
        super().__init__(msg)
        self.status = status
        self.recuperable = recuperable


_ELEVEN_LANG_MODELOS = ("turbo_v2_5", "flash_v2_5")     # solo estos modelos aceptan language_code
_eleven_ids = {}                                         # (url_base, nombre buscado) -> voice_id


def clave_eleven():
    k = os.environ.get("ELEVENLABS_API_KEY", "").strip().strip('"')
    ruta = getattr(config, "CLAVE_ELEVENLABS", None)
    if not k and ruta is not None and Path(ruta).exists():
        try:
            lineas = Path(ruta).read_text(encoding="utf-8").strip().splitlines()
            k = lineas[0].strip().strip('"') if lineas else ""
        except OSError:
            k = ""
    return k


def _http_eleven(metodo, ruta, cuerpo=None, timeout=90):
    """Una petición a ElevenLabs con 2 reintentos si falla la red o el servidor. Devuelve los bytes de la respuesta."""
    k = clave_eleven()
    if not k:
        raise ErrorEleven("Falta la clave de ElevenLabs. Ponla en la variable de entorno ELEVENLABS_API_KEY o en el archivo %s "
                          "(una sola línea)." % config.CLAVE_ELEVENLABS)
    url = config.ELEVENLABS_URL_BASE.rstrip("/") + ruta
    datos = json.dumps(cuerpo).encode("utf-8") if cuerpo is not None else None
    cab = {"xi-api-key": k, "Accept": "application/json", "User-Agent": "arche-canal/1.0"}
    if datos is not None:
        cab["Content-Type"] = "application/json"
    ultimo = None
    for intento in range(3):
        try:
            req = urllib.request.Request(url, data=datos, headers=cab, method=metodo)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            try:
                cuerpo_err = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                cuerpo_err = ""
            bajo = cuerpo_err.lower()
            if e.code == 401 and "quota" not in bajo:
                raise ErrorEleven("ElevenLabs rechazó la clave (401). Revisa ELEVENLABS_API_KEY o el archivo elevenlabs.key: "
                                  "debe ser la clave completa, sin comillas ni espacios.", 401)
            if e.code in (401, 402, 429):
                raise ErrorEleven("ElevenLabs: sin cuota o límite alcanzado (%d). Revisa el plan y los caracteres que te quedan, "
                                  "o espera un momento si fue por pedir muchas voces a la vez. %s" % (e.code, cuerpo_err[:120]),
                                  e.code, recuperable=True)
            if e.code >= 500:
                ultimo = ErrorEleven("ElevenLabs tuvo un error del servidor (%d)." % e.code, e.code, recuperable=True)
            else:
                raise ErrorEleven("ElevenLabs respondió %d: %s" % (e.code, cuerpo_err), e.code)
        except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
            ultimo = ErrorEleven("No hay conexión con ElevenLabs (internet, firewall, antivirus o VPN): %s" % str(e)[:120],
                                 0, recuperable=True)
        if intento < 2:
            time.sleep(1.5 * (intento + 1))
    raise ultimo


def voces_eleven():
    """Voces de la cuenta: lista de dicts {nombre, id, etiquetas}."""
    crudo = json.loads(_http_eleven("GET", "/v1/voices").decode("utf-8"))
    sal = []
    for v in crudo.get("voices", []):
        et = v.get("labels") or {}
        sal.append({"nombre": v.get("name", ""), "id": v.get("voice_id", ""),
                    "etiquetas": ", ".join("%s=%s" % (a, b) for a, b in et.items())})
    return sal


def _voz_id_eleven():
    fijo = (getattr(config, "ELEVENLABS_VOZ_ID", "") or "").strip()
    if fijo:
        return fijo
    nombre = (config.ELEVENLABS_VOZ or "").strip()
    clave_c = (config.ELEVENLABS_URL_BASE, nombre.lower())
    if clave_c in _eleven_ids:
        return _eleven_ids[clave_c]
    voces = voces_eleven()
    for v in voces:
        if nombre.lower() in v["nombre"].lower() and v["id"]:
            _eleven_ids[clave_c] = v["id"]
            return v["id"]
    disp = ", ".join(v["nombre"] for v in voces) or "(ninguna)"
    raise ErrorEleven("No encontré ninguna voz que contenga «%s» en tu cuenta de ElevenLabs. Voces disponibles: %s. "
                      "Añádela a «Mis voces» en elevenlabs.io o cambia ELEVENLABS_VOZ / ELEVENLABS_VOZ_ID en config.py."
                      % (nombre, disp))


def _palabras_de_alineacion(texto, al, dur):
    """alignment de ElevenLabs (por carácter) -> [(palabra, inicio, fin)], igual que _trozo_edge."""
    cs = al.get("characters") or []
    t0s = al.get("character_start_times_seconds") or []
    t1s = al.get("character_end_times_seconds") or []
    n = min(len(cs), len(t0s), len(t1s))
    pals, cur, a, b = [], "", 0.0, 0.0
    for i in range(n):
        c = cs[i]
        if c.isspace():
            if cur:
                pals.append((cur, a, b))
                cur = ""
            continue
        if not cur:
            a = float(t0s[i])
        cur += c
        b = float(t1s[i])
    if cur:
        pals.append((cur, a, b))
    toks = texto.split()
    if not pals:
        return _estimar(texto, dur)
    if len(pals) == len(toks):
        pals = [(tok, p[1], p[2]) for tok, p in zip(toks, pals)]
    return pals


_ACTUAL = {"sec": "", "prev": "", "next": ""}      # parte del video y frases vecinas, para que ElevenLabs entone con contexto


def _trozo_eleven(texto, ritmo, tono=0):
    """Sintetiza un trozo con ElevenLabs. El tono no se usa (la voz ya trae su entonación); el ritmo se vuelve speed."""
    vid = _voz_id_eleven()
    est_, sty_ = getattr(config, "ELEVENLABS_PERFILES", {}).get(_ACTUAL["sec"], (config.ELEVENLABS_ESTABILIDAD, config.ELEVENLABS_ESTILO))
    ajustes = {"stability": float(est_), "similarity_boost": float(config.ELEVENLABS_SIMILITUD),
               "style": float(sty_), "use_speaker_boost": True,
               "speed": round(max(0.7, min(1.2, 1 + float(ritmo) / 100.0)), 3)}
    cuerpo = {"text": texto, "model_id": config.ELEVENLABS_MODELO, "voice_settings": ajustes}
    if _ACTUAL["prev"]:
        cuerpo["previous_text"] = _ACTUAL["prev"][-300:]
    if _ACTUAL["next"]:
        cuerpo["next_text"] = _ACTUAL["next"][:300]
    if any(m in config.ELEVENLABS_MODELO for m in _ELEVEN_LANG_MODELOS):
        cuerpo["language_code"] = "es"
    resp, fmt = None, None
    for i, fmt in enumerate(("pcm_24000", "mp3_44100_128")):
        try:
            resp = _http_eleven("POST", "/v1/text-to-speech/%s/with-timestamps?output_format=%s" % (vid, fmt), cuerpo, timeout=120)
            break
        except ErrorEleven as e:
            if i == 0 and e.status in (400, 403, 422):          # PCM no disponible en este plan: probar mp3
                continue
            raise
    try:
        datos = json.loads(resp.decode("utf-8"))
        audio = base64.b64decode(datos["audio_base64"])
    except (ValueError, KeyError, TypeError):
        raise ErrorEleven("ElevenLabs devolvió una respuesta que no entiendo (sin audio_base64).")
    if fmt.startswith("pcm"):
        x = np.frombuffer(audio[:len(audio) // 2 * 2], dtype="<i2").astype(np.float32) / 32768.0
    else:
        tmp = Path(tempfile.mkdtemp(prefix="canal_eleven_"))
        mp3, wav = tmp / "t.mp3", tmp / "t.wav"
        mp3.write_bytes(audio)
        cod, out = correr([ffmpeg_ruta(), "-y", "-loglevel", "error", "-i", str(mp3), "-ar", str(SR), "-ac", "1", str(wav)], timeout=120)
        if cod != 0:
            raise ErrorEleven("FFmpeg no pudo leer la voz de ElevenLabs: " + out[-200:])
        x, _ = leer_wav(wav)
    if len(x) < SR // 20:
        raise ErrorEleven("ElevenLabs no devolvió audio.")
    al = datos.get("alignment") or datos.get("normalized_alignment") or {}
    return x, _palabras_de_alineacion(texto, al, len(x) / SR)


def elegir_backend():
    forzado = os.environ.get("ARCHE_CANAL_VOZ", "").strip().lower()
    if forzado == "prueba":
        return "prueba"                                   # el simulacro manda sobre todo lo demás
    if forzado in ("edge", "sapi"):
        return forzado
    if forzado in ("eleven", "elevenlabs"):
        return "eleven"
    modo = str(getattr(config, "VOZ_BACKEND", "auto")).strip().lower()
    if modo in ("elevenlabs", "eleven"):
        return "eleven"
    if modo in ("edge", "sapi", "prueba"):
        return modo
    if getattr(config, "ELEVENLABS_USAR", True) and clave_eleven():
        return "eleven"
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
    if backend == "eleven":
        return _trozo_eleven(texto, ritmo, tono)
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
    eleven_ok = False                                    # ya salió una frase con ElevenLabs: no se mezclan voces a mitad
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
            _ACTUAL["sec"] = sec
            _ACTUAL["prev"] = next((str(x) for x in reversed(frases[:i]) if not isinstance(x, (int, float))), "")
            _ACTUAL["next"] = next((str(x) for x in frases[i + 1:] if not isinstance(x, (int, float))), "")
            try:
                crudo = _trozo(backend, frase, ritmo + d_rit, d_ton)
            except ErrorEleven as e:
                if backend != "eleven" or eleven_ok or not e.recuperable:
                    raise
                print("AVISO: ElevenLabs no respondió (%s) Uso la voz de Microsoft (edge) en este video." % str(e)[:160])
                backend = "edge"
                crudo = _trozo(backend, frase, ritmo + d_rit, d_ton)
            if backend == "eleven":
                eleven_ok = True
            x, pals = _recortar(*crudo)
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
    if EXTERNO.get("activo"):                            # narración hecha por Daniel en la web de ElevenLabs
        return desde_audio(secciones, carpeta, inicio)
    base = config.VOZ_RITMO_BASE
    ritmo = base
    info = sintetizar(secciones, carpeta, backend, ritmo, inicio)
    backend = info["backend"]                            # si hubo plan B, las repeticiones usan la voz que de verdad sonó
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


# ---- narración externa: audio hecho en la web de ElevenLabs (o cualquier otro) ---------------------------------
EXTERNO = {}          # {"activo": True, "ruta": "archivo" | None (= esperar a que aparezca en Descargas), "avisar": callable}
_EXT_AUDIO = (".mp3", ".wav", ".m4a", ".ogg", ".flac", ".aac", ".opus")


def _norm_tok(w):
    import unicodedata
    w = unicodedata.normalize("NFD", w.lower())
    w = "".join(c for c in w if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", w)


def texto_narracion(secciones):
    """El texto exacto que hay que pegar en ElevenLabs: una línea por frase, sin números de pausa."""
    out = []
    for sec, texto in secciones.items():
        if isinstance(texto, (list, tuple)):
            fr = [normalizar_para_voz(str(x)) for x in texto if not isinstance(x, (int, float))]
        else:
            fr = _frases(normalizar_para_voz(texto))
        out.append(" ".join(f.strip() for f in fr if f.strip()))
    return "\n\n".join(o for o in out if o)


def _carpeta_descargas():
    c = getattr(config, "CARPETA_DESCARGAS", "") or ""
    if c:
        return Path(c)
    return Path.home() / "Downloads"


def esperar_audio(desde, minutos=45, avisar=print):
    """Espera a que aparezca un audio nuevo en Descargas (el que bajas de ElevenLabs) y devuelve su ruta."""
    carp = _carpeta_descargas()
    limite = time.time() + minutos * 60
    visto = {}
    while time.time() < limite:
        try:
            for f in carp.iterdir():
                if f.suffix.lower() in _EXT_AUDIO and f.stat().st_mtime >= desde - 2:
                    tam = f.stat().st_size
                    if tam > 2000 and visto.get(f) == tam:
                        return f
                    visto[f] = tam
        except OSError:
            pass
        time.sleep(1.5)
    raise ErrorVoz("No apareció ningún audio nuevo en %s en %d minutos. Descárgalo allí o usa --audio RUTA." % (carp, minutos))


def _a_wav(origen, destino, tempo=None):
    cmd = [ffmpeg_ruta(), "-y", "-i", str(origen), "-vn", "-ac", "1", "-ar", str(SR)]
    if tempo and abs(tempo - 1) > 0.005:
        cmd += ["-filter:a", "atempo=%.4f" % tempo]
    cmd += ["-c:a", "pcm_s16le", str(destino)]
    correr(cmd)


def transcribir_palabras(ruta_audio):
    """Tiempos por palabra con Whisper de Groq (gratis con tu clave). Devuelve [(palabra, t0, t1)] o None si no se puede."""
    try:
        from . import groq
        k = groq.clave()
        if not k:
            return None
        import requests
        tmp = Path(tempfile.gettempdir()) / "arche_whisper.mp3"
        correr([ffmpeg_ruta(), "-y", "-i", str(ruta_audio), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(tmp)])
        with open(tmp, "rb") as fh:
            r = requests.post("https://api.groq.com/openai/v1/audio/transcriptions",
                              headers={"Authorization": "Bearer " + k},
                              files={"file": ("voz.mp3", fh, "audio/mpeg")},
                              data={"model": "whisper-large-v3-turbo", "language": "es",
                                    "response_format": "verbose_json", "timestamp_granularities[]": "word"},
                              timeout=180)
        if r.status_code != 200:
            return None
        pals = r.json().get("words") or []
        return [(w.get("word", ""), float(w.get("start", 0)), float(w.get("end", 0))) for w in pals] or None
    except Exception:
        return None


def _alinear(guion_pals, transcritas, dur):
    """Pone tiempo a cada palabra del guion: empareja con lo que oyó Whisper y reparte el resto entre vecinas."""
    import difflib
    n = len(guion_pals)
    t0 = [None] * n
    t1 = [None] * n
    if transcritas:
        a = [_norm_tok(w) for w, _ in guion_pals]
        b = [_norm_tok(w) for w, _, _ in transcritas]
        sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
        for i, j, tam in sm.get_matching_blocks():
            for k in range(tam):
                t0[i + k], t1[i + k] = transcritas[j + k][1], transcritas[j + k][2]
    ok = [i for i in range(n) if t0[i] is not None]
    if len(ok) < max(3, n // 3):                         # sin Whisper o con muy poco acierto: reparto por largo de palabra
        inicio = transcritas[0][1] if transcritas else 0.0
        fin = transcritas[-1][2] if transcritas else dur
        pesos = [max(2, len(w)) + 2 for w, _ in guion_pals]
        tot, acc = float(sum(pesos)), 0.0
        for i, p in enumerate(pesos):
            t0[i] = inicio + (fin - inicio) * acc / tot
            acc += p
            t1[i] = inicio + (fin - inicio) * acc / tot
        return t0, t1
    ok = [i for i in range(n) if t0[i] is not None]
    # huecos: interpolar entre la última palabra emparejada y la siguiente
    prev_fin, prev_i = 0.0, -1
    for idx in ok + [n]:
        sig_ini = t0[idx] if idx < n else dur
        huecos = list(range(prev_i + 1, idx))
        if huecos:
            pesos = [max(2, len(guion_pals[h][0])) for h in huecos]
            tot, acc = float(sum(pesos)), 0.0
            span = max(sig_ini - prev_fin, 0.05 * len(huecos))
            for h, p in zip(huecos, pesos):
                t0[h] = prev_fin + span * acc / tot
                acc += p
                t1[h] = prev_fin + span * acc / tot
        if idx < n:
            prev_fin, prev_i = t1[idx], idx
    for i in range(n):                                   # monótono
        if i and t0[i] < t1[i - 1] - 0.02:
            t0[i] = t1[i - 1]
        if t1[i] < t0[i] + 0.04:
            t1[i] = t0[i] + 0.04
    return t0, t1


def desde_audio(secciones, carpeta, inicio=None):
    """Arma la voz del video con un audio hecho por Daniel (p. ej. con Ethan en la web de ElevenLabs)."""
    carpeta = Path(carpeta)
    carpeta.mkdir(parents=True, exist_ok=True)
    avisar = EXTERNO.get("avisar") or print
    texto = texto_narracion(secciones)
    (carpeta / "narracion.txt").write_text(texto, encoding="utf-8")
    ruta = EXTERNO.get("ruta")
    if not ruta:
        inicio_t = time.time()
        try:
            if sys.platform.startswith("win"):
                import subprocess
                subprocess.run("clip", input=texto.encode("utf-16le"), shell=True, check=False)
                copiado = " (ya está copiado: solo pégalo con Ctrl+V)"
            else:
                copiado = ""
        except Exception:
            copiado = ""
        avisar("\n=== NARRACIÓN PARA ELEVENLABS%s ===\n%s\n=== FIN ===" % (copiado, texto))
        avisar("1) En elevenlabs.io → Text to Speech elige la voz Ethan - Expresive & Warm. 2) Pega el texto y genera. "
               "3) Descarga el audio (queda en %s). Yo lo detecto solo y sigo; espero hasta 45 min." % _carpeta_descargas())
        ruta = esperar_audio(inicio_t, avisar=avisar)
        avisar("Audio recibido: %s" % ruta.name)
    ruta = Path(ruta)
    if not ruta.exists():
        raise ErrorVoz("No encuentro el audio: %s" % ruta)
    crudo = carpeta / "voz_externa.wav"
    _a_wav(ruta, crudo)
    x, _ = leer_wav(crudo)
    avisar("Alineando el texto con el audio (Whisper de Groq)…")
    trans = transcribir_palabras(ruta)
    avisar("Alineación: %s" % ("por Whisper" if trans else "estimada (sin Whisper; los subtítulos pueden ir un poco desfasados)"))
    # palabras del guion con su sección y frase
    gp, marcas = [], []
    for sec, tx in secciones.items():
        if isinstance(tx, (list, tuple)):
            frs = [normalizar_para_voz(str(y)) for y in tx if not isinstance(y, (int, float))]
        else:
            frs = _frases(normalizar_para_voz(tx))
        for fi, fr in enumerate(frs):
            for w in fr.split():
                gp.append((w, sec, fi))
    t0, t1 = _alinear([(w, s) for w, s, _ in gp], trans, len(x) / SR)
    # recorte/relleno del arranque: la voz entra tras el silencio que pide la apertura
    p0 = config.PAUSA_INICIO if inicio is None else max(inicio, config.PAUSA_INICIO)
    desfase = t0[0] - p0
    if desfase > 0:
        x = x[int(desfase * SR):]
    else:
        x = np.concatenate([np.zeros(int(-desfase * SR), np.float32), x])
    t0 = [t - desfase for t in t0]
    t1 = [t - desfase for t in t1]
    dur_voz = (t1[-1] + 0.3)
    tempo = 1.0
    if dur_voz > config.DUR_MAX + 6:                      # voz demasiado larga: se acelera un poco sin cambiar el tono
        tempo = min(1.15, dur_voz / (config.DUR_OBJETIVO + 4))
        escribir_wav(crudo, x)
        tmp2 = carpeta / "voz_externa_t.wav"
        _a_wav(crudo, tmp2, tempo)
        x, _ = leer_wav(tmp2)
        t0 = [t / tempo for t in t0]
        t1 = [t / tempo for t in t1]
        avisar("La narración duraba %.0f s: la aceleré x%.2f para que quepa." % (dur_voz, tempo))
    x = np.concatenate([x.astype(np.float32)[:int((t1[-1] + 0.35) * SR)], np.zeros(int(0.5 * SR), np.float32)])
    palabras = [{"w": w, "t0": t0[i], "t1": t1[i], "sec": s} for i, (w, s, _) in enumerate(gp)]
    info_secs, frases = {}, []
    orden = list(secciones.keys())
    for si, sec in enumerate(orden):
        idx = [i for i, (_, s, _) in enumerate(gp) if s == sec]
        if not idx:
            continue
        a = t0[idx[0]]
        sig = next((t0[i] for i, (_, s, _) in enumerate(gp) if i > idx[-1]), None)
        b = (t1[idx[-1]] + sig) / 2 if sig is not None else t1[idx[-1]] + 0.25
        info_secs[sec] = [max(0.0, a - (0.08 if si else 0.0)) if si else 0.0, b]
        for fi in sorted(set(gp[i][2] for i in idx)):
            ii = [i for i in idx if gp[i][2] == fi]
            frases.append({"sec": sec, "i": fi, "t0": t0[ii[0]], "t1": t1[ii[-1]]})
    for k in range(1, len(orden)):                        # secciones contiguas
        if orden[k] in info_secs and orden[k - 1] in info_secs:
            info_secs[orden[k]][0] = info_secs[orden[k - 1]][1]
    ruta_w = carpeta / "voz.wav"
    escribir_wav(ruta_w, x)
    d = len(x) / SR
    return {"audio": str(ruta_w), "duracion": d, "secciones": info_secs, "palabras": palabras, "frases": frases,
            "backend": "externa", "ritmo": 0, "en_rango": config.DUR_MIN <= d <= config.DUR_MAX + 8}
