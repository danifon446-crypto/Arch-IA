"""
prueba_enganche_reparacion.py
-----------------------------
Comprueba que el bucle principal de main.py ya no se cae cuando una orden falla
y que le pasa el error a la autorreparacion (core/IA/autodiagnostico.reparar_error).
No llama a Ollama ni toca archivos reales: todo lo que cambiaria algo esta simulado.

Desde la carpeta Arche:

    python prueba_enganche_reparacion.py
"""

import ast
import io
import os
import shutil
import sys
import tempfile
from contextlib import redirect_stdout
from unittest import mock

sys.path.insert(0, ".")

import aplicar_parche_blindaje as parche
from core import canales
from core.IA import autodiagnostico, orquestador_autonomo, registro_errores

resultados = []


def prueba(nombre, obtenido, esperado=True):
    ok = obtenido == esperado
    resultados.append(ok)
    print(("  ✔ " if ok else "  ✖ ") + nombre + ("" if ok else f"  (obtuve {obtenido!r}, esperaba {esperado!r})"))


def callado(f, *a, **k):
    with redirect_stdout(io.StringIO()) as s:
        r = f(*a, **k)
    return r, s.getvalue()


CARPETA = tempfile.mkdtemp(prefix="arche_prueba_enganche_")
try:
    autodiagnostico.ARCHIVO_INTENTOS = os.path.join(CARPETA, "intentos.json")
    llamadas = []

    class OrqFalso:
        def ejecutar_meta(self, meta, por_correo=None):
            llamadas.append((meta, por_correo))
            return True

    def registro(firma="f1", archivo="core/algo.py"):
        return {"firma": firma, "archivo": archivo, "linea": 12, "tipo": "ValueError", "mensaje": "boom"}

    print("1) qué hace con cada error")
    with mock.patch.object(autodiagnostico, "OrquestadorAutonomo", OrqFalso), \
            mock.patch.object(registro_errores, "_es_protegido", lambda rel: rel == "core/IA/autotest.py"), \
            mock.patch.object(canales, "canal_actual", lambda: "consola"):
        with mock.patch.object(registro_errores, "registrar", lambda *a, **k: None):
            prueba("fuera: un error que no es del código de Arché no se intenta arreglar",
                   callado(autodiagnostico.reparar_error, ValueError("x"), "abre algo")[0], "fuera")
        prueba("protegido: no toca archivos protegidos",
               callado(autodiagnostico.reparar_error, ValueError("x"), "", registro(archivo="core/IA/autotest.py"))[0],
               "protegido")
        r, salida = callado(autodiagnostico.reparar_error, ValueError("boom"), "abre chrome", registro("f1"))
        prueba("consola: le pasa el arreglo al orquestador", r, "aplicado")
        prueba("consola: deja que el orquestador decida (consola, o correo si no estás)", llamadas[-1][1], None)
        prueba("consola: la meta lleva archivo, línea, error y la orden que lo causó",
               all(x in llamadas[-1][0] for x in ("core/algo.py", "12", "ValueError", "abre chrome")), True)
        n = len(llamadas)
        r, salida = callado(autodiagnostico.reparar_error, ValueError("boom"), "", registro("f1"))
        prueba("repetido: el mismo error no se vuelve a intentar enseguida", (r, len(llamadas)), ("repetido", n))

    with mock.patch.object(autodiagnostico, "OrquestadorAutonomo", OrqFalso), \
            mock.patch.object(registro_errores, "_es_protegido", lambda rel: False), \
            mock.patch.object(canales, "canal_actual", lambda: "whatsapp"):
        with mock.patch.object(orquestador_autonomo, "_correo", lambda: object()):
            r, _ = callado(autodiagnostico.reparar_error, ValueError("x"), "", registro("f2"))
            prueba("whatsapp + correo configurado: la propuesta va por correo", (r, llamadas[-1][1]), ("aplicado", True))
        with mock.patch.object(orquestador_autonomo, "_correo", lambda: None):
            n = len(llamadas)
            r, _ = callado(autodiagnostico.reparar_error, ValueError("x"), "", registro("f3"))
            prueba("whatsapp sin correo: no aprueba código por ahí, espera al PC", (r, len(llamadas)), ("espera_pc", n))

    class OrqRoto:
        def ejecutar_meta(self, *a, **k):
            raise RuntimeError("ollama apagado")

    with mock.patch.object(autodiagnostico, "OrquestadorAutonomo", OrqRoto), \
            mock.patch.object(registro_errores, "_es_protegido", lambda rel: False), \
            mock.patch.object(canales, "canal_actual", lambda: "consola"):
        r, salida = callado(autodiagnostico.reparar_error, ValueError("x"), "", registro("f4"))
        prueba("si la reparación misma falla, no lanza: solo lo dice", (r, "no pude intentar repararlo" in salida),
               ("error", True))

    print("2) main.py")
    texto = parche._leer("main.py")
    prueba("main.py tiene el blindaje con autorreparación", ("_error_orden" in texto, "_reparar_error" in texto),
           (True, True))
    arbol = ast.parse(texto)
    bucle = arbol.body[-1]
    prueba("el bucle principal está envuelto en try/except",
           isinstance(bucle, ast.While) and len(bucle.body) == 1 and isinstance(bucle.body[0], ast.Try))
    nuevo, cambio = parche.parchar(texto)
    prueba("aplicar el parche otra vez no cambia nada", cambio, False)

    # el MISMO bloque except que el parche mete en main.py, en un bucle chiquito
    programa = (
        "import time\n"
        "_cola_comandos_naturales = ['paso 2', 'paso 3']\n"
        "_errores_seguidos = []\n"
        "_ordenes = iter(['falla', 'hola', 'salir'])\n"
        "_hechas = []\n"
        "while True:\n"
        "    try:\n"
        "        comando_original = next(_ordenes)\n"
        "        if comando_original == 'salir':\n"
        "            break\n"
        "        if comando_original == 'falla':\n"
        "            raise ValueError('boom')\n"
        "        _hechas.append(comando_original)\n"
        + parche.DESPUES_DEL_BUCLE
    )
    reparados = []
    with mock.patch.object(registro_errores, "registrar", lambda e, **k: registro("f9")), \
            mock.patch.object(autodiagnostico, "reparar_error", lambda e, frase, reg: reparados.append((str(e), frase, reg["firma"]))):
        espacio = {}
        _, salida = callado(exec, compile(programa, "bucle", "exec"), espacio)
    prueba("bucle: una orden que falla no cierra a Arché (sigue con la siguiente)", espacio["_hechas"], ["hola"])
    prueba("bucle: te dice que esa orden falló", "Esa orden me dio un error" in salida)
    prueba("bucle: le pasa el error a la autorreparación con la orden que lo causó", reparados, [("boom", "falla", "f9")])
    prueba("bucle: vacía los pasos pendientes de una cadena rota", espacio["_cola_comandos_naturales"], [])

finally:
    shutil.rmtree(CARPETA, ignore_errors=True)

fallos = resultados.count(False)
print(f"\n{len(resultados) - fallos}/{len(resultados)} comprobaciones pasaron.")
print("TODO OK" if not fallos else f"{fallos} FALLO(S)")
sys.exit(1 if fallos else 0)
