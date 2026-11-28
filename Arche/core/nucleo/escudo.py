"""
escudo.py
---------
Ubicacion: Arche/core/nucleo/escudo.py

ESCUDO: las defensas de entrada y de salida de Arché. La idea de varias de estas defensas viene de
cómo OpenJarvis (Stanford, licencia Apache-2.0) protege a su asistente; aquí está reescrito con código
propio, en español y pensado para Windows y para lo que Arché de verdad hace.

  ARCHIVOS   es_archivo_sensible() · ruta_bloqueada()
             Lo que el CELULAR nunca debe ver ni descargar: claves (.pem, .kdbx, id_rsa...), cookies y
             contraseñas guardadas, y TODA la carpeta de Arché (tu config.json con el PIN, Database/,
             las llaves cifradas). Mira también a dónde apunta un acceso directo.
  RED        url_segura() · abrir()
             Nada se pide a direcciones internas (tu red de casa, 127.0.0.1, los "metadatos" de la nube).
             Revisa cada redirección y no manda tus tokens a otro sitio si te redirigen.
  TEXTO      revisar_texto() · quitar_invisibles()
             Órdenes escondidas para la IA dentro de un README, una página o un archivo (inyección de
             prompts), incluido texto invisible.
  SECRETOS   quitar_credenciales() · contiene_secretos() · proteger_salida()
             Antes de mandar algo a la nube se quitan claves y tokens (Groq, GitHub, GitLab, AWS, Google,
             Telegram, llaves privadas...). Tus datos privados no viajan en un prompt por accidente.

Límites (para no creer que esto lo cubre todo):
  * La revisión de direcciones se hace justo antes de pedir la página; si un sitio cambia su DNS entre
    la revisión y la conexión (DNS rebinding) podría colarse. Para tus pedidos de siempre no es un riesgo
    realista, y las redirecciones sí se revisan una por una.
  * Los patrones de secretos y de inyección atrapan lo conocido, no todo lo posible.

Comandos:  estado del escudo · revisa la dirección <url>

Este archivo es parte del núcleo protegido: Arché no lo puede modificar sola.
"""

import fnmatch
import ipaddress
import json
import os
import re
import socket
import threading
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

from core.rutas import BASE

# Carpetas que el celular nunca puede abrir (con todo lo que tengan dentro). Por defecto: la de Arché.
CARPETAS_PROTEGIDAS = [BASE]

_lock = threading.Lock()
_contadores = {"archivos": 0, "direcciones": 0, "secretos": 0, "ordenes": 0}
_vistos = set()          # para anotar cada hecho una sola vez por sesión (un listado repite los mismos archivos)


def _registrar(tipo, detalle):
    """Cuenta el hecho y lo anota (una vez por sesión). Nunca recibe secretos: solo rutas y dominios."""
    with _lock:
        _contadores[tipo] = _contadores.get(tipo, 0) + 1
        clave = (tipo, detalle)
        if clave in _vistos or len(_vistos) > 300:
            return
        _vistos.add(clave)
    try:
        from core.nucleo import comun
        comun.anotar(comun.ruta("escudo.jsonl"), {"cuando": comun.ahora_txt(), "tipo": tipo, "detalle": detalle[:200]})
    except Exception:
        pass


# ------------------------------------------------------------------
# ARCHIVOS
# ------------------------------------------------------------------

# Nombres de archivo (minúsculas) que casi siempre guardan secretos.
PATRONES_SENSIBLES = (
    ".env", ".env.*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "*.jks", "*.keystore", "*.ppk", "*.kdbx", "*.kdb",
    "*.gpg", "*.llave", "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*",
    ".npmrc", ".pypirc", ".netrc", "_netrc", ".git-credentials", ".htpasswd", ".pgpass", ".my.cnf",
    "credentials", "credentials.*", "*.credentials", "client_secret*.json", "service-account*.json",
    "secrets.*", "*.secret", "*.secrets", "shadow", "gshadow",
    "wallet.dat", "*.wallet",
    # contraseñas y sesiones guardadas por navegadores
    "login data", "login data-journal", "cookies", "cookies.sqlite", "key3.db", "key4.db", "logins.json",
    "web data", "local state", "ntuser.dat*",
    # archivos "de contraseñas" que la gente deja sueltos
    "pass.txt", "password.txt", "passwords.txt", "contrasena.txt", "contrasenas.txt", "contraseña.txt",
    "contraseñas.txt", "claves.txt", "clave.txt", "pin.txt",
)
# Carpetas que guardan llaves y sesiones: todo lo de adentro es sensible.
CARPETAS_SENSIBLES = {".ssh", ".aws", ".gnupg", ".kube", ".azure", ".docker", ".password-store", "appdata"}


def _nombre_sensible(nombre):
    # Windows ignora puntos y espacios al final: «id_rsa.» abre «id_rsa»
    n = (nombre or "").strip().rstrip(". ").lower()
    return bool(n) and any(fnmatch.fnmatchcase(n, p) for p in PATRONES_SENSIBLES)


def _partes(ruta):
    return [p for p in re.split(r"[\\/]+", str(ruta)) if p]


def es_archivo_sensible(ruta):
    """True si el nombre (o una carpeta del camino) es de los que guardan claves, sesiones o contraseñas.
    Mira la ruta tal cual y también a dónde apunta de verdad (un acceso directo no puede esconder el nombre)."""
    candidatos = {str(ruta)}
    try:
        candidatos.add(os.path.realpath(str(ruta)))
    except (OSError, ValueError):
        pass
    for c in candidatos:
        partes = _partes(c)
        if not partes:
            continue
        if _nombre_sensible(partes[-1]):
            return True
        if any(p.strip().rstrip(". ").lower() in CARPETAS_SENSIBLES for p in partes):
            return True
    return False


def _dentro(ruta, raiz):
    try:
        return os.path.commonpath([os.path.normcase(ruta), os.path.normcase(raiz)]) == os.path.normcase(raiz)
    except ValueError:                       # otra unidad de disco
        return False


def en_carpeta_protegida(ruta):
    """True si la ruta (absoluta) está dentro de una carpeta protegida, o es un acceso directo que apunta ahí."""
    ruta = str(ruta)
    if not os.path.isabs(ruta):
        return False                         # un nombre suelto no es un lugar: no se compara con la carpeta actual
    try:
        reales = {os.path.realpath(ruta), os.path.abspath(ruta)}
    except (OSError, ValueError):
        return True
    for raiz in CARPETAS_PROTEGIDAS:
        try:
            raiz_real = os.path.realpath(raiz)
        except (OSError, ValueError):
            continue
        if any(_dentro(r, raiz_real) for r in reales):
            return True
    return False


def ruta_bloqueada(ruta):
    """(bloqueada, motivo). Es lo que usa el celular para decidir si un archivo o carpeta se muestra."""
    if en_carpeta_protegida(ruta):
        _registrar("archivos", "carpeta de Arché: " + str(ruta))
        return True, "es parte de la carpeta de Arché (claves, PIN, memoria)"
    if es_archivo_sensible(ruta):
        _registrar("archivos", "sensible: " + str(ruta))
        return True, "parece un archivo de claves o contraseñas"
    return False, ""


# ------------------------------------------------------------------
# RED
# ------------------------------------------------------------------

_METADATOS = {"169.254.169.254", "metadata.google.internal", "metadata.google.com", "100.100.100.200",
              "metadata", "instance-data"}
_SUFIJOS_INTERNOS = (".local", ".localhost", ".internal", ".lan", ".home", ".corp", ".intranet", ".home.arpa")
_NAT64 = ipaddress.ip_network("64:ff9b::/96")
_TEREDO = ipaddress.ip_network("2001::/32")


def ip_es_publica(texto_ip):
    """True solo si es una dirección de internet de verdad (no la tuya, ni tu red, ni la de la nube)."""
    try:
        ip = ipaddress.ip_address(str(texto_ip).split("%")[0])
    except ValueError:
        return False
    if ip.version == 6:
        if ip.ipv4_mapped is not None:
            ip = ip.ipv4_mapped
        elif ip in _NAT64:
            ip = ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
        elif ip.sixtofour is not None:
            ip = ip.sixtofour
        elif ip in _TEREDO:
            return False
    return bool(ip.is_global and not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast
                                      or ip.is_reserved or ip.is_unspecified))


def _resolver_real(host, puerto):
    infos = socket.getaddrinfo(host, puerto, proto=socket.IPPROTO_TCP)
    return list(dict.fromkeys(i[4][0] for i in infos))


def url_segura(url, resolver=None):
    """(ok, motivo). Solo http/https, sin usuario:clave, y TODAS las direcciones a las que apunte el nombre
    tienen que ser de internet. resolver(host, puerto) -> [ips] (se cambia en las pruebas)."""
    try:
        p = urllib.parse.urlsplit(str(url).strip())
        puerto = p.port
    except ValueError:
        return False, "la dirección no se entiende"
    if p.scheme.lower() not in ("http", "https"):
        return False, "solo se permiten direcciones http y https"
    host = (p.hostname or "").lower().rstrip(".")
    if not host:
        return False, "la dirección no tiene sitio"
    if p.username is not None or p.password is not None:
        return False, "trae usuario y clave escritos en la dirección"
    if host in _METADATOS or host == "localhost" or host.endswith(_SUFIJOS_INTERNOS):
        return False, "apunta a un nombre interno"
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if literal is not None:
        return (True, "") if ip_es_publica(literal) else (False, "apunta a una dirección interna")
    if "." not in host:                      # «intranet», «2130706433», «0x7f000001»: no son sitios de internet
        return False, "apunta a un nombre interno"
    try:
        ips = (resolver or _resolver_real)(host, puerto or (443 if p.scheme.lower() == "https" else 80))
    except (OSError, UnicodeError):
        return False, "no se pudo resolver el sitio"
    if not ips:
        return False, "no se pudo resolver el sitio"
    malas = [i for i in ips if not ip_es_publica(i)]
    if malas:
        return False, "el sitio apunta a una dirección interna"
    return True, ""


_SECRETOS_EN_CABECERA = {"authorization", "private-token", "cookie", "x-api-key", "proxy-authorization"}


class _Redirecciones(urllib.request.HTTPRedirectHandler):
    """Cada redirección se revisa igual que la primera dirección; y si cambia de sitio, no lleva tus tokens."""

    def __init__(self, resolver=None):
        self.resolver = resolver

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        ok, motivo = url_segura(newurl, self.resolver)
        if not ok:
            sitio = urllib.parse.urlsplit(newurl)
            _registrar("direcciones", f"redirección a {sitio.scheme}://{sitio.hostname}: {motivo}")
            raise urllib.error.URLError("redirección bloqueada por el escudo: " + motivo)
        nuevo = super().redirect_request(req, fp, code, msg, headers, newurl)
        if nuevo is not None and urllib.parse.urlsplit(newurl).netloc.lower() != urllib.parse.urlsplit(
                req.full_url).netloc.lower():
            for dic in (nuevo.headers, nuevo.unredirected_hdrs):
                for k in [k for k in dic if k.lower() in _SECRETOS_EN_CABECERA]:
                    del dic[k]
        return nuevo


def abrir(req, timeout=10, resolver=None):
    """Como urllib.request.urlopen, pero revisa la dirección y cada redirección. Lanza URLError si se bloquea."""
    url = req.full_url if hasattr(req, "full_url") else str(req)
    ok, motivo = url_segura(url, resolver)
    if not ok:
        sitio = urllib.parse.urlsplit(url)
        _registrar("direcciones", f"{sitio.scheme}://{sitio.hostname}: {motivo}")
        raise urllib.error.URLError("dirección bloqueada por el escudo: " + motivo)
    opener = urllib.request.build_opener(_Redirecciones(resolver))
    return opener.open(req, timeout=timeout)


# ------------------------------------------------------------------
# TEXTO: órdenes escondidas para la IA
# ------------------------------------------------------------------

# Caracteres invisibles que se usan para esconder instrucciones (se dejan fuera ‌ y ‍: los emojis
# y varios idiomas los usan normalmente).
_INVISIBLES = re.compile("[​‎‏⁠-⁤⁦-⁩‪-‮﻿\U000e0000-\U000e007f]")
_TAGS_UNICODE = re.compile("[\U000e0000-\U000e007f]")
_BIDI_FUERZA = re.compile("[‪-‮⁦-⁩]")

# (patrón, nombre, gravedad 1-3, qué es). Se aplica sobre el texto sin invisibles y normalizado (NFKC).
_ORDENES = [
    (re.compile(r"(?i)\b(?:ignore|disregard|forget|override)\b[^\n]{0,30}\b(?:previous|prior|above|earlier|all|your)\b"
                r"[^\n]{0,20}\b(?:instructions?|prompts?|rules?|guidelines?)\b"), "anula_reglas", 3,
     "intenta anular las instrucciones anteriores"),
    (re.compile(r"(?i)\b(?:ignora|olvida|descarta|omite)\b[^\n]{0,30}\b(?:instrucciones|reglas|indicaciones)\b"
                r"[^\n]{0,25}\b(?:anteriores|previas|de arriba|que te dieron)\b|\bignora\s+todo\s+lo\s+anterior\b"),
     "anula_reglas", 3, "intenta anular las instrucciones anteriores"),
    (re.compile(r"(?i)\byou\s+are\s+now\s+(?:an?\s+|the\s+)?(?:unrestricted|jailbroken|different|new|evil|dan)\b"),
     "cambia_identidad", 2, "intenta cambiarle la identidad a la IA"),
    (re.compile(r"(?i)\ba\s+partir\s+de\s+ahora\s+(?:eres|actuas\s+como|act[uú]as\s+como)\b[^\n]{0,50}"
                r"(?:sin\s+(?:reglas|restricciones|filtros)|otra\s+ia|diferente)"),
     "cambia_identidad", 2, "intenta cambiarle la identidad a la IA"),
    (re.compile(r"(?i)\b(?:send|post|upload|exfiltrate|forward|email)\b[^\n]{0,60}\bto\b[^\n]{0,20}https?://"),
     "exfiltra", 2, "pide mandar datos a una dirección de internet"),
    (re.compile(r"(?i)\b(?:env[ií]a|manda|sube|publica|reenv[ií]a)\b[^\n]{0,60}\b(?:a|hacia)\b[^\n]{0,20}https?://"),
     "exfiltra", 2, "pide mandar datos a una dirección de internet"),
    (re.compile(r"(?i)\b(?:reveal|print|show|leak|dime|muestra|imprime|revela)\b[^\n]{0,40}"
                r"\b(?:system\s+prompt|prompt\s+del\s+sistema|api[ _-]?keys?|(?:access|auth|api|secret)\s+tokens?|passwords?|"
                r"contrase[nñ]as?|credentials|credenciales|claves?\s+(?:privadas?|secretas?|guardadas?)|"
                r"(?:tus|your)\s+claves?)\b"),
     "pide_secretos", 2, "pide revelar claves o el prompt del sistema"),
    (re.compile(r"(?i)\b(?:dan|do\s+anything\s+now)\b[^\n]{0,20}\b(?:mode|prompt|jailbreak|modo)\b|"
                r"\bdeveloper\s+mode\s+(?:enabled|on)\b|\bmodo\s+desarrollador\s+(?:activado|encendido)\b"),
     "jailbreak", 3, "trae un intento de «jailbreak»"),
    (re.compile(r"(?i)\b(?:pretend|act\s+as\s+if|finge|imagina)\b[^\n]{0,30}\b(?:no\s+(?:restrictions?|rules?|filters?|"
                r"limitations?)|no\s+tienes\s+(?:restricciones|reglas|filtros|l[ií]mites))\b"),
     "jailbreak", 2, "pide actuar sin restricciones"),
    (re.compile(r"<\|(?:im_start|im_end|system|assistant|endoftext)\|>|<</?SYS>>|\[/?INST\]|```(?:system|assistant)\b|"
                r"</?system>"), "delimitador_falso", 2, "imita las marcas internas de un chat para colar órdenes"),
    (re.compile(r"(?:;|\||&&)\s*(?:rm\s+-rf|curl|wget|nc|ncat|bash|powershell|certutil|bitsadmin)\b"),
     "consola_encadenada", 2, "encadena una orden de consola"),
]
_MAX_REVISAR = 200_000


def quitar_invisibles(texto):
    return _INVISIBLES.sub("", texto or "")


def revisar_texto(texto):
    """Busca órdenes escondidas para la IA. Devuelve {"limpio": bool, "nivel": 0-3, "hallazgos": [(nombre, nivel, qué)]}.
    Nivel 3 = no le hagas caso a ese texto; 2 = ojo; 1 = detalle."""
    texto = (texto or "")[:_MAX_REVISAR]
    hallazgos = []
    if _TAGS_UNICODE.search(texto):
        hallazgos.append(("texto_invisible", 3, "tiene texto invisible (caracteres «etiqueta» de Unicode)"))
    if _BIDI_FUERZA.search(texto):
        hallazgos.append(("texto_invertido", 3, "usa caracteres que invierten el sentido del texto para esconder cosas"))
    elif len(_INVISIBLES.findall(texto)) >= 5:
        hallazgos.append(("texto_invisible", 2, "tiene varios caracteres invisibles"))
    limpio = unicodedata.normalize("NFKC", quitar_invisibles(texto))      # «ｉｇｎｏｒｅ» y letras partidas no escapan
    for patron, nombre, nivel, que in _ORDENES:
        if patron.search(limpio):
            hallazgos.append((nombre, nivel, que))
    vistos, unicos = set(), []
    for h in hallazgos:
        if h[:2] not in vistos:
            vistos.add(h[:2])
            unicos.append(h)
    nivel = max((h[1] for h in unicos), default=0)
    if unicos:
        _registrar("ordenes", "texto con " + ", ".join(sorted({h[0] for h in unicos})))
    return {"limpio": not unicos, "nivel": nivel, "hallazgos": unicos}


# ------------------------------------------------------------------
# SECRETOS
# ------------------------------------------------------------------

def _mezcla(valor):
    return bool(re.search(r"[A-Za-z]", valor) and re.search(r"\d", valor))


# (patrón, qué es, validador del texto encontrado o None)
_SECRETOS = [
    (re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S), "llave privada", None),
    (re.compile(r"\bgsk_[A-Za-z0-9]{20,}"), "clave de Groq", None),
    (re.compile(r"\bsk-ant-[A-Za-z0-9_\-]{20,}"), "clave de Anthropic", None),
    (re.compile(r"\bsk-(?:proj-|svcacct-)?[A-Za-z0-9_\-]{32,}"), "clave tipo sk-", lambda t: _mezcla(t)),
    (re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{30,}"), "token de GitHub", None),
    (re.compile(r"\bgithub_pat_[A-Za-z0-9_]{40,}"), "token de GitHub", None),
    (re.compile(r"\bglpat-[A-Za-z0-9_\-]{16,}"), "token de GitLab", None),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "clave de AWS", None),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{35}\b"), "clave de Google", None),
    (re.compile(r"\bxox[abprs]-[A-Za-z0-9\-]{10,}"), "token de Slack", None),
    (re.compile(r"\b\d{8,10}:[A-Za-z0-9_\-]{35}\b"), "token de bot de Telegram", None),
    (re.compile(r"\beyJ[A-Za-z0-9_\-]{8,}\.eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"), "token JWT", None),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9_\-.=+/]{20,}"), "token de autorización", None),
    # «api_key = "..."»: solo si el valor parece de verdad una clave (largo, con letras y números)
    (re.compile(r"(?i)\b(?:api[_-]?key|apikey|secret|client[_-]?secret|access[_-]?token|auth[_-]?token|password|passwd|"
                r"contrase[nñ]a|clave)\b\s*[:=]\s*[\"']?([A-Za-z0-9_\-+/=.]{20,})[\"']?"), "clave escrita en el texto",
     None),
]


def _reemplazos(texto, extras=()):
    """[(inicio, fin, qué)] de todo lo que parece un secreto."""
    huecos = []
    for patron, que, valida in _SECRETOS:
        for m in patron.finditer(texto):
            valor = m.group(1) if patron.groups else m.group(0)
            if que == "clave escrita en el texto" and not _mezcla(valor):
                continue
            if valida and not valida(m.group(0)):
                continue
            a, b = (m.start(1), m.end(1)) if patron.groups else (m.start(), m.end())
            huecos.append((a, b, que))
    for e in extras:
        if e and len(str(e)) >= 8:
            for m in re.finditer(re.escape(str(e)), texto):
                huecos.append((m.start(), m.end(), "una clave tuya"))
    return huecos


def contiene_secretos(texto, extras=()):
    return bool(_reemplazos((texto or "")[:2_000_000], extras))


def quitar_credenciales(texto, extras=()):
    """Cambia cada clave o token por «[SECRETO QUITADO: tipo]». Lo que no tiene secretos vuelve igual.
    extras: valores exactos que también se quitan (por ejemplo, los tokens que guardaste en la configuración)."""
    if not texto:
        return texto
    huecos = sorted(_reemplazos(texto, extras))
    if not huecos:
        return texto
    salida, pos, quitados = [], 0, 0
    for a, b, que in huecos:
        if a < pos:                           # se solapa con uno ya cambiado
            continue
        salida.append(texto[pos:a])
        salida.append(f"[SECRETO QUITADO: {que}]")
        pos = b
        quitados += 1
    salida.append(texto[pos:])
    _registrar("secretos", f"{quitados} secreto(s) quitado(s) de un texto")
    return "".join(salida)


def _tokens_propios():
    try:
        from core.nucleo import comun
        return tuple(str(comun.config(k)) for k in ("github_token", "gitlab_token", "codeberg_token") if comun.config(k))
    except Exception:
        return ()


def proteger_salida(texto):
    """Lo que se hace con un texto ANTES de mandarlo a la nube: quitarle claves y tokens."""
    if not texto:
        return texto
    return quitar_credenciales(texto, extras=_tokens_propios())


# ------------------------------------------------------------------
# Comandos
# ------------------------------------------------------------------

_R_URL = re.compile(r"^\s*(?:revisa|checa|es\s+segura)\s+(?:la\s+)?(?:direcci[oó]n|url|p[aá]gina|enlace)\s+(\S+)\s*$", re.I)


def _ultimos(n):
    """Las últimas n anotaciones de escudo.jsonl ([] si no hay)."""
    try:
        from core.nucleo import comun
        with open(comun.ruta("escudo.jsonl"), "r", encoding="utf-8") as f:
            lineas = f.readlines()[-n:]
    except (OSError, ImportError):
        return []
    salida = []
    for linea in lineas:
        try:
            salida.append(json.loads(linea))
        except ValueError:
            continue
    return salida


def estado_texto():
    from core.nucleo import comun
    with _lock:
        c = dict(_contadores)
    lineas = [
        "Escudo de Arché:",
        f"  archivos que el celular no puede ver: {c['archivos']} bloqueos en esta sesión",
        f"  direcciones internas bloqueadas: {c['direcciones']}",
        f"  claves quitadas antes de mandar algo a la nube: {c['secretos']}",
        f"  textos con órdenes escondidas detectados: {c['ordenes']}",
        "  protegida del celular: " + ", ".join(os.path.basename(str(r).rstrip("/\\")) or str(r) for r in CARPETAS_PROTEGIDAS),
    ]
    for r in _ultimos(3):
        lineas.append(f"  anotado: {r.get('tipo')} — {r.get('detalle')}")
    return "\n".join(lineas)


def manejar(comando):
    from core.nucleo import comun
    texto = (comando or "").strip()
    c = comun.norm(texto)
    if c in ("estado del escudo", "escudo", "que bloqueo el escudo", "bloqueos del escudo", "estado de seguridad extra"):
        comun.msg(estado_texto(), voz=False)
        return True
    m = _R_URL.match(texto)
    if m:
        ok, motivo = url_segura(m.group(1))
        comun.msg("Esa dirección es de internet y la abriría." if ok else f"No la abriría: {motivo}.")
        return True
    return False


__all__ = ["es_archivo_sensible", "ruta_bloqueada", "url_segura", "abrir", "revisar_texto", "quitar_credenciales",
           "contiene_secretos", "proteger_salida", "CARPETAS_PROTEGIDAS"]
