"""
base.py
-------
Ubicacion: Arche/core/protocolo/base.py

Lo que comparten todas las partes del Protocolo de autonomía v4 (core/protocolo/):

  * la carpeta de datos (Database/nucleo/protocolo/), la configuración y las bitácoras;
  * los límites por defecto del prompt v4 (sección 7): 10 iteraciones por subtarea,
    3 reintentos por el mismo error, tiempo y costo por tarea.

Reutiliza core/nucleo/comun.py (avisos, voz, pensar con la nube u Ollama): nada de lo que ya funcionaba se duplica.
"""

import os
import re
import threading
import unicodedata

from core.nucleo import comun

CARPETA = os.path.normpath(comun.ruta("protocolo", "."))
ARCH_CONFIG = os.path.join(CARPETA, "config.json")
lock = threading.RLock()

DEFECTO = {
    "activo": True,
    "proactivo": False,            # sección 12: solo trabaja por su cuenta si tú lo enciendes
    "red_permitida": True,         # nivel 3: red libre, siempre registrada
    "workspace": [],               # carpetas EXTRA (además de su espacio) donde puede leer y escribir
    "max_iteraciones": 10,         # por subtarea
    "max_reintentos": 3,           # por el mismo error
    "max_segundos_tarea": 900,     # por objetivo
    "max_llamadas_modelo": 60,     # por objetivo (tope de costo en la nube)
    "mostrar_razonamiento": True,  # imprime <analisis>/<plan>/<verificacion> (la voz solo lee la respuesta)
    "docker": False,               # laboratorio dentro de Docker (más aislado), si está instalado
    "memoria_categorias": ["usuario", "proyectos", "errores"],   # sección 10: empieza con tres
}


def ruta(*partes):
    r = os.path.join(CARPETA, *partes)
    os.makedirs(os.path.dirname(r), exist_ok=True)
    return r


def config(clave=None):
    datos = comun.cargar(ARCH_CONFIG, {})
    if clave is None:
        return {**DEFECTO, **datos}
    return datos.get(clave, DEFECTO.get(clave))


def fijar_config(clave, valor):
    with lock:
        datos = comun.cargar(ARCH_CONFIG, {})
        datos[clave] = valor
        comun.guardar(ARCH_CONFIG, datos)


def bitacora(nombre, **registro):
    """Agrega una línea a Database/nucleo/protocolo/<nombre>.jsonl con la hora."""
    comun.anotar(ruta(nombre + ".jsonl"), {"cuando": comun.ahora_txt(), **registro})


def leer_bitacora(nombre, desde=None):
    return comun.leer_bitacora(ruta(nombre + ".jsonl"), desde=desde)


def slug(texto, largo=40):
    t = unicodedata.normalize("NFD", str(texto or "").lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "_", t).strip("_")[:largo] or "sin_nombre"


def firma_error(texto):
    """Una forma corta del error para saber si es «el mismo» (sin números, rutas ni líneas)."""
    t = comun.norm(texto)
    t = re.sub(r"[a-z]:[\\/]\S+|/\S+", " ", t)
    t = re.sub(r"\d+", "#", t)
    return " ".join(t.split())[:120]
