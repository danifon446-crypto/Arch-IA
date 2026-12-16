"""
mejora_continua.py
------------------
Ubicacion: Arche/core/mejora_continua.py

El "piloto automatico de mejora": cuando no estas usando a Arche, se ocupa sola de
mejorar. Junta en un solo ciclo cosas que antes habia que pedir una por una:

  1. datos      : importa los ejemplos que escribiste a mano (ejemplos_manuales.txt) y siembra
                  el catalogo cuando hay intenciones nuevas.
  2. fallos     : lee lo que no entendio o contesto como charla siendo una orden, se lo pregunta
                  a la nube y aprende de la respuesta (frases nuevas para las redes).
  3. limpieza   : quita del cache las respuestas inutiles y limpia lo contaminado.
  4. pruebas    : se pasa el autotest y anota si algo se rompio.
  5. estudio    : si hay nube conectada, estudia sus temas (nunca recarga a Ollama sola).
  6. codigo     : (solo nivel "completa") busca duplicados, imports sin usar, codigo muerto;
                  NO modifica nada: te deja el informe y tu decides con 'revisate'.

  7. redes      : (nivel "total") rinde examenes y entrena rapido las redes de intenciones.
  8. propuestas : (nivel "total") revisa de a poco su codigo y arma parches para lo que encuentra.
  9. autocodigo : (nivel "total") APLICA ella sola los cambios seguros: imports sin usar y parches de
                  riesgo bajo. Cada cambio pasa por el mismo camino de siempre (sintaxis, entorno
                  aislado, respaldo, log) y despues se corre el autotest completo: si aparece una
                  falla nueva, DESHACE todo el lote sola. Maximo 3 por ciclo y 6 por dia; nunca toca
                  main.py, este archivo ni los archivos protegidos. Se puede deshacer con
                  'deshaz el ultimo cambio'.

Niveles: apagada | datos (por defecto: 1 a 5) | completa (1 a 6, solo informa) | total (1 a 5 y 7 a 9).
Reglas de seguridad: nunca toca tu PC, solo en nivel total cambia codigo (y solo asi), solo trabaja cuando llevas
unos minutos sin hablarle, se frena apenas vuelves a escribir, y cada tarea tiene su propio
descanso (no repite lo mismo a cada rato). Todo queda anotado: 'que has mejorado'.

Agenda adaptativa (el reloj de cada tarea ya no es fijo):
  * si una tarea cara (estudio, redes, codigo, propuestas, autocodigo) no produce nada varias veces
    seguidas, se va espaciando hasta 4 veces su descanso; cuando vuelve a producir, recupera su ritmo.
  * si hay trabajo acumulado (ejemplos tuyos sin importar, 5 o mas frases que no entendio) se
    adelanta, sin esperar todo el descanso (minimo 30 min entre repeticiones).
  * si una tarea falla 3 veces seguidas se pausa 24 h y avisa una sola vez ('mejorate ahora' la reintenta).
  * una tarea que se cuelga (internet caido, nube que no responde) se abandona a los minutos de su
    limite y el ciclo sigue con lo demas, en vez de dejar todo el piloto automatico parado.
  * las frases que no entendio ya no se pierden si hay mas de 6 en un ciclo: se siguen en el proximo.
El estado se guarda con core/guardado.py (atomico, con copia .bak), no se pierde si se cierra Arche a medias.

Lo que toca el sistema esta en funciones "_" para poder probarlo sin Windows ni internet.
"""

import json
import os
import re
import threading
import time
import traceback
import unicodedata
from datetime import datetime

from core.guardado import guardar_json, leer_json
from core.rutas import DATABASE

ARCHIVO = os.path.join(DATABASE, "mejora_continua.json")
NIVELES = ("apagada", "datos", "completa", "total")
INACTIVIDAD = 5 * 60            # segundos sin hablarle para considerar que no estas
REVISION = 10 * 60              # cada cuanto mira si toca algo
ARRANQUE = 3 * 60               # espera tras abrir Arche antes del primer ciclo
HORA = 3600
DESCANSO = {"datos": 2 * HORA, "fallos": 3 * HORA, "limpieza": 24 * HORA, "pruebas": 24 * HORA,
            "estudio": 48 * HORA, "codigo": 7 * 24 * HORA, "redes": 6 * HORA, "propuestas": 48 * HORA,
            "autocodigo": 12 * HORA}
MAX_CAMBIOS_CICLO = 3
MAX_CAMBIOS_DIA = 6
RIESGO_MAXIMO = 20              # solo parches de riesgo "bajo" (ver gran_sabio.evaluar_riesgo)
SOLO_ESTOS_ARCHIVOS_NUNCA = {"main.py", "core/mejora_continua.py", "core/IA/autotest.py"}
CARPETA_RESPALDOS = os.path.join(DATABASE, "mejora_respaldos")
MAX_FALLOS_POR_CICLO = 6
HISTORIAL_MAX = 40

# Agenda adaptativa: el reloj fijo (DESCANSO) es solo la base; lo que ve que hace falta la adelanta
# y lo que no da resultados la espacia, para no gastar nube ni CPU en vano.
BACKOFF_TAREAS = ("codigo", "estudio", "redes", "propuestas", "autocodigo")   # las caras
BACKOFF_MAX = 4                 # una tarea que no produce nada espera hasta 4 veces su descanso
ESPERA_URGENTE = 30 * 60        # si hay trabajo acumulado, la tarea puede repetirse pasados 30 min
FALLOS_PARA_URGENCIA = 5        # frases no entendidas acumuladas que adelantan la tarea 'fallos'
ERRORES_PARA_PAUSAR = 3         # errores seguidos tras los cuales una tarea se pausa
PAUSA_POR_ERRORES = 24 * HORA
# Tiempo maximo por tarea (segundos). Una tarea colgada (internet caido, nube que no responde) ya no
# detiene para siempre todo el piloto automatico. 'pruebas' y 'autocodigo' no llevan limite aqui
# porque ya tienen el suyo (subprocess con timeout) y cortar a la mitad un cambio de codigo es peor.
LIMITE_TAREA = {"datos": 20 * 60, "fallos": 30 * 60, "limpieza": 10 * 60, "estudio": 45 * 60,
                "codigo": 20 * 60, "redes": 30 * 60, "propuestas": 30 * 60}
FALLOS_VISTOS_MAX = 300

_lock = threading.Lock()
_ultimo_latido = time.time()
_hilo = None
_detener = threading.Event()
_trabajando = False

_RE_ORDEN = re.compile(r"^(sube|baja|pon|ponme|abre|cierra|activa|desactiva|enciende|apaga|reproduce|silencia|busca|"
                       r"muestrame|mueve|minimiza|maximiza|captura|bloquea|toma)\b")


def _msg(texto):
    print(f"Arché: {texto}")


def _sin_tildes(texto):
    t = unicodedata.normalize("NFD", str(texto).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[¿?¡!,.;:]", " ", t).split())


def _ahora():
    return time.time()


# ------------------------------------------------------------------
# Estado
# ------------------------------------------------------------------

def _cargar():
    """Lee el estado. Si el archivo quedó dañado, guardado.leer_json lo aparta y recupera la copia anterior
    (antes se perdía todo el historial y los descansos sin avisar)."""
    d = leer_json(ARCHIVO, defecto={}, tipo=dict)
    return d if isinstance(d, dict) else {}


def _guardar(datos):
    """Guarda de forma atómica (archivo temporal + os.replace): nunca queda a medias aunque se cierre Arché."""
    try:
        guardar_json(ARCHIVO, datos, indent=2)
    except OSError:
        pass


def nivel():
    n = _cargar().get("nivel")
    return n if n in NIVELES else "datos"


def fijar_nivel(nuevo):
    if nuevo not in NIVELES:
        raise ValueError(nuevo)
    with _lock:
        d = _cargar()
        d["nivel"] = nuevo
        _guardar(d)


def latido():
    """Main lo llama con cada cosa que escribes: mientras hablas, Arche no se pone a trabajar."""
    global _ultimo_latido
    _ultimo_latido = time.time()


def _contador(d, campo, tarea, valor=None):
    """Lee (o fija, si se da `valor`) un contador por tarea dentro del estado `d`."""
    cuentas = d.setdefault(campo, {})
    if valor is not None:
        cuentas[tarea] = valor
    return int(cuentas.get(tarea, 0))


def _anotar(tarea, texto, ahora=None):
    """Guarda el resultado de una tarea (y su hora, para el descanso) y lo deja como 'no visto'.
    Una tarea que dio resultado vuelve a su ritmo normal y se le borran los errores."""
    with _lock:
        d = _cargar()
        d.setdefault("ultima", {})[tarea] = ahora if ahora is not None else _ahora()
        _contador(d, "vacias", tarea, 0)
        _contador(d, "errores", tarea, 0)
        (d.get("suspendida") or {}).pop(tarea, None)
        hist = d.setdefault("historial", [])
        hist.append({"t": ahora if ahora is not None else _ahora(), "tarea": tarea, "texto": texto, "visto": False})
        d["historial"] = hist[-HISTORIAL_MAX:]
        _guardar(d)


def _tocar(tarea, ahora=None):
    """Marca que la tarea se intento y no tuvo nada que hacer (respeta el descanso, sin historial).
    Si pasa varias veces seguidas, la tarea se va espaciando (ver espera_de)."""
    with _lock:
        d = _cargar()
        d.setdefault("ultima", {})[tarea] = ahora if ahora is not None else _ahora()
        _contador(d, "vacias", tarea, _contador(d, "vacias", tarea) + 1)
        _contador(d, "errores", tarea, 0)
        _guardar(d)


def _registrar_error(tarea, error, ahora=None):
    """Una tarea fallo. A los ERRORES_PARA_PAUSAR seguidos se pausa un dia (y se avisa una sola vez),
    en vez de fallar y llenar el historial cada ciclo."""
    ahora = ahora if ahora is not None else _ahora()
    with _lock:
        d = _cargar()
        d.setdefault("ultima", {})[tarea] = ahora
        n = _contador(d, "errores", tarea) + 1
        _contador(d, "errores", tarea, n)
        detalle = f"{type(error).__name__}: {error}"
        if n >= ERRORES_PARA_PAUSAR:
            # El contador NO se borra: pasada la pausa, un solo fallo más la vuelve a pausar.
            # Solo se borra cuando la tarea funciona de verdad (_anotar / _tocar).
            d.setdefault("suspendida", {})[tarea] = ahora + PAUSA_POR_ERRORES
            texto = (f"la tarea '{tarea}' falló {n} veces seguidas ({detalle}); la pauso {PAUSA_POR_ERRORES // HORA} h "
                     f"para no gastar recursos. Con 'mejorate ahora' la intento de nuevo.")
        else:
            texto = f"la tarea '{tarea}' falló ({detalle}); la dejo para después."
        hist = d.setdefault("historial", [])
        hist.append({"t": ahora, "tarea": "error", "texto": texto, "visto": False})
        d["historial"] = hist[-HISTORIAL_MAX:]
        _guardar(d)


def espera_de(tarea, estado=None):
    """Segundos de descanso reales de la tarea: su base, multiplicada (hasta BACKOFF_MAX) si las ultimas
    veces no produjo nada. Solo las tareas caras se espacian; las baratas siguen a su ritmo."""
    estado = estado if estado is not None else _cargar()
    espera = DESCANSO[tarea]
    if tarea in BACKOFF_TAREAS:
        espera *= min(BACKOFF_MAX, 1 + _contador(estado, "vacias", tarea) // 2)
    return espera


def _es_urgente(tarea):
    """True si la tarea tiene trabajo acumulado que no conviene dejar esperando todo su descanso."""
    try:
        if tarea == "datos":
            return _ejemplos_pendientes() > 0
        if tarea == "fallos":
            if not _nube_lista():
                return False
            desde = _cargar().get("fallos_hasta", 0)
            return len(_nuevos_fallos(desde)) >= FALLOS_PARA_URGENCIA
    except Exception:
        pass
    return False


def toca(tarea, ahora=None):
    ahora = ahora if ahora is not None else _ahora()
    d = _cargar()
    if ahora < (d.get("suspendida") or {}).get(tarea, 0):
        return False                                    # pausada por errores seguidos
    transcurrido = ahora - (d.get("ultima") or {}).get(tarea, 0)
    if transcurrido >= espera_de(tarea, d):
        return True
    return transcurrido >= ESPERA_URGENTE and _es_urgente(tarea)


# ------------------------------------------------------------------
# Piezas que tocan el sistema (se simulan en las pruebas)
# ------------------------------------------------------------------

def _ejemplos_pendientes():
    from core.IA import ensenar
    r = ensenar.lineas_pendientes()
    return r if isinstance(r, int) else len(r)


def _importar_ejemplos():
    from core.IA import ensenar
    r = ensenar.importar_ejemplos(silencioso=True) or {}
    return int(r.get("agregados", 0)), len(r.get("rechazados", []))


def _sembrar():
    from core.IA import entrenador_masivo
    return int(entrenador_masivo.sembrar_catalogo(silencioso=True) or 0)


def _tamano_catalogo():
    from core.IA import catalogo
    return len(catalogo.ENTRADAS)


def _comandos_fallidos(desde):
    """Frases que Arche no entendio (desconocido) o contesto como charla siendo una orden, desde `desde`."""
    from core.IA import telemetria
    vistas, salida = set(), []
    for e in telemetria._cargar_eventos():
        if e.get("tipo") != "comando" or e.get("timestamp", 0) <= desde:
            continue
        frase = (e.get("comando") or "").strip()
        clave = _sin_tildes(frase)
        if not frase or clave in vistas or len(clave) < 6:
            continue
        if e.get("intencion") == "desconocido" or (e.get("intencion") == "conversar" and _RE_ORDEN.match(clave)):
            vistas.add(clave)
            salida.append(frase)
    return salida


def _nube_lista():
    from core.IA import aprender_de_nube
    return aprender_de_nube._listo_para_nube()


def _preguntar_a_la_nube(frase):
    from core.IA import aprender_de_nube
    return aprender_de_nube.resolver(frase)


def _purgar_cache():
    from core.IA import respuestas
    return respuestas.purgar_inutiles()


def _limpiar_conocimiento():
    from core.IA import limpieza_auto
    r = limpieza_auto.limpiar_automatico(simular=False) or {}
    return int(r.get("borrados", 0))


def _correr_autotest():
    """(pasaron, fallaron, texto): corre las pruebas internas en OTRO proceso, para no tocar
    lo que Arche imprime ni su estado mientras tanto."""
    import subprocess
    import sys
    raiz = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    # En Windows corre con prioridad baja: así, si el equipo ya va al 100 %, las pruebas no lo ahogan más.
    bajo = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0)
    try:
        r = subprocess.run([sys.executable, "-X", "utf8", "-m", "core.IA.autotest"], cwd=raiz, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=600, creationflags=bajo)
    except subprocess.TimeoutExpired:
        # No es un fallo de Arché: el equipo iba lento. Ni pasaron ni fallaron: se reintenta en el próximo turno.
        return 0, 0, "las pruebas pasaron de 10 minutos sin terminar (el equipo iba muy ocupado); las repito más tarde"
    texto = (r.stdout or "") + (r.stderr or "")
    m = re.search(r"(\d+)/(\d+) pruebas pasaron", texto)
    if m:
        return int(m.group(1)), int(m.group(2)) - int(m.group(1)), texto
    m = re.search(r"(\d+)/(\d+) pasaron", texto)
    if m:
        return int(m.group(1)), int(m.group(2)) - int(m.group(1)), texto
    return 0, 1, texto or "no pude correr las pruebas"


def _estudiar():
    from core.IA import estudio
    estudio.estudiar_todo(_detener)


def _revisar_codigo():
    from core.IA import autorevision
    r = autorevision.ejecutar_capa_1() or {}
    return {k: len(v) for k, v in r.items()}



def _estado_pruebas():
    """Conjunto de pruebas que fallan ahora (nombres), o None si no se pudieron correr."""
    ok, mal, texto = _correr_autotest()
    if not ok and not mal:
        return None
    fallan = set(re.findall(r"MAL\s+(\S+)", texto))
    if mal and not fallan:
        fallan = {f"?{i}" for i in range(mal)}
    return fallan


def _rendir_examen():
    from core.IA import examen
    r = examen.rendir_examen(silencioso=True) or {}
    return r.get("dominio"), int(r.get("aciertos", 0)), int(r.get("total", 0))


def _entrenar_rapido():
    """Entrenamiento de las redes donde mas fallan; con la nube conectada, ella genera los ejemplos (mejores y sin
    cargar a Ollama)."""
    from core.IA import entrenador_masivo
    entrenador_masivo.PERMITIR_NUBE = bool(_nube_lista())
    try:
        # solo las intenciones flojas, con frases de contraste (ver entrenador_masivo.entrenar_enfocado)
        r = entrenador_masivo.entrenar_enfocado(por_intencion=6, detener_evento=_detener, silencioso=True) or {}
    finally:
        entrenador_masivo.PERMITIR_NUBE = False
    return int(r.get("aceptadas", 0))


def _generar_parches():
    """Revisa de a poco el codigo (solo lo nuevo o modificado) y deja armados los parches."""
    from core.IA import autorevision
    r = autorevision.autorevisar(usar_ollama=True, limite_nuevas=8, generar_propuestas=True) or {}
    return len((r.get("revision_ia") or {}).get("propuestas_generadas", []))


def _raiz_app():
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _protegidos():
    from core.IA.proponer_cambio_codigo import ARCHIVOS_PROTEGIDOS
    return set(ARCHIVOS_PROTEGIDOS) | SOLO_ESTOS_ARCHIVOS_NUNCA


def _leer_archivo(rel):
    with open(os.path.join(_raiz_app(), rel), "r", encoding="utf-8") as f:
        return f.read()


def _escribir_archivo(rel, texto):
    with open(os.path.join(_raiz_app(), rel), "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    try:                                   # avisarle al guardián que fue un cambio de la propia Arché
        from core.seguridad import guardian
        guardian.registrar_cambio_propio(rel, motivo="mejora continua (deshacer/restaurar)")
    except Exception:
        pass


def _imports_sin_usar():
    from core.IA import autorevision
    return autorevision.buscar_imports_sin_usar()


def _archivos_py():
    from core.IA import autorevision
    return [rel for _, rel in autorevision._archivos_del_proyecto()]


def _crear_propuesta(archivo, buscar, reemplazar, que):
    from core.IA.proponer_cambio_codigo import proponer_cambio_manual
    return proponer_cambio_manual(archivo, buscar, reemplazar, que=que, origen="mejora_automatica")


def _aplicar(propuesta):
    from core.IA.revisar_cambios_codigo import aplicar_propuesta
    return bool(aplicar_propuesta(propuesta))


def _marcar_propuesta(id_propuesta, estado):
    from core.IA import proponer_cambio_codigo as pc
    props = pc._cargar_pendientes()
    for p in props:
        if p.get("id") == id_propuesta:
            p["estado"] = estado
    pc._guardar_pendientes(props)


def _pendientes_de_bajo_riesgo():
    from core.IA import gran_sabio
    from core.IA import proponer_cambio_codigo as pc
    salida = []
    for p in pc._cargar_pendientes():
        if p.get("estado") != "pendiente" or p.get("tipo") == "archivo_nuevo":
            continue
        puntaje, _ = gran_sabio.evaluar_riesgo(p)
        if puntaje < RIESGO_MAXIMO:
            salida.append(p)
    return salida


def _linea_del_import(contenido, nombre):
    """La linea de import de TOP LEVEL que trae solo `nombre`, o None si no es seguro quitarla."""
    candidatas = []
    for linea in contenido.splitlines(True):
        t = linea.rstrip("\r\n")
        m1 = re.match(r"^import\s+([\w.]+)(?:\s+as\s+(\w+))?$", t)
        m2 = re.match(r"^from\s+[\w.]+\s+import\s+(\w+)(?:\s+as\s+(\w+))?$", t)
        if m1:
            enlazado = m1.group(2) or m1.group(1).split(".")[0]
        elif m2:
            enlazado = m2.group(2) or m2.group(1)
        else:
            continue
        if enlazado == nombre and "noqa" not in t:
            candidatas.append(linea)
    if len(candidatas) != 1 or contenido.count(candidatas[0]) != 1:
        return None
    if len(re.findall(r"\b" + re.escape(nombre) + r"\b", contenido)) != 1:
        return None          # aparece en otro lado (un texto, __all__, un comentario): no se toca
    return candidatas[0]


def _lo_importan_de_afuera(rel, nombre, archivos):
    modulo = os.path.splitext(os.path.basename(rel))[0]
    patron = re.compile(r"from\s+[\w.]*\b" + re.escape(modulo) + r"\b\s+import\s+[^\n]*\b" + re.escape(nombre) + r"\b")
    for otro in archivos:
        if otro == rel:
            continue
        try:
            if patron.search(_leer_archivo(otro)):
                return True
        except OSError:
            continue
    return False


def parches_mecanicos(maximo):
    """[(archivo, buscar, reemplazar, que)] de imports sin usar que se pueden quitar sin riesgo."""
    protegidos = _protegidos()
    archivos = _archivos_py()
    salida = []
    for h in _imports_sin_usar():
        rel, nombre = h["archivo"].replace("\\", "/"), h["import"]
        if rel in protegidos or rel.endswith("__init__.py") or os.path.basename(rel).startswith("prueba"):
            continue
        try:
            contenido = _leer_archivo(rel)
        except OSError:
            continue
        linea = _linea_del_import(contenido, nombre)
        if linea is None or _lo_importan_de_afuera(rel, nombre, archivos):
            continue
        salida.append((rel, linea, "", f"Quitar el import sin usar '{nombre}' de {rel}"))
        if len(salida) >= maximo:
            return salida
    return salida + _parches_except(maximo - len(salida))


def _parches_except(maximo):
    """'except:' desnudo -> 'except Exception:' (para no tragarse Ctrl+C ni salidas del programa)."""
    from core.IA import autorevision
    protegidos = _protegidos()
    salida = []
    for h in autorevision.buscar_except_desnudos():
        rel, n = h["archivo"].replace("\\", "/"), h["linea"]
        if rel in protegidos or rel.endswith("__init__.py") or os.path.basename(rel).startswith("prueba"):
            continue
        try:
            texto = _leer_archivo(rel)
        except OSError:
            continue
        lineas = texto.split("\n")
        if n - 1 >= len(lineas) or not re.match(r"^\s*except\s*:\s*(#.*)?$", lineas[n - 1]):
            continue
        for radio in range(0, 4):            # contexto minimo que haga unico el fragmento
            buscar = "\n".join(lineas[max(0, n - 1 - radio):min(len(lineas), n + radio)])
            if texto.count(buscar) == 1:
                salida.append((rel, buscar, buscar.replace("except:", "except Exception:", 1),
                               f"Cambiar un 'except:' desnudo por 'except Exception:' en {rel} (línea {n})"))
                break
        if len(salida) >= maximo:
            break
    return salida


def _guardar_respaldo(rel, texto):
    os.makedirs(CARPETA_RESPALDOS, exist_ok=True)
    ruta = os.path.join(CARPETA_RESPALDOS, f"{int(time.time() * 1000)}_{rel.replace('/', '__')}.bak")
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        f.write(texto)
    return ruta


def _cambios_hoy(ahora=None):
    hoy = datetime.fromtimestamp(ahora if ahora is not None else _ahora()).strftime("%Y-%m-%d")
    d = _cargar().get("cambios_dia") or {}
    return d.get("n", 0) if d.get("dia") == hoy else 0


def _sumar_cambios_hoy(n, ahora=None):
    hoy = datetime.fromtimestamp(ahora if ahora is not None else _ahora()).strftime("%Y-%m-%d")
    with _lock:
        d = _cargar()
        previo = d.get("cambios_dia") or {}
        base = previo.get("n", 0) if previo.get("dia") == hoy else 0
        d["cambios_dia"] = {"dia": hoy, "n": base + n}
        _guardar(d)


def aplicar_lote_seguro(candidatas):
    """
    Aplica los parches (ya armados: lista de dicts propuesta o tuplas) con TODAS las barandas:
    respaldo propio, camino normal de aplicacion, autotest antes y despues, y deshace el lote si
    aparece una falla nueva. Devuelve (aplicadas, deshechas) como listas de descripciones.
    """
    antes = _estado_pruebas()
    if antes is None:
        return [], []                      # sin poder probarme no toco nada
    aplicadas, respaldos = [], []          # respaldos: (rel, texto_original, ruta_bak)
    for c in candidatas:
        if isinstance(c, dict):
            prop = c
        else:
            prop, error = _crear_propuesta(*c)
            if prop is None:
                continue
        rel = prop["archivo"]
        if rel in _protegidos():
            continue
        try:
            original = _leer_archivo(rel)
        except OSError:
            continue
        ruta_bak = _guardar_respaldo(rel, original)
        if _aplicar(prop):
            _marcar_propuesta(prop["id"], "aplicada")
            respaldos.append((rel, original, ruta_bak))
            aplicadas.append(prop.get("que") or prop["id"])
        else:
            _marcar_propuesta(prop["id"], "fallida")
    if not aplicadas:
        return [], []
    despues = _estado_pruebas()
    if despues is None or (despues - antes):
        for rel, original, _ in reversed(respaldos):
            _escribir_archivo(rel, original)
        nuevas = sorted((despues or set()) - antes)[:3]
        return [], [f"{q}" for q in aplicadas] if not nuevas else [f"{q} (rompía {', '.join(nuevas)})" for q in aplicadas]
    with _lock:
        d = _cargar()
        d.setdefault("lotes", []).append({"t": _ahora(), "cambios": aplicadas,
                                          "respaldos": [{"archivo": r, "bak": b} for r, _, b in respaldos]})
        d["lotes"] = d["lotes"][-20:]
        _guardar(d)
    _sumar_cambios_hoy(len(aplicadas))
    return aplicadas, []


def deshacer_ultimo_lote():
    """Restaura los archivos del ultimo lote que aplico la mejora automatica. Devuelve la lista de cambios."""
    with _lock:
        d = _cargar()
        lotes = d.get("lotes") or []
        if not lotes:
            return []
        lote = lotes.pop()
        d["lotes"] = lotes
        _guardar(d)
    for r in reversed(lote.get("respaldos", [])):
        try:
            with open(r["bak"], "r", encoding="utf-8", newline="") as f:
                _escribir_archivo(r["archivo"], f.read())
        except OSError:
            pass
    return lote.get("cambios", [])


# ------------------------------------------------------------------
# Tareas (cada una devuelve el texto para el historial, o None si no hubo nada)
# ------------------------------------------------------------------

def tarea_datos():
    partes = []
    if _ejemplos_pendientes():
        agregados, malos = _importar_ejemplos()
        if agregados:
            partes.append(f"importé {agregados} ejemplo(s) tuyos" + (f" ({malos} con error)" if malos else ""))
    d = _cargar()
    n = _tamano_catalogo()
    if d.get("catalogo_sembrado") != n:
        s = _sembrar()
        with _lock:
            d = _cargar()
            d["catalogo_sembrado"] = n
            _guardar(d)
        if s:
            partes.append(f"sembré {s} ejemplo(s) base de las intenciones nuevas")
    return " y ".join(partes) or None


def _nuevos_fallos(desde):
    """Frases no entendidas desde `desde` que todavia no se le han preguntado a la nube."""
    vistas = set(_cargar().get("fallos_vistos") or [])
    return [f for f in _comandos_fallidos(desde) if _sin_tildes(f) not in vistas]


def tarea_fallos():
    if not _nube_lista():
        return None
    d = _cargar()
    desde = d.get("fallos_hasta", 0)
    todas = _nuevos_fallos(desde)
    candidatas = todas[:MAX_FALLOS_POR_CICLO]
    if not candidatas:
        return None
    aprendidas, preguntadas = [], []
    for frase in candidatas:
        if _detener.is_set() or not _nube_lista():
            break
        preguntadas.append(_sin_tildes(frase))
        try:
            r = _preguntar_a_la_nube(frase)
        except Exception:
            r = None
        if r and r[0] not in ("desconocido", "conversar"):
            aprendidas.append(f"«{frase}» → {r[0]}")
    with _lock:
        d = _cargar()
        # Antes se avanzaba la fecha aunque sobraran frases y esas se perdian sin aprenderlas. Ahora se
        # recuerdan las ya preguntadas y la fecha solo avanza cuando no queda ninguna pendiente.
        vistas = (list(d.get("fallos_vistos") or []) + preguntadas)[-FALLOS_VISTOS_MAX:]
        d["fallos_vistos"] = vistas
        if len(todas) <= len(preguntadas):
            d["fallos_hasta"] = _ahora()
        _guardar(d)
    if aprendidas:
        return "aprendí de frases que no había entendido: " + "; ".join(aprendidas)
    return None


def tarea_limpieza():
    partes = []
    n = _purgar_cache()
    if n:
        partes.append(f"quité {n} respuesta(s) inútil(es) de mi caché")
    b = _limpiar_conocimiento()
    if b:
        partes.append(f"limpié {b} aprendizaje(s) contaminado(s)")
    return " y ".join(partes) or None


def tarea_pruebas():
    ok, mal, texto = _correr_autotest()
    if mal:
        falla = [l.strip() for l in texto.splitlines() if l.strip().startswith("MAL")][:3]
        return f"me probé y fallaron {mal} prueba(s) ({'; '.join(falla)}). Dime 'autotest' para verlas."
    return None   # todo bien: no hace falta molestar


def tarea_estudio():
    if not _nube_lista():
        return None
    _estudiar()
    return "estudié mis temas con la nube"


def tarea_codigo():
    r = _revisar_codigo()
    total = sum(r.values())
    if not total:
        return None
    detalle = ", ".join(f"{n} {k.replace('_', ' ')}" for k, n in r.items() if n)
    return f"revisé mi código y encontré {total} cosa(s) por mirar ({detalle}). No toqué nada: dime 'revisate' cuando quieras arreglarlas."


PENDIENTES_PARA_REENTRENAR = 30   # ejemplos nuevos sin entrenar a partir de los cuales el piloto reentrena


def _ejemplos_sin_entrenar():
    try:
        from core.IA import aprendizaje
        with open(aprendizaje.ARCHIVO_META, "r", encoding="utf-8") as f:
            return int(json.load(f).get("pendientes", 0))
    except (OSError, ValueError, ImportError):
        return 0


def _reentrenar_redes():
    from core.IA import aprendizaje
    aprendizaje.reentrenar_ahora()


def tarea_redes():
    partes = []
    # Importar ejemplos, la interfaz (con "reentrenar: con el botón") o la memoria en la nube agregan
    # ejemplos SIN reentrenar, y podían quedar cientos esperando. Si se juntaron muchos, el piloto
    # reentrena (cada red solo se reemplaza si la nueva no es peor).
    pendientes = _ejemplos_sin_entrenar()
    if pendientes >= PENDIENTES_PARA_REENTRENAR and not _detener.is_set():
        _reentrenar_redes()
        partes.append(f"reentrené las redes con {pendientes} ejemplo(s) que esperaban")
    for _ in range(2):
        if _detener.is_set():
            break
        dominio, aciertos, total = _rendir_examen()
        if total:
            partes.append(f"examen de '{dominio}': {aciertos}/{total}")
    d = _cargar()
    if _ahora() - d.get("ultimo_rapido", 0) >= 48 * HORA and not _detener.is_set():
        n = _entrenar_rapido()
        with _lock:
            d = _cargar()
            d["ultimo_rapido"] = _ahora()
            _guardar(d)
        if n:
            partes.append(f"entrené {n} ejemplo(s) nuevos")
    return ("practiqué con mis redes (" + "; ".join(partes) + ")") if partes else None


def tarea_propuestas():
    n = _generar_parches()
    return f"revisé una parte de mi código y dejé armados {n} parche(s)" if n else None


def tarea_autocodigo():
    if _cambios_hoy() >= MAX_CAMBIOS_DIA:
        return None
    cupo = min(MAX_CAMBIOS_CICLO, MAX_CAMBIOS_DIA - _cambios_hoy())
    candidatas = list(_pendientes_de_bajo_riesgo())[:cupo]
    if len(candidatas) < cupo:
        candidatas += parches_mecanicos(cupo - len(candidatas))
    if not candidatas:
        return None
    aplicadas, deshechas = aplicar_lote_seguro(candidatas)
    partes = []
    if aplicadas:
        partes.append("mejoré mi código: " + "; ".join(aplicadas) + ". Probé todo y no se rompió nada ('deshaz tus cambios' lo revierte)")
    if deshechas:
        partes.append("intenté cambios pero al probarme fallaron y los deshice: " + "; ".join(deshechas))
    return ". ".join(partes) or None


TAREAS = {"datos": tarea_datos, "fallos": tarea_fallos, "limpieza": tarea_limpieza,
          "pruebas": tarea_pruebas, "estudio": tarea_estudio, "codigo": tarea_codigo,
          "redes": tarea_redes, "propuestas": tarea_propuestas, "autocodigo": tarea_autocodigo}
POR_NIVEL = {"apagada": (), "datos": ("datos", "fallos", "limpieza", "pruebas", "estudio"),
             "completa": ("datos", "fallos", "limpieza", "pruebas", "estudio", "codigo"),
             "total": ("datos", "fallos", "limpieza", "pruebas", "estudio", "redes", "propuestas", "autocodigo")}


# ------------------------------------------------------------------
# Ciclo
# ------------------------------------------------------------------

def _hay_pausa(ahora=None):
    ahora = ahora if ahora is not None else time.time()
    return ahora - _ultimo_latido < INACTIVIDAD


class _SigueCorriendo(Exception):
    """La ejecucion anterior de la tarea (que pasó de su límite) sigue viva: no se lanza otra encima."""


_abandonadas = {}                   # tarea -> hilo que se pasó del limite y se dejó atrás


def _correr_tarea(nombre):
    """Corre la tarea. Las que tienen LIMITE_TAREA van en un hilo aparte: si se pasan, se abandonan
    (no se puede matar un hilo) y se lanza TimeoutError, así el ciclo sigue con lo demás."""
    funcion = TAREAS[nombre]
    limite = LIMITE_TAREA.get(nombre)
    if not limite:
        return funcion()
    previo = _abandonadas.get(nombre)
    if previo is not None:
        if previo.is_alive():
            raise _SigueCorriendo(nombre)
        _abandonadas.pop(nombre, None)
    caja = {}

    def _trabajo():
        try:
            caja["texto"] = funcion()
        except BaseException as e:       # se devuelve al hilo del ciclo para tratarlo igual que antes
            caja["error"] = e

    hilo = threading.Thread(target=_trabajo, name=f"arche-mejora-{nombre}", daemon=True)
    hilo.start()
    hilo.join(limite)
    if hilo.is_alive():
        _abandonadas[nombre] = hilo
        raise TimeoutError(f"pasó de {max(1, round(limite / 60))} min sin terminar")
    if "error" in caja:
        raise caja["error"]
    return caja.get("texto")


def ciclo(forzar=False, ahora=None):
    """Hace las tareas que tocan. Devuelve la lista de textos anotados."""
    global _trabajando
    hechas = []
    if nivel() == "apagada" or _trabajando:
        return hechas
    _trabajando = True
    try:
        for nombre in POR_NIVEL[nivel()]:
            if _detener.is_set() or (not forzar and _hay_pausa()):
                break                       # volviste a escribir: se frena
            if not forzar and not toca(nombre, ahora):
                continue
            try:
                texto = _correr_tarea(nombre)
            except _SigueCorriendo:
                continue
            except Exception as e:           # una tarea rota nunca tumba al resto
                traceback.print_exc()
                texto = None
                _registrar_error(nombre, e, ahora)
                continue
            if texto:
                _anotar(nombre, texto, ahora)
                hechas.append(texto)
            else:
                _tocar(nombre, ahora)
    finally:
        _trabajando = False
    return hechas


def _bucle():
    if _detener.wait(ARRANQUE):
        return
    while True:
        try:
            if not _hay_pausa():
                ciclo()
        except Exception:
            pass
        if _detener.wait(REVISION):
            return


def iniciar():
    global _hilo
    if _hilo is not None and _hilo.is_alive():
        return
    _detener.clear()
    _hilo = threading.Thread(target=_bucle, name="arche-mejora", daemon=True)
    _hilo.start()


def detener():
    _detener.set()


# ------------------------------------------------------------------
# Lo que se cuenta al volver
# ------------------------------------------------------------------

def resumen_pendiente(marcar=True, imprimir=True):
    """Lo hecho desde la ultima vez que lo viste. Lo imprime y lo marca como visto."""
    with _lock:
        d = _cargar()
        nuevos = [h for h in d.get("historial", []) if not h.get("visto")]
        if marcar and nuevos:
            for h in d["historial"]:
                h["visto"] = True
            _guardar(d)
    if nuevos and imprimir:
        _msg("Mientras no estabas, estuve mejorando:")
        for h in nuevos:
            print(f"  • {h['texto']}")
    return [h["texto"] for h in nuevos]


def _describir_estado():
    n = nivel()
    descr = {"apagada": "apagada: no hago nada por mi cuenta",
             "datos": "datos: aprendo, me limpio y me pruebo cuando no me usas (sin tocar mi código)",
             "completa": "completa: además reviso mi código y te dejo el informe (nunca lo cambio sin tu permiso)",
             "total": "total: además practico mis redes, reviso mi código y aplico yo sola los cambios seguros (probados y reversibles)"}[n]
    _msg(f"Mejora automática {descr}.")
    d = _cargar()
    ult = d.get("ultima") or {}
    pausadas = d.get("suspendida") or {}
    ahora = _ahora()
    for nombre in POR_NIVEL[n]:
        t = ult.get(nombre)
        cuando = datetime.fromtimestamp(t).strftime("%d/%m %H:%M") if t else "todavía no"
        extra = ""
        if pausadas.get(nombre, 0) > ahora:
            extra = f" (en pausa por errores hasta {datetime.fromtimestamp(pausadas[nombre]).strftime('%d/%m %H:%M')})"
        elif espera_de(nombre, d) > DESCANSO[nombre]:
            extra = f" (la espacio a cada {espera_de(nombre, d) // HORA} h porque últimamente no encuentra nada)"
        print(f"  • {nombre}: última vez {cuando}{extra}")
    hist = d.get("historial", [])[-5:]
    if hist:
        _msg("Lo último que hice:")
        for h in hist:
            print(f"  • {datetime.fromtimestamp(h['t']).strftime('%d/%m %H:%M')}: {h['texto']}")
    else:
        _msg("Todavía no he mejorado nada por mi cuenta (espero a que lleves unos minutos sin hablarme).")


# ------------------------------------------------------------------
# Comandos
# ------------------------------------------------------------------

_R_NIVEL = re.compile(r"^(?:nivel\s+de\s+mejora|mejora\s+automatica|mejora\s+continua)\s+(apagada|datos|completa|total)$")
_R_SOLA = re.compile(r"^(?:mejorate\s+sola|mejora\s+sola|centrate\s+en\s+mejorar|mejorate\s+tu\s+sola|mejorate\s+total|"
                     r"mejorate\s+sola\s+en\s+todo|quiero\s+que\s+te\s+mejores\s+sola|activa\s+la\s+mejora\s+automatica|"
                     r"activa\s+la\s+mejora\s+continua|mejorate\s+en\s+todo)$")
_R_DESHACER = re.compile(r"^(?:deshaz\s+el\s+ultimo\s+cambio|deshaz\s+tu\s+ultimo\s+cambio|deshaz\s+lo\s+que\s+cambiaste|"
                         r"revierte\s+tu\s+ultimo\s+cambio\s+automatico|deshaz\s+el\s+ultimo\s+cambio\s+automatico|"
                         r"deshaz\s+tus\s+cambios(?:\s+automaticos)?|revierte\s+tus\s+cambios(?:\s+automaticos)?|"
                         r"vuelve\s+atras\s+con\s+tus\s+arreglos)$")
_R_COMPLETA = re.compile(r"^(?:mejorate\s+sola\s+tambien\s+el\s+codigo|mejora\s+automatica\s+total|"
                         r"revisa\s+tu\s+codigo\s+sola)$")
_R_APAGAR = re.compile(r"^(?:no\s+te\s+mejores\s+sola|desactiva\s+la\s+mejora\s+(?:automatica|continua)|"
                       r"apaga\s+la\s+mejora\s+(?:automatica|continua)|deja\s+de\s+mejorarte\s+sola)$")
_R_AHORA = re.compile(r"^(?:mejorate\s+ahora|mejora\s+ahora|mejorate\s+ya|haz\s+tu\s+ciclo\s+de\s+mejora)$")
_R_ESTADO = re.compile(r"^(?:que\s+has\s+mejorado|que\s+cambiaste\s+en\s+tu\s+codigo|estado\s+de\s+la\s+mejora(?:\s+automatica)?|"
                       r"que\s+mejoraste|como\s+vas\s+mejorando)$")


def interpretar(comando):
    t = _sin_tildes(comando)
    if not t:
        return None
    m = _R_NIVEL.match(t)
    if m:
        return ("nivel_mejora", m.group(1))
    if _R_COMPLETA.match(t):
        return ("nivel_mejora", "completa")
    if _R_SOLA.match(t):
        return ("nivel_mejora", "total")
    if _R_DESHACER.match(t):
        return ("deshacer_mejora", None)
    if _R_APAGAR.match(t):
        return ("nivel_mejora", "apagada")
    if _R_AHORA.match(t):
        return ("mejorar_ahora", None)
    if _R_ESTADO.match(t):
        return ("estado_mejora", None)
    return None


def manejar(comando):
    cual = interpretar(comando)
    if cual is None:
        return None
    intencion, arg = cual
    if intencion == "nivel_mejora":
        fijar_nivel(arg)
        if arg == "apagada":
            _msg("Listo: no me mejoro por mi cuenta.")
        elif arg == "datos":
            _msg("Listo: cuando lleves unos minutos sin hablarme aprenderé de mis fallos, importaré tus ejemplos, "
                 "me limpiaré y me probaré. No toco mi código. Te cuento al volver, o dime 'que has mejorado'.")
        elif arg == "completa":
            _msg("Listo: además de eso reviso mi código y te dejo el informe. Nunca lo cambio sin que tú lo apruebes.")
        else:
            _msg("Listo: me mejoro en TODO cuando lleves unos minutos sin hablarme: aprendo de mis fallos, practico mis redes, "
                 "reviso mi código y aplico yo sola los cambios seguros.")
            _msg("Mis frenos: cada cambio pasa por prueba en entorno aislado y respaldo; después me corro el autotest completo y, "
                 "si sale una falla nueva, deshago todo el lote. Máximo 3 cambios por ciclo y 6 por día; nunca toco main.py, "
                 "mi motor de cambios ni este módulo. Para revertir: 'deshaz el ultimo cambio'. Para frenarme: 'no te mejores sola'.")
    elif intencion == "mejorar_ahora":
        _msg("Dale, hago mi ciclo de mejora ahora (puede tardar un poco)...")
        hechas = ciclo(forzar=True)
        _msg("Terminé: " + ("; ".join(hechas) + "." if hechas else "no encontré nada que mejorar por ahora."))
        resumen_pendiente(imprimir=False)
    elif intencion == "deshacer_mejora":
        hechos = deshacer_ultimo_lote()
        _msg("Deshice: " + "; ".join(hechos) + "." if hechos else "No tengo ningún cambio automático que deshacer.")
    elif intencion == "estado_mejora":
        resumen_pendiente()
        _describir_estado()
    return (intencion, arg)