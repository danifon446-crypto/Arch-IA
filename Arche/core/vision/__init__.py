"""
core/vision  —  LOS OJOS DE ARCHÉ (modo: solo sugerir)
=======================================================

Arché mira la ventana que tienes delante y, si tiene algo concreto y útil, te lo sugiere
(globo del avatar + notificación de Windows). NUNCA hace clic ni escribe nada: solo sugiere.

  * ojos.py        -> lee la ventana activa (UI Automation) y, si lo pides, le saca una foto en memoria.
  * privacidad.py  -> dónde no mira (contraseñas, bancos, pagos, modo privado...) y qué tapa.
  * sugeridor.py   -> le pregunta a Ollama EN ESTE PC si hay algo útil que decir (casi siempre no).
  * observador.py  -> el hilo que mira de a ratos, con esperas y límites para no molestarte.

Lo de tu pantalla no sale de tu PC: no usa la nube, ni Telegram, ni WhatsApp, ni el correo.
"""

import os
import threading
import time

from core.nucleo import comun
from core.vision import ojos, privacidad, sugeridor
from core.vision.observador import Observador, TeclaPausa

AYUDA = """Los ojos de Arché (solo sugerir: miro la ventana que tienes delante y, si hay algo útil, te lo digo;
nunca hago clic ni escribo nada). Lo que veo se piensa en tu PC, no sale a internet.

  activa los ojos / mira mi pantalla          · apaga los ojos / deja de mirar mi pantalla
  pausa los ojos (30 min)                      · reanuda los ojos          · Ctrl+Alt+A: pausa / reanuda al instante
  qué ves                                      · miro ahora la ventana que tengas delante (tienes 4 segundos para ir a ella)
  no me sugieras eso                           · dejo de sugerirte en el programa de la última sugerencia
  vuelve a sugerirme en <programa>             · lo quito de los silenciados
  no mires <programa>                          · ese programa queda ciego para mí
  buena sugerencia / mala sugerencia           · así aprendo qué te sirve
  ojos con imagen / ojos sin imagen            · además del texto, miro una foto de la ventana (necesita: ollama pull qwen2.5vl:3b)
  estado de los ojos                           · qué estoy haciendo y por qué callé la última vez

Nunca miro: gestores de contraseñas, inicio de sesión, bancos, pagos, ventanas privadas, ni campos de contraseña."""

CONFIG_DEFECTO = {
    "activo": False,
    "intervalo": 4,              # segundos entre miradas
    "permanencia": 8,            # segundos que llevas en una ventana antes de pensar en ella
    "repensar": 1800,            # la misma ventana no se vuelve a pensar antes de 30 min
    "espera_por_app": 300,       # 5 min entre sugerencias en el mismo programa
    "max_por_hora": 6,
    "usar_imagen": False,
    "modelo_vision": "qwen2.5vl:3b",
    "apps_silenciadas": [],
    "apps_ciegas": [],
}

_estado = {"obs": None, "tecla": None, "ultima": None, "lock": threading.RLock()}


# ------------------------------------------------------------------
# Configuración (Database/vision/config.json)
# ------------------------------------------------------------------

def _carpeta():
    from core import rutas
    c = os.path.join(rutas.DATABASE, "vision")
    os.makedirs(c, exist_ok=True)
    return c


def config():
    datos = comun.cargar(os.path.join(_carpeta(), "config.json"), {})
    return {**CONFIG_DEFECTO, **datos}


def fijar(clave, valor):
    with _estado["lock"]:
        datos = comun.cargar(os.path.join(_carpeta(), "config.json"), {})
        datos[clave] = valor
        comun.guardar(os.path.join(_carpeta(), "config.json"), datos)


def _bitacora(registro):
    comun.anotar(os.path.join(_carpeta(), "sugerencias.jsonl"), {"cuando": comun.ahora_txt(), **registro})


# ------------------------------------------------------------------
# Anunciar: SOLO en este PC (consola, globo del avatar, notificación de Windows)
# ------------------------------------------------------------------

def _anunciar(texto, lectura):
    app = privacidad.nombre_app((lectura or {}).get("proceso"))
    _estado["ultima"] = {"texto": texto, "app": app, "cuando": time.time()}
    _bitacora({"app": app, "texto": texto})
    print(f"\nArché (sugerencia en {app}): {texto}")
    try:
        comun._ultimo_globo.update(texto=texto, cuando=time.time(), nivel="info")
    except Exception:
        pass
    if os.environ.get("ARCHE_FONDO") != "1":
        try:
            from core import presencia
            presencia.notificar("Arché te sugiere", texto)
        except Exception:
            pass


# ------------------------------------------------------------------
# Arranque y parada
# ------------------------------------------------------------------

def _observador():
    if _estado["obs"] is None:
        _estado["obs"] = Observador(config, _anunciar)
    return _estado["obs"]


def _alternar_pausa():
    obs = _observador()
    if obs.pausado():
        obs.reanudar()
        print("\nArché: Vuelvo a mirar tu pantalla.")
    else:
        obs.pausar(30 * 60)
        print("\nArché: Ojos en pausa 30 minutos (Ctrl+Alt+A para reanudar).")


def _encender():
    if os.name != "nt":
        return False
    _observador().iniciar()
    if _estado["tecla"] is None:
        _estado["tecla"] = TeclaPausa(_alternar_pausa)
        _estado["tecla"].iniciar()
    return True


def iniciar():
    """Al abrir Arché: si los ojos quedaron encendidos la última vez, vuelven a mirar."""
    try:
        if config().get("activo"):
            _encender()
    except Exception:
        pass


def detener_todo():
    for clave in ("obs", "tecla"):
        try:
            if _estado[clave] is not None:
                _estado[clave].detener()
        except Exception:
            pass
    _estado["tecla"] = None


# ------------------------------------------------------------------
# «qué ves»: una mirada a pedido
# ------------------------------------------------------------------

def _mirar_ahora(espera=4):
    time.sleep(espera)
    v = ojos.ventana_activa()
    if not v or v.get("pid") in ojos.pids_propios():
        comun.msg("No vi otra ventana delante: dime «qué ves» y cambia a la ventana en los 4 segundos.", voz=False)
        return
    cfg = config()
    motivo = privacidad.debe_ignorar(v.get("proceso"), v.get("titulo"), extra_apps=cfg["apps_ciegas"])
    lectura = None if motivo else ojos.leer(v)
    if lectura and not motivo:
        motivo = privacidad.debe_ignorar(v.get("proceso"), v.get("titulo"), lectura.get("hay_password"),
                                         cfg["apps_ciegas"])
    if motivo:
        comun.msg(f"Esa ventana no la miro ({motivo}).", voz=False)
        return
    if not lectura:
        comun.msg("No pude leer esa ventana (puede que sea de administrador o no deje leer su contenido).", voz=False)
        return
    imagen = ojos.capturar(v) if cfg["usar_imagen"] else None
    texto = sugeridor.sugerir(lectura, imagen=imagen, modelo_vision=cfg["modelo_vision"],
                              extra=f"{comun.nombre_usuario()} te pidió que mires: si hay cualquier cosa útil, dila.")
    if texto:
        _anunciar(texto, lectura)
    else:
        comun.msg(f"Miré «{v.get('titulo')[:60]}» y no tengo nada útil que sugerirte ahí.", voz=False)


# ------------------------------------------------------------------
# Órdenes
# ------------------------------------------------------------------

_ENCENDER = ("activa los ojos", "enciende los ojos", "mira mi pantalla", "observa mi pantalla", "activa la vision",
             "prende los ojos", "ojos activados", "sugiereme cosas de mi pantalla")
_APAGAR = ("apaga los ojos", "desactiva los ojos", "deja de mirar mi pantalla", "deja de mirar", "no mires mi pantalla",
           "desactiva la vision", "cierra los ojos")


def _quitar(frase, prefijos):
    for p in prefijos:
        if frase.startswith(p + " "):
            return frase[len(p):].strip()
    return ""


def manejar(comando):
    c = comun.norm(comando)
    if not c:
        return False

    if c in ("ayuda de los ojos", "ayuda de vision", "que son los ojos", "comandos de los ojos", "ojos ayuda"):
        comun.msg(AYUDA, voz=False)
        return True

    if c in _ENCENDER:
        if os.name != "nt":
            comun.msg("Los ojos solo funcionan en Windows.")
            return True
        fijar("activo", True)
        _encender()
        tecla = _estado["tecla"]
        extra = "" if (tecla and tecla.registrada) else " (No pude registrar Ctrl+Alt+A: otra app la usa; di «pausa los ojos».)"
        comun.msg("Listo, ahora miro la ventana que tienes delante y, si veo algo útil, te lo sugiero. "
                  "Nunca hago clic ni escribo: solo sugiero. Lo que veo no sale de tu PC. "
                  "Ctrl+Alt+A me pausa al instante." + extra)
        return True

    if c in _APAGAR:
        fijar("activo", False)
        detener_todo()
        comun.msg("Listo, ya no miro tu pantalla.")
        return True

    if c in ("pausa los ojos", "pausa la vision", "ojos en pausa"):
        _observador().pausar(30 * 60)
        comun.msg("Ojos en pausa 30 minutos. Di «reanuda los ojos» o pulsa Ctrl+Alt+A para volver antes.")
        return True

    if c in ("reanuda los ojos", "reanuda la vision", "quita la pausa de los ojos"):
        _observador().reanudar()
        comun.msg("Vuelvo a mirar." if config()["activo"] else "Quité la pausa, pero los ojos están apagados: di «activa los ojos».")
        return True

    if c in ("que ves", "que ves en mi pantalla", "mira esto", "mira esta ventana", "sugiereme algo de esta ventana"):
        if os.name != "nt":
            comun.msg("Los ojos solo funcionan en Windows.")
            return True
        comun.msg("Ve a la ventana que quieres que mire: la miro en 4 segundos.", voz=False)
        threading.Thread(target=_mirar_ahora, name="arche-ojos-ahora", daemon=True).start()
        return True

    if c in ("no me sugieras eso", "no me sugieras eso mas", "no me sugieras mas ahi", "no me sugieras en esa app",
             "no me sugieras en ese programa", "silencia esa app", "silencia ese programa"):
        ultima = _estado["ultima"]
        if not ultima or not ultima.get("app"):
            comun.msg("Todavía no te sugerí nada en esta sesión. Para un programa concreto: «no mires <programa>».")
            return True
        lista = config()["apps_silenciadas"]
        if ultima["app"] not in lista:
            fijar("apps_silenciadas", lista + [ultima["app"]])
        _bitacora({"app": ultima["app"], "texto": ultima["texto"], "opinion": "silenciar"})
        comun.msg(f"Entendido, ya no te sugiero nada en «{ultima['app']}». "
                  f"Para deshacerlo: «vuelve a sugerirme en {ultima['app']}».")
        return True

    resto = _quitar(c, ("vuelve a sugerirme en", "sugiereme otra vez en", "vuelve a mirar", "ya puedes mirar"))
    if resto:
        app = privacidad.nombre_app(resto)
        cfg = config()
        quitado = False
        for clave in ("apps_silenciadas", "apps_ciegas"):
            if app in cfg[clave]:
                fijar(clave, [a for a in cfg[clave] if a != app])
                quitado = True
        comun.msg(f"Listo, vuelvo a mirar «{app}»." if quitado else f"«{app}» no estaba silenciado.")
        return True

    resto = _quitar(c, ("no mires nunca", "nunca mires", "no mires"))
    if resto and resto not in ("mi pantalla",):
        app = privacidad.nombre_app(resto)
        lista = config()["apps_ciegas"]
        if app not in lista:
            fijar("apps_ciegas", lista + [app])
        comun.msg(f"Hecho: «{app}» queda ciego para mí (uso el nombre del programa, p. ej. chrome, whatsapp, excel).")
        return True

    if c in ("buena sugerencia", "me sirvio la sugerencia", "gracias por la sugerencia", "mala sugerencia",
             "no me sirvio la sugerencia", "esa sugerencia no sirve"):
        ultima = _estado["ultima"]
        if not ultima:
            comun.msg("Todavía no te sugerí nada en esta sesión.")
            return True
        buena = c in ("buena sugerencia", "me sirvio la sugerencia", "gracias por la sugerencia")
        _bitacora({"app": ultima["app"], "texto": ultima["texto"], "opinion": "buena" if buena else "mala"})
        comun.msg("¡Bien! Lo anoto." if buena else "Anotado, intentaré no sugerir cosas así.")
        return True

    if c in ("ojos con imagen", "activa la imagen de los ojos", "mira con imagen"):
        fijar("usar_imagen", True)
        comun.msg(f"Ahora además miro una foto de la ventana (solo en memoria, nunca se guarda). "
                  f"Necesitas el modelo de visión: ollama pull {config()['modelo_vision']}")
        return True

    if c in ("ojos sin imagen", "desactiva la imagen de los ojos", "mira sin imagen"):
        fijar("usar_imagen", False)
        comun.msg("Listo, vuelvo a mirar solo el texto de las ventanas (más rápido y liviano).")
        return True

    if c in ("estado de los ojos", "como estan los ojos", "estado de la vision"):
        comun.msg(estado(), voz=False)
        return True

    return False


def estado():
    cfg = config()
    obs = _estado["obs"]
    if not cfg["activo"]:
        linea = "Ojos apagados. Di «activa los ojos» para que mire tu pantalla y te sugiera cosas."
    elif obs and obs.pausado():
        linea = f"Ojos en pausa {int((obs.pausado_hasta - time.time()) / 60) + 1} min más."
    elif obs and obs.vivo():
        linea = "Ojos encendidos, mirando la ventana que tienes delante."
    else:
        linea = "Ojos encendidos pero el hilo no está corriendo (reinicia Arché)."
    partes = [linea,
              f"Modo: solo sugerir · {'texto + imagen (' + cfg['modelo_vision'] + ')' if cfg['usar_imagen'] else 'solo texto'}",
              f"Límites: máx {cfg['max_por_hora']} por hora, {cfg['espera_por_app'] // 60} min entre sugerencias en el mismo programa"]
    if obs:
        partes.append(f"Sugerencias en la última hora: {len([t for t in obs.sugerencias if time.time() - t < 3600])}")
        if obs.motivo:
            partes.append(f"Última vez: {obs.motivo}")
    tecla = _estado["tecla"]
    if tecla is not None:
        partes.append("Ctrl+Alt+A: " + ("lista" if tecla.registrada else "no disponible (otra app la usa)"))
    if cfg["apps_silenciadas"]:
        partes.append("Silenciados: " + ", ".join(cfg["apps_silenciadas"]))
    if cfg["apps_ciegas"]:
        partes.append("Ciegos: " + ", ".join(cfg["apps_ciegas"]))
    return "\n".join(partes)
