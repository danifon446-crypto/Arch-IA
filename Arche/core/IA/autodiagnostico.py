"""
autodiagnostico.py
--------------------
Ubicación: Arche/core/IA/autodiagnostico.py

Decorador para capturar errores no controlados en funciones de Arché
y activar un intento de auto-reparación -- SIEMPRE con tu aprobación
antes de aplicar nada (ver orquestador_autonomo.py).

REESCRITO respecto a la version anterior, que llamaba directo a la
API de Ollama con urllib (duplicando lo que ya hace core/IA/ollamaIA.py)
y activaba el arreglo SIN pedir aprobacion. Ahora:
  - Usa conversar() de ollamaIA.py para la narracion, no una llamada
    HTTP cruda aparte.
  - El arreglo en si pasa por OrquestadorAutonomo, que ya tiene el
    gate de aprobacion incorporado (ver orquestador_autonomo.py).

Ademas, reparar_error() es lo que llama el bucle principal de main.py cuando una
orden falla (ver aplicar_parche_blindaje.py): anota el error y le pasa el arreglo al
orquestador. En la consola te pregunta ahi mismo; si no estas en el PC, o la orden
vino por WhatsApp/correo, la propuesta te llega por correo para aprobarla con su
codigo de un solo uso. Nunca intenta arreglar dos veces seguidas el mismo error
(ESPERA_MISMO_ERROR) ni toca archivos protegidos.
"""

import json
import os
import sys
import threading
import time
import traceback
from functools import wraps
from pathlib import Path

_RAIZ_APP = Path(__file__).resolve().parents[2]
if str(_RAIZ_APP) not in sys.path:
    sys.path.insert(0, str(_RAIZ_APP))

from core.IA.orquestador_autonomo import OrquestadorAutonomo


def _avisar_que_hay_un_problema(archivo: str, tipo_error: str, mensaje_error: str):
    """Le avisa al usuario en lenguaje natural que algo falló, ANTES
    de intentar nada -- para que no se sorprenda con preguntas de
    aprobación sin contexto."""
    print(f"\nArché: Che, me encontré con un problema en {archivo} "
          f"({tipo_error}: {mensaje_error}). Voy a intentar arreglarlo, "
          f"pero te aviso antes de tocar nada.")


def capturar_y_reparar(func):
    """
    Decorador para envolver funciones de Arché. Si la función tira una
    excepción no controlada, arma una descripción del problema y se la
    pasa al orquestador autónomo -- que va a generar una propuesta de
    arreglo y pedirte aprobación en lenguaje natural antes de aplicar
    nada (podés aprobar, rechazar, o sugerir un ajuste).
    """
    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except Exception as e:
            tb = traceback.extract_tb(e.__traceback__)
            ultimo_marco = tb[-1]
            archivo_fallido = Path(ultimo_marco.filename).name
            linea_error = ultimo_marco.lineno
            tipo_error = type(e).__name__
            mensaje_error = str(e)

            _avisar_que_hay_un_problema(archivo_fallido, tipo_error, mensaje_error)

            meta_autonoma = (
                f"En el archivo {archivo_fallido}, línea {linea_error}, "
                f"pasó este error: {tipo_error}: {mensaje_error}. "
                f"Corregilo para que vuelva a funcionar bien."
            )

            orquestador = OrquestadorAutonomo()
            exito = orquestador.ejecutar_meta(meta_autonoma)

            if exito is None:
                pass   # se te mandó por correo: tu respuesta llega por ahí (core/correo.py)
            elif not exito:
                print(f"\nArché: Por ahora quedó sin resolver, avisame si querés que lo intentemos de otra forma.")

            return None
    return wrapper


if __name__ == "__main__":
    @capturar_y_reparar
    def _funcion_de_prueba():
        return variable_que_no_existe + 10  # NameError intencional, para probar el flujo

    print("Probando el módulo de autodiagnóstico...")
    _funcion_de_prueba()

# ------------------------------------------------------------------
# Lo que usa el bucle principal de main.py cuando una orden falla
# ------------------------------------------------------------------

ARCHIVO_INTENTOS = os.path.join(str(_RAIZ_APP), "Database", "autorreparacion_intentos.json")
ESPERA_MISMO_ERROR = 12 * 3600     # no vuelve a proponer arreglo para el mismo error antes de esto
_lock = threading.Lock()


def _ya_lo_intente(firma):
    """True si ya se propuso arreglo para este error hace poco; si no, lo anota ahora."""
    with _lock:
        try:
            with open(ARCHIVO_INTENTOS, "r", encoding="utf-8") as f:
                intentos = json.load(f)
            if not isinstance(intentos, dict):
                intentos = {}
        except Exception:
            intentos = {}
        ahora = time.time()
        if ahora - float(intentos.get(firma, 0) or 0) < ESPERA_MISMO_ERROR:
            return True
        intentos = {k: v for k, v in intentos.items() if ahora - float(v or 0) < 7 * 24 * 3600}
        intentos[firma] = ahora
        try:
            os.makedirs(os.path.dirname(ARCHIVO_INTENTOS), exist_ok=True)
            tmp = ARCHIVO_INTENTOS + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(intentos, f, indent=2)
            os.replace(tmp, ARCHIVO_INTENTOS)
        except OSError:
            pass
        return False


def _canal():
    try:
        from core import canales
        return canales.canal_actual()
    except Exception:
        return "consola"


def reparar_error(exc, frase="", registro=None):
    """Una orden fallo en el bucle principal. Devuelve que paso (util para probar):
    'fuera' (el error no es del codigo de Arché), 'protegido', 'repetido', 'espera_pc',
    'aplicado', 'no_aplicado', 'correo' o 'error'. Nunca lanza."""
    try:
        if registro is None:
            from core.IA import registro_errores
            registro = registro_errores.registrar(exc, frase=frase, origen="comando")
        if not registro:
            return "fuera"
        rel = registro.get("archivo") or "?"
        from core.IA import registro_errores
        if registro_errores._es_protegido(rel):
            print(f"Arché: El fallo está en {rel}, que es de los archivos que no toco sola. "
                  "Lo dejé anotado ('errores registrados' para verlo).")
            return "protegido"
        if _ya_lo_intente(registro.get("firma") or f"{rel}:{registro.get('linea')}"):
            print("Arché: Ya te propuse un arreglo para este mismo error hace poco, así que no insisto.")
            return "repetido"
        from core.IA import orquestador_autonomo
        por_correo = None if _canal() == "consola" else True
        if por_correo and orquestador_autonomo._correo() is None:
            print("Arché: Lo intento arreglar cuando estés en el PC: por aquí no apruebo cambios de código.")
            return "espera_pc"
        meta = (f"En el archivo {rel}, línea {registro.get('linea')}, pasó este error: "
                f"{registro.get('tipo', type(exc).__name__)}: {registro.get('mensaje', str(exc))}. "
                + (f"Pasó al pedir: «{frase}». " if frase else "")
                + "Corregilo para que vuelva a funcionar bien.")
        if por_correo is None:
            print("Arché: Voy a intentar arreglarlo; te pregunto antes de tocar nada.")
        exito = OrquestadorAutonomo().ejecutar_meta(meta, por_correo=por_correo)
        return {True: "aplicado", False: "no_aplicado", None: "correo"}.get(exito, "no_aplicado")
    except Exception as e:
        try:
            print(f"Arché: (no pude intentar repararlo: {type(e).__name__}: {e})")
        except Exception:
            pass
        return "error"
