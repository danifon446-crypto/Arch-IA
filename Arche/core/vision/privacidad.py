"""
privacidad.py
-------------
Ubicacion: Arche/core/vision/privacidad.py

Dónde los ojos de Arché NO miran, y qué se tapa antes de que el modelo lea algo.

  * apps ciegas: gestores de contraseñas, pantallas de Windows de seguridad, etc.
  * títulos ciegos: inicio de sesión, bancos, pagos, ventanas privadas (InPrivate / incógnito)...
  * cualquier ventana con un campo de contraseña visible.
  * tapar(): borra números largos (tarjetas, cuentas, documentos), correos y claves antes de pensar.

Todo lo que se ve se piensa en ESTE PC (Ollama). Nada de la pantalla sale a la nube ni a otros canales.
"""

import re

from core.nucleo import comun

APPS_CIEGAS = {
    "keepass", "keepassxc", "1password", "bitwarden", "lastpass", "dashlane", "enpass", "nordpass",
    "roboform", "credentialuibroker", "consent", "logonui", "lockapp", "securityhealthsystray",
    "secureassessmentbrowser", "authy", "authenticator", "ledger live", "exodus", "electrum",
}

PALABRAS_TITULO_CIEGAS = [
    "contrasena", "password", "iniciar sesion", "inicia sesion", "inicio de sesion", "sign in", "log in",
    "login", "signin", "inprivate", "incognito", "private browsing", "navegacion privada", "banco", "bank",
    "banking", "paypal", "tarjeta", "checkout", "pago", "pagar", "payment", "wallet", "billetera",
    "cartera", "2fa", "verificacion en dos", "codigo de seguridad", "cvv", "token", "clave",
]

_R_NUMERO_LARGO = re.compile(r"(?:\d[ \-.]?){9,}")            # tarjetas, cuentas, documentos, teléfonos
_R_CORREO = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")


def nombre_app(proceso):
    p = comun.norm(proceso or "")
    return p[:-4] if p.endswith(".exe") else p


def app_ciega(proceso, extra=()):
    p = nombre_app(proceso)
    return bool(p) and (p in APPS_CIEGAS or p in {nombre_app(x) for x in (extra or ())})


def titulo_ciego(titulo):
    t = f" {comun.norm(titulo)} "
    return any(f" {palabra} " in t or (" " in palabra and palabra in t) for palabra in PALABRAS_TITULO_CIEGAS)


def debe_ignorar(proceso, titulo, hay_password=False, extra_apps=()):
    """Motivo (texto) si esta ventana NO se mira; None si se puede mirar."""
    if app_ciega(proceso, extra_apps):
        return "app protegida"
    if titulo_ciego(titulo):
        return "pantalla privada (sesión, banco, pago o modo privado)"
    if hay_password:
        return "hay un campo de contraseña"
    return None


def tapar(texto):
    """Quita lo sensible de un texto leído de la pantalla."""
    t = _R_NUMERO_LARGO.sub("[número]", str(texto or ""))
    t = _R_CORREO.sub("[correo]", t)
    try:
        from core.nucleo import escudo
        t = escudo.proteger_salida(t)
    except Exception:
        pass
    return t
