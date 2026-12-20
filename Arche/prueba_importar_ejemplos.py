"""
prueba_importar_ejemplos.py
---------------------------
Un archivo de ejemplos con líneas que NUNCA van a entrar (intención que no existe) tiene que quedar
marcado como importado. Si no, el piloto automático (tarea «datos», cada 2 h) lo volvía a cargar
entero y reentrenaba todas las redes cada vez, y se pasaba de su límite de 20 min.
Un error pasajero al aprender, en cambio, sí deja el archivo pendiente para reintentarlo.

No toca tus redes ni tu banco de ejemplos (todo va a una carpeta temporal y con dobles).

Uso (desde la carpeta Arche):   python prueba_importar_ejemplos.py
"""

import os
import sys
import tempfile
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.IA import ensenar, aprendizaje  # noqa: E402

fallos = []


def chequear(nombre, obtenido, esperado):
    if obtenido == esperado:
        print(f"OK    {nombre}")
    else:
        fallos.append(nombre)
        print(f"FALLA {nombre}\n      esperado: {esperado!r}\n      obtenido: {obtenido!r}")


def importar(contenido, aprender=None):
    carpeta = tempfile.mkdtemp()
    ruta = os.path.join(carpeta, "ejemplos_manuales.txt")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(contenido)
    registro = os.path.join(carpeta, "ejemplos_importados.json")
    with mock.patch.object(ensenar, "_archivo_registro", lambda: registro), \
         mock.patch.object(aprendizaje, "aprender", aprender or (lambda *a, **k: None)), \
         mock.patch.object(aprendizaje, "reentrenar_ahora", lambda: None):
        r = ensenar.importar_ejemplos(ruta, silencioso=True)
        return r, ensenar.lineas_pendientes(ruta)


VALIDA = "crea una nota llamada compras | crear_nota | compras\n"
SIN_INTENCION = "mueve el servo | intencion_que_no_existe_xyz\n"

r, pendientes = importar(VALIDA + SIN_INTENCION)
chequear("la línea buena entra", r["agregados"], 1)
chequear("la intención inexistente se rechaza", len(r["rechazados"]), 1)
chequear("con rechazos permanentes el archivo queda importado", pendientes, 0)

r, pendientes = importar(VALIDA + "linea sin separador\n")
chequear("error de formato tampoco lo deja pendiente para siempre", pendientes, 0)


def falla_pasajera(*a, **k):
    raise OSError("archivo bloqueado un momento")


r, pendientes = importar(VALIDA, aprender=falla_pasajera)
chequear("un error pasajero al aprender lo deja pendiente para reintentar", pendientes > 0, True)

print()
print("TODO OK" if not fallos else f"{len(fallos)} prueba(s) fallaron")
sys.exit(1 if fallos else 0)
