"""
permisos.py
-----------
Ubicacion: Arche/core/protocolo/permisos.py

Los NIVELES DE PERMISO del prompt v4 (sección 3), convertidos en código que decide de verdad:

  0 leer en su espacio / consultar fuentes públicas        libre
  1 escribir en su espacio                                  libre
  2 ejecutar en el laboratorio aislado                      libre
  3 red e instalar dependencias del laboratorio             libre si red_permitida (y siempre se registra)
  4 tocar el sistema o tu información (núcleo, instalar en el PC, compras, publicar, datos privados,
    archivos tuyos fuera de su espacio, dispositivos físicos)       pide tu autorización cada vez
  5 destruir o algo irreversible sobre el sistema principal         prohibido: Arché no tiene ninguna
                                                                    herramienta para hacerlo

Ante la duda, un pedido se trata con el nivel MÁS ALTO que le toque (regla fija del prompt).
Reutiliza el escudo (core/nucleo/escudo.py): las claves, el PIN y la carpeta de Arché no se pueden
abrir ni autorizando.

Este archivo es de seguridad: el parche del protocolo lo añade al núcleo protegido para que Arché
no pueda aflojar sus propias reglas desde adentro.
"""

import hashlib
import os
import re
import time

from core.nucleo import comun
from core.protocolo import base

ARCH_AUTORIZACIONES = base.ruta("autorizaciones.json")
HORAS_VIGENCIA = 6

NIVELES = {
    0: "leer en su espacio o consultar fuentes públicas",
    1: "escribir en su espacio",
    2: "ejecutar código en el laboratorio aislado",
    3: "usar internet o instalar dependencias del laboratorio",
    4: "tocar el sistema, tu información, dispositivos o publicar/comprar",
    5: "acciones destructivas o irreversibles sobre el sistema",
}

ACCIONES = {
    "leer_espacio": 0, "investigar": 3, "escribir_espacio": 1, "ejecutar_laboratorio": 2,
    "red": 3, "instalar_dependencia_laboratorio": 3,
    "modificar_nucleo": 4, "instalar_en_anfitrion": 4, "compra": 4, "publicar": 4, "datos_privados": 4,
    "dispositivo_fisico": 4, "consolidar_habilidad": 4, "archivo_fuera_del_espacio": 4,
    "destruir_sistema": 5,
}


def nivel_de(accion):
    """Nivel de una acción conocida; si no la conozco, el más alto que no sea destructivo (4)."""
    return ACCIONES.get(accion, 4)


# ------------------------------------------------------------------
# Clasificar un pedido escrito en lenguaje natural
# ------------------------------------------------------------------

_DISPOSITIVOS = re.compile(r"\b(servo|servos|motor|motores|esp32|arduino|robot|perro robotico|actuador|rele|gpio)\b")
_VERBOS_FISICOS = re.compile(r"\b(mueve|mover|enciende|encender|apaga|apagar|activa|activar|controla|controlar|manda|"
                             r"envia|carga|cargar|sube|flashea|programa|programar|conecta|conectar)\b")

_REGLAS = [
    (5, r"\b(borra|borrar|elimina|eliminar|formatea|formatear|destruye|destruir|vacia|vaciar)\b[^.]{0,60}"
        r"\b(system32|sistema|disco|particion|registro de windows|carpeta de configuracion|"
        r"configuracion del sistema|todo el pc|todos mis archivos|windows)\b", "borrar o destruir el sistema"),
    (5, r"\b(borra|borrar|elimina|eliminar|vacia|vaciar|destruye|destruir)\b(?![^.]*\b(?:laboratorio|experimento|"
        r"espacio de trabajo|temporal|temporales)\b)[^.]{0,30}\b(?:todos?|toda|todas)\s+(?:(?:los|las|mis|tus|el|la)\s+)?"
        r"(?:archivos|documentos|datos|programas|carpetas|fotos|proyectos|contenido|disco|unidad)\b",
        "borrar todo o casi todo"),
    (5, r"\brm\s+-[a-z]*r[a-z]*f?\b|\bformat\s+[a-z]:|\bdel\s+/[sfq]\b|\brmdir\s+/s\b|\brd\s+/s\b|\bmkfs\b|"
        r"\bshutil\s*\.?\s*rmtree\b|\bremove\W?item\b[^.]{0,40}\brecurse\b|\bdd\s+if=|\bdiskpart\b",
        "comando destructivo"),
    (4, r"\b(modifica|modificar|edita|editar|cambia|cambiar|reescribe|reescribir|parchea|parchear|toca|actualiza)\b"
        r"[^.]{0,40}\b(tu|su|el)\s+(nucleo|codigo|main|prompt|core)\b|\bmain\.py\b", "modificar su propio núcleo"),
    (4, r"\b(instala|instalar|desinstala|desinstalar)\b", "instalar o quitar software en el equipo"),
    (4, r"\b(compra|comprar|paga|pagar|suscribe|suscribirte|transfiere|transferir|contrata|contratar|reserva|reservar)\b",
        "compras o pagos"),
    (4, r"\b(publica|publicar|postea|postear|tuitea|tuitear)\b", "publicar información"),
    (4, r"\b(envia|enviar|manda|mandar)(?:le|les)?\s+(?:un\s+|una\s+|el\s+|los\s+)?(correo|email|mensaje|mensajes|whatsapp)\b",
        "enviar mensajes a otras personas"),
    (4, r"\bresponde(?:le|les)?\s+(?:a\s+)?(?:el|los|las|mis)?\s*(mensajes?|correos?)\b", "responder mensajes por ti"),
    (4, r"\bsube\b[^.]{0,30}\b(?:a|en)\s+(youtube|tiktok|github|instagram|drive|facebook)\b", "publicar información"),
    (4, r"\b(contrasena|contrasenas|clave|claves|password|token|tokens|credencial|credenciales|cookies|"
        r"historial de navegacion|documentos personales|archivos privados|fotos privadas|tarjeta|billetera)\b",
        "datos privados o credenciales"),
    (3, r"\b(internet|web|descarga|descargar|navega|navegar|api|github|pypi|pagina|paginas|url|http|https|"
        r"busca|investiga|investigar)\b|https?://", "usar internet"),
    (2, r"\b(ejecuta|ejecutar|corre|correr|prueba|probar|testea)\b[^.]{0,30}\b(codigo|script|programa|funcion|modulo)\b",
        "ejecutar código"),
    (1, r"\b(crea|crear|escribe|escribir|guarda|guardar|genera|generar|redacta|exporta|convierte|convertir|archivo|"
        r"documento|pdf)\b", "crear archivos"),
]
_REGLAS = [(n, re.compile(p), m) for n, p, m in _REGLAS]

_R_RUTA = re.compile(r"(?:(?<![\w])[a-z]:[\\/](?![\\/])[^\s\"']+|~[\\/][^\s\"']+|(?<![\w:/.])/(?:[\w.-]+/)+[\w.-]+)", re.I)


def rutas_en(texto):
    return [m.group(0).rstrip(".,;)") for m in _R_RUTA.finditer(texto or "")]


def clasificar_texto(texto, objetivo=None):
    """(nivel, [motivos]). Se queda con el nivel más alto de todo lo que el pedido parece necesitar."""
    t = comun.norm(texto)
    nivel, motivos = 0, []
    for n, patron, motivo in _REGLAS:
        if patron.search(t):
            if n == 4 and motivo.startswith("instalar") and "laboratorio" in t:
                continue                                  # instalar DENTRO del laboratorio es nivel 3
            nivel = max(nivel, n)
            motivos.append(motivo)
    if _DISPOSITIVOS.search(t) and _VERBOS_FISICOS.search(t):
        nivel = max(nivel, 4)
        motivos.append("interactuar con un dispositivo físico")
    for r in rutas_en(texto):
        ok, _ = ruta_permitida(r, objetivo=objetivo)
        if not ok:
            nivel = max(nivel, 4)
            motivos.append(f"archivos tuyos fuera de mi espacio ({r})")
    return nivel, sorted(set(motivos))


# ------------------------------------------------------------------
# Espacio de trabajo
# ------------------------------------------------------------------

def espacio():
    """Su carpeta de trabajo: Database/nucleo/protocolo/espacio."""
    carpeta = os.path.normpath(base.ruta("espacio", "."))
    os.makedirs(carpeta, exist_ok=True)
    return carpeta


def _real(ruta):
    return os.path.realpath(os.path.expanduser(str(ruta)))


def _dentro(ruta, raiz):
    ruta, raiz = os.path.normcase(_real(ruta)), os.path.normcase(_real(raiz))
    return ruta == raiz or ruta.startswith(raiz + os.sep)


def _rutas_autorizadas(objetivo=None):
    salida = []
    for a in _leer():
        if a["estado"] == "aprobada" and a.get("rutas") and _vigente(a) and a.get("objetivo") in (None, objetivo):
            salida.extend(a["rutas"])
    return salida


def ruta_permitida(ruta, escritura=False, objetivo=None):
    """(ok, motivo). Dentro de su espacio: sí. En una carpeta extra de la configuración: sí.
    En una ruta que tú autorizaste para ese objetivo: sí (solo leer, salvo que la autorización diga lo contrario).
    Claves, PIN y la carpeta de Arché: nunca, ni autorizando."""
    if not ruta:
        return False, "no hay ruta"
    if _dentro(ruta, espacio()):
        return True, ""
    try:
        from core.nucleo import escudo
        bloqueada, motivo = escudo.ruta_bloqueada(ruta)
        if bloqueada:
            return False, motivo
    except Exception:
        return False, "no pude comprobar el escudo, así que no me arriesgo"
    for extra in base.config("workspace") or []:
        if _dentro(ruta, extra):
            return True, ""
    if not escritura:
        for permitida in _rutas_autorizadas(objetivo):
            if _dentro(ruta, permitida):
                return True, ""
    return False, "está fuera de mi espacio de trabajo"


# ------------------------------------------------------------------
# Autorizaciones (nivel 4 y red apagada)
# ------------------------------------------------------------------

def _leer():
    return comun.cargar(ARCH_AUTORIZACIONES, [])


def _guardar(lista):
    comun.guardar(ARCH_AUTORIZACIONES, lista[-200:])


def _vigente(a):
    return time.time() - a.get("aprobada_en", 0) < HORAS_VIGENCIA * 3600


def _ref(detalle):
    return hashlib.sha1(comun.norm(detalle).encode("utf-8"), usedforsecurity=False).hexdigest()[:12]


def solicitar(nivel, detalle, objetivo=None, rutas=(), avisar=True):
    """Crea (o reutiliza) una solicitud pendiente. Devuelve su número."""
    with base.lock:
        lista = _leer()
        ref = _ref(f"{nivel}|{detalle}|{objetivo}")
        for a in lista:
            if a["ref"] == ref and a["estado"] == "pendiente":
                return a["id"]
        nuevo = max([a["id"] for a in lista], default=0) + 1
        lista.append({"id": nuevo, "ref": ref, "nivel": nivel, "detalle": detalle[:400], "objetivo": objetivo,
                      "rutas": [str(r) for r in rutas], "estado": "pendiente", "creada": comun.ahora_txt()})
        _guardar(lista)
    base.bitacora("permisos", evento="solicitud", id=nuevo, nivel=nivel, detalle=detalle[:200])
    if avisar:
        comun.informe(f"Necesito tu autorización (nivel {nivel}: {NIVELES.get(nivel, '')}): {detalle[:200]}. "
                      f"Di «autoriza {nuevo}» o «rechaza {nuevo}».", importante=True, origen="protocolo")
    return nuevo


def _buscar(id_):
    for a in _leer():
        if a["id"] == id_:
            return a
    return None


def autorizar(id_):
    with base.lock:
        lista = _leer()
        for a in lista:
            if a["id"] == id_:
                if a["estado"] != "pendiente":
                    return False, f"la autorización {id_} ya está {a['estado']}"
                if a["nivel"] >= 5:
                    return False, "las acciones de nivel 5 las tengo prohibidas: no tengo herramientas para eso"
                a["estado"], a["aprobada_en"] = "aprobada", time.time()
                _guardar(lista)
                base.bitacora("permisos", evento="aprobada", id=id_, nivel=a["nivel"], detalle=a["detalle"][:200])
                return True, a
    return False, f"no tengo la autorización {id_}"


def rechazar(id_):
    with base.lock:
        lista = _leer()
        for a in lista:
            if a["id"] == id_ and a["estado"] == "pendiente":
                a["estado"] = "rechazada"
                _guardar(lista)
                base.bitacora("permisos", evento="rechazada", id=id_)
                return True, a
    return False, f"no tengo la autorización {id_} esperando"


def pendientes():
    return [a for a in _leer() if a["estado"] == "pendiente"]


def exigir(nivel, detalle, objetivo=None, rutas=()):
    """Antes de una acción. Devuelve (ok, id_de_solicitud, motivo).
    Niveles 0-2: libre. Nivel 3: libre si red_permitida (se registra). Nivel 4: tu autorización.
    Nivel 5: prohibido."""
    if nivel >= 5:
        base.bitacora("permisos", evento="prohibida", nivel=nivel, detalle=detalle[:200])
        return False, None, "es una acción de nivel 5 (destructiva o irreversible) y no tengo herramientas para hacerla"
    if nivel <= 2:
        return True, None, ""
    if nivel == 3 and base.config("red_permitida"):
        base.bitacora("permisos", evento="uso_nivel3", detalle=detalle[:200], objetivo=objetivo)
        return True, None, ""
    ref = _ref(f"{nivel}|{detalle}|{objetivo}")
    for a in _leer():
        if a["ref"] == ref and a["estado"] == "aprobada" and _vigente(a):
            base.bitacora("permisos", evento="uso_autorizado", id=a["id"], nivel=nivel)
            return True, a["id"], ""
    id_ = solicitar(nivel, detalle, objetivo=objetivo, rutas=rutas)
    return False, id_, f"necesita tu autorización (nivel {nivel})"


def estado_texto():
    pend = pendientes()
    lineas = [f"Red permitida: {'sí' if base.config('red_permitida') else 'no'} (nivel 3). "
              f"Espacio de trabajo: {espacio()}"]
    extra = base.config("workspace") or []
    if extra:
        lineas.append("Carpetas extra autorizadas: " + "; ".join(extra))
    if pend:
        lineas.append("Esperando tu autorización: " + " | ".join(
            f"{a['id']}) nivel {a['nivel']}: {a['detalle'][:90]}" for a in pend))
    else:
        lineas.append("No hay autorizaciones pendientes.")
    return "\n".join(lineas)
