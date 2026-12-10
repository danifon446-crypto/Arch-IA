"""
recuperacion.py
---------------
Ubicacion: Arche/core/protocolo/recuperacion.py

RECUPERACIÓN Y CONTINUIDAD (prompt v4, sección 16):

  * puntos de restauración: un .zip con la memoria evolutiva (copia consistente de SQLite), la biblioteca,
    las autorizaciones, la configuración y las habilidades (core/habilidades_auto);
  * detectar módulos dañados: las habilidades y los archivos del protocolo que ya no compilan;
  * recuperar: restaurar un punto (guarda antes lo que había) o arreglar un módulo dañado con su respaldo;
  * al arrancar: tareas interrumpidas vuelven a pendiente y, si la memoria está corrupta, se restaura la última copia.

El código nuevo del núcleo sigue teniendo su propio respaldo y reversa automática en core/evolucion.py;
esto cubre la memoria y el estado del agente, que allá no se respaldaban.
"""

import glob
import os
import shutil
import tempfile
import time
import zipfile

from core.nucleo import comun
from core.protocolo import base, memoria, objetivos

CARPETA = base.ruta("respaldos", ".")
MAX_PUNTOS = 12


def _habilidades_dir():
    from core import evolucion as evo
    return evo.CARPETA_HABILIDADES


def crear_punto(nombre="manual"):
    """Devuelve la ruta del .zip."""
    os.makedirs(CARPETA, exist_ok=True)
    sello = time.strftime("%Y%m%d_%H%M%S")
    destino = os.path.join(CARPETA, f"{sello}_{base.slug(nombre, 20)}.zip")
    with tempfile.TemporaryDirectory(prefix="arche_punto_") as tmp:
        db = os.path.join(tmp, "memoria.db")
        try:
            memoria.respaldar(db)
        except Exception:                      # memoria dañada: no se respalda lo roto (se restaura de un punto anterior)
            db = None
        with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
            if db:
                z.write(db, "memoria.db")
            for nombre_json in ("biblioteca.json", "autorizaciones.json", "config.json"):
                ruta = os.path.join(base.CARPETA, nombre_json)
                if os.path.exists(ruta):
                    z.write(ruta, nombre_json)
            carpeta_hab = _habilidades_dir()
            if os.path.isdir(carpeta_hab):
                for f in glob.glob(os.path.join(carpeta_hab, "*.py")):
                    z.write(f, "habilidades_auto/" + os.path.basename(f))
    for viejo in puntos()[:-MAX_PUNTOS]:
        os.remove(viejo)
    base.bitacora("recuperacion", evento="punto", archivo=os.path.basename(destino))
    return destino


def puntos():
    """Del más viejo al más nuevo (por la hora real del archivo, no por el nombre)."""
    return sorted(glob.glob(os.path.join(CARPETA, "*.zip")), key=lambda r: (os.path.getmtime(r), r))


def _tiene_memoria(ruta_zip):
    try:
        with zipfile.ZipFile(ruta_zip) as z:
            return "memoria.db" in z.namelist()
    except (zipfile.BadZipFile, OSError):
        return False


def ultimo_punto_con_memoria():
    for ruta in reversed(puntos()):
        if _tiene_memoria(ruta):
            return ruta
    return None


def restaurar_punto(ruta_zip, con_habilidades=True):
    """Restaura la memoria (y las habilidades que falten o estén dañadas). Antes crea un punto «antes_de_restaurar»."""
    if not os.path.exists(ruta_zip):
        return False, "ese punto no existe"
    if not _tiene_memoria(ruta_zip):
        return False, "ese punto no trae la memoria (se hizo cuando estaba dañada)"
    crear_punto("antes_de_restaurar")
    with tempfile.TemporaryDirectory(prefix="arche_restaurar_") as tmp:
        with zipfile.ZipFile(ruta_zip) as z:
            for nombre in z.namelist():                       # sin rutas raras
                if nombre.startswith("/") or ".." in nombre.split("/"):
                    return False, "el punto trae rutas sospechosas"
            z.extractall(tmp)
        memoria.restaurar(os.path.join(tmp, "memoria.db"))
        restauradas = []
        if con_habilidades and os.path.isdir(os.path.join(tmp, "habilidades_auto")):
            destino = _habilidades_dir()
            os.makedirs(destino, exist_ok=True)
            for f in glob.glob(os.path.join(tmp, "habilidades_auto", "*.py")):
                d = os.path.join(destino, os.path.basename(f))
                if not os.path.exists(d) or modulo_danado(d):
                    shutil.copy2(f, d)
                    restauradas.append(os.path.basename(f))
    base.bitacora("recuperacion", evento="restaurar", archivo=os.path.basename(ruta_zip), habilidades=restauradas)
    return True, "memoria restaurada" + (f"; habilidades recuperadas: {', '.join(restauradas)}" if restauradas else "")


def modulo_danado(ruta):
    """True si el archivo no se puede leer o no compila (sin escribir nada en disco)."""
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            compile(f.read(), ruta, "exec")
        return False
    except (SyntaxError, ValueError, OSError):
        return True


def modulos_danados():
    """Lista de rutas de habilidades o archivos del protocolo que no compilan."""
    candidatos = glob.glob(os.path.join(_habilidades_dir(), "*.py")) + glob.glob(
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "*.py"))
    return sorted(r for r in candidatos if modulo_danado(r))


def reparar_modulos():
    """Para cada módulo dañado intenta recuperar su copia del último punto. Devuelve (reparados, sin_remedio)."""
    danados = modulos_danados()
    reparados, sin_remedio = [], []
    for ruta in danados:
        recuperado = False
        for zip_ in reversed(puntos()):
            with zipfile.ZipFile(zip_) as z:
                clave = "habilidades_auto/" + os.path.basename(ruta)
                if clave in z.namelist():
                    with tempfile.TemporaryDirectory(prefix="arche_mod_") as tmp:
                        z.extract(clave, tmp)
                        candidato = os.path.join(tmp, clave)
                        if not modulo_danado(candidato):
                            shutil.copy2(candidato, ruta)
                            recuperado = True
            if recuperado:
                break
        (reparados if recuperado else sin_remedio).append(ruta)
    return reparados, sin_remedio


def al_arrancar():
    """Lo que se hace cada vez que Arché abre. Devuelve un texto con lo que pasó ('' si nada)."""
    notas = []
    ok, detalle = memoria.integridad()
    if not ok:
        ultimo = ultimo_punto_con_memoria()
        if ultimo:
            restaurado, motivo = restaurar_punto(ultimo, con_habilidades=False)
            notas.append(f"mi memoria estaba dañada ({detalle[:60]}); {motivo if restaurado else 'no pude restaurarla'}")
        else:
            notas.append(f"mi memoria estaba dañada ({detalle[:60]}) y no tengo puntos de restauración")
    recuperados = objetivos.recuperar_interrumpidos()
    if recuperados:
        notas.append("objetivos interrumpidos por el cierre, listos para reanudar: " + ", ".join(map(str, recuperados)))
    danados = modulos_danados()
    if danados:
        reparados, sin = reparar_modulos()
        if reparados:
            notas.append("repare módulos dañados: " + ", ".join(os.path.basename(r) for r in reparados))
        if sin:
            notas.append("módulos dañados sin remedio: " + ", ".join(os.path.basename(r) for r in sin))
    return "; ".join(notas)


def texto_estado():
    p = puntos()
    ult = os.path.basename(p[-1]) if p else "ninguno"
    return f"Puntos de restauración: {len(p)} (último: {ult}). Módulos dañados ahora: {len(modulos_danados())}."
