"""
prueba_correo.py
----------------
Comprueba el canal de correo de Arché SIN conectarse a ningún servidor (correos armados en memoria,
configuración en una carpeta temporal).

Desde la carpeta Arche:

    python prueba_correo.py
"""

import io
import os
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from email.message import EmailMessage
from unittest import mock

sys.path.insert(0, ".")

from core import canales, correo

resultados = []


def prueba(nombre, obtenido, esperado=True):
    ok = obtenido == esperado
    resultados.append(ok)
    print(("  ✔ " if ok else "  ✖ ") + nombre + ("" if ok else f"  (obtuve {obtenido!r}, esperaba {esperado!r})"))


def callado(f, *a, **k):
    with redirect_stdout(io.StringIO()) as s:
        r = f(*a, **k)
    return r, s.getvalue()


def correo_crudo(de, asunto, cuerpo, autenticacion=None, msg_id=None, html=False):
    m = EmailMessage()
    m["From"] = de
    m["To"] = "arche@gmail.com"
    m["Subject"] = asunto
    m["Message-ID"] = msg_id or f"<{abs(hash((de, asunto, cuerpo)))}@prueba>"
    if autenticacion:
        m["Authentication-Results"] = autenticacion
    if html:
        m.set_content(cuerpo, subtype="html")
    else:
        m.set_content(cuerpo)
    return bytes(m)


CARPETA = tempfile.mkdtemp(prefix="arche_prueba_correo_")
try:
    correo.ARCHIVO = os.path.join(CARPETA, "correo.json")
    cfg = {"direccion": "arche@gmail.com", "clave": "x", "imap": "imap.gmail.com", "smtp": "smtp.gmail.com",
           "permitidos": ["yo@gmail.com"], "codigo": "4821"}

    print("1) leer y entender correos")
    m = correo.parsear(correo_crudo("Dani <Yo@Gmail.com>", "arche 4821", "que consume mas memoria\n\n--\nfirma"))
    prueba("parsear: saca la dirección en minúsculas", m["de"], "yo@gmail.com")
    prueba("orden: el código en el asunto y la orden en el cuerpo", correo.extraer_orden(m, "4821"),
           "que consume mas memoria")
    m = correo.parsear(correo_crudo("yo@gmail.com", "hola", "4821 abre spotify"))
    prueba("orden: el código también sirve en la primera línea", correo.extraer_orden(m, "4821"), "abre spotify")
    m = correo.parsear(correo_crudo("yo@gmail.com", "Re: arche 4821",
                                    "sube el volumen\n\nEl lun, 7 dic 2026, Arché escribió:\n> borra todo"))
    prueba("orden: ignora lo citado del correo anterior", correo.extraer_orden(m, "4821"), "sube el volumen")
    m = correo.parsear(correo_crudo("yo@gmail.com", "fotos del viaje", "mira estas fotos"))
    prueba("orden: sin código es un correo normal, no una orden", correo.extraer_orden(m, "4821"), None)
    m = correo.parsear(correo_crudo("yo@gmail.com", "arche 4821", "<p>que hora <b>es</b></p>", html=True))
    prueba("orden: entiende correos en HTML", correo.extraer_orden(m, "4821"), "que hora es")
    prueba("orden: sin código configurado nunca obedece", correo.extraer_orden(m, ""), None)

    print("2) seguridad")
    puestos, respuestas = [], []
    responder = lambda d, t: respuestas.append(t)
    with mock.patch.object(canales, "poner", lambda c, d, t: puestos.append((c, d, t))):
        def llega(de, asunto, cuerpo, **k):
            return correo.procesar_entrante(correo.parsear(correo_crudo(de, asunto, cuerpo, **k)), cfg, responder)

        prueba("seguridad: de otra dirección se ignora aunque traiga el código",
               llega("intruso@x.com", "arche 4821", "abre chrome"), "ignorado")
        prueba("seguridad: tuyo pero sin código no se toca", llega("yo@gmail.com", "hola", "abre chrome"), "sin_codigo")
        prueba("seguridad: si tu proveedor dice que es falso, se ignora",
               llega("yo@gmail.com", "arche 4821", "abre chrome", autenticacion="mx.google.com; dmarc=fail"),
               "suplantado")
        prueba("seguridad: borrar/apagar no se acepta por correo",
               llega("yo@gmail.com", "arche 4821", "borra la carpeta descargas"), "prohibido")
        prueba("seguridad: mandar correos a otros no se acepta por correo",
               llega("yo@gmail.com", "arche 4821", "envia un correo a ana@x.com: hola"), "prohibido")
        prueba("seguridad: y te explica por qué", "solo desde el PC" in respuestas[-1])
        prueba("normal: una orden válida entra a Arché",
               llega("yo@gmail.com", "arche 4821", "que consume mas cpu", msg_id="<a1@p>"), "encolado")
        prueba("normal: entra por el canal 'correo' con tu dirección", puestos[-1],
               ("correo", "yo@gmail.com", "que consume mas cpu"))
        prueba("normal: el mismo correo no se procesa dos veces",
               llega("yo@gmail.com", "arche 4821", "que consume mas cpu", msg_id="<a1@p>"), "repetido")

    print("3) avisos por correo")
    enviados = []
    with mock.patch.object(correo, "_cargar", lambda: dict(cfg)), \
            mock.patch.object(correo, "_enviar", lambda c, para, asunto, texto, r=None: enviados.append((para, texto))):
        correo._estado["ultimo_aviso"] = 0
        prueba("avisar: manda el aviso a tu correo", correo.avisar("Batería crítica: 7%"), True)
        prueba("avisar: va a tu dirección autorizada", enviados[-1][0], "yo@gmail.com")
        prueba("avisar: no manda otro enseguida (máx. uno cada 20 min)", correo.avisar("Disco lleno"), False)
    with mock.patch.object(correo, "_cargar", lambda: dict(cfg, avisos=False)):
        correo._estado["ultimo_aviso"] = 0
        prueba("avisar: con 'avisos por correo no' no manda nada", correo.avisar("x"), False)

    print("4) comandos")
    with mock.patch.object(correo, "configurado", lambda c=None: True), \
            mock.patch.object(correo, "_cmd_enviar", lambda *a: enviados.append(("cmd",) + a)), \
            mock.patch.object(correo, "_cmd_revisar", lambda: enviados.append(("revisar",))):
        callado(correo.manejar, "Envía un correo a ana@x.com asunto Cena: Nos vemos a las 8")
        prueba("enviar: entiende para quién, asunto y texto (con tildes)", enviados[-1],
               ("cmd", "ana@x.com", "Cena", "Nos vemos a las 8"))
        callado(correo.manejar, "revisa mi correo")
        prueba("revisar: 'revisa mi correo'", enviados[-1], ("revisar",))
    prueba("comandos: frases que no son del correo se dejan pasar", correo.manejar("abre chrome"), False)
    with mock.patch.object(canales, "canal_actual", lambda: "whatsapp"):
        _, salida = callado(correo._cmd_enviar, "ana@x.com", "a", "b")
        prueba("enviar: desde otro canal no se puede", "solo se hace desde el PC" in salida)
    prueba("servidores: conoce Gmail", correo.servidores_para("alguien@gmail.com")[0], "imap.gmail.com")
    prueba("canales: existe canal_actual (whatsapp.py lo usaba y no existía)", callable(canales.canal_actual))

    print("5) regresiones")
    respuestas = []
    with mock.patch.object(correo, "configurado", lambda c=None: True), \
            mock.patch.object(correo, "_cmd_responder", lambda *a: respuestas.append(a)):
        callado(correo.manejar, "responde al correo 1, nos vemos a las 10:30")
    prueba("responder con coma: no corta el texto en la hora", respuestas[-1], (1, "nos vemos a las 10:30"))

    falso = (b"Authentication-Results: mx.google.com; spf=fail smtp.mailfrom=yo@gmail.com\r\n"
             b"Authentication-Results: falso; dkim=pass\r\n" + correo_crudo("yo@gmail.com", "arche 4821", "hola"))
    prueba("suplantado: un «dkim=pass» que agrega el remitente no tapa el spf=fail",
           correo.suplantado(correo.parsear(falso)), True)

    class _ImapFalso:
        def __init__(self):
            self.leidos = []
        def select(self, *a, **k): pass
        def search(self, *a): return "OK", [b"1"]
        def fetch(self, n, q): return "OK", [(b"x", correo_crudo("yo@gmail.com", "hola", "nos vemos", msg_id="<n1@x>"))]
        def store(self, n, *a): self.leidos.append(n)
        def logout(self): pass
    imap = _ImapFalso()
    with mock.patch.object(correo, "_imap", lambda c: imap):
        correo.revisar_ordenes(cfg)
        correo.revisar_ordenes(cfg)
    prueba("buzón: un correo normal tuyo sigue sin leer tras dos pasadas", imap.leidos, [])

    print("6) aprobar arreglos del orquestador por correo")
    from core.IA import orquestador_autonomo as orq
    orq.ARCHIVO_APROBACIONES = os.path.join(CARPETA, "aprobaciones.json")
    pendientes = []
    aplicados, escritos = [], []
    contador = iter(range(1, 100))

    def generar(self, orden, sugerencia_extra=None):
        n = next(contador)
        p = {"id": f"p{n}", "archivo": "core/algo.py", "buscar": "return 1",
             "reemplazar": "return 2" if not sugerencia_extra else f"return {n + 10}",
             "que": "Cambio según: arreglar el fallo", "por_que": None, "estado": "pendiente"}
        pendientes.append(p)
        return dict(p), None

    def guardar_pend(nuevos):
        pendientes[:] = nuevos

    with mock.patch.object(orq.OrquestadorAutonomo, "_generar_propuesta", generar), \
            mock.patch.object(orq, "_cargar_pendientes", lambda: pendientes), \
            mock.patch.object(orq, "_guardar_pendientes", guardar_pend), \
            mock.patch.object(orq, "_log_inmutable", lambda e: None), \
            mock.patch.object(orq, "_area_natural", lambda a: "el área de prueba"), \
            mock.patch.object(orq, "aplicar_propuesta", lambda p: aplicados.append(p["id"]) or True), \
            mock.patch.object(correo, "_cargar", lambda: dict(cfg)), \
            mock.patch.object(correo, "_enviar", lambda c, para, asunto, texto, r=None: escritos.append((para, asunto, texto))), \
            mock.patch.object(canales, "poner", lambda c, d, t: None):

        def ultimo_token():
            import re as _re
            return _re.search(r"aprobar ([0-9A-F]{6})", escritos[-1][2]).group(1)

        def responde(cuerpo, mid):
            return correo.procesar_entrante(correo.parsear(correo_crudo("yo@gmail.com", "Re: arche 4821", cuerpo, msg_id=mid)),
                                            cfg, lambda d, t: escritos.append((d, "respuesta", t)))

        r, salida = callado(orq.OrquestadorAutonomo().ejecutar_meta, "falla algo", True)
        prueba("pedir: te manda la propuesta por correo y queda esperando (None)", r, None)
        prueba("pedir: el correo va a tu dirección y trae el cambio", (escritos[-1][0], "--- pongo ---" in escritos[-1][2]),
               ("yo@gmail.com", True))
        token = ultimo_token()
        prueba("aprobar: sin el código secreto no se toma como orden",
               correo.procesar_entrante(correo.parsear(correo_crudo("yo@gmail.com", "Re: hola", f"aprobar {token}")), cfg,
                                        lambda d, t: None), "sin_codigo")
        prueba("aprobar: de otra dirección se ignora",
               correo.procesar_entrante(correo.parsear(correo_crudo("intruso@x.com", "arche 4821", f"aprobar {token}")), cfg,
                                        lambda d, t: None), "ignorado")
        prueba("aprobar: con un código inventado no aplica nada", (responde("aprobar ABC123", "<z0@p>"), aplicados),
               ("aprobacion", []))
        prueba("aprobar: y te dice que no existe", "no existe o ya se usó" in escritos[-1][2])
        prueba("aprobar: con tu código y el de la propuesta, lo aplica", (responde(f"aprobar {token.lower()}", "<z1@p>"), aplicados),
               ("aprobacion", ["p1"]))
        prueba("aprobar: te confirma que quedó aplicado", "ya quedó aplicado" in escritos[-1][2])
        responde(f"aprobar {token}", "<z2@p>")
        prueba("aprobar: el mismo código no sirve dos veces", (aplicados, "ya se usó" in escritos[-1][2]), (["p1"], True))

        callado(orq.pedir_aprobacion_por_correo, "falla otra cosa")
        token = ultimo_token()
        responde(f"rechazar {token}", "<z3@p>")
        prueba("rechazar: no aplica y la marca rechazada", (len(aplicados), pendientes[-1]["estado"]), (1, "rechazada"))

        callado(orq.pedir_aprobacion_por_correo, "falla una tercera")
        token = ultimo_token()
        responde(f"ajustar {token}: usa un número más grande", "<z4@p>")
        prueba("ajustar: lo rehace y te manda la nueva versión con otro código",
               ("Lo rehice" in escritos[-1][2], ultimo_token() != token), (True, True))
        responde(f"aprobar {ultimo_token()}", "<z5@p>")
        prueba("ajustar: y la nueva versión se puede aprobar", aplicados[-1], pendientes[-1]["id"])

        callado(orq.pedir_aprobacion_por_correo, "falla vieja")
        token = ultimo_token()
        datos = orq._cargar_aprobaciones()
        datos[token]["expira"] = 0
        orq._guardar_aprobaciones(datos)
        n = len(aplicados)
        responde(f"aprobar {token}", "<z6@p>")
        prueba("caducado: un código viejo ya no aplica nada", (len(aplicados), "caducó" in escritos[-1][2]), (n, True))
        prueba("seguridad: otras órdenes de código siguen prohibidas por correo",
               responde("aplica el cambio de evolucion", "<z7@p>"), "prohibido")

    with mock.patch.object(orq, "_correo", lambda: None):
        prueba("sin correo configurado: sigue preguntando en la consola", orq.conviene_correo(), False)

    print("7) código y bloqueo")
    prueba("código nuevo: 8 cifras", len(correo.codigo_nuevo()), correo.LARGO_CODIGO)
    prueba("código de 4 cifras de antes: se avisa que es corto", correo.codigo_corto({"codigo": "4821"}), True)
    guardado = {}
    with mock.patch.object(correo, "_cargar", lambda: dict(cfg)), \
            mock.patch.object(correo, "_guardar", lambda d: guardado.update(d)):
        callado(correo.manejar, "nuevo codigo del correo")
    prueba("'nuevo codigo del correo' lo cambia por uno largo",
           (guardado.get("codigo") != cfg["codigo"], len(guardado.get("codigo", ""))), (True, correo.LARGO_CODIGO))
    correo._estado.update(fallos=[], bloqueado_hasta=0.0)
    con_codigo_malo = []
    with mock.patch.object(correo, "escribirte", lambda *a: True):
        for i in range(correo.MAX_FALLOS):
            r, _ = callado(correo.procesar_entrante, correo.parsear(
                correo_crudo("yo@gmail.com", f"arche {1000 + i}", "que hora es", msg_id=f"<f{i}@p>")), cfg, lambda *a: None)
            con_codigo_malo.append(r)
        prueba("códigos equivocados: se cuentan", set(con_codigo_malo), {"codigo_malo"})
        prueba("tras varios códigos equivocados: bloqueado", correo.bloqueado(), True)
        r, _ = callado(correo.procesar_entrante, correo.parsear(
            correo_crudo("yo@gmail.com", "arche 4821", "que hora es", msg_id="<f9@p>")), cfg, lambda *a: None)
        prueba("bloqueado: ni con el código bueno obedece", r, "bloqueado")
    correo._estado.update(fallos=[], bloqueado_hasta=0.0)

    print("8) preguntas solo desde el PC")
    llegadas = iter([("whatsapp", "s"), ("consola", "n")])
    devueltos = []

    def _input_falso(_pregunta):
        canal, texto = next(llegadas)
        canales._estado["canal"] = canal
        return texto
    canales.registrar_canal("whatsapp", lambda d, t: devueltos.append(t))
    with mock.patch("builtins.input", _input_falso):
        r, _ = callado(canales.preguntar_en_pc, "¿Lo envío? [s/n]\nTú: ")
    prueba("un «s» que llega por WhatsApp no confirma nada; vale lo del PC", r, "n")
    prueba("a quien escribió por el otro canal se le dice que espere", any("esperando" in t for t in devueltos))
    canales._estado.update(canal="consola", destino=None, buffer=[])

finally:
    shutil.rmtree(CARPETA, ignore_errors=True)

fallos = resultados.count(False)
print(f"\n{len(resultados) - fallos}/{len(resultados)} comprobaciones pasaron.")
print("TODO OK" if not fallos else f"{fallos} FALLO(S)")
sys.exit(1 if fallos else 0)
