"""
aplicar_parche_vision.py
------------------------
Se corre UNA vez, con Arché cerrado, desde la carpeta Arche (donde está main.py):

    python aplicar_parche_vision.py

Qué hace en main.py (hace copia de respaldo antes y se puede correr dos veces sin problema):
  1. importa core/vision (los ojos de Arché)
  2. los arranca después del núcleo (solo empiezan a mirar si tú dijiste «activa los ojos»)
  3. con cada orden: les pregunta si la frase es suya («activa los ojos», «qué ves»...), antes del núcleo
  4. al decir «adiós», los detiene

No toca ningún otro archivo. Para deshacerlo: copia main_antes_vision_FECHA.py encima de main.py.
"""

import os
import py_compile
import re
import shutil
import sys
import time

MAIN = "main.py"
MARCA = "vision_arche"
NUEVOS = [os.path.join("core", "vision", n) for n in (
    "__init__.py", "ojos.py", "privacidad.py", "sugeridor.py", "observador.py")]

IMPORT = "from core import vision as vision_arche             # ojos: mira tu pantalla y te sugiere cosas (solo sugerir)\n"
ARRANQUE = "vision_arche.iniciar()                  # ojos: vuelven a mirar si los dejaste encendidos\n"
HOOK = (
    "# OJOS (core/vision): «activa los ojos», «qué ves», «no me sugieras eso», «estado de los ojos»...\n"
    "if vision_arche.manejar(comando_original):\n"
    "    continue\n"
    "\n"
)
DETENER = "vision_arche.detener_todo()   # los ojos dejan de mirar\n"

ANCLA_IMPORT = "from core import nucleo as nucleo_arche"
ANCLA_ARRANQUE = "nucleo_arche.iniciar()"
ANCLA_HOOK = r"^([ \t]+)# NÚCLEO \(core/nucleo\): anota la hora"
ANCLA_DETENER = r"^([ \t]+)nucleo_arche\.detener_todo\(\)"


def _leer(ruta):
    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()


def _escribir(ruta, texto):
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        f.write(texto)


def _error(nombre):
    raise RuntimeError(f"No encontré el lugar para «{nombre}» en main.py (o aparece más de una vez). "
                       "¿Ya aplicaste el parche del núcleo? No se tocó nada.")


def _linea(texto, inicio):
    lineas = [l for l in texto.splitlines() if l.startswith(inicio)]
    return lineas[0] if len(lineas) == 1 else None


def _con_sangria(bloque, sangria, nl):
    return "".join((sangria + l if l.strip() else "") + nl for l in bloque.split("\n")[:-1])


def parchar(texto):
    if MARCA in texto:
        return texto, False
    nl = "\r\n" if "\r\n" in texto else "\n"

    linea = _linea(texto, ANCLA_IMPORT)
    if not linea:
        _error("imports")
    texto = texto.replace(linea + nl, linea + nl + IMPORT.replace("\n", nl), 1)

    linea = _linea(texto, ANCLA_ARRANQUE)
    if not linea:
        _error("arranque")
    texto = texto.replace(linea + nl, linea + nl + ARRANQUE.replace("\n", nl), 1)

    encontrados = list(re.finditer(ANCLA_HOOK, texto, re.M))
    if len(encontrados) != 1:
        _error("gancho de órdenes")
    m = encontrados[0]
    texto = texto[:m.start()] + _con_sangria(HOOK, m.group(1), nl) + texto[m.start():]

    encontrados = list(re.finditer(ANCLA_DETENER, texto, re.M))
    if len(encontrados) != 1:
        _error("adiós")
    m = encontrados[0]
    fin = texto.index(nl, m.start()) + len(nl)
    texto = texto[:fin] + m.group(1) + DETENER.replace("\n", nl) + texto[fin:]
    return texto, True


def main():
    if not os.path.exists(MAIN):
        sys.exit("Corre esto desde la carpeta Arche (donde está main.py).")
    faltan = [f for f in NUEVOS if not os.path.exists(f)]
    if faltan:
        sys.exit("Faltan archivos nuevos (copia la carpeta core/vision completa): " + ", ".join(faltan))
    for f in NUEVOS:
        try:
            py_compile.compile(f, doraise=True)
        except py_compile.PyCompileError as e:
            sys.exit(f"{f} tiene un error: {e}")

    original = _leer(MAIN)
    try:
        nuevo, cambio = parchar(original)
    except RuntimeError as e:
        sys.exit(str(e))
    if not cambio:
        print("Ya estaba aplicado; no cambié nada.")
        return

    respaldo = "main_antes_vision_" + time.strftime("%Y%m%d_%H%M%S") + ".py"
    shutil.copy2(MAIN, respaldo)
    try:
        _escribir(MAIN, nuevo)
        py_compile.compile(MAIN, doraise=True)
    except Exception as e:
        _escribir(MAIN, original)
        sys.exit(f"Algo falló y dejé main.py como estaba: {e}")

    print("Listo. main.py quedó conectado a los ojos de Arché.")
    print(f"  Copia de respaldo: {respaldo}")
    print("Ahora:")
    print("  1. python prueba_vision.py       -> debe decir que todo pasó")
    print("  2. python seguridad.py sellar    -> para que el guardián de seguridad apruebe los archivos nuevos")
    print("  3. Abre Arché y di: «activa los ojos»  (y «ayuda de los ojos» para ver todo)")


if __name__ == "__main__":
    main()
