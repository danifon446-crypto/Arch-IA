"""
memoria.py
----------
Ubicacion: Arche/core/protocolo/memoria.py

MEMORIA EVOLUTIVA (prompt v4, sección 10), en SQLite y separada en tres archivos:

  memoria.db         producción: lo real (usuario, proyectos, errores, y las demás cuando haga falta)
  memoria_pruebas.db datos ficticios para probar sin tocar lo real
  experimentos.db    hipótesis, resultados y conclusiones del laboratorio

Categorías: usuario, conocimiento, episodica, tecnica, errores, proyectos, experimentos.
«Implementación progresiva»: arranca con TRES activas (usuario, proyectos, errores). Una categoría apagada no
guarda nada, pero cuenta los intentos; cuando hay necesidad real (5 intentos) se enciende sola y te avisa.

Reglas de escritura: nada de trivialidades (muy corto = no se guarda), y si ya existe algo casi igual se
actualiza en vez de duplicar. Lo que viene de internet se guarda marcado, y al volver a leerlo se trata como dato.

Esta memoria NO reemplaza a core/memoria.py ni a la memoria en la nube: es la del agente (objetivos, estrategias
que funcionaron o fallaron, lecciones). Los objetivos y tareas del gestor viven en las mismas tablas (objetivos.py).
"""

import json
import os
import shutil
import sqlite3
import time

from core.nucleo import comun
from core.protocolo import base

CATEGORIAS = ("usuario", "conocimiento", "episodica", "tecnica", "errores", "proyectos", "experimentos")
ENTORNOS = {"produccion": "memoria.db", "pruebas": "memoria_pruebas.db", "experimentos": "experimentos.db"}
INTENTOS_PARA_ACTIVAR = 5
MIN_CARACTERES = 15
PARECIDO_DUPLICADO = 0.8

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS registros (
    id INTEGER PRIMARY KEY AUTOINCREMENT, categoria TEXT NOT NULL, titulo TEXT NOT NULL, contenido TEXT NOT NULL,
    etiquetas TEXT DEFAULT '', origen TEXT DEFAULT 'propio', datos TEXT DEFAULT '', creada TEXT, actualizada TEXT,
    usos INTEGER DEFAULT 0, vigente INTEGER DEFAULT 1);
CREATE INDEX IF NOT EXISTS ix_registros_cat ON registros(categoria, vigente);
CREATE TABLE IF NOT EXISTS objetivos (
    id INTEGER PRIMARY KEY AUTOINCREMENT, texto TEXT NOT NULL, estado TEXT NOT NULL, nivel INTEGER DEFAULT 0,
    motivo TEXT DEFAULT '', resumen TEXT DEFAULT '', creado TEXT, actualizado TEXT);
CREATE TABLE IF NOT EXISTS tareas (
    id INTEGER PRIMARY KEY AUTOINCREMENT, objetivo_id INTEGER NOT NULL, orden INTEGER DEFAULT 0, titulo TEXT NOT NULL,
    tipo TEXT DEFAULT 'responder', detalle TEXT DEFAULT '', estado TEXT NOT NULL, intentos INTEGER DEFAULT 0,
    resultado TEXT DEFAULT '', error TEXT DEFAULT '', nivel INTEGER DEFAULT 0, creado TEXT, actualizado TEXT);
CREATE INDEX IF NOT EXISTS ix_tareas_obj ON tareas(objetivo_id, orden);
"""


def ruta_db(entorno="produccion"):
    return base.ruta("memoria", ENTORNOS[entorno])


def conectar(entorno="produccion"):
    """Conexión nueva (una por llamada, para que varios hilos no se pisen). Crea las tablas si faltan."""
    con = sqlite3.connect(ruta_db(entorno), timeout=15)
    con.row_factory = sqlite3.Row
    con.executescript(_ESQUEMA)
    return con


def activas():
    return list(base.config("memoria_categorias") or [])


def _entorno_de(categoria, entorno):
    return "experimentos" if categoria == "experimentos" and entorno == "produccion" else entorno


def activar(categoria):
    if categoria not in CATEGORIAS:
        return False, f"no existe la categoría «{categoria}» (hay: {', '.join(CATEGORIAS)})"
    with base.lock:
        lista = activas()
        if categoria not in lista:
            lista.append(categoria)
            base.fijar_config("memoria_categorias", lista)
    return True, f"memoria de {categoria} activa"


def _anotar_intento(categoria):
    """Una categoría apagada que se intenta usar 5 veces es una necesidad real: se enciende."""
    with base.lock:
        cuentas = comun.cargar(base.ruta("memoria", "intentos_inactivas.json"), {})
        cuentas[categoria] = int(cuentas.get(categoria, 0)) + 1
        comun.guardar(base.ruta("memoria", "intentos_inactivas.json"), cuentas)
        if cuentas[categoria] >= INTENTOS_PARA_ACTIVAR:
            activar(categoria)
            comun.informe(f"Mi memoria de «{categoria}» estaba apagada y la necesité {cuentas[categoria]} veces: "
                          "la encendí.", origen="protocolo")
            return True
    return False


def guardar(categoria, titulo, contenido, etiquetas=(), origen="propio", datos=None, entorno="produccion"):
    """Guarda (o actualiza si ya hay algo casi igual). Devuelve el id, o None si no se guardó
    (categoría apagada, o demasiado trivial)."""
    if categoria not in CATEGORIAS:
        return None
    contenido = (contenido or "").strip()
    titulo = (titulo or "").strip()[:200]
    if len(contenido) < MIN_CARACTERES or not titulo:
        return None
    entorno = _entorno_de(categoria, entorno)
    if entorno == "produccion" and categoria not in activas():
        if not _anotar_intento(categoria):
            return None
    ahora = comun.ahora_txt()
    with base.lock:
        con = conectar(entorno)
        try:
            for fila in con.execute("SELECT id, titulo FROM registros WHERE categoria=? AND vigente=1", (categoria,)):
                if comun.parecido(fila["titulo"], titulo) >= PARECIDO_DUPLICADO:
                    con.execute("UPDATE registros SET contenido=?, etiquetas=?, actualizada=?, datos=? WHERE id=?",
                                (contenido[:4000], ",".join(etiquetas), ahora, json.dumps(datos or {}), fila["id"]))
                    con.commit()
                    return fila["id"]
            cur = con.execute(
                "INSERT INTO registros (categoria, titulo, contenido, etiquetas, origen, datos, creada, actualizada) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (categoria, titulo, contenido[:4000], ",".join(etiquetas), origen, json.dumps(datos or {}), ahora, ahora))
            con.commit()
            return cur.lastrowid
        finally:
            con.close()


def buscar(texto, categorias=None, limite=5, entorno="produccion"):
    """Los registros que más se parecen al texto: [{id, categoria, titulo, contenido, ...}]."""
    categorias = list(categorias or CATEGORIAS)
    entornos = [entorno] if entorno != "produccion" else ["produccion", "experimentos"]
    candidatos = []
    for e in entornos:
        con = conectar(e)
        try:
            marcas = ",".join("?" * len(categorias))
            for fila in con.execute(f"SELECT * FROM registros WHERE vigente=1 AND categoria IN ({marcas})", categorias):
                puntos = max(comun.parecido(texto, fila["titulo"]) * 1.5, comun.parecido(texto, fila["contenido"]))
                if puntos > 0.05:
                    candidatos.append((puntos, e, dict(fila)))
        finally:
            con.close()
    candidatos.sort(key=lambda x: -x[0])
    elegidos = candidatos[:limite]
    for _, e, fila in elegidos:
        con = conectar(e)
        try:
            con.execute("UPDATE registros SET usos = usos + 1 WHERE id=?", (fila["id"],))
            con.commit()
        finally:
            con.close()
    return [f for _, _, f in elegidos]


def experiencias_previas(tarea, limite=4):
    """Antes de repetir una tarea (sección 10): lo que funcionó y lo que falló en tareas parecidas,
    como TEXTO ya envuelto como dato (pudo venir de internet)."""
    encontrados = buscar(tarea, ["proyectos", "errores"], limite=limite)
    if not encontrados:
        return ""
    from core.protocolo import no_confiable
    lineas = [f"- ({f['categoria']}) {f['titulo']}: {f['contenido'][:300]}" for f in encontrados]
    return no_confiable.envolver("\n".join(lineas), origen="memoria", avisar=False)


def olvidar(id_, entorno="produccion"):
    with base.lock:
        con = conectar(entorno)
        try:
            n = con.execute("UPDATE registros SET vigente=0 WHERE id=?", (id_,)).rowcount
            con.commit()
            return n > 0
        finally:
            con.close()


def contar(entorno="produccion"):
    con = conectar(entorno)
    try:
        return {f["categoria"]: f["n"] for f in con.execute(
            "SELECT categoria, COUNT(*) n FROM registros WHERE vigente=1 GROUP BY categoria")}
    finally:
        con.close()


def resumen():
    cuentas = contar()
    return {"activas": activas(), "registros": sum(cuentas.values()), "por_categoria": cuentas,
            "archivo": ruta_db(), "bytes": os.path.getsize(ruta_db()) if os.path.exists(ruta_db()) else 0}


def texto_estado():
    r = resumen()
    partes = [f"Memoria evolutiva: {r['registros']} registros; categorías activas: {', '.join(r['activas'])}."]
    if r["por_categoria"]:
        partes.append("Por categoría: " + ", ".join(f"{k} {v}" for k, v in sorted(r["por_categoria"].items())) + ".")
    apagadas = [c for c in CATEGORIAS if c not in r["activas"]]
    if apagadas:
        partes.append("Apagadas (se encienden solas al necesitarlas): " + ", ".join(apagadas) + ".")
    return " ".join(partes)


def integridad(entorno="produccion"):
    """(ok, detalle) con PRAGMA integrity_check."""
    try:
        con = conectar(entorno)
        try:
            r = con.execute("PRAGMA integrity_check").fetchone()[0]
        finally:
            con.close()
        return r == "ok", r
    except sqlite3.DatabaseError as e:
        return False, str(e)


def respaldar(destino, entorno="produccion"):
    """Copia consistente (API de respaldo de SQLite, aunque otro hilo esté escribiendo)."""
    origen = conectar(entorno)
    try:
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        copia = sqlite3.connect(destino)
        try:
            origen.backup(copia)
        finally:
            copia.close()
    finally:
        origen.close()
    return destino


def restaurar(desde, entorno="produccion"):
    """Reemplaza la memoria por un respaldo, guardando antes la que estaba (por si el respaldo era peor)."""
    ruta = ruta_db(entorno)
    with base.lock:
        if os.path.exists(ruta):
            shutil.copy2(ruta, ruta + f".antes_{int(time.time())}")
        shutil.copy2(desde, ruta)
    return ruta
