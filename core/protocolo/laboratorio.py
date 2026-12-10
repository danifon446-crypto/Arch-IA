"""
laboratorio.py
--------------
Ubicacion: Arche/core/protocolo/laboratorio.py

LABORATORIO AUTÓNOMO DE EXPERIMENTACIÓN (prompt v4, sección 9): un lugar aparte donde Arché escribe, ejecuta
y prueba código sin tocar su instalación principal. Cada experimento tiene las cinco zonas del prompt:

    desarrollo     A. donde se crea y se cambia el código
    ejecucion      B. donde se corre (copia limpia de desarrollo)
    pruebas        C. pruebas (copia limpia de desarrollo + un lanzador)
    evaluacion     D. resultados, tiempos, memoria, riesgos
    consolidacion  E. lo verificado que se propone pasar al sistema principal (solo con tu aprobación)

CÓMO SE AÍSLA (sé realista: no es una máquina virtual):
  * proceso aparte con «python -I», carpeta propia, variables de entorno limpias (sin claves ni tokens),
    TEMP dentro del laboratorio, tiempo máximo y, en Linux/Mac, límites de CPU, memoria y tamaño de archivo;
  * un GUARDIA DE AUDITORÍA dentro del proceso (sys.addaudithook): el código solo puede ESCRIBIR dentro del
    laboratorio y solo LEER del laboratorio y de la instalación de Python; no abre sockets (salvo que se
    autorice red, y entonces solo a direcciones de internet, nunca a tu red); no lanza programas, ni ctypes,
    ni registro de Windows;
  * antes de correr, una revisión estática del código (sin eval/exec/subprocess/etc.).
  Es una defensa en capas, NO una frontera de seguridad perfecta. Para código de origen dudoso hay un modo
  Docker (config «docker») que de verdad aísla: contenedor sin red, sin permisos, de solo lectura.
  Si Docker está activado pero no existe, NO baja el nivel: se niega a correr.

  * dependencias experimentales en un entorno virtual por experimento (venv), nunca en tu Python;
  * todo el laboratorio se puede borrar y reconstruir sin afectar a Arché (reconstruir()).
"""

import ast
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

from core.nucleo import comun
from core.protocolo import base, permisos

RAIZ = os.path.join(base.CARPETA, "laboratorio")
ZONAS = ("desarrollo", "ejecucion", "pruebas", "evaluacion", "consolidacion")
MAX_BYTES_ARCHIVO = 200_000
MAX_SALIDA = 12_000
MB_POR_DEFECTO = 1024
_ENTORNO_PERMITIDO = ("SYSTEMROOT", "SystemRoot", "PATH", "PATHEXT", "COMSPEC", "LANG", "LC_ALL", "TZ", "WINDIR")

# Revisión estática: lo que el código del laboratorio no debería ni intentar (el guardia lo bloquea además al correr).
_IMPORTS_PROHIBIDOS = {"ctypes", "_ctypes", "winreg", "_winreg", "subprocess", "pty", "telnetlib", "ftplib", "smtplib",
                       "pynput", "keyboard", "pyautogui", "paramiko", "win32api", "win32con", "win32crypt"}
_IMPORTS_DE_RED = {"socket", "urllib", "http", "requests", "httpx", "aiohttp", "websocket", "websockets", "ssl"}
_LLAMADAS_PROHIBIDAS = {"eval", "exec", "compile", "__import__", "system", "popen", "startfile", "spawnl", "spawnv",
                        "execv", "execl", "execvp", "fork"}


# ------------------------------------------------------------------
# El guardia: se escribe dentro de cada experimento y corre ANTES del código
# ------------------------------------------------------------------

_RUNNER = r'''
import ipaddress, os, runpy, sys

sys.dont_write_bytecode = True
LAB = os.path.realpath(sys.argv[1])
RED = sys.argv[2] == "1"
DESTINO = os.path.realpath(sys.argv[3])
MB = int(sys.argv[4])
SEG = int(sys.argv[5])
PICO = sys.argv[6]
sys.argv = [DESTINO] + sys.argv[7:]
sys.path.insert(0, os.path.dirname(DESTINO))

try:
    import resource
    resource.setrlimit(resource.RLIMIT_CPU, (SEG + 2, SEG + 2))
    resource.setrlimit(resource.RLIMIT_AS, (MB * 1048576, MB * 1048576))
    resource.setrlimit(resource.RLIMIT_FSIZE, (50 * 1048576, 50 * 1048576))
except Exception:
    pass

_LEER = {LAB, os.path.dirname(DESTINO)}
for _p in list(sys.path) + [sys.prefix, sys.base_prefix, sys.exec_prefix, sys.base_exec_prefix,
                            os.path.dirname(os.path.realpath(sys.executable))]:
    if _p:
        _LEER.add(os.path.realpath(_p))
_LEER = [os.path.normcase(x) for x in _LEER]
_LAB = os.path.normcase(LAB)
_NADA = {os.devnull, "nul", "NUL"}
_ESCRIBE = set("wax+")
_MUTAN = {"os.remove", "os.rmdir", "os.rename", "os.mkdir", "os.chmod", "os.symlink", "os.link", "os.truncate",
          "os.utime", "os.chown", "shutil.rmtree", "shutil.copyfile", "shutil.copytree", "shutil.move",
          "shutil.make_archive", "shutil.unpack_archive", "shutil.chown", "os.removexattr", "os.setxattr"}
_SIEMPRE = {"os.system", "os.exec", "os.posix_spawn", "os.spawn", "subprocess.Popen", "os.fork", "os.forkpty",
            "pty.spawn", "ctypes.dlopen", "ctypes.dlsym", "ctypes.cdata", "ctypes.call_function", "os.startfile",
            "webbrowser.open", "socket.bind", "os.kill", "os.killpg", "signal.pthread_kill"}
_IMPORTS_NO = {"ctypes", "_ctypes", "winreg", "_winreg"}


def _real(p):
    try:
        return os.path.normcase(os.path.realpath(os.fsdecode(p)))
    except Exception:
        return None


def _dentro(p, raices):
    r = _real(p)
    if r is None:
        return False
    return any(r == x or r.startswith(x + os.sep) for x in raices)


def _no(motivo):
    raise PermissionError("laboratorio: " + motivo)


def _publica(ip):
    try:
        return ipaddress.ip_address(ip).is_global
    except ValueError:
        return False


def _guardia(ev, args):
    try:
        if ev == "open":
            p, modo, flags = args
            if isinstance(p, int) or str(p) in _NADA:
                return
            escribe = bool(_ESCRIBE & set(str(modo or "")))
            if not escribe and flags:
                escribe = bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC))
            if not _dentro(p, [_LAB] if escribe else _LEER):
                _no(("escribir en " if escribe else "leer ") + str(p) + " no está permitido (solo dentro del laboratorio)")
        elif ev in ("os.listdir", "os.scandir"):
            p = args[0] if args else None
            if p is not None and not isinstance(p, int) and not _dentro(p, _LEER):
                _no("listar " + str(p) + " no está permitido")
        elif ev in _MUTAN:
            for a in args:
                if isinstance(a, (str, bytes, os.PathLike)) and not _dentro(a, [_LAB]):
                    _no("tocar " + str(a) + " no está permitido (solo dentro del laboratorio)")
        elif ev.startswith("sqlite3.connect") and args:
            if not _dentro(args[0], [_LAB]):
                _no("abrir una base de datos fuera del laboratorio no está permitido")
        elif ev in _SIEMPRE:
            _no(ev + " no está permitido")
        elif ev == "import" and args and str(args[0]).split(".")[0] in _IMPORTS_NO:
            raise ImportError("laboratorio: no se permite importar " + str(args[0]))
        elif ev in ("socket.connect", "socket.sendto"):
            if not RED:
                _no("no hay red en este experimento")
            direccion = args[1]
            host = direccion[0] if isinstance(direccion, tuple) else direccion
            if not _publica(host):
                _no("solo se permite conectar a direcciones de internet, no a " + str(host))
        elif ev in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyaddr"):
            if not RED:
                _no("no hay red en este experimento")
    except (PermissionError, ImportError):
        raise
    except Exception:
        return


sys.addaudithook(_guardia)


def _anotar_pico():
    try:
        pico = None
        try:
            import resource
            pico = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / (1024 if sys.platform != "darwin" else 1048576)
        except Exception:
            import psutil
            pico = psutil.Process().memory_info().peak_wset / 1048576
        with open(PICO, "w") as f:
            f.write(str(round(pico, 1)))
    except Exception:
        pass


import atexit
atexit.register(_anotar_pico)
runpy.run_path(DESTINO, run_name="__main__")
'''


# ------------------------------------------------------------------
# Experimentos
# ------------------------------------------------------------------

def _dentro_de(ruta, raiz):
    ruta, raiz = os.path.normcase(os.path.realpath(ruta)), os.path.normcase(os.path.realpath(raiz))
    return ruta == raiz or ruta.startswith(raiz + os.sep)


def ruta_exp(exp):
    return os.path.join(RAIZ, base.slug(exp))


def zona(exp, nombre):
    if nombre not in ZONAS:
        raise ValueError(f"zona desconocida: {nombre}")
    return os.path.join(ruta_exp(exp), nombre)


def existe(exp):
    return os.path.isdir(ruta_exp(exp))


def crear(nombre):
    """Crea un experimento con sus cinco zonas. Devuelve su id (el nombre ya en limpio, único)."""
    os.makedirs(RAIZ, exist_ok=True)
    exp = base.slug(nombre)
    candidato, n = exp, 2
    while existe(candidato):
        candidato, n = f"{exp}_{n}", n + 1
    for z in ZONAS:
        os.makedirs(zona(candidato, z), exist_ok=True)
    comun.guardar(os.path.join(ruta_exp(candidato), "meta.json"),
                  {"nombre": nombre[:120], "creado": comun.ahora_txt(), "dependencias": [], "venv": False})
    base.bitacora("laboratorio", evento="crear", experimento=candidato)
    return candidato


def meta(exp):
    return comun.cargar(os.path.join(ruta_exp(exp), "meta.json"), {})


def _guardar_meta(exp, datos):
    comun.guardar(os.path.join(ruta_exp(exp), "meta.json"), datos)


def listar():
    if not os.path.isdir(RAIZ):
        return []
    return sorted(d for d in os.listdir(RAIZ) if os.path.isdir(os.path.join(RAIZ, d)))


def _ruta_segura(exp, nombre_zona, rel):
    destino = os.path.join(zona(exp, nombre_zona), rel.replace("\\", "/"))
    if os.path.isabs(rel) or ".." in rel.replace("\\", "/").split("/") or not _dentro_de(destino, zona(exp, nombre_zona)):
        raise ValueError(f"ruta no permitida: {rel}")
    return destino


def escribir(exp, rel, texto, nombre_zona="desarrollo"):
    """Nivel 1: escribe un archivo dentro de una zona del experimento."""
    if len(texto.encode("utf-8")) > MAX_BYTES_ARCHIVO:
        raise ValueError("el archivo es demasiado grande para el laboratorio")
    destino = _ruta_segura(exp, nombre_zona, rel)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    return destino


def leer(exp, rel, nombre_zona="desarrollo"):
    with open(_ruta_segura(exp, nombre_zona, rel), "r", encoding="utf-8") as f:
        return f.read()


def revisar_codigo(texto, con_red=False):
    """Revisión estática. (ok, motivo). Es un primer filtro y da pistas para que el modelo corrija;
    el guardia de auditoría vuelve a bloquear al correr."""
    try:
        arbol = ast.parse(texto)
    except SyntaxError as e:
        return False, f"error de sintaxis en la línea {e.lineno} ({e.msg})"
    for n in ast.walk(arbol):
        if isinstance(n, ast.ImportFrom) and (n.module or "").split(".")[0] in ("os", "posix", "nt", "builtins"):
            for a in n.names:
                if a.name in _LLAMADAS_PROHIBIDAS or a.name == "*":
                    return False, f"importa {a.name} de {n.module}, que el laboratorio no permite"
        if isinstance(n, ast.Name) and n.id in ("__builtins__", "builtins"):
            return False, f"usa {n.id}, que el laboratorio no permite"
        if isinstance(n, (ast.Import, ast.ImportFrom)):
            nombres = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
            for m in nombres:
                raiz = m.split(".")[0]
                if raiz in _IMPORTS_PROHIBIDOS:
                    return False, f"importa {m}, que el laboratorio no permite"
                if raiz in _IMPORTS_DE_RED and not con_red:
                    return False, f"importa {m} pero este experimento no tiene red"
        elif isinstance(n, ast.Call):
            f = n.func
            nombre = f.id if isinstance(f, ast.Name) else (f.attr if isinstance(f, ast.Attribute) else "")
            dueno = f.value.id if isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) else ""
            # eval(...) suelta es peligroso; re.compile(...), modelo.eval(), platform.system() no.
            if nombre in ("import_module", "__import__", "find_spec", "spec_from_file_location"):
                return False, f"usa {nombre}(), que el laboratorio no permite (importa con 'import' normal)"
            if nombre in ("getattr", "setattr", "delattr", "globals", "vars") and isinstance(f, ast.Name):
                dinamico = nombre in ("globals", "vars") or len(n.args) < 2 or not (
                    isinstance(n.args[1], ast.Constant) and isinstance(n.args[1].value, str))
                if dinamico and nombre != "vars":
                    return False, f"usa {nombre}() con un nombre armado al vuelo, que el laboratorio no permite"
            if nombre in _LLAMADAS_PROHIBIDAS and (isinstance(f, ast.Name) or dueno in ("os", "posix", "nt", "builtins")):
                return False, f"usa {nombre}(), que el laboratorio no permite"
        elif isinstance(n, ast.Attribute) and n.attr.startswith("__") and n.attr not in (
                "__name__", "__init__", "__file__", "__doc__", "__class__", "__dict__", "__len__", "__str__",
                "__repr__", "__enter__", "__exit__", "__iter__", "__next__", "__eq__", "__hash__"):
            return False, f"usa {n.attr}, que el laboratorio no permite"
    return True, "ok"


# ------------------------------------------------------------------
# Entorno virtual y dependencias (nivel 3)
# ------------------------------------------------------------------

def _python_de(exp):
    for rel in (("venv", "Scripts", "python.exe"), ("venv", "bin", "python")):
        p = os.path.join(ruta_exp(exp), *rel)
        if os.path.exists(p):
            return p
    return sys.executable


def crear_venv(exp):
    """Entorno virtual propio del experimento (sus dependencias nunca van a tu Python). (ok, motivo)."""
    if os.path.exists(os.path.join(ruta_exp(exp), "venv")):
        return True, "ya existía"
    try:
        r = subprocess.run([sys.executable, "-m", "venv", os.path.join(ruta_exp(exp), "venv")],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)[:200]
    if r.returncode != 0:
        return False, ((r.stderr or r.stdout).strip().splitlines() or ["venv falló"])[-1][:200]
    datos = meta(exp)
    datos["venv"] = True
    _guardar_meta(exp, datos)
    return True, "creado"


def instalar_dependencia(exp, paquete, objetivo=None):
    """Nivel 3: instala UN paquete (ya vetado en PyPI, solo ruedas) en el venv del experimento. (ok, motivo)."""
    ok, id_, motivo = permisos.exigir(3, f"instalar «{paquete}» en el laboratorio ({exp})", objetivo=objetivo)
    if not ok:
        return False, motivo
    try:
        from core.nucleo import depredador
        bueno, por_que = depredador._vetar_paquete(paquete)
    except Exception as e:
        return False, f"no pude vetar el paquete ({e})"
    if not bueno:
        return False, f"no instalo «{paquete}»: {por_que}"
    ok, motivo = crear_venv(exp)
    if not ok:
        return False, f"no pude crear el entorno virtual: {motivo}"
    try:
        r = subprocess.run([_python_de(exp), "-m", "pip", "install", "--only-binary", ":all:",
                            "--disable-pip-version-check", "--no-input", paquete],
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=420)
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)[:200]
    if r.returncode != 0:
        cola = [l for l in ((r.stderr or "") + (r.stdout or "")).strip().splitlines() if l.strip()]
        return False, (cola[-1] if cola else "pip falló")[:200]
    datos = meta(exp)
    datos["dependencias"] = sorted(set(datos.get("dependencias", [])) | {paquete})
    _guardar_meta(exp, datos)
    base.bitacora("laboratorio", evento="dependencia", experimento=exp, paquete=paquete)
    return True, "instalada en el entorno virtual del experimento"


def dependencias_de(codigo):
    """Paquetes de PyPI que el código importa y no son de la librería estándar: [(import, paquete)]."""
    try:
        arbol = ast.parse(codigo)
    except SyntaxError:
        return []
    try:
        from core.nucleo import depredador
        mapa = depredador._PAQUETE_DE_IMPORT
    except Exception:
        mapa = {}
    raices = set()
    for n in ast.walk(arbol):
        if isinstance(n, ast.Import):
            raices |= {a.name.split(".")[0] for a in n.names}
        elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
            raices.add(n.module.split(".")[0])
    estandar = getattr(sys, "stdlib_module_names", set())
    return [(r, mapa.get(r, r)) for r in sorted(raices) if r not in estandar and r not in ("core", "__future__")]


# ------------------------------------------------------------------
# Correr
# ------------------------------------------------------------------

def _entorno_limpio(carpeta_tmp):
    entorno = {k: os.environ[k] for k in _ENTORNO_PERMITIDO if k in os.environ}
    entorno.update(TMPDIR=carpeta_tmp, TEMP=carpeta_tmp, TMP=carpeta_tmp, HOME=carpeta_tmp, USERPROFILE=carpeta_tmp,
                   PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    return entorno


def _matar(proceso):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proceso.pid)], capture_output=True, timeout=10)
        else:
            os.killpg(os.getpgid(proceso.pid), signal.SIGKILL)
    except Exception:
        try:
            proceso.kill()
        except Exception:
            pass


def _cola(texto, maximo=MAX_SALIDA):
    texto = texto or ""
    return texto if len(texto) <= maximo else "[…recortado…]\n" + texto[-maximo:]


def _vigilar_memoria(proceso, limite_mb, aviso):
    """Sin 'resource' (Windows): si psutil está, vigila la memoria y mata el proceso si se pasa."""
    try:
        import psutil
    except Exception:
        return
    p = psutil.Process(proceso.pid)
    while proceso.poll() is None:
        try:
            if p.memory_info().rss / 1048576 > limite_mb:
                aviso.append(f"usó más de {limite_mb} MB de memoria")
                _matar(proceso)
                return
        except Exception:
            return
        time.sleep(0.3)


def _comando_docker(carpeta, script_rel, con_red, mb, args=()):
    return ["docker", "run", "--rm", "--network", "bridge" if con_red else "none", "--memory", f"{mb}m", "--cpus", "1",
            "--pids-limit", "64", "--read-only", "--tmpfs", "/tmp:size=64m", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges", "-v", f"{carpeta}:/work", "-w", "/work", "python:3.12-slim",
            "python", "-I", script_rel, *args]


def nivel_aislamiento():
    if base.config("docker"):
        return "docker" if shutil.which("docker") else "docker no disponible"
    return "proceso aislado con guardia de auditoría"


def _preparar_zona(exp, nombre_zona):
    """Copia limpia de desarrollo a la zona (así se prueba lo que hay, no restos de otra corrida)."""
    destino, origen = zona(exp, nombre_zona), zona(exp, "desarrollo")
    for nombre in os.listdir(destino):
        ruta = os.path.join(destino, nombre)
        shutil.rmtree(ruta, ignore_errors=True) if os.path.isdir(ruta) else os.remove(ruta)
    for nombre in os.listdir(origen):
        s = os.path.join(origen, nombre)
        d = os.path.join(destino, nombre)
        shutil.copytree(s, d) if os.path.isdir(s) else shutil.copy2(s, d)
    os.makedirs(os.path.join(destino, "_tmp"), exist_ok=True)
    return destino


def _correr_en_zona(exp, nombre_zona, script_rel, args=(), timeout=30, con_red=False, mb=MB_POR_DEFECTO):
    carpeta = zona(exp, nombre_zona)
    script = _ruta_segura(exp, nombre_zona, script_rel)
    tmp = os.path.join(carpeta, "_tmp")
    os.makedirs(tmp, exist_ok=True)
    pico = os.path.join(tmp, "_pico.txt")
    avisos = []
    inicio = time.time()
    modo = nivel_aislamiento()
    if modo == "docker no disponible":
        return {"ok": False, "salida": "", "errores": "Docker está activado en la configuración pero no está "
                "instalado; no bajo el nivel de aislamiento por mi cuenta.", "segundos": 0, "pico_mb": None,
                "aislamiento": modo, "codigo": -1}
    if modo == "docker":
        cmd, entorno, cwd = _comando_docker(carpeta, script_rel, con_red, mb, args), None, None
    else:
        runner = os.path.join(carpeta, "_runner.py")
        with open(runner, "w", encoding="utf-8") as f:
            f.write(_RUNNER)
        cmd = [_python_de(exp), "-I", runner, carpeta, "1" if con_red else "0", script, str(mb), str(int(timeout)),
               pico, *args]
        entorno, cwd = _entorno_limpio(tmp), carpeta
    try:
        banderas = {"start_new_session": True} if os.name != "nt" else {"creationflags": 0x08000000 | 0x00000200}
        p = subprocess.Popen(cmd, cwd=cwd, env=entorno, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace", **banderas)
    except OSError as e:
        return {"ok": False, "salida": "", "errores": f"no pude lanzar el proceso: {e}", "segundos": 0,
                "pico_mb": None, "aislamiento": modo, "codigo": -1}
    if modo != "docker" and os.name == "nt":
        threading.Thread(target=_vigilar_memoria, args=(p, mb, avisos), daemon=True).start()
    try:
        salida, errores = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _matar(p)
        salida, errores = p.communicate()
        avisos.append(f"se pasó del tiempo ({int(timeout)} s)")
    pico_mb = None
    try:
        with open(pico, "r") as f:
            pico_mb = float(f.read().strip())
    except (OSError, ValueError):
        pass
    resultado = {"ok": p.returncode == 0 and not avisos, "codigo": p.returncode, "salida": _cola(salida),
                 "errores": _cola("\n".join(avisos + ([errores] if errores else []))),
                 "segundos": round(time.time() - inicio, 2), "pico_mb": pico_mb, "aislamiento": modo}
    base.bitacora("laboratorio", evento="correr", experimento=exp, zona=nombre_zona, script=script_rel,
                  ok=resultado["ok"], segundos=resultado["segundos"], con_red=con_red)
    comun.anotar(os.path.join(zona(exp, "evaluacion"), "ejecuciones.jsonl"),
                 {"cuando": comun.ahora_txt(), "script": script_rel, "ok": resultado["ok"],
                  "segundos": resultado["segundos"], "pico_mb": pico_mb, "error": resultado["errores"][-300:]})
    return resultado


def ejecutar(exp, archivo, args=(), timeout=30, con_red=False, objetivo=None):
    """Nivel 2 (y 3 si pide red): corre un archivo de desarrollo en una copia limpia. Devuelve un dict
    {ok, codigo, salida, errores, segundos, pico_mb, aislamiento}."""
    if not existe(exp):
        return {"ok": False, "errores": f"no existe el experimento {exp}", "salida": "", "segundos": 0}
    if con_red:
        ok, _, motivo = permisos.exigir(3, f"dar red al experimento {exp}", objetivo=objetivo)
        if not ok:
            return {"ok": False, "errores": f"no tengo permiso de red: {motivo}", "salida": "", "segundos": 0}
    try:
        codigo = leer(exp, archivo)
    except (OSError, ValueError) as e:
        return {"ok": False, "errores": f"no pude leer {archivo}: {e}", "salida": "", "segundos": 0}
    bueno, motivo = revisar_codigo(codigo, con_red=con_red)
    if not bueno:
        return {"ok": False, "errores": f"la revisión previa lo rechazó: {motivo}", "salida": "", "segundos": 0}
    _preparar_zona(exp, "ejecucion")
    _anotar_experimentos(exp, "ejecución de " + archivo)
    return _correr_en_zona(exp, "ejecucion", archivo, args=args, timeout=timeout, con_red=con_red)


_LANZADOR = '''import importlib, sys
modulo = importlib.import_module(sys.argv[1])
modulo.probar()
print("PRUEBAS_OK")
'''


def probar_habilidad(exp, modulo, timeout=60, objetivo=None):
    """Zona C: corre la función probar() de un módulo con formato de habilidad (ejecutar/probar/PALABRAS/DESCRIPCION).
    Devuelve el dict de siempre; ok solo si imprimió PRUEBAS_OK."""
    if not existe(exp):
        return {"ok": False, "errores": f"no existe el experimento {exp}", "salida": "", "segundos": 0}
    try:
        codigo = leer(exp, modulo + ".py")
    except (OSError, ValueError) as e:
        return {"ok": False, "errores": f"no pude leer {modulo}.py: {e}", "salida": "", "segundos": 0}
    bueno, motivo = revisar_codigo(codigo)
    if not bueno:
        return {"ok": False, "errores": f"la revisión previa lo rechazó: {motivo}", "salida": "", "segundos": 0}
    _preparar_zona(exp, "pruebas")
    escribir(exp, "_lanzador.py", _LANZADOR, "pruebas")
    _anotar_experimentos(exp, "pruebas de " + modulo)
    r = _correr_en_zona(exp, "pruebas", "_lanzador.py", args=(modulo,), timeout=timeout)
    r["ok"] = bool(r["ok"] and "PRUEBAS_OK" in r["salida"])
    if not r["ok"] and not r["errores"]:
        r["errores"] = "probar() no llegó al final"
    return r


def _anotar_experimentos(exp, que):
    """La primera vez que se corre algo, la categoría «experimentos» de la memoria se vuelve necesaria."""
    try:
        from core.protocolo import memoria
        memoria.guardar("experimentos", f"{exp}: {que}", f"El experimento {exp} corrió «{que}» en el laboratorio.",
                        entorno="experimentos")
    except Exception:
        pass


# ------------------------------------------------------------------
# Evaluar y preparar la consolidación (zonas D y E)
# ------------------------------------------------------------------

def evaluar(exp):
    """Zona D: resumen de lo que pasó en el experimento y los riesgos que se ven. Guarda informe.json."""
    corridas = comun.leer_bitacora(os.path.join(zona(exp, "evaluacion"), "ejecuciones.jsonl"))
    riesgos, veredicto = [], "limpio"
    dev = zona(exp, "desarrollo")
    for nombre in sorted(os.listdir(dev)):
        if not nombre.endswith(".py"):
            continue
        codigo = leer(exp, nombre)
        for raiz, paquete in dependencias_de(codigo):
            riesgos.append(f"{nombre}: usa la librería externa «{paquete}»")
        try:
            arbol = ast.parse(codigo)
        except SyntaxError:
            riesgos.append(f"{nombre}: no compila")
            continue
        for n in ast.walk(arbol):
            if isinstance(n, (ast.Import, ast.ImportFrom)):
                nombres = [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module or ""]
                if any(m.split(".")[0] in _IMPORTS_DE_RED for m in nombres):
                    riesgos.append(f"{nombre}: usa red")
            elif isinstance(n, ast.Call) and getattr(n.func, "id", "") == "open":
                riesgos.append(f"{nombre}: abre archivos")
    try:
        from core.nucleo import cuarentena
        revision = cuarentena.escanear(dev, usar_defender=False)
        veredicto = revision.get("veredicto", "limpio")
        riesgos += [f"escáner: {h[2]}" for h in revision.get("hallazgos", [])[:5]]
    except Exception:
        veredicto = "no se pudo escanear"
    informe = {"experimento": exp, "evaluado": comun.ahora_txt(), "corridas": len(corridas),
               "correctas": sum(1 for c in corridas if c.get("ok")),
               "segundos_total": round(sum(c.get("segundos") or 0 for c in corridas), 2),
               "pico_mb": max([c.get("pico_mb") or 0 for c in corridas] or [0]),
               "veredicto_escaner": veredicto, "riesgos": sorted(set(riesgos)),
               "aislamiento": nivel_aislamiento()}
    comun.guardar(os.path.join(zona(exp, "evaluacion"), "informe.json"), informe)
    return informe


def paquete_para_consolidar(exp, modulo, pruebas_ok):
    """Zona E: lo que se le presenta a una persona para aprobar: código, permisos, dependencias, pruebas y riesgos."""
    codigo = leer(exp, modulo + ".py")
    try:
        from core.nucleo import depredador
        permisos_habilidad = list(depredador._permisos_de(codigo))
    except Exception:
        permisos_habilidad = []
    informe = evaluar(exp)
    paquete = {"experimento": exp, "modulo": modulo, "codigo": codigo, "permisos": permisos_habilidad,
               "dependencias": [p for _, p in dependencias_de(codigo)], "pruebas_ok": bool(pruebas_ok),
               "informe": informe, "preparado": comun.ahora_txt()}
    comun.guardar(os.path.join(zona(exp, "consolidacion"), modulo + ".paquete.json"), paquete)
    return paquete


# ------------------------------------------------------------------
# Limpiar y reconstruir
# ------------------------------------------------------------------

def eliminar(exp):
    ruta = ruta_exp(exp)
    if not os.path.isdir(ruta) or not _dentro_de(ruta, RAIZ) or os.path.realpath(ruta) == os.path.realpath(RAIZ):
        return False
    shutil.rmtree(ruta, ignore_errors=True)
    base.bitacora("laboratorio", evento="eliminar", experimento=exp)
    return True


def reconstruir():
    """Borra TODO el laboratorio y lo deja vacío y listo. No toca nada de Arché."""
    shutil.rmtree(RAIZ, ignore_errors=True)
    os.makedirs(RAIZ, exist_ok=True)
    base.bitacora("laboratorio", evento="reconstruir")


def limpiar_antiguos(dias=14):
    """Borra experimentos con más de N días sin tocarse. Devuelve cuántos."""
    limite, borrados = time.time() - dias * 86400, 0
    for exp in listar():
        if os.path.getmtime(ruta_exp(exp)) < limite and eliminar(exp):
            borrados += 1
    return borrados


def texto_estado():
    exps = listar()
    ais = nivel_aislamiento()
    return (f"Laboratorio: {len(exps)} experimento(s). Aislamiento: {ais}. "
            + (("Últimos: " + ", ".join(exps[-5:]) + ".") if exps else "Está vacío."))
