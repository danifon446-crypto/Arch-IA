"""
biblioteca.py
-------------
Ubicacion: Arche/core/protocolo/biblioteca.py

BIBLIOTECA DE HABILIDADES (prompt v4, sección 8): lleva la ficha de cada habilidad (categoría, versión,
parámetros, retorno, dependencias, pruebas) y evita crear dos habilidades con la misma función.

Las habilidades siguen viviendo donde siempre (core/habilidades_auto/, registradas por core/evolucion.py);
esto solo agrega el catálogo por categorías del prompt:
    archivos · investigacion · programacion · automatizacion · analisis · comunicacion · sistema ·
    dispositivos · experimentacion
"""

import ast
import os

from core.nucleo import comun
from core.protocolo import base

ARCH = base.ruta("biblioteca.json")
CATEGORIAS = {
    "archivos": ("pdf", "word", "docx", "excel", "csv", "archivo", "archivos", "convertir archivo", "carpeta", "zip"),
    "investigacion": ("buscar", "investigar", "web", "pagina", "noticias", "wikipedia", "fuente"),
    "programacion": ("codigo", "python", "funcion", "programa", "script", "depurar"),
    "automatizacion": ("automatizar", "rutina", "alarma", "recordatorio", "programar tarea", "calendario"),
    "analisis": ("calcular", "estadistica", "datos", "grafico", "promedio", "convertir", "unidades", "numero", "gramos", "metros"),
    "comunicacion": ("correo", "mensaje", "whatsapp", "telegram", "traducir", "resumir", "redactar"),
    "sistema": ("sistema", "ventana", "volumen", "brillo", "proceso", "disco", "limpieza"),
    "dispositivos": ("esp32", "arduino", "servo", "sensor", "robot", "motor", "serial"),
    "experimentacion": ("experimento", "laboratorio", "prueba", "simulacion"),
}


def _leer():
    return comun.cargar(ARCH, {})


def categoria_de(texto):
    t = comun.norm(texto)
    mejor, puntos = "experimentacion", 0
    for cat, claves in CATEGORIAS.items():
        p = sum(1 for c in claves if c in t)
        if p > puntos:
            mejor, puntos = cat, p
    return mejor


def _ficha_desde_codigo(codigo):
    datos = {"palabras": [], "descripcion": "", "parametros": "texto: str", "retorno": "str", "pruebas": 0}
    try:
        arbol = ast.parse(codigo)
    except SyntaxError:
        return datos
    for n in arbol.body:
        if isinstance(n, ast.Assign):
            nombres = [getattr(t, "id", "") for t in n.targets]
            try:
                if "PALABRAS" in nombres:
                    datos["palabras"] = [str(p) for p in ast.literal_eval(n.value)]
                if "DESCRIPCION" in nombres:
                    datos["descripcion"] = str(ast.literal_eval(n.value))
            except (ValueError, SyntaxError):
                pass
        elif isinstance(n, ast.FunctionDef) and n.name == "probar":
            datos["pruebas"] = sum(isinstance(x, ast.Assert) for x in ast.walk(n))
        elif isinstance(n, ast.FunctionDef) and n.name == "ejecutar":
            datos["parametros"] = ", ".join(a.arg for a in n.args.args)
    return datos


def registrar(nombre, codigo, tema, dependencias=(), origen="protocolo"):
    """Crea o actualiza la ficha (sube la versión si ya existía)."""
    with base.lock:
        lib = _leer()
        ficha = _ficha_desde_codigo(codigo)
        anterior = lib.get(nombre, {})
        lib[nombre] = {**ficha, "tema": tema[:200], "categoria": categoria_de(tema + " " + ficha["descripcion"]),
                       "version": int(anterior.get("version", 0)) + 1, "dependencias": list(dependencias),
                       "origen": origen, "actualizada": comun.ahora_txt()}
        comun.guardar(ARCH, lib)
        return lib[nombre]


def sincronizar():
    """Rellena la ficha de las habilidades que ya existían antes del protocolo. Devuelve cuántas agregó."""
    try:
        from core import evolucion as evo
        registro = evo._cargar(evo.ARCH_HABILIDADES, {})
        carpeta = evo.CARPETA_HABILIDADES
    except Exception:
        return 0
    agregadas = 0
    with base.lock:
        lib = _leer()
        for nombre, info in registro.items():
            ruta = os.path.join(carpeta, nombre + ".py")
            if nombre in lib or not os.path.exists(ruta):
                continue
            try:
                with open(ruta, "r", encoding="utf-8") as f:
                    codigo = f.read()
            except OSError:
                continue
            ficha = _ficha_desde_codigo(codigo)
            lib[nombre] = {**ficha, "tema": info.get("tarea", ""), "version": 1, "dependencias": [],
                           "categoria": categoria_de(info.get("tarea", "") + " " + ficha["descripcion"]),
                           "origen": info.get("origen", "evolucion"), "actualizada": comun.ahora_txt()}
            agregadas += 1
        if agregadas:
            comun.guardar(ARCH, lib)
    return agregadas


def buscar_duplicada(descripcion, umbral=0.45):
    """(nombre, ficha) de una habilidad que ya hace casi lo mismo, o (None, None). Antes de crear una, se mira esto."""
    sincronizar()
    mejor, puntos = None, 0.0
    for nombre, f in _leer().items():
        p = max(comun.parecido(descripcion, f.get("tema", "")),
                comun.parecido(descripcion, f.get("descripcion", "")),
                comun.parecido(descripcion, " ".join(f.get("palabras", []))))
        if p > puntos:
            mejor, puntos = nombre, p
    return (mejor, _leer()[mejor]) if mejor and puntos >= umbral else (None, None)


def listar():
    sincronizar()
    return _leer()


def texto_estado():
    lib = listar()
    if not lib:
        return "Mi biblioteca de habilidades está vacía."
    por_cat = {}
    for n, f in lib.items():
        por_cat.setdefault(f.get("categoria", "?"), []).append(f"{n} v{f.get('version', 1)}")
    return "Biblioteca de habilidades:\n" + "\n".join(f"  {c}: {', '.join(v)}" for c, v in sorted(por_cat.items()))
