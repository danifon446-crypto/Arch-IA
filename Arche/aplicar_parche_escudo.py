"""
aplicar_parche_escudo.py
------------------------
Ubicacion: Arche/aplicar_parche_escudo.py

Engancha el ESCUDO (core/nucleo/escudo.py) y el MODO AHORRO (core/nucleo/complejidad.py) en lo que Arché ya tenía,
cambiando lo mínimo de cuatro archivos:

  core/interfaz/remoto.py   el celular ya no ve claves, ni tu carpeta de Arché (config.json con el PIN, Database/...)
  core/web.py               nada se pide a direcciones internas (tu red, 127.0.0.1, la nube) ni sigue redirecciones raras
  core/nucleo/comun.py      antes de mandar algo a la nube se quitan claves y tokens; y el modo ahorro (opcional)
  core/nucleo/__init__.py   registra los comandos nuevos y la ayuda

Uso (desde la carpeta Arche):   python aplicar_parche_escudo.py
Es seguro correrlo otra vez: lo que ya está puesto no se toca. De cada archivo guarda una copia
«<nombre>_antes_escudo.py» (solo la primera vez). Si un archivo no tiene el punto exacto donde engancharse
(porque lo cambiaste a mano), no lo toca y te lo dice; los demás sí se parchan.
Para deshacerlo: copia el «_antes_escudo» encima del archivo.

Después: python seguridad.py sellar     (cambiaron archivos del núcleo)
"""

import os
import py_compile
import shutil
import sys
import tempfile

# nombre del archivo -> [(marca que prueba que ya está puesto, texto a buscar (1 vez), texto nuevo)]
PARCHES = {
    "core/interfaz/remoto.py": [
        ("# ESCUDO: lo que el celular nunca debe ver",
         "from . import ajustes, datos, en_vivo, entrada\n",
         "from . import ajustes, datos, en_vivo, entrada\n"
         "\n"
         "try:                                   # ESCUDO: lo que el celular nunca debe ver (claves, tu carpeta de Arché...)\n"
         "    from core.nucleo import escudo as _escudo\n"
         "except Exception:                      # sin el escudo todo sigue como antes\n"
         "    _escudo = None\n"
         "\n"
         "\n"
         "def _escudo_bloquea(ruta):\n"
         "    \"\"\"True si el escudo dice que el celular no debe ver ni tocar esta ruta (claves, carpeta de Arché).\"\"\"\n"
         "    if _escudo is None:\n"
         "        return False\n"
         "    try:\n"
         "        return bool(_escudo.ruta_bloqueada(ruta)[0])\n"
         "    except Exception:\n"
         "        return True                    # ante la duda, no se muestra\n"
         "\n"),
        ("if _escudo_bloquea(ruta or nombre):",
         "def _oculto(nombre, ruta=None):\n",
         "def _oculto(nombre, ruta=None):\n"
         "    if _escudo_bloquea(ruta or nombre):      # ESCUDO\n"
         "        return True\n"),
        ("or _escudo_bloquea(ruta) or not os.path.exists(ruta)",
         "if not _dentro(ruta, base) or not os.path.exists(ruta):",
         "if not _dentro(ruta, base) or _escudo_bloquea(ruta) or not os.path.exists(ruta):    # ESCUDO"),
        ("if not _dentro(real, base) or _escudo_bloquea(real):",
         "                if not _dentro(real, base):",
         "                if not _dentro(real, base) or _escudo_bloquea(real):    # ESCUDO"),
    ],
    "core/web.py": [
        ("def _abrir(req, timeout):",
         "def _get(url, timeout=TIMEOUT, datos=None):",
         "try:                                   # ESCUDO: no se pide nada a direcciones internas\n"
         "    from core.nucleo import escudo as _escudo\n"
         "except Exception:\n"
         "    _escudo = None\n"
         "\n"
         "\n"
         "def _abrir(req, timeout):\n"
         "    if _escudo is None:\n"
         "        return urllib.request.urlopen(req, timeout=timeout)\n"
         "    return _escudo.abrir(req, timeout=timeout)\n"
         "\n"
         "\n"
         "def _get(url, timeout=TIMEOUT, datos=None):"),
        ("with _abrir(req, timeout) as r:",
         "with urllib.request.urlopen(req, timeout=timeout) as r:",
         "with _abrir(req, timeout) as r:"),
    ],
    "core/nucleo/comun.py": [
        ("# MODO AHORRO (opcional",
         "    if preferir_nube and nube_lista():\n"
         "        try:\n"
         "            from core.IA import nube\n"
         "            texto = nube.responder([{\"role\": \"user\", \"content\": prompt}], sistema=sistema or None,\n"
         "                                   max_tokens=max_tokens, temperature=temperatura)\n",
         "    if preferir_nube and nube_lista():\n"
         "        # MODO AHORRO (opcional, «modo ahorro encendido»): lo simple lo contesta primero el modelo local\n"
         "        if not codigo and config(\"modo_ahorro\"):\n"
         "            try:\n"
         "                from core.nucleo import complejidad\n"
         "                if complejidad.es_simple(prompt):\n"
         "                    local = _ollama(prompt, sistema=sistema, temperatura=temperatura, codigo=codigo,\n"
         "                                    max_tokens=max_tokens)\n"
         "                    if local and local.strip():\n"
         "                        return local.strip()\n"
         "            except Exception:\n"
         "                pass\n"
         "        try:\n"
         "            from core.IA import nube\n"
         "            try:                                  # ESCUDO: ni claves ni tokens salen hacia la nube\n"
         "                from core.nucleo import escudo\n"
         "                enviado, sistema_enviado = escudo.proteger_salida(prompt), escudo.proteger_salida(sistema)\n"
         "            except Exception:\n"
         "                enviado, sistema_enviado = prompt, sistema\n"
         "            texto = nube.responder([{\"role\": \"user\", \"content\": enviado}], sistema=sistema_enviado or None,\n"
         "                                   max_tokens=max_tokens, temperature=temperatura)\n"),
    ],
    "core/nucleo/__init__.py": [
        ("\"escudo\", \"complejidad\",",
         "           \"resolver\")       # el resolvedor va de último",
         "           \"escudo\", \"complejidad\",\n"
         "           \"resolver\")       # el resolvedor va de último"),
        ("ESCUDO Y AHORRO\n",
         "CONVERSACIÓN VIVA\n",
         "ESCUDO Y AHORRO\n"
         "  estado del escudo · revisa la dirección <url>\n"
         "  modo ahorro encendido / apagado · mide la complejidad de: <texto>\n"
         "CONVERSACIÓN VIVA\n"),
        ("  escudo.py           ",
         "  guardian.py         vigila impostores, programas raros, arranque automático, mineros\n",
         "  guardian.py         vigila impostores, programas raros, arranque automático, mineros\n"
         "  escudo.py           claves que el celular no ve, direcciones internas bloqueadas, secretos fuera de la nube\n"
         "  complejidad.py      mide qué tan difícil es un pedido; modo ahorro de la nube\n"),
    ],
}

NUEVOS = [os.path.join("core", "nucleo", n) for n in ("escudo.py", "complejidad.py")]


def parchar(nombre, texto):
    """(texto_nuevo, cambio, avisos). Si falta un punto de enganche no se cambia nada de ese archivo."""
    crlf = "\r\n" in texto
    t = texto.replace("\r\n", "\n")
    avisos, cambio = [], False
    for marca, buscar, nuevo in PARCHES[nombre]:
        if marca in t:
            continue
        if t.count(buscar) != 1:
            avisos.append(f"no encontré el punto exacto de enganche («{buscar.strip()[:50]}…»)")
            return texto, False, avisos
        t = t.replace(buscar, nuevo)
        cambio = True
    if not cambio:
        return texto, False, avisos
    return (t.replace("\n", "\r\n") if crlf else t), True, avisos


def _compila(ruta_py, texto):
    with tempfile.TemporaryDirectory() as tmp:
        p = os.path.join(tmp, "x.py")
        with open(p, "w", encoding="utf-8", newline="") as f:
            f.write(texto)
        py_compile.compile(p, doraise=True)


def main():
    faltan = [f for f in NUEVOS if not os.path.exists(f)]
    if faltan:
        print("Faltan archivos nuevos (descomprime el zip encima de tu carpeta Arche primero):")
        for f in faltan:
            print("  ", f)
        return 1
    hubo_aviso = False
    for nombre in PARCHES:
        ruta = os.path.join(*nombre.split("/"))
        if not os.path.exists(ruta):
            print(f"NO ESTÁ   {nombre}")
            hubo_aviso = True
            continue
        with open(ruta, "r", encoding="utf-8", newline="") as f:
            original = f.read()
        nuevo, cambio, avisos = parchar(nombre, original)
        if avisos:
            hubo_aviso = True
            print(f"SIN TOCAR {nombre}: " + "; ".join(avisos))
            continue
        if not cambio:
            print(f"YA ESTABA {nombre}")
            continue
        try:
            _compila(ruta, nuevo)
        except py_compile.PyCompileError as e:
            hubo_aviso = True
            print(f"SIN TOCAR {nombre}: el resultado no compilaba ({e.msg.strip()[:100]})")
            continue
        copia = ruta[:-3] + "_antes_escudo.py"
        if not os.path.exists(copia):
            shutil.copy2(ruta, copia)
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            f.write(nuevo)
        print(f"PARCHADO  {nombre}")
    print("\nListo. Ahora: python seguridad.py sellar" if not hubo_aviso else
          "\nTerminé con avisos (arriba). Lo parchado funciona; mándame los avisos si quieres que los resuelva.")
    return 1 if hubo_aviso else 0


if __name__ == "__main__":
    sys.exit(main())
