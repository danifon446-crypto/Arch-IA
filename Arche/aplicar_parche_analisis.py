"""
aplicar_parche_analisis.py
--------------------------
Se corre UNA vez, con Arché cerrado, desde la carpeta Arche (donde está main.py):

    python aplicar_parche_analisis.py

Qué hace en main.py (hace copia de respaldo antes y se puede correr dos veces sin problema):
  1. importa core/analisis (Arché analiza videos, páginas y documentos)
  2. con cada orden: le pregunta si la frase es suya («analiza <enlace>», «pregúntale al video ...»...),
     justo después de los ojos y antes del núcleo

No toca ningún otro archivo. Para deshacerlo: copia main_antes_analisis_FECHA.py encima de main.py.
"""

import os
import py_compile
import re
import shutil
import sys
import time

MAIN = "main.py"
MARCA = "analisis_arche"
NUEVOS = [os.path.join("core", "analisis", n) for n in ("__init__.py", "fuentes.py", "cerebro.py")]

IMPORT = "from core import analisis as analisis_arche         # analiza videos, páginas y documentos (idea central, ideas clave...)\n"
HOOK = (
    "# ANÁLISIS (core/analisis): «analiza <enlace o ruta>», «resume ...», «pregúntale al video ...», «hazme un quiz»...\n"
    "if analisis_arche.manejar(comando_original):\n"
    "    continue\n"
    "\n"
)

ANCLA_IMPORT = "from core import vision as vision_arche"
ANCLA_HOOK = r"^([ \t]+)# NÚCLEO \(core/nucleo\): anota la hora"


def _leer(ruta):
    with open(ruta, "r", encoding="utf-8") as f:
        return f.read()


def _escribir(ruta, texto):
    with open(ruta, "w", encoding="utf-8", newline="") as f:
        f.write(texto)


def _error(nombre):
    raise RuntimeError(f"No encontré el lugar para «{nombre}» en main.py (o aparece más de una vez). "
                       "¿Ya aplicaste el parche de los ojos (aplicar_parche_vision.py)? No se tocó nada.")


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

    encontrados = list(re.finditer(ANCLA_HOOK, texto, re.M))
    if len(encontrados) != 1:
        _error("gancho de órdenes")
    m = encontrados[0]
    texto = texto[:m.start()] + _con_sangria(HOOK, m.group(1), nl) + texto[m.start():]
    return texto, True


def main():
    if not os.path.exists(MAIN):
        sys.exit("Corre esto desde la carpeta Arche (donde está main.py).")
    faltan = [f for f in NUEVOS if not os.path.exists(f)]
    if faltan:
        sys.exit("Faltan archivos nuevos (copia la carpeta core/analisis completa): " + ", ".join(faltan))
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

    respaldo = "main_antes_analisis_" + time.strftime("%Y%m%d_%H%M%S") + ".py"
    shutil.copy2(MAIN, respaldo)
    try:
        _escribir(MAIN, nuevo)
        py_compile.compile(MAIN, doraise=True)
    except Exception as e:
        _escribir(MAIN, original)
        sys.exit(f"Algo falló y dejé main.py como estaba: {e}")

    print("Listo. main.py quedó conectado al análisis de videos, páginas y documentos.")
    print(f"  Copia de respaldo: {respaldo}")
    print("Ahora:")
    print("  1. python prueba_analisis.py     -> debe decir que todo pasó")
    print("  2. python seguridad.py sellar    -> para que el guardián de seguridad apruebe los archivos nuevos")
    print("  3. Abre Arché y di: «analiza https://www.youtube.com/watch?v=...»  (y «ayuda del análisis»)")


if __name__ == "__main__":
    main()
