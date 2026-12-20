"""
correo.py
---------
Ubicacion: Arche/core/correo.py

Arché por correo electronico. Dos cosas:

1) HABLAR CON ARCHÉ POR CORREO (como WhatsApp, pero por email)
   - Le escribes desde TU direccion autorizada, con tu CODIGO SECRETO en el asunto
     (ej. asunto "arche 4821", y en el cuerpo la orden: "que consume mas memoria").
   - La orden entra por core/canales.py y la procesa el mismo main.py de siempre.
     Lo que Arché responde te llega como respuesta en el mismo hilo.
   - Si no estas en el PC, los avisos importantes de la autonomia (bateria critica,
     disco lleno...) te llegan por correo (core/autonomia.py -> avisar()).

2) MANEJAR TU CORREO DESDE EL PC
   - "revisa mi correo"            -> los ultimos no leidos (sin marcarlos como leidos)
   - "lee el correo 2"             -> el texto de ese correo
   - "responde al correo 2: texto" -> responde (te pide confirmacion antes de enviar)
   - "envia un correo a ana@x.com asunto Hola: texto"  -> (con confirmacion)

Seguridad (Arché controla tu PC, asi que esto es lo importante):
   - Solo obedece correos de las direcciones autorizadas Y que traigan el codigo secreto
     (el "De:" de un correo se puede falsificar; el codigo no). Si tu proveedor marca el
     correo como suplantado (SPF/DKIM/DMARC = fail), se ignora aunque traiga el codigo.
   - Por correo NO se aceptan las ordenes peligrosas (las mismas que WhatsApp prohibe:
     apagar, borrar, instalar, tocar el codigo, claves...) ni mandar correos a otros.
   - El contenido de los correos que LEES nunca se toma como orden: solo se muestra.
   - La contraseña se guarda cifrada (core/seguridad/cifrado.py). Usa una
     "contraseña de aplicacion" (Gmail: myaccount.google.com/apppasswords), nunca la tuya normal.
   - Configurar, autorizar direcciones y enviar correos solo se hace desde el PC.

Comandos de configuracion (desde la consola):
   conectar correo / iniciar correo / detener correo / estado correo
   correo permitir <direccion> / correo quitar <direccion>
   avisos por correo si|no
"""

import atexit
import email
import email.utils
import html
import imaplib
import json
import os
import re
import secrets
import smtplib
import ssl
import threading
import time
from email.message import EmailMessage
from email.policy import default as POLITICA

from core import canales
from core.rutas import DATABASE

ARCHIVO = os.path.join(DATABASE, "correo.json")
INTERVALO = 60                 # segundos entre revisiones del buzon
MAX_TEXTO = 20000
AVISO_CADA = 20 * 60           # como mucho un aviso por correo cada 20 min
CAMPOS_SECRETOS = ("clave",)

SERVIDORES = {
    "gmail.com": ("imap.gmail.com", 993, "smtp.gmail.com", 465),
    "googlemail.com": ("imap.gmail.com", 993, "smtp.gmail.com", 465),
    "yahoo.com": ("imap.mail.yahoo.com", 993, "smtp.mail.yahoo.com", 465),
    "icloud.com": ("imap.mail.me.com", 993, "smtp.mail.me.com", 587),
    "outlook.com": ("outlook.office365.com", 993, "smtp-mail.outlook.com", 587),
    "hotmail.com": ("outlook.office365.com", 993, "smtp-mail.outlook.com", 587),
    "live.com": ("outlook.office365.com", 993, "smtp-mail.outlook.com", 587),
}

# Ademas de lo que WhatsApp ya prohibe: nada de mandar correos ni tocar este canal desde un correo.
_PROHIBIDOS_EXTRA = re.compile(r"\b(correo|correos|email|mail|envia|enviar|manda|mandar|reenvia|responde)\b")

# Respuesta a una propuesta de arreglo del orquestador: "aprobar A1B2C3", "rechazar A1B2C3",
# "ajustar A1B2C3: que cambie X". Es lo UNICO que toca codigo y se acepta por correo, y solo con
# el codigo de un solo uso de esa propuesta (core/IA/orquestador_autonomo.py).
_R_APROBACION = re.compile(r"^(aprobar|apruebo|aprueba|aplicar|aplica|aplicalo|rechazar|rechazo|rechaza|descartar|"
                           r"descarta|ajustar|ajusta|corregir|corrige)\s+([a-f0-9]{6})\b\s*[:,-]?\s*(.*)$", re.S)
_ACCION_APROBACION = {"aprobar": "aprobar", "apruebo": "aprobar", "aprueba": "aprobar", "aplicar": "aprobar",
                      "aplica": "aprobar", "aplicalo": "aprobar", "rechazar": "rechazar", "rechazo": "rechazar",
                      "rechaza": "rechazar", "descartar": "rechazar", "descarta": "rechazar"}

# Codigo secreto: 8 cifras (100 millones de posibilidades). Antes eran 4 (9.000): quien falsificara tu
# direccion podia probarlas todas. Los codigos de 4 de antes siguen sirviendo, pero el estado avisa.
LARGO_CODIGO = 8
# Tras MAX_FALLOS correos tuyos con un codigo EQUIVOCADO en una hora, no acepta ordenes por correo
# durante BLOQUEO segundos (ni siquiera con el codigo bueno) y te avisa.
MAX_FALLOS = 5
BLOQUEO = 60 * 60
_R_INTENTO = re.compile(r"(?i)\barch[eé]\s*[:#-]?\s*\d{3,}\b")   # «arche 1234» con un codigo que no es
_R_CODIGO = re.compile(r"^(?:nuevo|cambia(?:r)?|cambiar el|cambia el)\s+(?:el\s+)?codigo\s+(?:del\s+|de\s+)?correo$")

_hilo = None
_detener = threading.Event()
_vistos = []                   # Message-ID ya procesados
_hilos = {}                    # direccion -> (asunto, message_id) para responder en el mismo hilo
_ultima_lista = []             # lo que mostro "revisa mi correo" (para "lee el correo 2")
_estado = {"ultimo_aviso": 0.0, "ultimo_texto": {}, "fallos": [], "bloqueado_hasta": 0.0}


def codigo_nuevo():
    return str(secrets.randbelow(9 * 10 ** (LARGO_CODIGO - 1)) + 10 ** (LARGO_CODIGO - 1))


def codigo_corto(cfg):
    return bool(cfg.get("codigo")) and len(str(cfg["codigo"]).strip()) < LARGO_CODIGO


def bloqueado():
    return time.time() < _estado["bloqueado_hasta"]


def _anotar_fallo():
    """Un correo tuyo con un codigo equivocado. Si son muchos seguidos, alguien esta probando codigos."""
    ahora = time.time()
    _estado["fallos"] = [t for t in _estado["fallos"] if ahora - t < 3600] + [ahora]
    if len(_estado["fallos"]) >= MAX_FALLOS and not bloqueado():
        _estado["bloqueado_hasta"] = ahora + BLOQUEO
        _estado["fallos"] = []
        aviso = (f"Llegaron {MAX_FALLOS} correos con tu dirección y un código equivocado en menos de una hora: "
                 "puede que alguien esté probando códigos. Durante una hora no acepto órdenes por correo. "
                 "Si no fuiste tú, cambia el código desde el PC con 'nuevo codigo del correo'.")
        _msg(f"(seguridad) {aviso}")
        try:
            escribirte("Arché: alguien prueba códigos", aviso)
        except Exception:
            pass


def _msg(texto):
    print(f"Arché: {texto}")


def _sin_tildes(texto):
    for a, b in (("á", "a"), ("é", "e"), ("í", "i"), ("ó", "o"), ("ú", "u"), ("ü", "u"), ("ñ", "n")):
        texto = texto.replace(a, b)
    return texto


def _direccion(texto):
    return (email.utils.parseaddr(str(texto or ""))[1] or "").strip().lower()


# ------------------------------------------------------------------
# Configuracion (la clave va cifrada en el disco)
# ------------------------------------------------------------------

def _cargar():
    try:
        with open(ARCHIVO, "r", encoding="utf-8") as f:
            datos = json.load(f)
        if not isinstance(datos, dict):
            return {}
    except Exception:
        return {}
    try:
        from core.seguridad import cifrado
        for campo in CAMPOS_SECRETOS:
            valor = datos.get(campo)
            if isinstance(valor, str) and valor and cifrado.esta_cifrado(valor):
                datos[campo] = cifrado.descifrar(valor)
    except Exception as e:
        _msg(f"(seguridad) No pude abrir la clave del correo: {e}")
        datos["clave"] = ""
    return datos


def _guardar(datos):
    en_disco = dict(datos)
    try:
        from core.seguridad import cifrado
        for campo in CAMPOS_SECRETOS:
            if isinstance(en_disco.get(campo), str) and en_disco[campo]:
                en_disco[campo] = cifrado.cifrar(en_disco[campo])
    except Exception:
        pass
    tmp = ARCHIVO + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(en_disco, f, ensure_ascii=False, indent=2)
    try:
        os.chmod(tmp, 0o600)
    except Exception:
        pass
    os.replace(tmp, ARCHIVO)


def configurado(cfg=None):
    c = cfg if cfg is not None else _cargar()
    return bool(c.get("direccion") and c.get("clave") and c.get("imap") and c.get("smtp"))


def activo():
    return _hilo is not None and _hilo.is_alive()


def servidores_para(direccion):
    """(imap, puerto, smtp, puerto) segun el dominio, o None si no lo conozco."""
    return SERVIDORES.get(direccion.rsplit("@", 1)[-1].lower()) if "@" in direccion else None


# ------------------------------------------------------------------
# Leer correos (funciones puras: se pueden probar sin servidor)
# ------------------------------------------------------------------

def _texto_de(mensaje):
    try:
        parte = mensaje.get_body(preferencelist=("plain", "html"))
        if parte is None:
            return ""
        texto = parte.get_content()
        if parte.get_content_type() == "text/html":
            texto = re.sub(r"(?is)<(script|style).*?</\1>", " ", texto)
            texto = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", texto)
            texto = html.unescape(re.sub(r"<[^>]+>", " ", texto))
            texto = "\n".join(" ".join(l.split()) for l in texto.splitlines())
        return texto[:MAX_TEXTO]
    except Exception:
        return ""


def parsear(crudo):
    """bytes del correo -> {'de', 'asunto', 'id', 'fecha', 'texto', 'autenticacion'}."""
    m = email.message_from_bytes(crudo, policy=POLITICA)
    return {
        "de": _direccion(m.get("From")),
        "nombre": email.utils.parseaddr(str(m.get("From") or ""))[0],
        "asunto": str(m.get("Subject") or "").strip(),
        "id": str(m.get("Message-ID") or "").strip(),
        "fecha": str(m.get("Date") or ""),
        "texto": _texto_de(m),
        # Solo la PRIMERA (la de más arriba): la pone tu proveedor al recibir el correo. Las de más abajo
        # las puede escribir quien manda el correo (ej. un «dkim=pass» falso para tapar un «spf=fail»).
        "autenticacion": str((m.get_all("Authentication-Results") or [""])[0]).lower(),
    }


def suplantado(msg):
    """True si el propio proveedor de correo dice que el remitente es falso."""
    a = msg.get("autenticacion", "")
    return "dmarc=fail" in a or ("spf=fail" in a and "dkim=pass" not in a)


def extraer_orden(msg, codigo):
    """La orden del correo, sin el codigo ni la parte citada de correos anteriores.
    Devuelve None si el codigo no esta en el asunto ni en la primera linea."""
    codigo = str(codigo or "").strip()
    if not codigo:
        return None
    lineas = []
    for linea in msg.get("texto", "").splitlines():
        l = linea.strip()
        if l.startswith(">") or re.match(r"^(?:el|on)\s.+(?:escribi[oó]|wrote):\s*$", l, re.I) or l in ("--", "-- "):
            break
        if l:
            lineas.append(l)
    asunto = re.sub(r"^(?:\s*(?:re|rv|fw|fwd)\s*:\s*)+", "", msg.get("asunto", ""), flags=re.I)
    patron = re.compile(rf"(?i)\b(?:arch[eé]\s*)?{re.escape(codigo)}\b[\s:,-]*")
    en_asunto = bool(patron.search(asunto))
    en_cuerpo = bool(lineas) and bool(patron.search(lineas[0]))
    if not (en_asunto or en_cuerpo):
        return None
    if en_cuerpo:
        lineas[0] = patron.sub("", lineas[0]).strip()
    cuerpo = " ".join(l for l in lineas[:5] if l).strip()
    orden = cuerpo or patron.sub("", asunto).strip()
    return orden[:500] or None


def es_prohibido(texto):
    t = _sin_tildes(texto.lower())
    try:
        from core import whatsapp
        if whatsapp.es_prohibido(texto):
            return True
    except Exception:
        pass
    return bool(_PROHIBIDOS_EXTRA.search(t))


def procesar_entrante(msg, cfg=None, responder=None):
    """Decide que hacer con un correo que llego. Devuelve una etiqueta (util para probar)."""
    cfg = cfg if cfg is not None else _cargar()
    responder = responder or enviar_respuesta
    permitidos = {_direccion(d) for d in cfg.get("permitidos", [])}
    if msg["de"] not in permitidos:
        return "ignorado"            # cualquier otro correo: ni se lee como orden
    if msg["id"] and msg["id"] in _vistos:
        return "repetido"
    if msg["id"]:
        _vistos.append(msg["id"])
        del _vistos[:-300]
    if suplantado(msg):
        _msg("(correo: ignoré un correo que decía venir de ti pero tu proveedor lo marcó como falso)")
        return "suplantado"
    orden = extraer_orden(msg, cfg.get("codigo"))
    if orden is None:
        primera = next((l for l in msg.get("texto", "").splitlines() if l.strip()), "")
        if _R_INTENTO.search(msg.get("asunto", "")) or _R_INTENTO.search(primera):
            _anotar_fallo()          # parece una orden («arche 1234») pero con un codigo que no es
            return "codigo_malo"
        return "sin_codigo"          # es un correo normal tuyo, no una orden: no se toca
    if bloqueado():
        responder(msg["de"], "Ahora mismo no acepto órdenes por correo: llegaron muchos códigos equivocados. "
                             "Prueba en un rato o desde el PC.")
        return "bloqueado"
    _hilos[msg["de"]] = (msg["asunto"], msg["id"])
    if not orden:
        responder(msg["de"], "Recibí tu código pero no la orden. Escríbeme qué necesitas en el cuerpo del correo.")
        return "vacio"
    a = _R_APROBACION.match(_sin_tildes(orden.lower()).strip())
    if a:
        accion = _ACCION_APROBACION.get(a.group(1), "ajustar")
        texto = a.group(3)
        if accion == "ajustar" and re.search(r"[:,-]", orden):
            texto = re.split(r"[:,-]", orden, maxsplit=1)[1].strip()   # del original: conserva tildes
        try:
            from core.IA import orquestador_autonomo
            respuesta = orquestador_autonomo.resolver_por_correo(a.group(2), accion, texto)
        except Exception as e:
            respuesta = f"No pude procesar tu respuesta a la propuesta: {e}. No toqué nada."
        responder(msg["de"], respuesta)
        return "aprobacion"
    if es_prohibido(orden):
        responder(msg["de"], "Eso, por seguridad, no lo hago por correo: solo desde el PC.")
        return "prohibido"
    canales.poner("correo", msg["de"], orden)
    return "encolado"


# ------------------------------------------------------------------
# Servidor: IMAP (leer) y SMTP (enviar)
# ------------------------------------------------------------------

def _imap(cfg):
    m = imaplib.IMAP4_SSL(cfg["imap"], int(cfg.get("imap_puerto", 993)), timeout=30)
    m.login(cfg["direccion"], cfg["clave"])
    return m


def _enviar(cfg, para, asunto, texto, responde_a=None):
    msg = EmailMessage()
    msg["From"] = cfg["direccion"]
    msg["To"] = para
    msg["Subject"] = asunto
    msg["Message-ID"] = email.utils.make_msgid(domain=cfg["direccion"].rsplit("@", 1)[-1])
    if responde_a:
        msg["In-Reply-To"] = responde_a
        msg["References"] = responde_a
    msg.set_content(texto)
    puerto = int(cfg.get("smtp_puerto", 465))
    contexto = ssl.create_default_context()
    if puerto == 465:
        with smtplib.SMTP_SSL(cfg["smtp"], puerto, context=contexto, timeout=30) as s:
            s.login(cfg["direccion"], cfg["clave"])
            s.send_message(msg)
    else:
        with smtplib.SMTP(cfg["smtp"], puerto, timeout=30) as s:
            s.starttls(context=contexto)
            s.login(cfg["direccion"], cfg["clave"])
            s.send_message(msg)
    return True


def enviar_respuesta(destino, texto):
    """canales.py llama esto para devolverte lo que Arché respondio a tu correo."""
    cfg = _cargar()
    if not configurado(cfg):
        return False
    asunto, msg_id = _hilos.get(destino, ("Arché", None))
    asunto = asunto if asunto.lower().startswith("re:") else f"Re: {asunto}"
    try:
        _enviar(cfg, destino, asunto, texto, msg_id)
        return True
    except Exception as e:
        _msg(f"(no pude responderte por correo: {e})")
        return False


def direccion_del_dueno(cfg=None):
    """Tu direccion personal (la primera autorizada), o None."""
    c = cfg if cfg is not None else _cargar()
    return (c.get("permitidos") or [None])[0]


def escribirte(asunto, texto):
    """Te manda un correo a ti (sin limite de frecuencia: lo usa el orquestador para pedirte aprobacion)."""
    cfg = _cargar()
    para = direccion_del_dueno(cfg)
    if not configurado(cfg) or not para:
        return False
    try:
        _enviar(cfg, para, asunto, texto + "\n\n(Para responderme pon tu código de siempre en el asunto, "
                                          "por ejemplo: «arche 1234».)")
        return True
    except Exception as e:
        _msg(f"(no pude escribirte por correo: {e})")
        return False


def avisar(texto, forzar=False):
    """Manda un aviso de Arché a tu correo (la autonomia lo usa cuando no estas en el PC).
    Respeta 'avisos por correo no' y no manda mas de uno cada 20 minutos (ni el mismo texto en 6 h)."""
    cfg = _cargar()
    if not configurado(cfg) or not cfg.get("permitidos") or not (cfg.get("avisos", True) or forzar):
        return False
    ahora = time.time()
    if not forzar:
        if ahora - _estado["ultimo_aviso"] < AVISO_CADA:
            return False
        if ahora - _estado["ultimo_texto"].get(texto, 0) < 6 * 3600:
            return False
    try:
        _enviar(cfg, cfg["permitidos"][0], "Arché: aviso",
                f"{texto}\n\n(Te escribo porque no estabas en el PC. Puedes responderme a este correo con tu código "
                "en el asunto para darme una orden.)")
    except Exception as e:
        _msg(f"(no pude mandarte el aviso por correo: {e})")
        return False
    _estado["ultimo_aviso"] = ahora
    _estado["ultimo_texto"][texto] = ahora
    return True


def revisar_ordenes(cfg=None):
    """Una pasada por el buzon: procesa los correos NO LEIDOS de tus direcciones autorizadas.
    Solo marca como leidos los que eran ordenes (los demas quedan como estaban)."""
    cfg = cfg or _cargar()
    if not configurado(cfg) or not cfg.get("permitidos"):
        return []
    etiquetas = []
    m = _imap(cfg)
    try:
        m.select("INBOX")
        for de in cfg["permitidos"]:
            tipo, datos = m.search(None, "UNSEEN", "FROM", f'"{_direccion(de)}"')
            if tipo != "OK":
                continue
            for num in datos[0].split()[-20:]:
                tipo, partes = m.fetch(num, "(BODY.PEEK[])")
                if tipo != "OK" or not partes or not isinstance(partes[0], tuple):
                    continue
                etiqueta = procesar_entrante(parsear(partes[0][1]), cfg)
                etiquetas.append(etiqueta)
                if etiqueta not in ("ignorado", "sin_codigo", "repetido"):   # repetido = ya se decidió antes
                    m.store(num, "+FLAGS", "\\Seen")
    finally:
        try:
            m.logout()
        except Exception:
            pass
    return etiquetas


def _bucle():
    errores = 0
    while not _detener.is_set():
        try:
            revisar_ordenes()
            errores = 0
        except Exception as e:
            errores += 1
            if errores in (1, 5):
                _msg(f"(correo: no pude revisar el buzón: {e})")
        _detener.wait(min(INTERVALO * (2 ** min(errores, 4)), 30 * 60))   # si falla, espera cada vez mas


def iniciar(silencioso=False):
    global _hilo
    if activo():
        if not silencioso:
            _msg("El correo ya está encendido.")
        return True
    cfg = _cargar()
    if not configurado(cfg):
        if not silencioso:
            _msg("Primero hay que configurarlo. Di 'conectar correo'.")
        return False
    canales.registrar_canal("correo", enviar_respuesta)
    _detener.clear()
    _hilo = threading.Thread(target=_bucle, name="arche-correo", daemon=True)
    _hilo.start()
    atexit.register(_detener.set)
    if not silencioso:
        _msg(f"Correo encendido: reviso {cfg['direccion']} cada minuto. Escríbeme desde "
             f"{', '.join(cfg.get('permitidos', [])) or '(ninguna dirección autorizada)'} con tu código en el asunto.")
    return True


def detener(silencioso=False):
    _detener.set()
    if not silencioso:
        cfg = _cargar()
        if cfg.get("auto_inicio"):
            cfg["auto_inicio"] = False
            _guardar(cfg)
        _msg("Correo apagado (y ya no arranca solo).")


def arrancar_si_corresponde():
    cfg = _cargar()
    if cfg.get("auto_inicio") and configurado(cfg):
        iniciar(silencioso=True)


def estado_texto():
    cfg = _cargar()
    if not cfg:
        return "Correo: sin configurar. Di 'conectar correo'."
    return "\n".join([
        f"Correo: {'encendido' if activo() else 'apagado'}{' (arranque automático)' if cfg.get('auto_inicio') else ''}",
        f"Cuenta: {cfg.get('direccion', '?')}",
        f"Direcciones autorizadas: {', '.join(cfg.get('permitidos', [])) or 'ninguna'}",
        f"Código secreto: {'configurado' if cfg.get('codigo') else 'FALTA'}"
        + (" (es corto: di 'nuevo codigo del correo' para uno más seguro)" if codigo_corto(cfg) else ""),
        f"Avisos por correo cuando no estás: {'sí' if cfg.get('avisos', True) else 'no'}",
    ] + ([f"BLOQUEADO hasta las {time.strftime('%H:%M', time.localtime(_estado['bloqueado_hasta']))} "
          "por muchos códigos equivocados"] if bloqueado() else []))


def _cmd_codigo_nuevo():
    if not _desde_pc("Cambiar el código"):
        return
    cfg = _cargar()
    cfg["codigo"] = codigo_nuevo()
    _guardar(cfg)
    _msg(f"Tu código secreto nuevo es {cfg['codigo']} (el anterior ya no sirve). Para darme una orden por "
         f"correo, pon en el asunto «arche {cfg['codigo']}».")


# ------------------------------------------------------------------
# Manejar tu buzon desde el PC
# ------------------------------------------------------------------

def no_leidos(cfg=None, maximo=10):
    """[{de, nombre, asunto, fecha, num (UID)}] de los ultimos no leidos, SIN marcarlos como leidos."""
    cfg = cfg or _cargar()
    m = _imap(cfg)
    try:
        m.select("INBOX", readonly=True)
        # UID y no número de secuencia: el número puede cambiar si llega o se borra un correo
        # entre «revisa mi correo» y «lee el correo 2»; el UID no.
        tipo, datos = m.uid("SEARCH", None, "UNSEEN")
        salida = []
        for num in reversed(datos[0].split()[-maximo:]):
            tipo, partes = m.uid("FETCH", num, "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE MESSAGE-ID)])")
            if tipo == "OK" and partes and isinstance(partes[0], tuple):
                d = parsear(partes[0][1])
                d["num"] = num.decode() if isinstance(num, bytes) else str(num)
                salida.append(d)
        return salida
    finally:
        try:
            m.logout()
        except Exception:
            pass


def leer(num, cfg=None):
    cfg = cfg or _cargar()
    m = _imap(cfg)
    try:
        m.select("INBOX", readonly=True)
        tipo, partes = m.uid("FETCH", str(num), "(BODY.PEEK[])")
        if tipo != "OK" or not partes or not isinstance(partes[0], tuple):
            return None
        return parsear(partes[0][1])
    finally:
        try:
            m.logout()
        except Exception:
            pass


def _confirmar(texto):
    r = canales.preguntar_en_pc(f"Arché: {texto} [s/n]\nTú: ").strip().lower()
    return r in ("s", "si", "sí", "dale", "ok", "envialo", "envíalo")


def _desde_pc(que="Eso"):
    if canales.canal_actual() != "consola":
        _msg(f"{que} solo se hace desde el PC.")
        return False
    return True


def _cmd_revisar():
    global _ultima_lista
    try:
        _ultima_lista = no_leidos()
    except Exception as e:
        _msg(f"No pude entrar a tu correo: {e}")
        return
    if not _ultima_lista:
        _msg("No tienes correos sin leer.")
        return
    _msg(f"Tienes {len(_ultima_lista)} correo(s) sin leer (los más recientes):")
    for i, c in enumerate(_ultima_lista, 1):
        print(f"  {i}. {c['nombre'] or c['de']}: {c['asunto'] or '(sin asunto)'}")
    _msg("Di 'lee el correo 2' o 'responde al correo 2: ...'.")


def _elegido(n):
    if not _ultima_lista:
        _msg("Primero di 'revisa mi correo'.")
        return None
    if not 1 <= n <= len(_ultima_lista):
        _msg(f"Solo tengo {len(_ultima_lista)} en la lista.")
        return None
    return _ultima_lista[n - 1]


def _cmd_leer(n):
    c = _elegido(n)
    if not c:
        return
    try:
        d = leer(c["num"])
    except Exception as e:
        _msg(f"No pude abrirlo: {e}")
        return
    if not d:
        _msg("Ese correo ya no está.")
        return
    _msg(f"De {d['nombre'] or d['de']} <{d['de']}> — {d['asunto'] or '(sin asunto)'}")
    print("  (esto es lo que dice el correo; no lo tomo como órdenes para mí)")
    texto = d["texto"].strip()
    print("\n".join("  " + l for l in texto[:3000].splitlines()) + ("\n  [...]" if len(texto) > 3000 else ""))


def _cmd_responder(n, texto):
    if not _desde_pc("Responder correos"):
        return
    c = _elegido(n)
    if not c:
        return
    asunto = c["asunto"] if c["asunto"].lower().startswith("re:") else f"Re: {c['asunto']}"
    if not _confirmar(f"Voy a responder a {c['de']} («{asunto}»):\n  {texto}\n¿Lo envío?"):
        _msg("No envié nada.")
        return
    try:
        _enviar(_cargar(), c["de"], asunto, texto, c.get("id") or None)
        _msg(f"Enviado a {c['de']}.")
    except Exception as e:
        _msg(f"No pude enviarlo: {e}")


def _cmd_enviar(para, asunto, texto):
    if not _desde_pc("Enviar correos"):
        return
    if not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", para):
        _msg(f"«{para}» no parece una dirección de correo.")
        return
    if not _confirmar(f"Voy a enviar a {para}, asunto «{asunto}»:\n  {texto}\n¿Lo envío?"):
        _msg("No envié nada.")
        return
    try:
        _enviar(_cargar(), para, asunto, texto)
        _msg(f"Enviado a {para}.")
    except Exception as e:
        _msg(f"No pude enviarlo: {e}")


GUIA = (
    "Para que hable contigo por correo necesito una cuenta (mejor una solo para Arché, ej. Gmail nueva):\n"
    "  1. Activa la verificación en dos pasos de esa cuenta.\n"
    "  2. Crea una 'contraseña de aplicación' (Gmail: myaccount.google.com/apppasswords). Esa es la que\n"
    "     me das; nunca tu contraseña normal. (Outlook/Hotmail ya no deja entrar así: usa Gmail o Yahoo.)\n"
    "  3. Me dices TU correo personal: solo obedeceré correos que vengan de ahí con tu código secreto."
)


def configurar():
    if not _desde_pc("La configuración del correo"):
        return
    _msg(GUIA)
    cfg = _cargar()

    def pedir(texto, actual=""):
        sufijo = " (Enter para dejar el actual)" if actual else ""
        return canales.preguntar_en_pc(f"Arché: {texto}{sufijo}\nTú: ").strip() or actual

    cfg["direccion"] = _direccion(pedir("¿Qué cuenta de correo uso yo?", cfg.get("direccion", "")))
    cfg["clave"] = pedir("Escribe la contraseña de aplicación de esa cuenta (se guarda cifrada):", cfg.get("clave", ""))
    srv = servidores_para(cfg["direccion"])
    if srv:
        cfg["imap"], cfg["imap_puerto"], cfg["smtp"], cfg["smtp_puerto"] = srv
    else:
        cfg["imap"] = pedir("No conozco ese proveedor. ¿Servidor IMAP? (ej. imap.tudominio.com)", cfg.get("imap", ""))
        cfg["imap_puerto"] = int(pedir("¿Puerto IMAP?", str(cfg.get("imap_puerto", 993))))
        cfg["smtp"] = pedir("¿Servidor SMTP?", cfg.get("smtp", ""))
        cfg["smtp_puerto"] = int(pedir("¿Puerto SMTP? (465 o 587)", str(cfg.get("smtp_puerto", 465))))
    mio = _direccion(pedir("¿Cuál es TU correo personal (el único al que obedeceré)?",
                           (cfg.get("permitidos") or [""])[0]))
    if mio:
        cfg["permitidos"] = [mio] + [d for d in cfg.get("permitidos", []) if d != mio]
    if not cfg.get("codigo"):
        cfg["codigo"] = codigo_nuevo()
    cfg.setdefault("avisos", True)
    auto = canales.preguntar_en_pc("Arché: ¿Lo enciendo solo cada vez que abras Arché? [s/n]\nTú: ").strip().lower()
    cfg["auto_inicio"] = auto in ("s", "si", "sí", "y", "yes")
    _guardar(cfg)
    try:
        m = _imap(cfg)
        m.logout()
        _msg("Probé la cuenta y entré bien.")
    except Exception as e:
        _msg(f"Guardado, pero no pude entrar a la cuenta todavía ({e}). Revisa la contraseña de aplicación.")
        return
    _msg(f"Tu código secreto es {cfg['codigo']}. Para darme una orden por correo, escríbeme desde {mio} con "
         f"asunto «arche {cfg['codigo']}» y la orden en el cuerpo. Ahora di 'iniciar correo'.")


def _permitir(direccion, agregar):
    if not _desde_pc():
        return
    d = _direccion(direccion)
    cfg = _cargar()
    lista = [x for x in cfg.get("permitidos", []) if x != d]
    if agregar and d:
        lista.append(d)
    cfg["permitidos"] = lista
    _guardar(cfg)
    _msg(f"Direcciones autorizadas: {', '.join(lista) or 'ninguna'}.")


# ------------------------------------------------------------------
# Comandos
# ------------------------------------------------------------------

_R_ACCION = re.compile(r"^(iniciar|inicia|activa|activar|enciende|encender|prende|detener|deten|apaga|desactiva|"
                       r"desactivar|conectar|conecta|configurar|configura|estado)\s+(?:el\s+|del\s+|de\s+)?"
                       r"(?:canal\s+(?:de\s+)?)?(?:correo|email|mail)$")
_R_REVISAR = re.compile(r"^(?:revisa|mira|chequea|checa|lee)\s+(?:mi|el|mis|los)\s+(?:correo|correos|email|mail|bandeja)"
                        r"(?:\s+nuevos?)?$|^(?:tengo\s+correos(?:\s+nuevos)?|hay\s+correos\s+nuevos)$")
_R_LEER = re.compile(r"^(?:lee|abre|muestrame)\s+el\s+correo\s+(?:numero\s+)?(\d+)$")
_R_RESPONDER = re.compile(r"^responde(?:le)?\s+al\s+correo\s+(?:numero\s+)?(\d+)\s*[:,]\s*(.+)$", re.S)
_R_ENVIAR = re.compile(r"^(?:envia|manda|escribe)\s+un\s+correo\s+a\s+(\S+@\S+?)(?:\s+(?:con\s+)?asunto\s+(.+?))?"
                       r"\s*(?::|diciendo|que\s+diga)\s*(.+)$", re.S)
_R_PERMISO = re.compile(r"^correo\s+(permitir|autorizar|quitar)\s+(\S+@\S+)$")
_R_AVISOS = re.compile(r"^avisos\s+por\s+correo\s+(si|no|activa|desactiva)$")


def manejar(comando):
    """True si la frase era del correo (y ya la atendio)."""
    original = comando.strip()
    c = _sin_tildes(original.lower())
    m = _R_ACCION.match(c)
    if m:
        a = m.group(1)
        if a == "estado":
            _msg(estado_texto())
        elif a in ("conectar", "conecta", "configurar", "configura"):
            configurar()
        elif a in ("detener", "deten", "apaga", "desactiva", "desactivar"):
            detener()
        else:
            iniciar()
        return True
    if c in ("correo estado", "como esta el correo"):
        _msg(estado_texto())
        return True
    if _R_CODIGO.match(c):
        _cmd_codigo_nuevo()
        return True
    m = _R_PERMISO.match(c)
    if m:
        _permitir(m.group(2), m.group(1) != "quitar")
        return True
    m = _R_AVISOS.match(c)
    if m:
        if _desde_pc():
            cfg = _cargar()
            cfg["avisos"] = m.group(1) in ("si", "activa")
            _guardar(cfg)
            _msg("Listo: " + ("si no estás en el PC, los avisos importantes te llegan por correo." if cfg["avisos"]
                              else "ya no te mando avisos por correo."))
        return True
    if not (_R_REVISAR.match(c) or _R_LEER.match(c) or _R_RESPONDER.match(c) or _R_ENVIAR.match(c)):
        return False
    if not configurado():
        _msg("Todavía no tengo acceso a un correo. Di 'conectar correo'.")
        return True
    if _R_REVISAR.match(c):
        _cmd_revisar()
        return True
    m = _R_LEER.match(c)
    if m:
        _cmd_leer(int(m.group(1)))
        return True
    m = _R_RESPONDER.match(c)
    if m:
        # el texto se toma del original (con tildes y mayusculas), en la MISMA posicion que en c
        # (_sin_tildes cambia una letra por otra, asi que los indices coinciden). Antes se cortaba en
        # el primer «:», y «responde al correo 1, nos vemos a las 10:30» enviaba solo «30».
        texto = original[m.start(2):].strip() if len(original) == len(c) else m.group(2)
        _cmd_responder(int(m.group(1)), texto)
        return True
    m = _R_ENVIAR.match(c)
    if m:
        # mismas posiciones sobre el original, para conservar tildes y mayusculas del mensaje
        def g(n):
            if m.group(n) is None:
                return None
            return original[m.start(n):m.end(n)] if len(original) == len(c) else m.group(n)
        _cmd_enviar(m.group(1).strip(".,;"), (g(2) or "Mensaje de Arché").strip(), g(3).strip())
        return True
    return True
