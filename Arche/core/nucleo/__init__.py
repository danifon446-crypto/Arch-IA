"""
Núcleo de Arché
---------------
Carpeta: Arche/core/nucleo/

Todo lo nuevo de Arché en un solo lugar. main.py solo llama a cuatro cosas:

    nucleo_arche.iniciar()                      # al arrancar
    nucleo_arche.registrar_actividad(frase)     # con cada orden (para aprender tu ritmo)
    nucleo_arche.manejar(frase)                 # True si la frase era del núcleo
    nucleo_arche.detener_todo()                 # al decir «adiós»

  comun.py            avisos («Respuesta:» / «Informe:»), pensar con la nube u Ollama, archivos
  analista.py         cerebro de la fábrica de habilidades: revisión, niveles, combinar, versiones del núcleo
  depredador.py       caza habilidades en GitHub
  cuarentena.py       donde se encierra y escanea lo que se baja de internet
  imaginacion.py      imagina futuros antes de cambiar código; pensamiento en paralelo
  equipo.py           el equipo de Arché: miembros que trabajan en paralelo y suben de nivel con experiencia
  cronista.py         noticias, fracasos del día, lecciones, resúmenes de mañana y noche
  fracasos_semilla.py la biblioteca base de fracasos
  ritmo.py            aprende a qué hora empiezas y terminas tu día
  guardian.py         vigila impostores, programas raros, arranque automático, mineros
  escudo.py           claves que el celular no ve, direcciones internas bloqueadas, secretos fuera de la nube
  complejidad.py      mide qué tan difícil es un pedido; modo ahorro de la nube
  limpieza.py         resuelve sola lo que encuentra la autorevisión (código muerto, duplicadas)
  resolver.py         resuelve al vuelo lo que no sabe hacer (un programa corto) y lo vuelve habilidad
  voz_viva.py         conversación seguida, interrupciones, reconocer tu voz
  avatar.py           Arché en tu escritorio: solo la figura, sobre una ventana transparente de Windows
  avatar_dibujo.py    el mismo dibujo de tu interfaz web (dibujarOrbe de app.js) pasado a Python
"""

import re
import threading
import time

from core.nucleo import comun

_reloj = {"hilo": None, "parar": threading.Event(), "ultimo_analista": 0.0}
_iniciado = {"listo": False}

# Orden en que cada parte revisa una frase. Las frases son específicas, así que no se pisan
# con los comandos que Arché ya tenía.
_PARTES = ("analista", "depredador", "equipo", "imaginacion", "cronista", "guardian", "limpieza", "voz_viva", "avatar",
           "escudo", "complejidad",
           "resolver")       # el resolvedor va de último: solo toma lo que nadie más reconoce como suyo

AYUDA = """Lo nuevo de Arché (Núcleo):

NÚCLEO Y HABILIDADES
  estado del núcleo · rangos · combina <habilidad> y <habilidad> · la habilidad falló
DEPREDADOR
  caza <lo que quieres que aprenda> · presas · absorbe presa N · descarta presa N
  depredador apagado / encendido · token de github <token>
EQUIPO DE ARCHÉ
  misión: <lo que quieres> · tu equipo · misiones · nombra al investigador <Nombre> (opcional)
  informe de la misión N · abre la misión N · cancela la misión
IMAGINACIÓN
  imagina: <plan> · qué pasaría si <algo> · piensa a fondo: <pregunta> · qué imaginaste
CRONISTA
  ponme al día · fracaso del día · cuéntame un fracaso de <tema> · cuéntame más de la N
  noticias del día (Colombia, mundo, tecnología e IA, economía y bolsa) · cómo va la bolsa
  mi bolsa · agrega TSLA a mi bolsa · quita bitcoin de mi bolsa
  resumen de hoy · lecciones · se parece a algún fracaso: <idea>
  mis noticias · agrega X a mis noticias · quita X de mis noticias
  tu ritmo · dame las noticias a las 7 · noticias a tu ritmo · resúmenes apagados
RESOLVER AL VUELO
  (lo que no sepa hacer lo resuelve con un programa: «convierte 10 km a millas», «qué día cae el 25 de diciembre»)
  resuelve: <pedido> · qué aprendiste resolviendo · resolver apagado / encendido
LIMPIEZA DE SU CÓDIGO
  estado de la limpieza · qué limpiaste · límpiate ahora · devuelve la función <nombre>
  limpieza apagada / encendida
GUARDIÁN DEL PC
  estado del guardián · escanea mi pc · alertas del guardián · confía en <programa>
  termina el proceso N · guardián apagado / encendido
ESCUDO Y AHORRO
  estado del escudo · revisa la dirección <url>
  modo ahorro encendido / apagado · mide la complejidad de: <texto>
CONVERSACIÓN VIVA
  conversación viva encendida / apagada · aprende mi voz · solo obedece mi voz
  obedece a todos · sensibilidad de interrupción alta/media/baja
AVATAR
  muestra el avatar · esconde el avatar · avatar grande · avatar pequeño · avatar sin halo · estado del avatar
  (su forma, colores y tamaño son los de tu interfaz: cámbialos allá y el avatar cambia solo)"""


def _parte(nombre):
    import importlib
    return importlib.import_module(f"core.nucleo.{nombre}")


def _tic():
    """Lo que el reloj hace cada minuto. Cada parte se protege sola: un error no apaga a las demás."""
    from core.nucleo import ritmo, cronista, guardian, depredador, analista, limpieza
    for funcion in (ritmo.muestrear, cronista.revisar, guardian.revisar, depredador.revisar, limpieza.revisar):
        try:
            funcion()
        except Exception as e:
            comun.anotar(comun.ruta("errores.jsonl"), {"cuando": comun.ahora_txt(), "donde": funcion.__module__,
                                                       "error": repr(e)[:400]})
    if time.time() - _reloj["ultimo_analista"] > 600:
        _reloj["ultimo_analista"] = time.time()
        try:
            analista.revisar()
        except Exception as e:
            comun.anotar(comun.ruta("errores.jsonl"), {"cuando": comun.ahora_txt(), "donde": "analista",
                                                       "error": repr(e)[:400]})


def _bucle(con_avatar=True):
    time.sleep(20)               # deja que Arché termine de arrancar (canales, voz, interfaz)
    if con_avatar:
        try:
            _parte("avatar").iniciar()
        except Exception as e:
            comun.anotar(comun.ruta("errores.jsonl"), {"cuando": comun.ahora_txt(), "donde": "avatar",
                                                       "error": repr(e)[:400]})
    while not _reloj["parar"].is_set():
        _tic()
        _reloj["parar"].wait(60)


def iniciar(con_avatar=True, con_voz=True):
    if _iniciado["listo"]:
        return
    _iniciado["listo"] = True
    from core.nucleo import analista, imaginacion, limpieza, resolver
    try:
        resolver.instalar()               # lo que no sepa hacer, lo resuelve al vuelo con un programa
    except Exception as e:
        print(f"Arché: (El resolvedor no se pudo conectar: {e})")
    try:
        limpieza.instalar()               # limpia su código sola y calla el aviso de la autorevisión al abrir
    except Exception as e:
        print(f"Arché: (La limpieza sola no se pudo conectar: {e})")
    try:
        analista.instalar_ganchos()          # el núcleo revisa cada habilidad nueva y lleva sus niveles
    except Exception as e:
        print(f"Arché: (El núcleo no se pudo conectar a la evolución: {e})")
    try:
        imaginacion.instalar()            # imagina antes de cambiar su propio código
    except Exception as e:
        print(f"Arché: (La imaginación no se pudo conectar: {e})")
    if con_voz:
        comun.en_hilo(lambda: _parte("voz_viva").instalar(), nombre="arche-voz-viva")
    _reloj["parar"].clear()
    _reloj["hilo"] = threading.Thread(target=_bucle, args=(con_avatar,), name="arche-nucleo-reloj", daemon=True)
    _reloj["hilo"].start()


def registrar_actividad(comando=None):
    try:
        from core.nucleo import ritmo
        ritmo.registrar(comando)
    except Exception:
        pass


_R_RUTA = re.compile(r"[A-Za-z]:[\\/]\S")          # «C:\Users\...»: la frase trae un archivo o carpeta


def _habilidad_para_archivo(comando):
    """Una orden con una ruta de archivo («convierte C:\\...\\a.pdf a word») es de una habilidad, no de la
    calculadora ni de la conversación: si alguna habilidad fabricada o cazada encaja con sus palabras, la usa
    ANTES de que otra parte de Arché la entienda mal. True si respondió."""
    if not _R_RUTA.search(comando or ""):
        return False
    try:
        from core import evolucion as evo
        respuesta = evo.usar_habilidad(comando)
    except Exception:
        return False
    if respuesta:
        comun.msg(respuesta)
        return True
    try:                                  # ninguna habilidad la sabe hacer: la anota y sale a cazar la que falta
        from core.nucleo import depredador
        aviso = depredador.cazar_para_orden(comando)
    except Exception:
        aviso = None
    if aviso:
        comun.msg(aviso)
        return True
    return False


def manejar(comando):
    c = comun.norm(comando)
    if c in ("ayuda del nucleo", "que hay de nuevo", "novedades", "comandos del nucleo", "que es el nucleo"):
        comun.msg(AYUDA)
        return True
    for nombre in _PARTES:
        try:
            if _parte(nombre).manejar(comando):
                return True
        except Exception as e:
            comun.msg(f"Esa orden de {nombre} me dio un error ({type(e).__name__}: {str(e)[:120]}).")
            return True
    return _habilidad_para_archivo(comando)


def detener_todo():
    _reloj["parar"].set()
    for nombre, funcion in (("equipo", "detener"), ("avatar", "detener")):
        try:
            getattr(_parte(nombre), funcion)()
        except Exception:
            pass
