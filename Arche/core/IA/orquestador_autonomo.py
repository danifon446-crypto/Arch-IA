"""
orquestador_autonomo.py
-------------------------
Ubicación: Arche/core/IA/orquestador_autonomo.py

Motor de Autonomía de Arché:
Modifica archivos directamente usando la API de Ollama, respaldado por 
un sistema de backups preventivos y Smoke Tests (AST) con auto-rollback.


REGLAS DE REPARACIÓN:
1. Si falta una función o variable (NameError), DEBES definir la función directamente en el archivo fallido.
2. NO agregues sentencias 'import' hacia funciones que no existan previamente en otros módulos.
3. Genera código Python válido en UTF-8 puro, sin usar caracteres especiales o acentos en cadenas de texto si no es necesario.


Motor de auto-reparación de Arché. Se dispara cuando algo falla en
tiempo de ejecución (ver autodiagnostico.py) y trata de arreglarlo
solo -- pero SIEMPRE pidiendo tu aprobación antes de tocar un archivo
real, en lenguaje natural, y dándote la posibilidad de sugerir un
ajuste antes de que se aplique.

REESCRITO por completo respecto a la version anterior. La version
vieja tenia dos problemas graves de seguridad:
  1. Reescribia el archivo ENTERO pidiendole a Ollama el contenido
     completo modificado -- el mismo enfoque de alto riesgo que se
     evito deliberadamente en todo el resto del sistema (un modelo
     chico puede truncar, resumir de mas, o alucinar partes que no
     tocaste).
  2. Aplicaba el cambio directo al archivo real, SIN pedir ninguna
     aprobacion -- rompia la regla de seguridad mas importante de
     todo el proyecto.

Ahora reutiliza el MISMO pipeline validado que usa el resto de Arche
(proponer_cambio_codigo.py: fragmentos chicos, sin alucinaciones, sin
confundir tipos, ejecucion real cuando es posible) y el MISMO paso de
aplicacion segura que usa revisar_cambios_codigo.py (backup + smoke
test + log inmutable) -- nada de codigo duplicado ni caminos nuevos
sin las mismas protecciones.
"""

import json
import os
import re
import secrets
import sys
import threading
import time
import unicodedata
from pathlib import Path

_RAIZ_APP = Path(__file__).resolve().parents[2]
if str(_RAIZ_APP) not in sys.path:
    sys.path.insert(0, str(_RAIZ_APP))

from core.IA.enrutar_cambio import decidir_destino, es_pedido_de_agregado
from core.IA.proponer_cambio_codigo import (
    proponer_cambio_ia, proponer_agregar_funcion_cerca, _extraer_funcion,
    _cargar_pendientes, _guardar_pendientes,
)
from core.IA.revisar_cambios_codigo import aplicar_propuesta, _area_natural, _log_inmutable


# Respuestas que cuentan como "si" o "no". Tienen que ser la respuesta ENTERA: "si, pero cambia X"
# no es un si, es una sugerencia (antes "dale", "ok" o "no gracias" tambien se tomaban como sugerencia
# y se gastaba un reintento generando otro arreglo).
_SI = re.compile(r"^(?:s|si+|sip|dale|ok|okay|okey|va|vale|claro|listo|de una|hazlo|aplicalo|aplica|aprobado|"
                 r"apruebo|adelante|perfecto|correcto|yes)(?:\s+(?:si|dale|hazlo|aplicalo|claro|porfa|por favor|"
                 r"gracias|adelante))*$")
_NO = re.compile(r"^(?:n|no+|nop|nope|nel|para nada|mejor no|ahora no|dejalo|dejalo asi|descartalo|descarta|"
                 r"cancela|cancelar|olvidalo|no lo apliques|no gracias|no toques nada)(?:\s+(?:gracias|mejor))?$")


def _normalizar(respuesta):
    t = unicodedata.normalize("NFD", str(respuesta).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[¿?¡!,.;:]", " ", t).split())


def es_si(respuesta):
    return bool(_SI.match(_normalizar(respuesta)))


def es_no(respuesta):
    return bool(_NO.match(_normalizar(respuesta)))


class OrquestadorAutonomo:
    """
    Intenta reparar un problema por su cuenta, pero SIEMPRE pasa por
    el mismo gate de aprobación que cualquier otro cambio de código
    en Arché -- esto no es una excepción a la regla, es una aplicación
    más de la misma regla.
    """

    def __init__(self, reintentos_max=2):
        self.reintentos_max = reintentos_max

    def _generar_propuesta(self, orden_usuario, sugerencia_extra=None):
        """
        Genera una propuesta de arreglo usando el mismo pipeline
        confiable de siempre (routing + generación aislada/acotada +
        validaciones). Si `sugerencia_extra` viene de vos (una vuelta
        de corrección), se le suma a la instrucción original.
        """
        instruccion = orden_usuario
        if sugerencia_extra:
            instruccion = f"{orden_usuario} Además, quien te pidió esto agregó: {sugerencia_extra}"

        decision = decidir_destino(instruccion)

        if decision["tipo"] == "editar_existente" and decision["funcion"] and es_pedido_de_agregado(instruccion):
            ruta = _RAIZ_APP / decision["archivo"]
            contenido = ruta.read_text(encoding="utf-8") if ruta.exists() else ""
            ancla = _extraer_funcion(contenido, decision["funcion"])
            if ancla:
                return proponer_agregar_funcion_cerca(decision["archivo"], ancla, instruccion, origen="autodiagnostico")

        return proponer_cambio_ia(decision["archivo"], instruccion, origen="autodiagnostico")

    def ejecutar_meta(self, orden_usuario: str, por_correo=None):
        """
        Genera una propuesta de arreglo y la lleva por un ciclo de
        aprobación EN LENGUAJE NATURAL: podés aprobarla, descartarla,
        o escribir una sugerencia de qué cambiar -- en ese caso se
        regenera con tu sugerencia sumada, hasta reintentos_max veces.

        Devuelve True si el arreglo quedó aplicado, False si no, y None si la
        propuesta se te mandó por correo y queda esperando tu respuesta.

        `por_correo`: True = pedir la aprobacion por correo; False = aqui, en la
        consola; None = decide solo (por correo si no estas en el PC o si esto
        corre en un hilo de fondo, donde nadie contestaria un input()).
        """
        if por_correo is None:
            por_correo = conviene_correo()
        if por_correo:
            return None if pedir_aprobacion_por_correo(orden_usuario, self) else False

        propuesta, error = self._generar_propuesta(orden_usuario)

        if error:
            print(f"\nArché: Intenté armar un arreglo, pero no lo logré: {error}")
            return False

        intentos_usados = 1
        while True:
            area = _area_natural(propuesta["archivo"])
            print(f"\nArché: Tuve un problema en {area}. Esto es lo que se me ocurre para arreglarlo:")
            print(f"       {propuesta['que'].split('según:', 1)[-1].strip()}")
            if propuesta.get("por_que"):
                print(f"       {propuesta['por_que']}")

            respuesta = input(
                "\nArché: ¿Lo aplico? Decime 's' para aprobar, 'n' para descartar, "
                "o contame directamente qué te gustaría que ajuste.\nTú: "
            ).strip()

            if not respuesta:
                continue                      # Enter sin nada: vuelve a preguntar, no gasta un reintento

            if es_si(respuesta):
                aplicado = aplicar_propuesta(propuesta)
                if aplicado:
                    print(f"\nArché: Listo, ya quedó aplicado en {area}.")
                else:
                    print(f"\nArché: Lo intenté pero no pasó una verificación final, así que no quedó aplicado -- no se rompió nada, se restauró solo.")
                return aplicado

            if es_no(respuesta):
                pendientes = _cargar_pendientes()
                for p in pendientes:
                    if p["id"] == propuesta["id"]:
                        p["estado"] = "rechazada"
                _guardar_pendientes(pendientes)
                _log_inmutable({"tipo": "cambio_codigo_rechazado", "id": propuesta["id"]})
                print(f"\nArché: Entendido, no toco nada en {area}.")
                return False

            # Cualquier otra cosa se toma como una sugerencia para regenerar
            if intentos_usados >= self.reintentos_max:
                print(f"\nArché: Ya lo intenté un par de veces con tus sugerencias y no logro cerrarlo bien. "
                      f"Mejor lo dejamos así por ahora -- podés pedírmelo de nuevo más adelante, o hacerlo vos con 'escribe en {propuesta['archivo']} : ...'.")
                return False

            print("\nArché: Dale, lo intento de nuevo con eso en cuenta...")
            nueva_propuesta, nuevo_error = self._generar_propuesta(orden_usuario, sugerencia_extra=respuesta)
            intentos_usados += 1

            if nuevo_error:
                print(f"\nArché: No pude regenerarlo con tu sugerencia: {nuevo_error}")
                return False

            # Detección de bucle atascado: si el intento nuevo termina
            # siendo el MISMO buscar/reemplazar que el anterior, el
            # modelo no le hizo caso de verdad a tu corrección (o no
            # supo cómo aplicarla) -- insistir automáticamente hasta
            # agotar los reintentos sería repetir el mismo error a
            # ciegas. Mejor cortar acá y decírtelo, en vez de simular
            # que "lo intentó de nuevo" cuando en los hechos no cambió nada.
            si_no_cambio_nada = (
                nueva_propuesta["buscar"] == propuesta["buscar"]
                and nueva_propuesta["reemplazar"] == propuesta["reemplazar"]
            )
            if si_no_cambio_nada:
                print(f"\nArché: Con tu corrección me salió exactamente el mismo cambio que antes -- "
                      f"parece que no estoy entendiendo bien qué querés que ajuste. Mejor lo dejamos "
                      f"acá; si querés, probá pedírmelo de otra forma o hacelo vos directamente.")
                return False

            propuesta = nueva_propuesta


if __name__ == "__main__":
    if len(sys.argv) > 1:
        meta = " ".join(sys.argv[1:])
        orquestador = OrquestadorAutonomo()
        orquestador.ejecutar_meta(meta)
    else:
        print('Uso: python core/IA/orquestador_autonomo.py "<instrucción>"')

# ------------------------------------------------------------------
# Aprobar por correo
# ------------------------------------------------------------------
# Cada propuesta mandada por correo lleva un CODIGO DE UN SOLO USO (6 caracteres) que caduca.
# Para aprobarla hace falta: venir de tu direccion autorizada + tu codigo secreto de siempre
# (lo comprueba core/correo.py) + este codigo de la propuesta. Un correo viejo o reenviado no
# sirve: el codigo se borra al usarlo y caduca a las VIGENCIA_CORREO horas.

ARCHIVO_APROBACIONES = os.path.join(str(_RAIZ_APP), "Database", "aprobaciones_correo.json")
VIGENCIA_CORREO = 24 * 3600
_lock_aprob = threading.Lock()


def _cargar_aprobaciones():
    try:
        with open(ARCHIVO_APROBACIONES, "r", encoding="utf-8") as f:
            datos = json.load(f)
        return datos if isinstance(datos, dict) else {}
    except Exception:
        return {}


def _guardar_aprobaciones(datos):
    os.makedirs(os.path.dirname(ARCHIVO_APROBACIONES), exist_ok=True)
    tmp = ARCHIVO_APROBACIONES + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ARCHIVO_APROBACIONES)


def _correo():
    try:
        from core import correo
        return correo if correo.configurado() and correo.direccion_del_dueno() else None
    except Exception:
        return None


def conviene_correo():
    """Por correo si esta configurado Y (no estas en el PC o esto no corre en el hilo principal)."""
    if _correo() is None:
        return False
    if threading.current_thread() is not threading.main_thread():
        return True
    try:
        from core import autonomia
        return bool(autonomia._estado.get("ausente"))
    except Exception:
        return False


def _texto_propuesta(propuesta, token):
    area = _area_natural(propuesta["archivo"])
    que = propuesta["que"].split("según:", 1)[-1].strip()
    buscar = (propuesta.get("buscar") or "").strip()
    reemplazar = (propuesta.get("reemplazar") or "").strip()
    cambio = ""
    if buscar or reemplazar:
        corta = lambda t: t if len(t) <= 1500 else t[:1500] + "\n[...]"
        cambio = (f"\n\nEl cambio en {propuesta['archivo']}:\n--- quito ---\n{corta(buscar)}\n"
                  f"--- pongo ---\n{corta(reemplazar)}\n")
    return (f"Tuve un problema en {area}. Esto es lo que se me ocurre para arreglarlo:\n  {que}\n"
            + (f"  {propuesta['por_que']}\n" if propuesta.get("por_que") else "")
            + cambio
            + f"\nResponde a este correo (con tu código de siempre en el asunto) escribiendo en el cuerpo:\n"
              f"  aprobar {token}            -> lo aplico (con respaldo y verificación; si algo falla, lo deshago)\n"
              f"  rechazar {token}           -> no toco nada\n"
              f"  ajustar {token}: <qué cambiar>  -> lo rehago con tu indicación\n"
              f"Este código sirve una sola vez y caduca en {VIGENCIA_CORREO // 3600} horas.")


def _registrar_token(propuesta, orden, intentos):
    token = secrets.token_hex(3).upper()
    with _lock_aprob:
        datos = {t: d for t, d in _cargar_aprobaciones().items() if d.get("expira", 0) > time.time()}
        datos[token] = {"propuesta_id": propuesta["id"], "orden": orden, "intentos": intentos,
                        "buscar": propuesta.get("buscar"), "reemplazar": propuesta.get("reemplazar"),
                        "expira": time.time() + VIGENCIA_CORREO}
        _guardar_aprobaciones(datos)
    return token


def pedir_aprobacion_por_correo(orden_usuario, orquestador=None):
    """Genera el arreglo y te lo manda por correo para que lo apruebes. True si el correo salio."""
    correo = _correo()
    if correo is None:
        return False
    orquestador = orquestador or OrquestadorAutonomo()
    propuesta, error = orquestador._generar_propuesta(orden_usuario)
    if error:
        correo.escribirte("Arché: no pude armar un arreglo",
                          f"Tuve un problema y no logré armar un arreglo: {error}\n\nCuando vuelvas al PC lo vemos.")
        return False
    token = _registrar_token(propuesta, orden_usuario, 1)
    ok = correo.escribirte(f"Arché: ¿apruebo este arreglo? [{token}]", _texto_propuesta(propuesta, token))
    _log_inmutable({"tipo": "cambio_codigo_enviado_por_correo", "id": propuesta["id"], "enviado": bool(ok)})
    if ok:
        print(f"\nArché: Tuve un problema en {_area_natural(propuesta['archivo'])}. Te mandé la propuesta de "
              f"arreglo por correo para que la apruebes.")
    return bool(ok)


def _marcar(propuesta_id, estado):
    pendientes = _cargar_pendientes()
    for p in pendientes:
        if p["id"] == propuesta_id:
            p["estado"] = estado
    _guardar_pendientes(pendientes)


def resolver_por_correo(token, accion, texto="", reintentos_max=2):
    """Lo que respondiste por correo a una propuesta. Devuelve el texto de la respuesta para ti.
    accion: 'aprobar' | 'rechazar' | 'ajustar'."""
    token = str(token or "").strip().upper()
    with _lock_aprob:
        datos = _cargar_aprobaciones()
        entrada = datos.pop(token, None)          # un solo uso: se borra ya, salga como salga
        _guardar_aprobaciones(datos)
    if entrada is None:
        return f"El código {token} no existe o ya se usó. No toqué nada."
    if entrada.get("expira", 0) < time.time():
        return f"El código {token} caducó. No toqué nada; cuando vuelvas al PC lo vemos."
    propuesta = next((p for p in _cargar_pendientes() if p["id"] == entrada["propuesta_id"]), None)
    if propuesta is None or propuesta.get("estado") not in (None, "pendiente"):
        return "Esa propuesta ya no está pendiente (se aplicó, se descartó o se reemplazó). No toqué nada."
    area = _area_natural(propuesta["archivo"])

    if accion == "rechazar":
        _marcar(propuesta["id"], "rechazada")
        _log_inmutable({"tipo": "cambio_codigo_rechazado", "id": propuesta["id"], "via": "correo"})
        return f"Entendido, no toco nada en {area}."

    if accion == "aprobar":
        _log_inmutable({"tipo": "cambio_codigo_aprobado", "id": propuesta["id"], "via": "correo"})
        try:
            aplicado = aplicar_propuesta(propuesta)
        except Exception as e:
            aplicado = False
            print(f"Arché: (no pude aplicar el arreglo aprobado por correo: {e})")
        if aplicado:
            print(f"\nArché: Apliqué el arreglo de {area} que aprobaste por correo.")
            return f"Listo, ya quedó aplicado en {area}."
        return ("Lo intenté pero no pasó la verificación final, así que no quedó aplicado. "
                "No se rompió nada: se restauró solo.")

    # ajustar
    if not texto.strip():
        nuevo = _registrar_token(propuesta, entrada["orden"], entrada.get("intentos", 1))
        return f"No me dijiste qué ajustar. Escríbeme «ajustar {nuevo}: lo que quieres cambiar»."
    if entrada.get("intentos", 1) >= reintentos_max:
        _marcar(propuesta["id"], "rechazada")
        return ("Ya lo intenté un par de veces con tus sugerencias y no logro cerrarlo bien. "
                "Mejor lo vemos cuando vuelvas al PC.")
    nueva, error = OrquestadorAutonomo(reintentos_max)._generar_propuesta(entrada["orden"], sugerencia_extra=texto)
    if error:
        return f"No pude rehacerlo con tu sugerencia: {error}"
    if nueva.get("buscar") == entrada.get("buscar") and nueva.get("reemplazar") == entrada.get("reemplazar"):
        _marcar(nueva["id"], "rechazada")
        return ("Con tu corrección me salió exactamente el mismo cambio que antes; parece que no estoy "
                "entendiendo qué quieres ajustar. Lo vemos en el PC.")
    _marcar(propuesta["id"], "reemplazada")
    nuevo = _registrar_token(nueva, entrada["orden"], entrada.get("intentos", 1) + 1)
    return "Lo rehice con tu indicación.\n\n" + _texto_propuesta(nueva, nuevo)
