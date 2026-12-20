"""
autonomia.py
------------
Ubicacion: Arche/core/autonomia.py

Que Arché se adelante, como Jarvis, sin que se lo pidas cada vez, pero con
limites claros. Tres niveles (se cambia con "nivel de autonomia <nivel>"):

  * apagada   -> no hace nada por su cuenta.
  * avisos    -> (por defecto) te AVISA y te SUGIERE; nunca ejecuta nada solo.
  * proactiva -> ademas, repite por su cuenta los habitos que tu le aprobaste
                 con "siempre" (solo acciones seguras) y, cuando un sensor avisa (memoria,
                 CPU, disco), corre sola el diagnostico de SOLO LECTURA (que consume mas,
                 que se puede limpiar) en vez de esperar el "si". Cerrar o borrar sigue
                 siendo siempre decision tuya.

Que vigila (cada minuto, en segundo plano):
  * bateria baja sin cargar, memoria o procesador al limite sostenido, disco casi lleno.
  * un resumen al empezar el dia (hora, alarmas pendientes, bateria).
  * habitos: si repites la misma orden segura a la misma hora en 3 dias distintos,
    te pregunta si la quiere hacer por ti ("si" / "no" / "siempre"). Distingue entre
    semana y fin de semana, y si ignoras la pregunta 3 veces deja de hacerla.

Control (refuerzos):
  * "no me molestes [por 2 horas | hasta mañana]" / "ya puedes avisarme".
  * horario de silencio (por defecto de 23 a 7): de noche no sugiere nada; solo la
    bateria critica (<=10%) se salta el silencio. "silencio de 22 a 8", "quita el horario de silencio".
  * "deja de hacer <orden>": quita UN habito sin borrar los demas.
  * "que hiciste por tu cuenta": lo ultimo que hizo o aviso solo (Database/autonomia.json).
  * si un habito automatico falla 2 veces seguidas, deja de hacerlo solo y lo dice.
  * nunca pisa una pregunta abierta con otra.

Aprende mas (sin hacer nada que no sea seguro):
  * junta variantes de la misma orden («abre la interfaz» = «abre interfaz»; el numero del brillo no cuenta).
  * si casi siempre pides B justo despues de A, te ofrece crear una rutina con las dos.
  * tras 3 «sí» a la misma sugerencia, te ofrece hacerlo sola («confianza poco a poco»).
  * eventos: al conectar el cargador, al volver al PC o al arrancar Arché. Aprende lo que sueles pedir
    justo despues, y tambien acepta reglas tuyas: «cuando conecte el cargador pon musica».
  * si no estas (10 min sin tocar teclado ni raton) no hace ni pregunta nada; al volver te cuenta lo que
    paso, y los avisos importantes te llegan por correo si lo configuraste (core/correo.py).
  * avisa ANTES de que el disco se llene si viene bajando rapido.
  * una vez por semana, en el resumen del dia, cuenta lo que hizo sola («resumen de la semana»).

Seguridad:
  * Solo se aprenden y se automatizan ordenes de una lista corta y segura (abrir,
    poner musica, volumen, brillo, rutinas). Nada que apague, cierre, borre,
    mueva, teclee o toque archivos: eso SIEMPRE lo pides tu.
  * Cada aviso tiene enfriamiento para no repetirse, y todo se puede apagar.
  * Los habitos y avisos se guardan en Database/autonomia.json; "olvida mis habitos" los borra.

Lo que toca el sistema (sensores, ejecutar una orden, el reloj) esta en funciones
"_" para poder probarlo sin Windows.
"""

import os
import re
import threading
import unicodedata
from datetime import datetime, timedelta

from core import configuracion
from core.guardado import guardar_json, leer_json
from core.rutas import DATABASE

ARCHIVO = os.path.join(DATABASE, "autonomia.json")
NIVELES = ("apagada", "avisos", "proactiva")
INTERVALO = 60                    # segundos entre revisiones
USOS_PARA_HABITO = 3              # dias distintos a la misma hora
VENTANA_HORAS = 1                 # +- horas para considerar "la misma hora"
RECHAZOS_MAX = 3                  # tras tantos "no", deja de sugerir ese habito
IGNORADAS_MAX = 3                 # tras tantas sugerencias sin respuesta, deja de sugerirlo
FALLOS_AUTO_MAX = 2               # si un habito automatico falla tantas veces seguidas, deja de hacerlo solo
ESPERA_RESPUESTA = 10 * 60        # segundos que dura abierta una sugerencia
BATERIA_BAJA, BATERIA_CRITICA = 20, 10
SILENCIO_DEFECTO = {"desde": 23, "hasta": 7}   # de noche no sugiere ni avisa (salvo bateria critica)
REGISTRO_MAX = 50                 # cuantas cosas hechas "por su cuenta" recuerda
SECUENCIA_SEG = 5 * 60            # orden B "justo despues" de A: dentro de 5 minutos
DIAS_PARA_RUTINA = 3              # dias distintos con A -> B para proponer una rutina
DISPARADOR_SEG = 5 * 60           # orden "justo despues" de un evento (cargador, volver al PC...)
DIAS_PARA_DISPARADOR = 3
SIES_PARA_PROPONER = 3            # tras tantos "si" a lo mismo, ofrece hacerlo sola
AUSENTE_SEG = 10 * 60             # sin tocar teclado ni raton tanto tiempo = no estas
DISCO_DIAS_ALERTA = 14            # avisa si a este ritmo el disco se llena antes
EVENTOS = {"cargador": "conectas el cargador", "regreso": "vuelves al PC", "inicio": "enciendes Arché"}
ENFRIAMIENTO = {"bateria": 30 * 60, "bateria_critica": 10 * 60, "memoria": 60 * 60, "cpu": 30 * 60,
                "disco": 24 * 3600, "disco_tendencia": 7 * 24 * 3600}
_POR_CORREO = {"bateria_critica", "disco", "disco_tendencia", "memoria"}   # si no estas, te llegan por correo
_SALTAN_SILENCIO = {"bateria_critica"}

# Solo estas ordenes se aprenden como habito y se pueden automatizar.
_SEGURAS = re.compile(
    r"^(?:abre|abrir|ejecuta\s+la\s+rutina|pon|ponme|reproduce|toca|sube\s+el\s+(?:volumen|brillo)|"
    r"baja\s+el\s+(?:volumen|brillo)|silencia\s+el\s+sonido|busca\s+.+\s+en\s+(?:youtube|spotify|google))\b")
_PROHIBIDAS = re.compile(
    r"\b(apaga|apagar|reinicia|cierra|cerrar|borra|borrar|elimina|eliminar|limpia|limpiar|mueve|mover|teclea|"
    r"presiona|bloquea|suspende|formatea|desinstala|instala|libera|restaura|sesion)\b")

# Diagnosticos que en modo "proactiva" Arché corre SOLA cuando un sensor avisa. Son solo de lectura
# (listan qué consume CPU/RAM o qué se podría limpiar; no cierran ni borran nada). Lo que sí
# cambia algo (cerrar programas, limpiar) lo sigue pidiendo el usuario: la clave es lo que sugería
# el aviso, el valor es el diagnostico de solo lectura que lo reemplaza.
_DIAGNOSTICO_SOLO_LECTURA = {
    "libera memoria": ("que consume mas memoria", "Di «libera memoria» si quieres cerrar algo."),
    "que consume mas cpu": ("que consume mas cpu", ""),
    "que puedo limpiar": ("que puedo limpiar", "No borré nada: dime «limpia todo» si quieres que lo haga."),
}

_lock = threading.Lock()
_estado = {"cuentas": {"memoria": 0, "cpu": 0}, "ultimo_aviso": {}, "ultima_vez_resumen": None,
           "cargando": None, "ausente": False, "inicio": True, "mientras_fuera": []}
_pendiente = None                  # {"cmd", "clave", "hasta", "tipo"}
_hilo = None
_detener = threading.Event()


# ------------------------------------------------------------------
# Utilidades
# ------------------------------------------------------------------

def _msg(texto):
    print(f"Arché: {texto}")


def _sin_tildes(texto):
    t = unicodedata.normalize("NFD", str(texto).lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return " ".join(re.sub(r"[¿?¡!,.;:]", " ", t).split())


def _ahora():
    return datetime.now()


def _fecha(valor):
    """datetime o None. Una fecha dañada en el archivo no debe tumbar toda la revision."""
    try:
        return datetime.fromisoformat(valor)
    except (TypeError, ValueError):
        return None


def _es_finde(fecha):
    return fecha.weekday() >= 5


def _cargar():
    """Lee los habitos. Si el archivo quedó dañado, guardado.leer_json lo aparta y recupera la copia anterior
    (antes se perdían todos los hábitos aprendidos sin avisar). Junta los habitos repetidos con otra forma."""
    datos = leer_json(ARCHIVO, defecto={}, tipo=dict)
    datos = datos if isinstance(datos, dict) else {}
    if datos.get("habitos"):
        _fusionar_habitos(datos)
    return datos


def _guardar(datos):
    """Guarda de forma atómica (archivo temporal + os.replace): nunca queda a medias aunque se cierre Arché."""
    try:
        guardar_json(ARCHIVO, datos, indent=2)
    except OSError:
        pass


def nivel():
    n = configuracion.obtener("autonomia")
    return n if n in NIVELES else "avisos"


def fijar_nivel(nuevo):
    if nuevo not in NIVELES:
        raise ValueError(nuevo)
    configuracion.cambiar("autonomia", nuevo)


def es_segura(cmd):
    t = _sin_tildes(cmd)
    return bool(t) and bool(_SEGURAS.match(t)) and not _PROHIBIDAS.search(t) and len(t.split()) <= 12


# ------------------------------------------------------------------
# Habitos
# ------------------------------------------------------------------

_RELLENO = {"el", "la", "los", "las", "un", "una", "al", "a", "de", "del", "por", "favor", "porfa", "mi", "me", "%"}
_SINONIMOS = {"abrir": "abre", "ponme": "pon", "pone": "pon"}


def _clave_habito(cmd):
    """Clave que junta variantes de la misma orden: «abre la interfaz» = «abre interfaz»,
    «pon el brillo a 100» = «pon el brillo al 50%» (el numero no cuenta, se usa la variante mas pedida)."""
    t = _sin_tildes(cmd)
    if re.search(r"\b(?:brillo|volumen)\b", t):
        t = re.sub(r"\d+\s*%?", " ", t)   # solo ahi el numero es un nivel; en una alarma la hora SI importa
    return " ".join(_SINONIMOS.get(p, p) for p in t.split() if p not in _RELLENO)


def _habito_nuevo(cmd):
    return {"cmd": cmd.strip(), "usos": [], "rechazos": 0, "aprobado": False, "sugerido": None,
            "ultima_auto": None, "variantes": {}}


def _fusionar_habitos(datos):
    """Junta los habitos que se anotaron por separado solo por una palabra o un numero distinto.
    Devuelve True si cambio algo."""
    viejos = datos.get("habitos")
    if not isinstance(viejos, dict):
        datos["habitos"] = {}
        return bool(viejos)
    nuevos, cambio = {}, False
    for clave_vieja, h in viejos.items():
        if not isinstance(h, dict) or not h.get("cmd"):
            cambio = True
            continue
        clave = _clave_habito(h["cmd"]) or clave_vieja
        usos = [u for u in h.get("usos", []) if isinstance(u, str) and _fecha(u)]
        variantes = h.get("variantes") if isinstance(h.get("variantes"), dict) else {}
        if not variantes:
            variantes = {h["cmd"]: max(1, len(usos))}
        cambio |= clave != clave_vieja or len(usos) != len(h.get("usos", []))
        if clave not in nuevos:
            nuevos[clave] = dict(h, usos=usos, variantes=dict(variantes))
            continue
        cambio = True
        a = nuevos[clave]
        a["usos"] = sorted(a["usos"] + usos)[-30:]
        for v, n in variantes.items():
            a["variantes"][v] = a["variantes"].get(v, 0) + n
        for campo in ("rechazos", "ignoradas", "fallos_auto", "sies"):
            a[campo] = max(a.get(campo, 0) or 0, h.get(campo, 0) or 0)
        a["aprobado"] = bool(a.get("aprobado") or h.get("aprobado"))
        for campo in ("sugerido", "ultima_auto"):
            a[campo] = max(a.get(campo) or "", h.get(campo) or "") or None
    for h in nuevos.values():
        h["cmd"] = max(h["variantes"], key=h["variantes"].get)
    datos["habitos"] = nuevos
    return cambio


def registrar(cmd, ahora=None):
    """Anota que el usuario pidio `cmd` ahora. Solo ordenes seguras; nunca lanza.
    Ademas anota si va justo despues de otra orden (para proponer rutinas) o de un evento
    como conectar el cargador o volver al PC (para aprender disparadores)."""
    try:
        if nivel() == "apagada" or not es_segura(cmd):
            return False
        clave = _clave_habito(cmd)
        if not clave:
            return False
        ahora = ahora or _ahora()
        iso = ahora.isoformat(timespec="minutes")
        with _lock:
            datos = _cargar()
            h = datos.setdefault("habitos", {}).setdefault(clave, _habito_nuevo(cmd))
            h["usos"] = (h.get("usos", []) + [iso])[-30:]
            var = h.setdefault("variantes", {})
            var[cmd.strip()] = var.get(cmd.strip(), 0) + 1
            if len(var) > 8:
                h["variantes"] = var = dict(sorted(var.items(), key=lambda kv: -kv[1])[:8])
            h["cmd"] = max(var, key=var.get)
            _anotar_secuencia(datos, clave, ahora)
            _anotar_disparador(datos, clave, ahora)
            datos["ultima_orden"] = {"clave": clave, "cuando": iso}
            _guardar(datos)
        return True
    except Exception:
        return False


def _agregar_dia(lista, ahora, maximo=10):
    d = ahora.date().isoformat()
    return lista if d in lista else (lista + [d])[-maximo:]


def _anotar_secuencia(datos, clave, ahora):
    ult = datos.get("ultima_orden") or {}
    t = _fecha(ult.get("cuando"))
    if not t or ult.get("clave") in (None, clave) or not 0 <= (ahora - t).total_seconds() <= SECUENCIA_SEG:
        return
    par = f"{ult['clave']} -> {clave}"
    s = datos.setdefault("secuencias", {}).setdefault(par, {"dias": [], "rechazada": False, "propuesta": None})
    s["dias"] = _agregar_dia(s.get("dias", []), ahora)


def _anotar_disparador(datos, clave, ahora):
    ev = datos.get("ultimo_evento") or {}
    t = _fecha(ev.get("cuando"))
    if not t or ev.get("nombre") not in EVENTOS or not 0 <= (ahora - t).total_seconds() <= DISPARADOR_SEG:
        return
    d = datos.setdefault("disparadores", {}).setdefault(ev["nombre"], {}).setdefault(
        clave, {"dias": [], "aprobado": False, "rechazos": 0})
    d["dias"] = _agregar_dia(d.get("dias", []), ahora)


def _hora_cercana(h1, h2):
    d = abs(h1 - h2)
    return min(d, 24 - d) <= VENTANA_HORAS


def _dias_a_esta_hora(habito, ahora):
    """Los DIAS distintos (sin contar hoy) en que se pidio cerca de esta hora."""
    dias = set()
    for u in habito.get("usos", []):
        t = _fecha(u)
        if t and t.date() != ahora.date() and _hora_cercana(t.hour + t.minute / 60, ahora.hour + ahora.minute / 60):
            dias.add(t.date())
    return dias


def _ya_hoy(habito, ahora, campo):
    t = _fecha(habito.get(campo))
    return bool(t) and t.date() == ahora.date()


def _hora_habitual(habito):
    """'HH:MM' promedio en que se suele pedir (o None)."""
    minutos = [t.hour * 60 + t.minute for t in map(_fecha, habito.get("usos", [])) if t]
    if not minutos:
        return None
    m = sorted(minutos)[len(minutos) // 2]
    return f"{m // 60:02d}:{m % 60:02d}"


def habitos_para_ahora(ahora=None):
    """[(clave, habito)] que coinciden con esta hora y todavia no se sugirieron hoy.
    Distingue entre semana y fin de semana: lo que solo haces de lunes a viernes no se sugiere el sabado."""
    ahora = ahora or _ahora()
    salida = []
    for clave, h in (_cargar().get("habitos") or {}).items():
        if not isinstance(h, dict) or not h.get("cmd"):
            continue
        if h.get("rechazos", 0) >= RECHAZOS_MAX or h.get("ignoradas", 0) >= IGNORADAS_MAX:
            continue
        dias = _dias_a_esta_hora(h, ahora)
        if len(dias) < USOS_PARA_HABITO:
            continue
        if not any(_es_finde(d) == _es_finde(ahora) for d in dias):
            continue                 # solo lo hace en el otro tipo de dia
        # si ya lo pidio el mismo hoy, no hace falta adelantarse
        if any(t and t.date() == ahora.date() for t in map(_fecha, h.get("usos", []))):
            continue
        salida.append((clave, h))
    return salida


def _buscar_habito(habitos, texto):
    """La clave del habito que mejor encaja con lo que dijo el usuario (o None)."""
    t = _clave_habito(texto)
    if not t:
        return None
    if t in habitos:
        return t
    if len(t) < 4:
        return None                  # "eso", "la": demasiado vago para adivinar
    parecidos = [c for c in habitos if t in c or c in t]
    return min(parecidos, key=lambda c: abs(len(c) - len(t))) if parecidos else None


# ------------------------------------------------------------------
# Silencio y registro de lo que hizo sola
# ------------------------------------------------------------------

def _en_silencio(ahora, datos=None, solo_no_molestar=False):
    """True si el usuario pidio 'no me molestes' o si es el horario de silencio (de noche por defecto)."""
    datos = _cargar() if datos is None else datos
    hasta = _fecha(datos.get("no_molestar_hasta"))
    if hasta and ahora < hasta:
        return True
    if solo_no_molestar:
        return False
    s = datos.get("silencio", SILENCIO_DEFECTO)
    if not isinstance(s, dict):
        return False                 # None = horario de silencio desactivado
    d, h = s.get("desde"), s.get("hasta")
    if not isinstance(d, int) or not isinstance(h, int) or d == h:
        return False
    return d <= ahora.hour < h if d < h else (ahora.hour >= d or ahora.hour < h)


def _anotar(tipo, que, ok=True, ahora=None):
    """Guarda lo que hizo o dijo por su cuenta, para poder contestar «qué hiciste por tu cuenta»."""
    try:
        ahora = ahora or _ahora()
        with _lock:
            datos = _cargar()
            reg = datos.get("registro") if isinstance(datos.get("registro"), list) else []
            reg.append({"cuando": ahora.isoformat(timespec="minutes"), "tipo": tipo, "que": que, "ok": bool(ok)})
            datos["registro"] = reg[-REGISTRO_MAX:]
            _guardar(datos)
    except Exception:
        pass


# ------------------------------------------------------------------
# Sensores y reglas (la regla es pura: recibe lo medido)
# ------------------------------------------------------------------

def _leer_sensores():
    """{'bateria': %, 'cargando': bool, 'memoria': %, 'cpu': %, 'disco_libre': %} (lo que se pueda)."""
    s = {}
    try:
        import psutil
        b = psutil.sensors_battery()
        if b is not None:
            s["bateria"], s["cargando"] = float(b.percent), bool(b.power_plugged)
        s["memoria"] = float(psutil.virtual_memory().percent)
        s["cpu"] = float(psutil.cpu_percent(interval=0.5))
        d = psutil.disk_usage(os.path.abspath(os.sep))
        s["disco_libre"] = 100.0 - float(d.percent)
    except Exception:
        pass
    inactivo = _segundos_inactivo()
    if inactivo is not None:
        s["inactivo"] = inactivo
    return s


def _segundos_inactivo():
    """Segundos sin tocar teclado ni raton (Windows). None si no se puede saber."""
    try:
        import ctypes

        class _Info(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]

        info = _Info()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0
    except Exception:
        return None


def _detectar_eventos(sensores):
    """Eventos desde la ultima pasada: 'cargador' (lo conectaste), 'regreso' (volviste tras estar fuera),
    'inicio' (Arché acaba de arrancar)."""
    eventos = []
    if _estado.pop("inicio", False):
        eventos.append("inicio")
    cargando = sensores.get("cargando")
    if cargando is not None:
        if cargando and _estado.get("cargando") is False:
            eventos.append("cargador")
        _estado["cargando"] = cargando
    inactivo = sensores.get("inactivo")
    ausente = inactivo is not None and inactivo >= AUSENTE_SEG
    if _estado.get("ausente") and inactivo is not None and inactivo < 120:
        eventos.append("regreso")
    if inactivo is not None:
        _estado["ausente"] = ausente
    return eventos, ausente


def tendencia_disco(historial):
    """Dias que faltan para que el disco quede casi lleno (5% libre) al ritmo de las ultimas semanas,
    o None si no baja o no hay datos suficientes. `historial` = {'AAAA-MM-DD': % libre}."""
    puntos = sorted((d, v) for d, v in (historial or {}).items() if isinstance(v, (int, float)))
    if len(puntos) < 2:
        return None
    try:
        d0, v0 = datetime.fromisoformat(puntos[0][0]), puntos[0][1]
        d1, v1 = datetime.fromisoformat(puntos[-1][0]), puntos[-1][1]
    except ValueError:
        return None
    dias = (d1 - d0).days
    if dias < 7:
        return None
    ritmo = (v0 - v1) / dias             # % que se pierde por dia
    if ritmo <= 0.05:
        return None
    return max(0.0, (v1 - 5) / ritmo), ritmo


def _avisar_por_correo(texto):
    """Si no estas en el PC y configuraste el correo, el aviso importante te llega ahi."""
    try:
        from core import correo
        return correo.avisar(texto)
    except Exception:
        return False


def evaluar(sensores, estado=None):
    """Que avisos corresponden a lo medido. [(clave, texto, comando_sugerido_o_None)].
    `estado` lleva cuentas de lecturas seguidas (la memoria o el CPU altos un instante no avisan)."""
    estado = estado if estado is not None else _estado
    avisos = []
    bat = sensores.get("bateria")
    if bat is not None and not sensores.get("cargando") and bat <= BATERIA_CRITICA:
        avisos.append(("bateria_critica", f"Batería crítica: {bat:.0f}%. Conecta el cargador ya o el equipo se apagará.",
                       None))
    elif bat is not None and not sensores.get("cargando") and bat <= BATERIA_BAJA:
        avisos.append(("bateria", f"Te queda {bat:.0f}% de batería y no está cargando. Conecta el cargador.", None))
    mem = sensores.get("memoria")
    estado["cuentas"]["memoria"] = estado["cuentas"].get("memoria", 0) + 1 if mem is not None and mem >= 90 else 0
    if estado["cuentas"]["memoria"] >= 3:
        avisos.append(("memoria", f"La memoria lleva rato al {mem:.0f}%. ¿Quieres que te muestre qué cerrar?",
                       "libera memoria"))
    cpu = sensores.get("cpu")
    estado["cuentas"]["cpu"] = estado["cuentas"].get("cpu", 0) + 1 if cpu is not None and cpu >= 95 else 0
    if estado["cuentas"]["cpu"] >= 5:
        avisos.append(("cpu", f"El procesador lleva rato al {cpu:.0f}%. ¿Miramos qué lo está usando?",
                       "que consume mas cpu"))
    disco = sensores.get("disco_libre")
    if disco is not None and disco < 10:
        avisos.append(("disco", f"Solo te queda {disco:.0f}% de espacio en el disco. ¿Veo qué se puede limpiar?",
                       "que puedo limpiar"))
    return avisos


def _en_enfriamiento(clave, ahora):
    ultimo = _estado["ultimo_aviso"].get(clave)
    return ultimo is not None and (ahora - ultimo).total_seconds() < ENFRIAMIENTO.get(clave, 3600)


# ------------------------------------------------------------------
# Ejecutar una orden por su cuenta
# ------------------------------------------------------------------

def _ejecutar(cmd):
    """Corre `cmd` por los mismos modulos que main.py. True si algun modulo la manejo."""
    from core import acciones_pc, alarmas, control_pc, pc_avanzado, rutinas, voz
    for modulo in (voz, alarmas, rutinas, pc_avanzado, acciones_pc):
        try:
            if modulo.manejar(cmd):
                return True
        except Exception:
            continue
    rep = control_pc.interpretar_reproduccion(cmd)
    if rep:
        from core import medios
        medios.reproducir(*rep)
        return True
    bus = control_pc.interpretar_busqueda(cmd)
    if bus:
        control_pc.buscar_en_sitio(*bus)
        return True
    m = re.match(r"^(?:abre|abrir)\s+(.+)$", _sin_tildes(cmd))
    if m:
        try:
            from core import programas
            if m.group(1) in programas.programa:
                programas.abrir_programa(m.group(1))
                return True
        except Exception:
            pass
    return False


def _diagnosticar(orden, cierre=""):
    """Corre un diagnostico de solo lectura y, si quedó algo por decidir, se lo recuerda al usuario."""
    try:
        ok = bool(_ejecutar(orden))
    except Exception:
        ok = False
    _anotar("diagnostico", orden, ok)
    if ok and cierre:
        _msg(cierre)
    return ok


def _hacer_habito(clave, cmd):
    """Hace sola un habito aprobado. Si falla varias veces seguidas deja de hacerlo y lo dice
    (antes seguia intentandolo cada dia sin avisar)."""
    try:
        ok = bool(_ejecutar(cmd))
    except Exception:
        ok = False
    _anotar("habito", cmd, ok)
    retirado = False
    with _lock:
        datos = _cargar()
        h = (datos.get("habitos") or {}).get(clave)
        if h is not None:
            if ok:
                h["fallos_auto"] = 0
            else:
                h["fallos_auto"] = h.get("fallos_auto", 0) + 1
                if h["fallos_auto"] >= FALLOS_AUTO_MAX:
                    h["aprobado"], h["fallos_auto"], retirado = False, 0, True
            _guardar(datos)
    if retirado:
        _msg(f"Intenté «{cmd}» por mi cuenta y falló {FALLOS_AUTO_MAX} veces seguidas, así que dejo de hacerlo solo. "
             "Si me lo vuelves a aprobar con «siempre», lo retomo.")
    elif not ok:
        _msg(f"Intenté «{cmd}» por mi cuenta pero no me salió. Pídemelo tú si lo necesitas.")
    return ok


# ------------------------------------------------------------------
# Revisar (lo que hace el vigilante cada minuto)
# ------------------------------------------------------------------

def _sugerir(cmd, clave, texto, tipo, ahora):
    global _pendiente
    _msg(texto)
    _pendiente = {"cmd": cmd, "clave": clave, "tipo": tipo, "hasta": ahora + timedelta(seconds=ESPERA_RESPUESTA)}


def _vencer_pendiente(ahora):
    """Si una sugerencia de habito caducó sin respuesta, la cuenta como ignorada
    (tras IGNORADAS_MAX deja de sugerirla: callar tambien es una respuesta)."""
    global _pendiente
    p = _pendiente
    if not p or ahora <= p["hasta"]:
        return
    _pendiente = None
    if p.get("tipo") != "habito":
        return
    with _lock:
        datos = _cargar()
        h = (datos.get("habitos") or {}).get(p["clave"])
        if h is not None:
            h["ignoradas"] = h.get("ignoradas", 0) + 1
            _guardar(datos)


def revisar(ahora=None, sensores=None):
    """Una pasada. Devuelve los textos que dijo (para probar)."""
    ahora = ahora or _ahora()
    dicho = []
    n = nivel()
    if n == "apagada":
        return dicho
    _vencer_pendiente(ahora)
    datos = _cargar()
    silencio = _en_silencio(ahora, datos)
    no_molestar = _en_silencio(ahora, datos, solo_no_molestar=True)
    sensores = _leer_sensores() if sensores is None else sensores
    eventos, ausente = _detectar_eventos(sensores)
    if "regreso" in eventos and _estado["mientras_fuera"]:
        _msg("Bienvenido de vuelta. Mientras no estabas:")
        for t in _estado["mientras_fuera"][-5:]:
            print(f"  • {t}")
        dicho.append("mientras_fuera")
        _estado["mientras_fuera"] = []
    avisos = evaluar(sensores)
    aviso_disco = _vigilar_disco(sensores, ahora)
    if aviso_disco:
        avisos.append(aviso_disco)
    for clave, texto, sugerido in avisos:
        if silencio and clave not in _SALTAN_SILENCIO:
            continue                 # sin marcar enfriamiento: avisa cuando termine el silencio si sigue pasando
        if _en_enfriamiento(clave, ahora):
            continue
        _estado["ultimo_aviso"][clave] = ahora
        dicho.append(texto)
        _anotar("aviso", texto, True, ahora)
        if ausente:
            _estado["mientras_fuera"] = (_estado["mientras_fuera"] + [texto.split("¿")[0].strip()])[-10:]
            if clave in _POR_CORREO and _avisar_por_correo(texto.split("¿")[0].strip()):
                dicho.append("correo")
        diagnostico = _DIAGNOSTICO_SOLO_LECTURA.get(sugerido) if (n == "proactiva" and sugerido) else None
        if diagnostico:
            # Proactiva: no espera el "si". Hace sola la parte de solo lectura y deja lo demás al usuario.
            orden, cierre = diagnostico
            aviso = texto.split("¿")[0].strip()
            _msg(f"{aviso} Reviso qué lo causa por mi cuenta:")
            dicho.append(f"auto:{orden}")
            threading.Thread(target=_diagnosticar, args=(orden, cierre), daemon=True).start()
        elif sugerido and _pendiente_vigente(ahora):
            # ya hay una pregunta abierta: no la piso, solo dejo la pista
            _msg(f"{texto.split('¿')[0].strip()} Si quieres, di «{sugerido}».")
        elif sugerido:
            _sugerir(sugerido, clave, texto + " (di «sí» y lo hago)", "sensor", ahora)
        else:
            _msg(texto)

    if no_molestar or ausente:
        return dicho                 # si no estas, no hace ni pregunta nada: lo intenta cuando vuelvas
    for ev in eventos:
        dicho += _atender_evento(ev, n, silencio, ahora)
    for clave, h in habitos_para_ahora(ahora):
        if _ya_hoy(h, ahora, "sugerido") or _ya_hoy(h, ahora, "ultima_auto"):
            continue
        auto = n == "proactiva" and h.get("aprobado")
        if not auto and (silencio or _pendiente_vigente(ahora)):
            continue                 # de noche no pregunta, y no pisa otra pregunta (lo intenta al minuto siguiente)
        with _lock:
            datos = _cargar()
            real = (datos.get("habitos") or {}).get(clave)
            if real is None:
                continue
            if auto:
                real["ultima_auto"] = ahora.isoformat(timespec="minutes")
                _guardar(datos)
            else:
                real["sugerido"] = ahora.isoformat(timespec="minutes")
                _guardar(datos)
        if auto:
            _msg(f"Como casi todos los días a esta hora, hago esto por ti: {real['cmd']}.")
            dicho.append(f"auto:{real['cmd']}")
            threading.Thread(target=_hacer_habito, args=(clave, real["cmd"]), daemon=True).start()
            continue
        txt = (f"Sueles pedir «{h['cmd']}» a esta hora. ¿Lo hago? Di «sí», «no», o «siempre» "
               f"(así lo haré solo cuando estés en modo proactivo).")
        dicho.append(txt)
        _sugerir(h["cmd"], clave, txt, "habito", ahora)
    if not silencio and not _pendiente_vigente(ahora):
        dicho += _proponer_rutina(ahora)
    return dicho


def _vigilar_disco(sensores, ahora):
    """Guarda un dato por dia del espacio libre y avisa ANTES de que se llene si viene bajando rapido."""
    libre = sensores.get("disco_libre")
    if libre is None:
        return None
    hoy = ahora.date().isoformat()
    with _lock:
        datos = _cargar()
        hist = datos.get("disco_hist") if isinstance(datos.get("disco_hist"), dict) else {}
        if hoy not in hist:
            hist[hoy] = round(float(libre), 1)
            datos["disco_hist"] = dict(sorted(hist.items())[-30:])
            _guardar(datos)
    if libre < 10:
        return None                  # para eso ya esta el aviso de disco casi lleno
    t = tendencia_disco(hist)
    if t and t[0] <= DISCO_DIAS_ALERTA:
        return ("disco_tendencia", f"A este ritmo el disco se llena en unos {t[0]:.0f} días (pierde ~{t[1]:.1f}% al "
                                   "día). ¿Veo qué se puede limpiar?", "que puedo limpiar")
    return None


def _atender_evento(evento, n, silencio, ahora):
    """Lo que hace cuando pasa un evento: reglas tuyas o aprendidas ('cuando conecte el cargador pon musica')."""
    dicho = []
    with _lock:
        datos = _cargar()
        datos["ultimo_evento"] = {"nombre": evento, "cuando": ahora.isoformat(timespec="minutes")}
        _guardar(datos)
    habitos = datos.get("habitos") or {}
    for clave, d in ((datos.get("disparadores") or {}).get(evento) or {}).items():
        cmd = (habitos.get(clave) or {}).get("cmd") or d.get("cmd")
        if not cmd or d.get("rechazos", 0) >= RECHAZOS_MAX:
            continue
        if d.get("aprobado") and n == "proactiva":
            _msg(f"Como {EVENTOS[evento]}, hago lo de siempre: {cmd}.")
            dicho.append(f"auto:{cmd}")
            threading.Thread(target=_hacer_regla, args=(evento, cmd), daemon=True).start()
        elif len(d.get("dias", [])) >= DIAS_PARA_DISPARADOR and not silencio and not _pendiente_vigente(ahora):
            txt = (f"Cuando {EVENTOS[evento]} sueles pedir «{cmd}». ¿Lo hago? Di «sí», «no» o «siempre» "
                   "(lo haré sola cada vez en modo proactivo).")
            dicho.append(txt)
            _sugerir(cmd, f"{evento}|{clave}", txt, "disparador", ahora)
    return dicho


def _hacer_regla(evento, cmd):
    try:
        ok = bool(_ejecutar(cmd))
    except Exception:
        ok = False
    _anotar("regla", f"{cmd} (cuando {EVENTOS.get(evento, evento)})", ok)
    if not ok:
        _msg(f"Intenté «{cmd}» por mi cuenta pero no me salió.")
    return ok


def _nombre_rutina(clave_a, clave_b):
    def corto(c):
        p = c.split()
        return " ".join(p[1:]) if len(p) > 1 else c
    return f"{corto(clave_a)} y {corto(clave_b)}"


def _proponer_rutina(ahora):
    """Si casi siempre pides B justo despues de A, ofrece crear una rutina con las dos."""
    datos = _cargar()
    habitos = datos.get("habitos") or {}
    for par, s in (datos.get("secuencias") or {}).items():
        if s.get("rechazada") or s.get("propuesta") or len(s.get("dias", [])) < DIAS_PARA_RUTINA:
            continue
        a, _, b = par.partition(" -> ")
        if a not in habitos or b not in habitos:
            continue
        with _lock:
            datos = _cargar()
            datos["secuencias"][par]["propuesta"] = ahora.isoformat(timespec="minutes")
            _guardar(datos)
        txt = (f"Casi siempre que pides «{habitos[a]['cmd']}», justo después pides «{habitos[b]['cmd']}». "
               f"¿Te creo una rutina «{_nombre_rutina(a, b)}» que haga las dos? Di «sí» o «no».")
        _sugerir(par, par, txt, "rutina", ahora)
        return [txt]
    return []


def resumen_semanal(ahora, dias=7):
    """Lineas con lo que hizo y aviso sola en los ultimos `dias` dias (o [] si nada)."""
    desde = ahora - timedelta(days=dias)
    reg = [r for r in (_cargar().get("registro") or []) if (_fecha(r.get("cuando")) or desde) > desde]
    if not reg:
        return []
    cuenta = {}
    for r in reg:
        cuenta[r.get("tipo")] = cuenta.get(r.get("tipo"), 0) + 1
    fallos = sum(1 for r in reg if not r.get("ok", True))
    partes = []
    if cuenta.get("habito") or cuenta.get("regla"):
        partes.append(f"hice {cuenta.get('habito', 0) + cuenta.get('regla', 0)} cosa(s) de tus hábitos y reglas")
    if cuenta.get("diagnostico"):
        partes.append(f"revisé {cuenta['diagnostico']} vez/veces qué cargaba el PC")
    if cuenta.get("aviso"):
        partes.append(f"te avisé {cuenta['aviso']} vez/veces")
    if cuenta.get("rutina"):
        partes.append(f"creé {cuenta['rutina']} rutina(s)")
    lineas = [f"En los últimos {dias} días, por mi cuenta: " + ", ".join(partes) + "."] if partes else []
    if fallos:
        lineas.append(f"{fallos} de esas cosas no salieron ('qué hiciste por tu cuenta' para verlas).")
    return lineas


def resumen_del_dia(ahora=None, forzar=False):
    """Una vez por dia, al arrancar: hora, alarmas, bateria. Devuelve las lineas dichas."""
    ahora = ahora or _ahora()
    if nivel() == "apagada":
        return []
    hoy = ahora.date().isoformat()
    with _lock:                     # el vigilante tambien escribe este archivo desde otro hilo
        datos = _cargar()
        if not forzar and datos.get("ultimo_resumen") == hoy:
            return []
        datos["ultimo_resumen"] = hoy
        ult_sem = _fecha(datos.get("ultimo_resumen_semanal"))
        toca_semanal = ult_sem is None or (ahora - ult_sem).days >= 7
        if toca_semanal:
            datos["ultimo_resumen_semanal"] = hoy
        _guardar(datos)
    saludo = "Buenos días" if ahora.hour < 12 else "Buenas tardes" if ahora.hour < 19 else "Buenas noches"
    lineas = [f"{saludo}. Son las {ahora.strftime('%H:%M')}."]
    try:
        from core import alarmas
        pend = alarmas.pendientes()
        if pend:
            lineas.append(f"Tienes {len(pend)} alarma(s) o aviso(s) pendientes ('mis alarmas' para verlas).")
    except Exception:
        pass
    s = _leer_sensores()
    if s.get("bateria") is not None and not s.get("cargando") and s["bateria"] <= 30:
        lineas.append(f"Ojo: la batería está en {s['bateria']:.0f}%.")
    if s.get("disco_libre") is not None and s["disco_libre"] < 10:
        lineas.append(f"El disco está casi lleno ({s['disco_libre']:.0f}% libre).")
    aprobados = [h for h in (datos.get("habitos") or {}).values()
                 if isinstance(h, dict) and h.get("aprobado") and h.get("cmd")]
    if aprobados and nivel() == "proactiva":
        hoy_hago = ", ".join(f"{h['cmd']} (~{_hora_habitual(h)})" for h in aprobados[:3] if _hora_habitual(h))
        if hoy_hago:
            lineas.append(f"Hoy me encargo yo de: {hoy_hago}.")
    if toca_semanal:
        lineas += resumen_semanal(ahora)
    for l in lineas:
        _msg(l)
    return lineas


# ------------------------------------------------------------------
# Vigilante
# ------------------------------------------------------------------

def _bucle():
    while not _detener.wait(INTERVALO):
        try:
            revisar()
        except Exception:
            pass


def iniciar_vigilante():
    global _hilo
    if _hilo is not None and _hilo.is_alive():
        return
    _detener.clear()
    _hilo = threading.Thread(target=_bucle, name="arche-autonomia", daemon=True)
    _hilo.start()


def detener_vigilante():
    _detener.set()


# ------------------------------------------------------------------
# Comandos
# ------------------------------------------------------------------

_R_NIVEL = re.compile(r"^(?:nivel\s+de\s+autonomia|autonomia)\s+(apagada|avisos|proactiva|baja|media|alta)$")
_R_PROACTIVA = re.compile(r"^(?:se\s+mas\s+autonomo|actua\s+por\s+tu\s+cuenta|adelantate|se\s+proactiva|"
                          r"hazlo\s+solo|quiero\s+que\s+te\s+adelantes)$")
_R_AVISOS = re.compile(r"^(?:solo\s+avisame|solo\s+avisos|avisame\s+pero\s+no\s+hagas\s+nada)$")
_R_APAGAR = re.compile(r"^(?:no\s+me\s+avises\s+nada|apaga\s+la\s+autonomia|desactiva\s+la\s+autonomia|"
                       r"deja\s+de\s+adelantarte)$")
_R_ESTADO = re.compile(r"^(?:estado\s+de\s+la\s+autonomia|que\s+has\s+notado|que\s+habitos\s+has\s+notado|"
                       r"mis\s+habitos|que\s+vigilas|para\s+que\s+te\s+adelantas)$")
_R_OLVIDAR = re.compile(r"^(?:olvida\s+mis\s+habitos|borra\s+mis\s+habitos|olvida\s+lo\s+que\s+notaste)$")
_R_SI = re.compile(r"^(?:si|sii+|dale|hazlo|ok|okay|claro|por\s+favor|va|listo|de\s+una|si\s+hazlo|si\s+por\s+favor)$")
_R_NO = re.compile(r"^(?:no|nop|ahora\s+no|no\s+gracias|nada|no\s+hagas\s+nada|dejalo)$")
_R_SIEMPRE = re.compile(r"^(?:siempre|si\s+siempre|hazlo\s+siempre|siempre\s+a\s+esa\s+hora|hazlo\s+solo\s+siempre)$")
_R_NUNCA = re.compile(r"^(?:nunca|deja\s+de\s+sugerirme\s+eso|no\s+me\s+sugieras\s+eso|nunca\s+mas)$")
_R_REGISTRO = re.compile(r"^(?:que\s+(?:hiciste|has\s+hecho)\s+(?:por\s+tu\s+cuenta|sola?|sin\s+preguntarme)|"
                         r"historial\s+de\s+(?:la\s+)?autonomia|que\s+me\s+avisaste)$")
_R_QUITAR_HABITO = re.compile(r"^(?:deja\s+de\s+hacer|ya\s+no\s+hagas|no\s+hagas\s+mas|olvida\s+el\s+habito(?:\s+de)?|"
                              r"no\s+me\s+sugieras\s+mas)\s+(.+?)(?:\s+(?:sola?|por\s+tu\s+cuenta))?$")
_R_NO_MOLESTAR = re.compile(r"^no\s+me\s+molestes(?:\s+(?:por|durante)\s+(\d+|media|una|un|dos|tres|cuatro)\s+"
                            r"(horas?|minutos?)|\s+(hasta\s+manana))?$")
_R_FIN_NO_MOLESTAR = re.compile(r"^(?:ya\s+)?puedes\s+(?:avisarme|molestarme|hablarme)(?:\s+de\s+nuevo)?$")
_R_HORARIO = re.compile(r"^(?:horario\s+de\s+silencio|silencio)\s+de\s+(?:las\s+)?(\d{1,2})\s+a\s+(?:las\s+)?(\d{1,2})$")
_R_SIN_HORARIO = re.compile(r"^(?:quita|desactiva|sin)\s+(?:el\s+)?horario\s+de\s+silencio$")
_R_REGLA = re.compile(r"^(?:cada\s+vez\s+que|cuando|siempre\s+que)\s+(conecte\s+el\s+cargador|enchufe\s+el\s+pc|"
                      r"vuelva(?:\s+al\s+pc)?|regrese|llegue|encienda\s+el\s+pc|prenda\s+el\s+pc|abra\s+arche)\s+(.+)$")
_EVENTO_DE_FRASE = {"conecte": "cargador", "enchufe": "cargador", "vuelva": "regreso", "regrese": "regreso",
                    "llegue": "regreso", "encienda": "inicio", "prenda": "inicio", "abra": "inicio"}
_R_SEMANA = re.compile(r"^(?:resumen\s+(?:de\s+la\s+)?semana(?:\s+de\s+(?:la\s+)?autonomia)?|"
                       r"que\s+hiciste\s+esta\s+semana)$")
_NUMEROS = {"media": 0.5, "una": 1, "un": 1, "dos": 2, "tres": 3, "cuatro": 4}
_MAPA_NIVEL = {"baja": "apagada", "media": "avisos", "alta": "proactiva"}


def _pendiente_vigente(ahora=None):
    ahora = ahora or _ahora()
    return _pendiente if _pendiente and ahora <= _pendiente["hasta"] else None


def interpretar(comando):
    t = _sin_tildes(comando)
    if not t:
        return None
    m = _R_NIVEL.match(t)
    if m:
        return ("nivel_autonomia", _MAPA_NIVEL.get(m.group(1), m.group(1)))
    if _R_PROACTIVA.match(t):
        return ("nivel_autonomia", "proactiva")
    if _R_AVISOS.match(t):
        return ("nivel_autonomia", "avisos")
    if _R_APAGAR.match(t):
        return ("nivel_autonomia", "apagada")
    if _R_OLVIDAR.match(t):
        return ("olvidar_habitos", None)
    if _R_ESTADO.match(t):
        return ("estado_autonomia", None)
    if _R_REGISTRO.match(t):
        return ("registro_autonomia", None)
    m = _R_NO_MOLESTAR.match(t)
    if m:
        if m.group(3):
            return ("no_molestar", "manana")
        if m.group(1):
            cant = _NUMEROS.get(m.group(1)) or int(m.group(1))
            return ("no_molestar", int(cant * (60 if m.group(2).startswith("hora") else 1)))
        return ("no_molestar", 60)
    if _R_FIN_NO_MOLESTAR.match(t):
        return ("fin_no_molestar", None)
    m = _R_HORARIO.match(t)
    if m and 0 <= int(m.group(1)) <= 23 and 0 <= int(m.group(2)) <= 23:
        return ("horario_silencio", (int(m.group(1)), int(m.group(2))))
    if _R_SIN_HORARIO.match(t):
        return ("horario_silencio", None)
    if _R_SEMANA.match(t):
        return ("resumen_semana", None)
    m = _R_REGLA.match(t)
    if m:
        evento = _EVENTO_DE_FRASE[m.group(1).split()[0]]
        orden = m.group(2).strip()
        return ("crear_regla", (evento, orden)) if es_segura(orden) else ("regla_insegura", orden)
    m = _R_QUITAR_HABITO.match(t)
    if m:
        # solo si de verdad es un habito anotado; si no, la frase es de otro modulo
        clave = _buscar_habito(_cargar().get("habitos") or {}, m.group(1))
        if clave:
            return ("quitar_habito", clave)
    if _pendiente_vigente():
        if _R_SIEMPRE.match(t):
            return ("responder_sugerencia", "siempre")
        if _R_NUNCA.match(t):
            return ("responder_sugerencia", "nunca")
        if _R_SI.match(t):
            return ("responder_sugerencia", "si")
        if _R_NO.match(t):
            return ("responder_sugerencia", "no")
    return None


def _describir_estado():
    n = nivel()
    descr = {"apagada": "apagada: no hago nada por mi cuenta",
             "avisos": "avisos: te aviso y te sugiero, pero no hago nada solo",
             "proactiva": "proactiva: además hago solo los hábitos seguros que me aprobaste con «siempre» y miro sola qué causa "
                          "los avisos de memoria, procesador y disco (solo leo, no cierro ni borro nada)"}[n]
    _msg(f"Autonomía {descr}.")
    habitos = (_cargar().get("habitos") or {})
    frecuentes = sorted(habitos.values(), key=lambda h: len(h.get("usos", [])), reverse=True)[:5]
    if frecuentes:
        _msg("Lo que he notado que repites:")
        for h in frecuentes:
            marca = " (lo hago solo)" if h.get("aprobado") else (" (no me lo sugieras más)" if h.get("rechazos", 0) >= RECHAZOS_MAX else "")
            print(f"  • {h['cmd']}: {len(h.get('usos', []))} vez/veces{marca}")
    else:
        _msg("Todavía no he notado hábitos; los voy anotando mientras me pides cosas seguras (abrir, música, volumen...).")
    _msg("Vigilo: batería baja, memoria o procesador al límite y disco casi lleno. "
         "Cambia el nivel con 'nivel de autonomia avisos|proactiva|apagada'.")
    datos = _cargar()
    ahora = _ahora()
    reglas = [(ev, d.get("cmd") or (habitos.get(c) or {}).get("cmd") or c)
              for ev, rs in (datos.get("disparadores") or {}).items() for c, d in rs.items()
              if d.get("aprobado") and d.get("rechazos", 0) < RECHAZOS_MAX]
    if reglas:
        _msg("Reglas que cumplo sola:")
        for ev, cmd in reglas:
            print(f"  • cuando {EVENTOS.get(ev, ev)}: {cmd}")
    hasta = _fecha(datos.get("no_molestar_hasta"))
    if hasta and ahora < hasta:
        _msg(f"Ahora mismo estoy en «no molestar» hasta las {hasta.strftime('%H:%M')} ('ya puedes avisarme' lo quita).")
    s = datos.get("silencio", SILENCIO_DEFECTO)
    if isinstance(s, dict):
        _msg(f"Horario de silencio: de {s['desde']} a {s['hasta']} h no te sugiero nada (la batería crítica sí te la aviso).")
    else:
        _msg("No tengo horario de silencio ('silencio de 23 a 7' para poner uno).")


def _describir_registro():
    reg = _cargar().get("registro") or []
    if not reg:
        _msg("Todavía no he hecho ni avisado nada por mi cuenta.")
        return
    nombres = {"habito": "hice", "diagnostico": "revisé", "aviso": "te avisé"}
    _msg("Lo último que hice o te avisé por mi cuenta:")
    for r in reg[-10:]:
        t = _fecha(r.get("cuando"))
        cuando = t.strftime("%d/%m %H:%M") if t else "?"
        fallo = "" if r.get("ok", True) else " (no salió)"
        print(f"  • {cuando}  {nombres.get(r.get('tipo'), r.get('tipo'))}: {r.get('que')}{fallo}")


def manejar(comando):
    global _pendiente
    cual = interpretar(comando)
    if cual is None:
        return None
    intencion, arg = cual
    if intencion == "nivel_autonomia":
        fijar_nivel(arg)
        if arg == "apagada":
            _msg("Listo: no te aviso ni hago nada por mi cuenta.")
        elif arg == "avisos":
            _msg("Listo: te aviso y te sugiero cosas, pero no hago nada sin que me lo pidas.")
        else:
            _msg("Listo: además de avisarte, haré solo los hábitos seguros que me apruebes con «siempre» y, cuando un "
                 "sensor avise (memoria, procesador, disco), miraré yo sola qué lo causa. "
                 "Nunca apago, cierro ni borro nada sin que me lo pidas.")
    elif intencion == "estado_autonomia":
        _describir_estado()
    elif intencion == "registro_autonomia":
        _describir_registro()
    elif intencion == "no_molestar":
        ahora = _ahora()
        if arg == "manana":
            fin_noche = (_cargar().get("silencio") or SILENCIO_DEFECTO).get("hasta", 7)
            hasta = (ahora + timedelta(days=1)).replace(hour=fin_noche, minute=0, second=0, microsecond=0)
        else:
            hasta = ahora + timedelta(minutes=arg)
        with _lock:
            datos = _cargar()
            datos["no_molestar_hasta"] = hasta.isoformat(timespec="minutes")
            _guardar(datos)
        _pendiente = None
        _msg(f"Vale, no te sugiero ni hago nada por mi cuenta hasta las {hasta.strftime('%H:%M')} "
             "(si la batería se pone crítica sí te aviso).")
    elif intencion == "fin_no_molestar":
        with _lock:
            datos = _cargar()
            datos.pop("no_molestar_hasta", None)
            _guardar(datos)
        _msg("Listo, vuelvo a avisarte como siempre.")
    elif intencion == "horario_silencio":
        with _lock:
            datos = _cargar()
            datos["silencio"] = {"desde": arg[0], "hasta": arg[1]} if arg else None
            _guardar(datos)
        if arg:
            _msg(f"Listo: de {arg[0]} a {arg[1]} h no te sugiero nada (solo te aviso si la batería está crítica).")
        else:
            _msg("Listo: sin horario de silencio, te aviso a cualquier hora.")
    elif intencion == "resumen_semana":
        for linea in resumen_semanal(_ahora()) or ["Esta semana no hice nada por mi cuenta todavía."]:
            _msg(linea)
    elif intencion == "regla_insegura":
        _msg(f"Eso («{arg}») no lo hago sola: solo automatizo cosas seguras como abrir programas, poner música, "
             "volumen o brillo. Cerrar, borrar o apagar siempre me lo pides tú.")
    elif intencion == "crear_regla":
        evento, orden = arg
        clave = _clave_habito(orden)
        with _lock:
            datos = _cargar()
            datos.setdefault("habitos", {}).setdefault(clave, _habito_nuevo(orden))
            d = datos.setdefault("disparadores", {}).setdefault(evento, {}).setdefault(
                clave, {"dias": [], "aprobado": False, "rechazos": 0})
            d.update(aprobado=True, rechazos=0, cmd=orden)
            _guardar(datos)
        extra = "" if nivel() == "proactiva" else " (necesito estar en modo proactivo: 'nivel de autonomia proactiva')"
        _msg(f"Listo: cada vez que {EVENTOS[evento]}, haré «{orden}»{extra}.")
    elif intencion == "quitar_habito":
        with _lock:
            datos = _cargar()
            h = datos["habitos"][arg]
            h["aprobado"], h["rechazos"] = False, RECHAZOS_MAX
            for reglas in (datos.get("disparadores") or {}).values():
                if arg in reglas:
                    reglas[arg]["aprobado"], reglas[arg]["rechazos"] = False, RECHAZOS_MAX
            _guardar(datos)
        _msg(f"Entendido: ya no hago ni te sugiero «{h['cmd']}» por mi cuenta.")
    elif intencion == "olvidar_habitos":
        with _lock:                 # el vigilante escribe este archivo desde otro hilo
            datos = _cargar()
            datos["habitos"] = {}
            _guardar(datos)
        _msg("Listo, olvidé los hábitos que había notado.")
    elif intencion == "responder_sugerencia":
        p, _pendiente = _pendiente, None
        _responder(p, arg)
    return (intencion, arg)

def _responder(p, arg):
    """Respuesta del usuario a una sugerencia abierta, segun de que tipo era."""
    global _pendiente
    tipo, si = p.get("tipo"), arg in ("si", "siempre")
    if tipo == "rutina":
        with _lock:
            datos = _cargar()
            s = (datos.get("secuencias") or {}).get(p["clave"])
            if s is not None and not si:
                s["rechazada"] = True
                _guardar(datos)
        if not si:
            _msg("Vale, no creo esa rutina." if arg == "no" else "Entendido, no te lo vuelvo a proponer.")
            return
        a, _, b = p["clave"].partition(" -> ")
        habitos = _cargar().get("habitos") or {}
        nombre = _nombre_rutina(a, b)
        try:
            from core import rutinas
            rutinas.guardar(nombre, [habitos[a]["cmd"], habitos[b]["cmd"]])
            _anotar("rutina", f"creé la rutina «{nombre}»", True)
            _msg(f"Listo, creé la rutina «{nombre}». Úsala con «ejecuta la rutina {nombre}».")
        except Exception:
            _msg("No pude crear la rutina ahora; puedes crearla tú con «crea una rutina».")
        return

    if tipo == "disparador":
        evento, _, clave = p["clave"].partition("|")
        with _lock:
            datos = _cargar()
            d = ((datos.get("disparadores") or {}).get(evento) or {}).get(clave)
            if d is not None:
                if arg == "siempre":
                    d["aprobado"], d["rechazos"] = True, 0
                elif arg == "no":
                    d["rechazos"] = d.get("rechazos", 0) + 1
                elif arg == "nunca":
                    d["rechazos"] = RECHAZOS_MAX
                _guardar(datos)
        if not si:
            _msg("Vale, no lo hago.")
            return
        if arg == "siempre":
            _msg(f"Anotado: cada vez que {EVENTOS.get(evento, evento)} lo haré sola (en modo proactivo).")
        if not _ejecutar(p["cmd"]):
            _msg("No pude hacerlo ahora; dímelo tú directamente.")
        return

    if tipo == "ascenso":
        with _lock:
            datos = _cargar()
            h = (datos.get("habitos") or {}).get(p["clave"])
            if h is not None:
                if si:
                    h["aprobado"], h["ignoradas"], h["fallos_auto"] = True, 0, 0
                else:
                    h["ascenso_rechazado"] = True
                _guardar(datos)
        _msg("Hecho: a esa hora lo haré sola cuando estés en modo proactivo." if si else
             "Vale, te lo seguiré preguntando.")
        return

    aprobado_ahora = ofrecer_ascenso = False
    with _lock:                 # leer-cambiar-guardar sin que se cruce con el vigilante
        datos = _cargar()
        h = (datos.get("habitos") or {}).get(p["clave"]) if tipo == "habito" else None
        if h is not None:
            if arg == "no":
                h["rechazos"] = h.get("rechazos", 0) + 1
            elif arg == "nunca":
                h["rechazos"] = RECHAZOS_MAX
            elif arg == "siempre":
                h["aprobado"] = aprobado_ahora = True
                h["ignoradas"] = h["fallos_auto"] = 0
            else:
                h["ignoradas"] = 0
                h["sies"] = h.get("sies", 0) + 1
                ofrecer_ascenso = (h["sies"] >= SIES_PARA_PROPONER and not h.get("aprobado")
                                   and not h.get("ascenso_rechazado") and not h.get("ascenso_ofrecido"))
                if ofrecer_ascenso:
                    h["ascenso_ofrecido"] = True
            _guardar(datos)
    if arg == "no":
        _msg("Vale, no lo hago.")
        return
    if arg == "nunca":
        _msg("Entendido, no te vuelvo a sugerir eso.")
        return
    if aprobado_ahora:
        _msg("Anotado: lo haré solo a esa hora cuando estés en modo proactivo "
             "('nivel de autonomia proactiva').")
    if not _ejecutar(p["cmd"]):
        _msg("No pude hacerlo ahora; dímelo tú directamente.")
    if ofrecer_ascenso:
        _msg(f"Ya me has dicho que sí {h['sies']} veces a «{h['cmd']}». ¿Quieres que a esta hora lo haga yo sola, "
             "sin preguntarte? Di «sí» o «no».")
        _pendiente = {"cmd": p["cmd"], "clave": p["clave"], "tipo": "ascenso",
                      "hasta": _ahora() + timedelta(seconds=ESPERA_RESPUESTA)}
