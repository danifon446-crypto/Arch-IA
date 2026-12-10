"""
inventario.py
-------------
Ubicacion: Arche/core/protocolo/inventario.py

El INVENTARIO REAL del entorno (prompt v4, sección 5). Se mide, no se supone: sistema operativo, rutas,
módulos del núcleo, habilidades registradas, memoria, permisos, recursos (CPU, RAM, disco, modelos de IA,
red, tecnologías de aislamiento) y límites activos.

  capturar()      dict con todo (se recuerda 60 s)
  texto()         versión corta para pegar al final del prompt
  tiene(nombre)   True si ese módulo del núcleo o esa habilidad existe de verdad
  simultaneas()   cuántos objetivos puede llevar a la vez según el equipo
  modelo_sugerido() qué tamaño de modelo local aguanta el equipo (modelos intercambiables según recursos)

Nada de aquí lanza errores: lo que no se pueda medir sale como «desconocido».
"""

import json
import os
import platform
import shutil
import sys
import time
import urllib.request

from core.nucleo import comun
from core.protocolo import base

_cache = {"cuando": 0.0, "datos": None}


def _ram_mb():
    """(total_mb, libre_mb) o (None, None)."""
    try:
        import psutil
        m = psutil.virtual_memory()
        return int(m.total / 1048576), int(m.available / 1048576)
    except Exception:
        pass
    try:
        if os.name == "nt":
            import ctypes

            class _Mem(ctypes.Structure):
                _fields_ = [("largo", ctypes.c_ulong), ("carga", ctypes.c_ulong), ("total", ctypes.c_ulonglong),
                            ("libre", ctypes.c_ulonglong), ("pag_total", ctypes.c_ulonglong),
                            ("pag_libre", ctypes.c_ulonglong), ("v_total", ctypes.c_ulonglong),
                            ("v_libre", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]
            m = _Mem()
            m.largo = ctypes.sizeof(_Mem)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            return int(m.total / 1048576), int(m.libre / 1048576)
        datos = {}
        with open("/proc/meminfo", "r", encoding="utf-8") as f:
            for linea in f:
                k, _, v = linea.partition(":")
                datos[k] = int(v.split()[0])
        return int(datos["MemTotal"] / 1024), int(datos.get("MemAvailable", datos["MemFree"]) / 1024)
    except Exception:
        return None, None


def _modelos_ollama():
    """Lista de modelos de Ollama que hay en ESTE equipo (127.0.0.1), o []."""
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=1.5) as r:
            return [m.get("name", "?") for m in json.loads(r.read().decode("utf-8")).get("models", [])]
    except Exception:
        return []


def _nube():
    try:
        from core.IA import nube
        if not nube.configurada():
            return "sin configurar"
        return f"{nube.proveedor()} ({'lista' if nube.disponible() else 'sin conexión'})"
    except Exception:
        return "desconocida"


def _hay_internet():
    try:
        from core import web
        return bool(web.hay_internet())
    except Exception:
        return False


def aislamiento():
    """Qué tecnologías de aislamiento hay disponibles (para el laboratorio, sección 9)."""
    tecnologias = {"venv": True, "proceso_aislado": True}
    try:
        import venv  # noqa: F401
    except Exception:
        tecnologias["venv"] = False
    tecnologias["docker"] = bool(shutil.which("docker"))
    tecnologias["windows_sandbox"] = bool(os.name == "nt" and os.path.exists(
        os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "WindowsSandbox.exe")))
    tecnologias["hyper_v"] = bool(os.name == "nt" and shutil.which("vmconnect"))
    return tecnologias


def _modulos_del_nucleo():
    salida = []
    from core import rutas
    for carpeta in ("core/nucleo", "core/protocolo", "core/agente"):
        d = os.path.join(rutas.BASE, *carpeta.split("/"))
        if os.path.isdir(d):
            salida += [f"{carpeta.split('/')[-1]}.{f[:-3]}" for f in sorted(os.listdir(d))
                       if f.endswith(".py") and not f.startswith("_")]
    return salida


def habilidades():
    """{nombre: tarea} de las habilidades registradas que de verdad tienen archivo."""
    try:
        from core import evolucion as evo
        registro = evo._cargar(evo.ARCH_HABILIDADES, {})
        return {n: i.get("tarea", "") for n, i in registro.items()
                if os.path.exists(os.path.join(evo.CARPETA_HABILIDADES, n + ".py"))}
    except Exception:
        return {}


def _memoria():
    try:
        from core.protocolo import memoria
        return memoria.resumen()
    except Exception:
        return {"activas": base.config("memoria_categorias"), "registros": "desconocido"}


def capturar(forzar=False):
    if not forzar and _cache["datos"] and time.time() - _cache["cuando"] < 60:
        return _cache["datos"]
    from core import rutas
    from core.protocolo import permisos
    total, libre = _ram_mb()
    try:
        libre_disco = round(shutil.disk_usage(rutas.DATABASE).free / 1073741824, 1)
    except Exception:
        libre_disco = None
    cfg = base.config()
    datos = {
        "sistema": f"{platform.system()} {platform.release()}",
        "python": platform.python_version(),
        "rutas": {"arche": rutas.BASE, "datos": rutas.DATABASE, "espacio": permisos.espacio(),
                  "laboratorio": os.path.join(base.CARPETA, "laboratorio")},
        "modulos": _modulos_del_nucleo(),
        "habilidades": habilidades(),
        "memoria": _memoria(),
        "permisos": {"red_permitida": cfg["red_permitida"], "pendientes": len(permisos.pendientes()),
                     "carpetas_extra": cfg["workspace"]},
        "recursos": {"cpus": os.cpu_count() or 1, "ram_total_mb": total, "ram_libre_mb": libre,
                     "disco_libre_gb": libre_disco, "ollama": _modelos_ollama(), "nube": _nube(),
                     "internet": _hay_internet(), "aislamiento": aislamiento()},
        "limites": {"iteraciones_por_subtarea": cfg["max_iteraciones"], "reintentos_mismo_error": cfg["max_reintentos"],
                    "segundos_por_objetivo": cfg["max_segundos_tarea"], "llamadas_al_modelo": cfg["max_llamadas_modelo"]},
    }
    _cache.update(cuando=time.time(), datos=datos)
    return datos


def texto():
    d = capturar()
    r = d["recursos"]
    hab = d["habilidades"]
    ais = ", ".join(k for k, v in r["aislamiento"].items() if v) or "ninguna"
    lineas = [
        f"- Sistema: {d['sistema']}, Python {d['python']}. Espacio de trabajo: {d['rutas']['espacio']}",
        f"- Núcleo: {len(d['modulos'])} módulos. Habilidades registradas ({len(hab)}): "
        + (", ".join(list(hab)[:12]) + ("…" if len(hab) > 12 else "") if hab else "ninguna"),
        f"- Memoria evolutiva: categorías activas {d['memoria'].get('activas')}",
        f"- Permisos: red {'permitida' if d['permisos']['red_permitida'] else 'apagada'}; "
        f"{d['permisos']['pendientes']} autorización(es) pendiente(s)",
        f"- Recursos: {r['cpus']} CPU, RAM libre {r['ram_libre_mb']} de {r['ram_total_mb']} MB, "
        f"disco libre {r['disco_libre_gb']} GB, internet {'sí' if r['internet'] else 'no'}",
        f"- Modelos: nube {r['nube']}; Ollama local: {', '.join(r['ollama']) or 'ninguno detectado'}",
        f"- Aislamiento disponible para el laboratorio: {ais}",
        f"- Límites: {d['limites']['iteraciones_por_subtarea']} iteraciones por subtarea, "
        f"{d['limites']['reintentos_mismo_error']} reintentos por el mismo error, "
        f"{d['limites']['segundos_por_objetivo']} s por objetivo",
    ]
    return "\n".join(lineas)


def tiene(nombre):
    """¿Existe de verdad ese módulo del núcleo (ej. 'nucleo.depredador') o esa habilidad?"""
    d = capturar()
    return nombre in d["modulos"] or nombre in d["habilidades"]


def simultaneas():
    """Cuántos objetivos a la vez: 1 en un equipo justo, 2 si sobra RAM y CPU."""
    r = capturar()["recursos"]
    if (r["ram_libre_mb"] or 0) >= 6000 and r["cpus"] >= 6:
        return 2
    return 1


def modelo_sugerido():
    """Texto corto: qué tamaño de modelo local conviene según la RAM libre (modelos intercambiables)."""
    libre = capturar()["recursos"]["ram_libre_mb"]
    if libre is None:
        return "desconocido"
    if libre >= 12000:
        return "hasta ~7B parámetros en CPU (cuantizado)"
    if libre >= 6000:
        return "hasta ~3B parámetros (cuantizado)"
    return "solo modelos de 1.5B o menos; mejor usar la nube para lo difícil"


def sistema_python():
    return sys.executable
