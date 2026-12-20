"""
ojos.py
-------
Ubicacion: Arche/core/vision/ojos.py

Lo que Arché ve de tu pantalla. Solo LEE: aquí no hay nada que haga clic ni escriba.

  * ventana_activa()   -> la ventana que tienes delante (hwnd, título, programa, posición).
  * leer(ventana)      -> su contenido con la Automatización de la interfaz de Windows (UI Automation):
                          campos y su texto, botones, textos visibles. Así Arché sabe QUÉ es cada cosa
                          (no adivina por píxeles) y nota si hay un campo de contraseña.
  * capturar(ventana)  -> una foto SOLO de esa ventana, en memoria (PNG en bytes). Nunca se guarda en disco.

Si algo falla (otra versión de Windows, una ventana de administrador...), devuelve None y Arché sigue igual.
"""

import ctypes
import io
import os
import threading
import time
from ctypes import wintypes

try:
    import psutil
except ImportError:          # pragma: no cover
    psutil = None

# Tipos de control de UI Automation (UIA_*ControlTypeId)
_TIPOS = {
    50000: "botón", 50002: "casilla", 50003: "lista desplegable", 50004: "campo", 50005: "enlace",
    50007: "elemento de lista", 50011: "menú", 50013: "opción", 50019: "pestaña", 50020: "texto",
    50030: "documento", 50037: "título",
}
_CON_VALOR = {50004, 50003, 50030}      # campos, listas desplegables y documentos: se lee su texto escrito
_UIA_VALOR = 30045                       # UIA_ValueValuePropertyId

MAX_ELEMENTOS = 800        # no recorrer ventanas gigantes enteras
MAX_PROFUNDIDAD = 40       # las páginas web y apps Electron tienen el contenido muy adentro
TIEMPO_MAX = 4.0           # segundos máximo para leer una ventana
MAX_TEXTO = 3000           # caracteres que llegan al modelo

_local = threading.local()


# ------------------------------------------------------------------
# Ventana activa
# ------------------------------------------------------------------

def _u32():
    return ctypes.windll.user32


def _proceso(pid):
    if psutil is None:
        return ""
    try:
        return psutil.Process(pid).name()
    except Exception:
        return ""


def pids_propios():
    """Arché y sus padres (python -> consola -> terminal): sus ventanas no se miran."""
    pids = {os.getpid()}
    if psutil is not None:
        try:
            pids |= {p.pid for p in psutil.Process().parents()}
        except Exception:
            pass
    return pids


def ventana_activa():
    """dict(hwnd, titulo, proceso, pid, rect) o None."""
    if os.name != "nt":
        return None
    try:
        u = _u32()
        hwnd = u.GetForegroundWindow()
        if not hwnd or not u.IsWindowVisible(hwnd) or u.IsIconic(hwnd):
            return None
        largo = u.GetWindowTextLengthW(hwnd)
        buf = ctypes.create_unicode_buffer(largo + 1)
        u.GetWindowTextW(hwnd, buf, largo + 1)
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        r = wintypes.RECT()
        u.GetWindowRect(hwnd, ctypes.byref(r))
        return {"hwnd": int(hwnd), "titulo": buf.value.strip(), "pid": int(pid.value),
                "proceso": _proceso(pid.value), "rect": (r.left, r.top, r.right, r.bottom)}
    except Exception:
        return None


# ------------------------------------------------------------------
# Leer el contenido (UI Automation)
# ------------------------------------------------------------------

def _uia():
    """Un objeto UI Automation por hilo (COM se inicializa en cada hilo que lo use)."""
    if getattr(_local, "uia", None) is None:
        import comtypes
        import comtypes.client
        try:
            comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
        except OSError:
            pass                       # el hilo ya tenía COM
        comtypes.client.GetModule("UIAutomationCore.dll")
        from comtypes.gen.UIAutomationClient import CUIAutomation, IUIAutomation
        _local.uia = comtypes.client.CreateObject(CUIAutomation, interface=IUIAutomation)
    return _local.uia


def _texto(valor, maximo=160):
    t = " ".join(str(valor or "").split())
    return t if len(t) <= maximo else t[:maximo] + "…"


def leer(ventana):
    """
    Devuelve dict:
      titulo, proceso, enfocado (el campo donde estás escribiendo, si hay),
      elementos: [{"tipo", "nombre", "valor"}], hay_password (bool)
    o None si no se pudo leer.
    """
    if not ventana:
        return None
    try:
        uia = _uia()
        raiz = uia.ElementFromHandle(ventana["hwnd"])
        caminante = uia.ControlViewWalker
    except Exception:
        return None

    elementos, vistos, hay_password = [], set(), False
    limite = time.time() + TIEMPO_MAX
    pendientes = [(raiz, 0)]
    contados = 0
    while pendientes and contados < MAX_ELEMENTOS and time.time() < limite:
        el, nivel = pendientes.pop(0)
        contados += 1
        try:
            if el.CurrentIsPassword:
                hay_password = True
                continue
            if el.CurrentIsOffscreen and nivel > 0:
                continue
            tipo = el.CurrentControlType
            nombre = _texto(el.CurrentName)
            valor = ""
            if tipo in _CON_VALOR:
                try:
                    valor = _texto(el.GetCurrentPropertyValue(_UIA_VALOR), 400)
                except Exception:
                    valor = ""
            if tipo in _TIPOS and (nombre or valor):
                clave = (tipo, nombre, valor)
                if clave not in vistos:
                    vistos.add(clave)
                    elementos.append({"tipo": _TIPOS[tipo], "nombre": nombre, "valor": valor})
        except Exception:
            continue
        if nivel < MAX_PROFUNDIDAD:
            try:
                hijo = caminante.GetFirstChildElement(el)
                while hijo:
                    pendientes.append((hijo, nivel + 1))
                    hijo = caminante.GetNextSiblingElement(hijo)
            except Exception:
                pass

    enfocado = None
    try:
        f = uia.GetFocusedElement()
        if f and f.CurrentProcessId == ventana["pid"]:
            if f.CurrentIsPassword:
                hay_password = True
            else:
                tipo = f.CurrentControlType
                valor = ""
                if tipo in _CON_VALOR:
                    try:
                        valor = _texto(f.GetCurrentPropertyValue(_UIA_VALOR), 400)
                    except Exception:
                        pass
                enfocado = {"tipo": _TIPOS.get(tipo, "elemento"), "nombre": _texto(f.CurrentName), "valor": valor}
    except Exception:
        pass

    return {"titulo": ventana.get("titulo", ""), "proceso": ventana.get("proceso", ""),
            "enfocado": enfocado, "elementos": elementos, "hay_password": hay_password}


def resumen(lectura):
    """Texto compacto de lo leído (lo que se le pasa al modelo)."""
    if not lectura:
        return ""
    lineas = [f"Programa: {lectura.get('proceso', '')}", f"Ventana: {lectura.get('titulo', '')}"]
    f = lectura.get("enfocado")
    if f:
        lineas.append(f"Estás escribiendo en: {f['tipo']} «{f['nombre']}»" + (f" (tiene: {f['valor']})" if f["valor"] else " (vacío)"))
    for e in lectura.get("elementos", []):
        if e["tipo"] in ("campo", "lista desplegable"):
            lineas.append(f"- {e['tipo']} «{e['nombre']}»: " + (e["valor"] or "(vacío)"))
        elif e["tipo"] == "documento" and e["valor"]:
            lineas.append(f"- documento: {e['valor']}")
        else:
            lineas.append(f"- {e['tipo']}: {e['nombre']}")
    texto = "\n".join(lineas)
    return texto if len(texto) <= MAX_TEXTO else texto[:MAX_TEXTO] + "\n…"


# ------------------------------------------------------------------
# Foto de la ventana (solo si activas «ojos con imagen»)
# ------------------------------------------------------------------

def capturar(ventana, lado_max=1280):
    """PNG (bytes) de la ventana, achicado a lado_max. Solo en memoria. None si falla."""
    if not ventana:
        return None
    try:
        from PIL import ImageGrab
        izq, arr, der, aba = ventana["rect"]
        if der - izq < 50 or aba - arr < 50:
            return None
        img = ImageGrab.grab(bbox=(izq, arr, der, aba), all_screens=True)
        img.thumbnail((lado_max, lado_max))
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    except Exception:
        return None
