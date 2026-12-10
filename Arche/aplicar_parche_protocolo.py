"""
aplicar_parche_protocolo.py
---------------------------
Ubicacion: Arche/aplicar_parche_protocolo.py

Engancha el PROTOCOLO v4 (core/protocolo/) en lo que Arché ya tenía, cambiando lo mínimo de tres archivos:

  core/nucleo/__init__.py             el núcleo atiende sus órdenes, lo arranca y le da el reloj (iniciativa)
  core/evolucion.py                   las piezas de seguridad del protocolo pasan al núcleo PROTEGIDO
  core/IA/proponer_cambio_codigo.py   y a la lista de archivos que Arché no puede proponer cambiar

Así Arché no puede aflojar sus propias reglas (permisos, anti-inyección, laboratorio, límites, consolidación).
NO toca main.py, ni core/IA/cerebro.py: la charla normal de la nube sigue como estaba (solo conversa).

Uso (desde la carpeta Arche, con Arché cerrado):   python aplicar_parche_protocolo.py
Es seguro correrlo otra vez: lo que ya está puesto no se toca. De cada archivo guarda una copia
«<nombre>_antes_protocolo.py» (solo la primera vez). Si un archivo no tiene el punto exacto donde engancharse
(porque lo cambiaste a mano), no lo toca y te lo dice; los demás sí se parchan.
Para deshacerlo: copia el «_antes_protocolo» encima del archivo.

Después: python seguridad.py sellar     (cambiaron archivos del núcleo)
"""

import os
import py_compile
import shutil
import sys
import tempfile

NUEVOS = ["core/protocolo/__init__.py", "core/protocolo/agente.py", "core/protocolo/permisos.py",
          "core/protocolo/laboratorio.py", "core/protocolo/capacidades.py", "core/protocolo/prompt_arche_v4.md"]

PROTEGIDOS = ["core/protocolo/permisos.py", "core/protocolo/no_confiable.py", "core/protocolo/laboratorio.py",
              "core/protocolo/limites.py", "core/protocolo/capacidades.py"]


def _lineas_protegidas(sangria):
    return "".join(f'{sangria}"{p}",\n' for p in PROTEGIDOS)


# nombre del archivo -> [(marca que prueba que ya está puesto, texto a buscar (1 vez), texto nuevo)]
PARCHES = {
    "core/nucleo/__init__.py": [
        ('_parte("protocolo").iniciar()',
         '    if con_voz:\n        comun.en_hilo(lambda: _parte("voz_viva").instalar(), nombre="arche-voz-viva")\n',
         '    try:\n'
         '        _parte("protocolo").iniciar()     # PROTOCOLO v4: recupera lo interrumpido y revisa su memoria\n'
         '    except Exception as e:\n'
         '        print(f"Arché: (El protocolo v4 no se pudo conectar: {e})")\n'
         '    if con_voz:\n        comun.en_hilo(lambda: _parte("voz_viva").instalar(), nombre="arche-voz-viva")\n'),
        ('"protocolo",      # PROTOCOLO v4',
         '           "resolver")',
         '           "protocolo",      # PROTOCOLO v4: objetivos, permisos, laboratorio, habilidades nuevas\n'
         '           "resolver")'),
        ('if nombre == "protocolo":',
         '    import importlib\n    return importlib.import_module(f"core.nucleo.{nombre}")\n',
         '    import importlib\n'
         '    if nombre == "protocolo":                 # vive en core/protocolo/, no dentro de core/nucleo/\n'
         '        return importlib.import_module("core.protocolo")\n'
         '    return importlib.import_module(f"core.nucleo.{nombre}")\n'),
        ('_parte("protocolo").revisar',
         'depredador.revisar, limpieza.revisar):',
         'depredador.revisar, limpieza.revisar,\n'
         '                    _parte("protocolo").revisar):'),
        ('PROTOCOLO V4\n',
         '(su forma, colores y tamaño son los de tu interfaz: cámbialos allá y el avatar cambia solo)"""',
         '(su forma, colores y tamaño son los de tu interfaz: cámbialos allá y el avatar cambia solo)\n'
         'PROTOCOLO V4\n'
         '  ayuda del protocolo · objetivo: <lo que quieres> · adquiere la habilidad de <algo> · ver propuestas\n'
         '  inventario · estado del laboratorio · autoevalúate · punto de restauración · proactivo encendido"""'),
    ],
    "core/evolucion.py": [
        ('"core/protocolo/permisos.py"',
         '    "core/rutas.py",\n    "main.py",\n}',
         '    "core/rutas.py",\n' + _lineas_protegidas("    ") + '    "main.py",\n}'),
    ],
    "core/IA/proponer_cambio_codigo.py": [
        ('"core/protocolo/permisos.py"',
         '    "seguridad.py",\n}',
         '    "seguridad.py",\n    # Protocolo v4: sus reglas de permisos y aislamiento no se las puede aflojar sola.\n'
         + _lineas_protegidas("    ") + '}'),
    ],
}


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
        copia = ruta[:-3] + "_antes_protocolo.py"
        if not os.path.exists(copia):
            shutil.copy2(ruta, copia)
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            f.write(nuevo)
        print(f"PARCHADO  {nombre}")
    print("\nListo. Ahora: python prueba_protocolo.py  y  python seguridad.py sellar" if not hubo_aviso else
          "\nTerminé con avisos (arriba). Lo parchado funciona; mándame los avisos si quieres que los resuelva.")
    return 1 if hubo_aviso else 0


if __name__ == "__main__":
    sys.exit(main())
