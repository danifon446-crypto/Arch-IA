"""Utilidades pequeñas: archivos, texto, FFmpeg, tipografías."""
import datetime
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from pathlib import Path


def ahora():
    return datetime.datetime.now().isoformat(timespec="seconds")


def sin_tildes(s):
    s = unicodedata.normalize("NFD", s or "")
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def normalizar(s):
    """minúsculas, sin tildes, sin signos: para comparar textos."""
    s = sin_tildes(s).lower()
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", s).split())


def slug(s, n=40):
    s = re.sub(r"[^a-z0-9]+", "-", sin_tildes(s).lower()).strip("-")
    return (s[:n].strip("-")) or "video"


def leer_json(ruta, defecto=None):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return defecto


def escribir_json(ruta, obj):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(ruta.parent), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        os.replace(tmp, ruta)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def escribir_texto(ruta, texto):
    ruta = Path(ruta)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_text(texto, encoding="utf-8")


# ---- FFmpeg -----------------------------------------------------------------
def ffmpeg_ruta():
    return shutil.which("ffmpeg")


def ffprobe_ruta():
    return shutil.which("ffprobe")


def _prioridad_baja():
    """Que renderizar no te trabe el PC: prioridad baja para FFmpeg."""
    if sys.platform.startswith("win"):
        return {"creationflags": 0x00004000}   # BELOW_NORMAL_PRIORITY_CLASS
    return {"preexec_fn": lambda: os.nice(10)}


def correr(cmd, entrada=None, timeout=900):
    """Corre un comando (lista de argumentos, sin shell). Devuelve (código, salida)."""
    p = subprocess.run(cmd, input=entrada, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                       timeout=timeout, **_prioridad_baja())
    return p.returncode, p.stdout.decode("utf-8", "replace")


def abrir_proceso(cmd):
    return subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE, **_prioridad_baja())


def duracion_media(ruta):
    fp = ffprobe_ruta()
    if not fp:
        return None
    cod, out = correr([fp, "-v", "error", "-show_entries", "format=duration",
                       "-of", "default=nw=1:nk=1", str(ruta)], timeout=60)
    try:
        return float(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None


# ---- Tipografías ------------------------------------------------------------
_CANDIDATAS = [
    r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\calibrib.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/opentype/inter/Inter-Bold.otf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]
_cache_fuentes = {}


def fuente(tam):
    from PIL import ImageFont
    if tam in _cache_fuentes:
        return _cache_fuentes[tam]
    f = None
    for c in _CANDIDATAS:
        if os.path.exists(c):
            try:
                f = ImageFont.truetype(c, tam)
                break
            except OSError:
                continue
    if f is None:
        f = ImageFont.load_default(tam)
    _cache_fuentes[tam] = f
    return f


_TITULO = ["C:\\Windows\\Fonts\\impact.ttf", "/System/Library/Fonts/Supplemental/Impact.ttf"]
_MONO = [r"C:\Windows\Fonts\consolab.ttf", r"C:\Windows\Fonts\consola.ttf", "/System/Library/Fonts/Menlo.ttc",
         "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationMono-Bold.ttf"]


def _cargar(cands, tam):
    from PIL import ImageFont
    for c in cands:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, tam)
            except OSError:
                continue
    return None


def fuente_titulo(tam):
    """Tipografía condensada y pesada para los titulares (Anton, incluida en datos/fuentes; si falta, Impact o la normal)."""
    clave = ("titulo", tam)
    if clave not in _cache_fuentes:
        propia = os.path.join(os.path.dirname(os.path.abspath(__file__)), "datos", "fuentes", "Anton-Regular.ttf")
        _cache_fuentes[clave] = _cargar([propia] + _TITULO, tam) or fuente(tam)
    return _cache_fuentes[clave]


def fuente_mono(tam):
    clave = ("mono", tam)
    if clave not in _cache_fuentes:
        _cache_fuentes[clave] = _cargar(_MONO, tam) or fuente(tam)
    return _cache_fuentes[clave]


def contar_palabras(texto):
    return len(re.findall(r"\w+", texto or "", flags=re.UNICODE))
