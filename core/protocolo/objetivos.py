"""
objetivos.py
------------
Ubicacion: Arche/core/protocolo/objetivos.py

GESTOR DE OBJETIVOS (prompt v4, sección 6): recibe objetivos generales, los divide en tareas, guarda el
progreso, recupera lo interrumpido y detecta bloqueos. Todo en la memoria SQLite (memoria.db), así que
sobrevive a cerrar Arché o apagar el PC (sección 16: «cada tarea importante tiene un estado persistente»).

Estados de una tarea (y de un objetivo), tal cual el prompt:
    pendiente · en_ejecucion · completada · fallida · esperando_autorizacion
Un objetivo que cancelas queda «fallida» con el motivo «cancelado por el usuario».
"""

from core.nucleo import comun
from core.protocolo import base, memoria

ESTADOS = ("pendiente", "en_ejecucion", "completada", "fallida", "esperando_autorizacion")
TIPOS = ("responder", "investigar", "calcular", "usar_habilidad", "programar", "archivo")


def _ejecutar(sql, params=(), uno=False, todos=False):
    with base.lock:
        con = memoria.conectar()
        try:
            cur = con.execute(sql, params)
            con.commit()
            if uno:
                f = cur.fetchone()
                return dict(f) if f else None
            if todos:
                return [dict(f) for f in cur.fetchall()]
            return cur.lastrowid
        finally:
            con.close()


def crear_objetivo(texto, nivel=0, estado="pendiente", motivo=""):
    ahora = comun.ahora_txt()
    return _ejecutar("INSERT INTO objetivos (texto, estado, nivel, motivo, creado, actualizado) VALUES (?,?,?,?,?,?)",
                     (texto.strip()[:600], estado, nivel, motivo, ahora, ahora))


def objetivo(id_):
    return _ejecutar("SELECT * FROM objetivos WHERE id=?", (id_,), uno=True)


def marcar_objetivo(id_, estado, motivo=None, resumen=None):
    if estado not in ESTADOS:
        raise ValueError(f"estado desconocido: {estado}")
    campos, params = ["estado=?", "actualizado=?"], [estado, comun.ahora_txt()]
    if motivo is not None:
        campos.append("motivo=?")
        params.append(motivo[:400])
    if resumen is not None:
        campos.append("resumen=?")
        params.append(resumen[:3000])
    _ejecutar(f"UPDATE objetivos SET {', '.join(campos)} WHERE id=?", (*params, id_))


def agregar_tareas(objetivo_id, tareas):
    """tareas: [{titulo, tipo, detalle, nivel}]. Devuelve los ids."""
    ids = []
    ahora = comun.ahora_txt()
    for orden, t in enumerate(tareas):
        tipo = t.get("tipo") if t.get("tipo") in TIPOS else "responder"
        ids.append(_ejecutar(
            "INSERT INTO tareas (objetivo_id, orden, titulo, tipo, detalle, estado, nivel, creado, actualizado) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            (objetivo_id, orden, str(t.get("titulo", ""))[:200] or "tarea", tipo, str(t.get("detalle", ""))[:800],
             "pendiente", int(t.get("nivel", 0) or 0), ahora, ahora)))
    return ids


def tareas(objetivo_id, estados=None):
    filas = _ejecutar("SELECT * FROM tareas WHERE objetivo_id=? ORDER BY orden, id", (objetivo_id,), todos=True)
    return [f for f in filas if not estados or f["estado"] in estados]


def marcar_tarea(id_, estado, resultado=None, error=None, sumar_intento=False):
    if estado not in ESTADOS:
        raise ValueError(f"estado desconocido: {estado}")
    campos, params = ["estado=?", "actualizado=?"], [estado, comun.ahora_txt()]
    if resultado is not None:
        campos.append("resultado=?")
        params.append(resultado[:3000])
    if error is not None:
        campos.append("error=?")
        params.append(error[:600])
    if sumar_intento:
        campos.append("intentos = intentos + 1")
    _ejecutar(f"UPDATE tareas SET {', '.join(campos)} WHERE id=?", (*params, id_))


def siguiente(objetivo_id):
    """La próxima tarea que toca (la primera pendiente), o None."""
    p = tareas(objetivo_id, ("pendiente",))
    return p[0] if p else None


def listar(estados=None, limite=20):
    filas = _ejecutar("SELECT * FROM objetivos ORDER BY id DESC LIMIT ?", (limite * 3,), todos=True)
    return [f for f in filas if not estados or f["estado"] in estados][:limite]


def en_ejecucion():
    return [o for o in listar(("en_ejecucion",))]


def recuperar_interrumpidos():
    """Al arrancar: lo que quedó «en_ejecucion» porque se cerró Arché vuelve a «pendiente» para poder
    reanudarse. Devuelve los ids de objetivos recuperados."""
    recuperados = []
    for o in listar(("en_ejecucion",), limite=50):
        marcar_objetivo(o["id"], "pendiente", motivo="interrumpido por un reinicio; se puede reanudar")
        for t in tareas(o["id"], ("en_ejecucion",)):
            marcar_tarea(t["id"], "pendiente", error="interrumpida por un reinicio")
        recuperados.append(o["id"])
    return recuperados


def bloqueos(max_intentos=None):
    """Tareas atascadas: esperando autorización, o con demasiados intentos."""
    tope = max_intentos or base.config("max_reintentos")
    salida = []
    for o in listar(("pendiente", "en_ejecucion", "esperando_autorizacion"), limite=50):
        for t in tareas(o["id"]):
            if t["estado"] == "esperando_autorizacion" or (t["estado"] != "completada" and t["intentos"] >= tope):
                salida.append({"objetivo": o["id"], "tarea": t["id"], "titulo": t["titulo"], "estado": t["estado"],
                               "intentos": t["intentos"]})
    return salida


def cancelar(id_):
    o = objetivo(id_)
    if not o or o["estado"] in ("completada", "fallida"):
        return False
    marcar_objetivo(id_, "fallida", motivo="cancelado por el usuario")
    for t in tareas(id_, ("pendiente", "en_ejecucion", "esperando_autorizacion")):
        marcar_tarea(t["id"], "fallida", error="cancelado por el usuario")
    return True


def texto_objetivo(id_):
    o = objetivo(id_)
    if not o:
        return f"No tengo el objetivo {id_}."
    lineas = [f"Objetivo {o['id']} ({o['estado']}): {o['texto']}"]
    if o["motivo"]:
        lineas.append(f"  Motivo: {o['motivo']}")
    for t in tareas(id_):
        marca = {"completada": "✔", "fallida": "✖", "en_ejecucion": "…", "esperando_autorizacion": "⏸"}.get(t["estado"], "·")
        extra = f" — {t['error'][:80]}" if t["error"] and t["estado"] != "completada" else ""
        lineas.append(f"  {marca} {t['orden'] + 1}. {t['titulo']} [{t['tipo']}] {t['estado']}{extra}")
    if o["resumen"]:
        lineas.append(f"  Resumen: {o['resumen'][:300]}")
    return "\n".join(lineas)


def texto_lista():
    todos = listar(limite=8)
    if not todos:
        return "No tengo objetivos todavía. Dime «objetivo: <lo que quieres>»."
    return "\n".join(f"{o['id']}) [{o['estado']}] {o['texto'][:80]}" for o in todos)
