"""
sugeridor.py
------------
Ubicacion: Arche/core/vision/sugeridor.py

Con lo que leyeron los ojos, decide si hay ALGO ÚTIL que decirte. Casi siempre la respuesta es «no»:
una sugerencia solo sale si es concreta (un error que se arregla así, un campo que te falta, un atajo
para lo que estás haciendo a mano...). Nunca describe tu pantalla ni da consejos genéricos.

Piensa SOLO con Ollama en este PC (no usa la nube): lo de tu pantalla no sale de aquí.
  * sin imagen: el modelo juez de la evolución (qwen2.5:3b si lo tienes; si no, arche-lora).
  * con imagen («ojos con imagen»): un modelo de visión de Ollama (por defecto qwen2.5vl:3b).
"""

import base64
import threading

from core.nucleo import comun
from core.vision import ojos, privacidad

TIEMPO_MODELO = 60          # segundos máximo esperando al modelo
MIN_LARGO, MAX_LARGO = 12, 320

SISTEMA = (
    "Eres Arché, el asistente de {nombre}. Estás mirando la ventana que {nombre} tiene abierta en su PC. "
    "Tu trabajo es SOLO sugerir, nunca haces nada por tu cuenta. "
    "Responde SIEMPRE con un JSON así: {{\"util\": true o false, \"sugerencia\": \"...\"}}.\n"
    "Pon util=true SOLO si tienes algo concreto y valioso para ESTA pantalla, por ejemplo:\n"
    "• un error visible y cómo arreglarlo;\n"
    "• un campo obligatorio vacío o un dato que parece mal escrito;\n"
    "• un atajo o una forma más rápida de lo que está haciendo;\n"
    "• algo que Arché podría hacer por él (dilo como pregunta: «¿quieres que…?»).\n"
    "Si no hay nada así, responde {{\"util\": false, \"sugerencia\": \"\"}}. Eso es lo normal.\n"
    "Reglas: en español, máximo 2 frases cortas, háblale de tú. No describas la pantalla. "
    "No des consejos genéricos (descansar, guardar a menudo, etc.). "
    "Nunca pidas ni menciones contraseñas, tarjetas ni datos de pago."
)

_GENERICAS = ("parece que estas", "veo que estas", "estas usando", "recuerda guardar", "toma un descanso",
              "no olvides guardar", "en la pantalla hay", "la ventana muestra")


def _preguntar(prompt, sistema, imagen=None, modelo_vision=None):
    """Texto del modelo local ('' si no respondió a tiempo)."""
    if imagen is None:
        try:
            from core import evolucion
            return evolucion._llm(prompt, sistema=sistema, temperatura=0.2, max_tokens=200, juez=True) or ""
        except Exception:
            return ""
    resultado = {}

    def _llamar():
        try:
            import ollama
            r = ollama.chat(model=modelo_vision, keep_alive="5m",
                            options={"temperature": 0.2, "num_predict": 200},
                            messages=[{"role": "system", "content": sistema},
                                      {"role": "user", "content": prompt,
                                       "images": [base64.b64encode(imagen).decode("ascii")]}])
            resultado["texto"] = (r.get("message") or {}).get("content", "") if isinstance(r, dict) \
                else r.message.content
        except Exception as e:          # noqa: BLE001
            resultado["error"] = e
    hilo = threading.Thread(target=_llamar, name="arche-ojos-modelo", daemon=True)
    hilo.start()
    hilo.join(TIEMPO_MODELO)
    return resultado.get("texto", "") or ""


def limpiar(respuesta, recientes=()):
    """La sugerencia final (texto) o None si no vale la pena."""
    datos = comun.json_de(respuesta)
    if not isinstance(datos, dict) or not datos.get("util"):
        return None
    texto = comun.sin_markdown(str(datos.get("sugerencia") or "")).strip().strip('"')
    if not (MIN_LARGO <= len(texto) <= MAX_LARGO):
        return None
    n = comun.norm(texto)
    if any(g in n for g in _GENERICAS):
        return None
    if any(p in n for p in ("contrasena", "password", "tarjeta", "cvv")):
        return None
    if any(comun.parecido(texto, r) >= 0.6 for r in recientes):
        return None
    return texto


def sugerir(lectura, imagen=None, modelo_vision=None, recientes=(), extra=""):
    """Sugerencia (texto) para lo que se ve, o None."""
    contenido = privacidad.tapar(ojos.resumen(lectura))
    if not contenido.strip():
        return None
    prompt = ("Esto es lo que hay en la ventana:\n" + contenido +
              ("\n\n" + extra if extra else "") +
              "\n\nResponde solo con el JSON.")
    sistema = SISTEMA.format(nombre=comun.nombre_usuario())
    return limpiar(_preguntar(prompt, sistema, imagen, modelo_vision), recientes)
