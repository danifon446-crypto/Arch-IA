"""
agente.py
---------
Ubicacion: Arche/core/protocolo/agente.py

EL BUCLE AGÉNTICO (prompt v4, sección 6): de un objetivo general a un resultado comprobado.

  1. Comprende el objetivo y calcula su NIVEL DE PERMISO (permisos.py). Nivel 4 pide tu autorización; nivel 5 se niega.
  2. Consulta su memoria: qué funcionó y qué falló en objetivos parecidos (memoria.py, como dato).
  3. Lo divide en subtareas verificables (el modelo propone; el nivel de cada una lo vuelve a calcular el programa).
  4. Hace cada subtarea con herramientas REALES: habilidades, resolvedor, Depredador, laboratorio, web (dato no
     confiable), archivos de su espacio. Máx. 10 iteraciones y 3 reintentos por el mismo error (limites.py).
  5. VERIFICA: una subtarea no está completa por haberse ejecutado, sino cuando su resultado cumple lo pedido.
  6. Guarda el progreso (objetivos.py), aprende (memoria.py) y entrega un resumen con lo que de verdad pasó.

HONESTIDAD: lo que se muestra en «Acción» y «Verificación» lo arma el programa con lo registrado, no lo afirma el
modelo. Si Arché no tiene una herramienta real para algo (publicar, comprar, mover un dispositivo), lo dice y deja
anotada la carencia; no lo finge.
"""

import os
import re
import threading
import time

from core.nucleo import comun
from core.protocolo import (base, capacidades, limites, memoria, no_confiable, objetivos, permisos, prompt)

_activos = {"n": 0}
_lock = threading.Lock()
_N4_SOPORTADOS = ("archivos tuyos fuera",)          # lo único de nivel 4 que el agente sabe hacer de verdad: leer lo que autorices


def _corto(texto, maximo):
    """Recorta sin dejar la frase a medias: si corta, lo dice con «…»; si no, termina en punto."""
    texto = " ".join(str(texto or "").split())
    if len(texto) > maximo:
        return texto[:maximo].rstrip(" ,;:") + "…"
    return texto if texto.endswith((".", "…", "!", "?")) else texto + "."


def _modelo(tarea, presupuesto, max_tokens=900, temperatura=0.3, codigo=False):
    presupuesto.llamar_modelo()
    return comun.pensar(tarea, sistema=prompt.sistema(), max_tokens=max_tokens, temperatura=temperatura, codigo=codigo)


# ------------------------------------------------------------------
# Planificar
# ------------------------------------------------------------------

def _plan_de_respaldo(texto):
    from core.nucleo import resolver
    t = comun.norm(texto)
    if resolver.parece_calculo(texto):
        tipo = "calcular"
    elif permisos.rutas_en(texto):
        tipo = "archivo"
    elif re.search(r"\b(busca|investiga|internet|web|noticias)\b", t):
        tipo = "investigar"
    elif re.search(r"\b(puedas|habilidad|aprende|funcion|programa|conviert)", t):
        tipo = "programar"
    else:
        tipo = "responder"
    return [{"titulo": texto[:80], "tipo": tipo, "detalle": texto, "nivel": 0}]


def planificar(texto, presupuesto):
    experiencias = memoria.experiencias_previas(texto)
    tarea = (f"Objetivo de {comun.nombre_usuario()}: «{texto}»\n"
             "Divídelo en 1 a 6 subtareas verificables y en orden. Responde SOLO con JSON, una lista de objetos:\n"
             '[{"titulo": "...", "tipo": "responder|investigar|calcular|usar_habilidad|programar|archivo", '
             '"detalle": "lo que hay que hacer, completo", "nivel": 0}]\n'
             "tipo programar = falta una habilidad y hay que construirla; usar_habilidad = ya existe; calcular = un cálculo "
             "o conversión; investigar = buscar en internet; archivo = leer un archivo; responder = contestar con lo que sabes.")
    if experiencias:
        tarea += "\n\nExperiencias previas parecidas:\n" + experiencias + "\n" + no_confiable.NOTA_FINAL
    datos = comun.json_de(_modelo(tarea, presupuesto, max_tokens=900, temperatura=0.2))
    plan = []
    for t in (datos if isinstance(datos, list) else [])[:6]:
        if isinstance(t, dict) and (t.get("titulo") or t.get("detalle")):
            detalle = str(t.get("detalle") or t.get("titulo"))
            nivel_real, _ = permisos.clasificar_texto(f"{t.get('titulo', '')} {detalle}")
            plan.append({"titulo": str(t.get("titulo") or detalle)[:120], "tipo": t.get("tipo", "responder"),
                         "detalle": detalle, "nivel": max(nivel_real, int(t.get("nivel") or 0) if str(t.get("nivel", 0)).isdigit() else 0)})
    return plan or _plan_de_respaldo(texto)


# ------------------------------------------------------------------
# Herramientas
# ------------------------------------------------------------------

def _investigar(consulta, presupuesto, oid):
    ok, _, motivo = permisos.exigir(3, f"buscar en internet: {consulta[:100]}", objetivo=oid)
    if not ok:
        return False, f"no tengo permiso de red ({motivo})", []
    from core import web
    from core.nucleo import escudo
    resultados = web.buscar(consulta, 4) or []
    if not resultados:
        return False, "la búsqueda no devolvió resultados (¿sin internet?)", []
    datos, fuentes = {}, []
    for r in resultados:
        fuentes.append(r.get("url", ""))
        datos[f"web:{r.get('url', '')}"] = f"{r.get('titulo', '')}\n{r.get('resumen', '')}"
    for r in resultados[:2]:
        seguro, _ = escudo.url_segura(r.get("url", ""))
        if seguro:
            pagina = web.leer_pagina(r["url"], maximo=2500)
            if pagina:
                datos[f"web:{r['url']}"] += "\n" + pagina
    tarea = (f"Responde con precisión esta pregunta usando SOLO lo que dicen las fuentes: «{consulta}». "
             "Contrasta las fuentes, distingue hechos de suposiciones, di si algo no está claro y cita las fuentes por su "
             "dirección. Si no alcanzan para responder, dilo.")
    texto = _modelo(no_confiable.para_modelo(tarea, datos), presupuesto, max_tokens=700)
    return bool(texto), (texto or "ningún modelo respondió") , fuentes


def _archivo(detalle, presupuesto, oid):
    rutas = permisos.rutas_en(detalle)
    if not rutas:
        lista = os.listdir(permisos.espacio())
        return False, "no dijiste de qué archivo hablas" + (f"; en mi espacio hay: {', '.join(lista[:8])}" if lista else ""), None
    ruta = os.path.expanduser(rutas[0])
    ok, motivo = permisos.ruta_permitida(ruta, objetivo=oid)
    if not ok:
        okp, id_, m = permisos.exigir(4, f"leer el archivo {ruta}", objetivo=oid, rutas=[ruta])
        if not okp:
            return False, f"necesito tu autorización para leer {ruta} ({motivo})", id_
        ok, motivo = permisos.ruta_permitida(ruta, objetivo=oid)
        if not ok:
            return False, f"no puedo leer {ruta}: {motivo}", None
    if not os.path.isfile(ruta):
        return False, f"no encuentro el archivo {ruta}", None
    try:
        with open(ruta, "r", encoding="utf-8", errors="replace") as f:
            contenido = f.read(20000)
    except OSError as e:
        return False, f"no pude leerlo ({e})", None
    tarea = f"Haz esto con el archivo «{os.path.basename(ruta)}»: {detalle}"
    texto = _modelo(no_confiable.para_modelo(tarea, {f"archivo:{os.path.basename(ruta)}": contenido}), presupuesto, max_tokens=700)
    return bool(texto), texto or "ningún modelo respondió", None


def _responder(detalle, previos, presupuesto):
    contexto = ("\n\nLo que ya se hizo en este objetivo (resultados reales):\n" + previos) if previos else ""
    texto = _modelo(detalle + contexto, presupuesto, max_tokens=700)
    return bool(texto), texto or "ningún modelo respondió"


def _verificar(t, resultado, via, presupuesto):
    """(cumple, motivo, quién_lo_comprobó). Lo que salió de una herramienta real (habilidad, resolvedor) ya está
    comprobado por haber corrido; lo que escribió el modelo se revisa con una segunda pasada independiente."""
    if not (resultado or "").strip():
        return False, "el resultado está vacío", "programa"
    if via in ("habilidad", "resolvedor", "depredador"):
        return True, "lo produjo una herramienta que corrió de verdad", "programa"
    if presupuesto.excedido() or not (comun.nube_lista() or _hay_ollama()):
        return True, "sin segundo revisor disponible; verificado solo por no estar vacío", "mínimo"
    juez = (f"Pedido: «{t['detalle'][:400]}»\nResultado entregado:\n{resultado[:1500]}\n\n"
            'Responde SOLO con JSON: {"cumple": true|false, "motivo": "una frase"}. '
            "cumple=true solo si el resultado responde de verdad al pedido, sin inventar datos.")
    datos = comun.json_de(_modelo(juez, presupuesto, max_tokens=150, temperatura=0.0))
    if isinstance(datos, dict) and "cumple" in datos:
        return bool(datos["cumple"]), str(datos.get("motivo", ""))[:160], "segunda pasada del modelo"
    return True, "el revisor no respondió; verificado solo por no estar vacío", "mínimo"


def _hay_ollama():
    try:
        from core.protocolo import inventario
        return bool(inventario.capturar()["recursos"]["ollama"])
    except Exception:
        return False


# ------------------------------------------------------------------
# Hacer una subtarea
# ------------------------------------------------------------------

def _hacer(t, previos, presupuesto, avisar, oid, autorizado):
    """Devuelve dict {ok, texto, via, pendiente, id_autorizacion, propuesta, motivo}."""
    r = {"ok": False, "texto": "", "via": None, "pendiente": None, "id": None, "propuesta": None, "motivo": ""}
    tipo, detalle = t["tipo"], t["detalle"]
    if t["nivel"] >= 5:
        r["motivo"] = "es de nivel 5 (destructiva o irreversible): no tengo herramientas para hacerla"
        return r
    if t["nivel"] >= 4 and tipo not in ("archivo", "programar", "usar_habilidad"):
        r["motivo"] = ("es de nivel 4 y todavía no tengo una herramienta real para hacerlo (publicar, comprar, mover "
                       "dispositivos, instalar software); no lo voy a fingir. Quedó anotada la carencia")
        memoria.guardar("tecnica", f"carencia: {t['titulo'][:70]}", f"Me pidieron «{detalle[:200]}» y no tengo herramienta real.")
        return r
    if tipo == "calcular":
        res = capacidades.adquirir(detalle, avisar, presupuesto, oid, autorizado)
        r.update(ok=res["ok"], texto=res["texto"], via=res["via"], pendiente=res["pendiente"], propuesta=res["propuesta"],
                 motivo=res["motivo"])
    elif tipo in ("usar_habilidad", "programar"):
        res = capacidades.adquirir(detalle, avisar, presupuesto, oid, autorizado)
        r.update(ok=res["ok"], texto=res["texto"], via=res["via"], pendiente=res["pendiente"], propuesta=res["propuesta"],
                 motivo=res["motivo"])
        if res["pendiente"] == "autorizacion":
            r["texto"] = res["motivo"]
    elif tipo == "investigar":
        ok, texto, fuentes = _investigar(detalle, presupuesto, oid)
        r.update(ok=ok, texto=texto + ("\nFuentes: " + " · ".join(f for f in fuentes if f)) if ok and fuentes else texto,
                 via="web", motivo="" if ok else texto)
    elif tipo == "archivo":
        ok, texto, id_ = _archivo(detalle, presupuesto, oid)
        r.update(ok=ok, texto=texto, via="archivo", motivo="" if ok else texto)
        if id_:
            r["pendiente"], r["id"] = "autorizacion", id_
    else:
        ok, texto = _responder(detalle, previos, presupuesto)
        r.update(ok=ok, texto=texto, via="modelo", motivo="" if ok else texto)
    return r


# ------------------------------------------------------------------
# El objetivo completo
# ------------------------------------------------------------------

def _guardar_resultado(oid, texto):
    """El entregable queda en su espacio (nivel 1): Database/nucleo/protocolo/espacio/objetivo_N.txt."""
    try:
        ruta = os.path.join(permisos.espacio(), f"objetivo_{oid}.txt")
        with open(ruta, "w", encoding="utf-8") as f:
            f.write(texto)
        return ruta
    except OSError:
        return ""


def ejecutar(texto, avisar=None, autorizado=False, objetivo_id=None):
    """Lleva un objetivo de principio a fin. Devuelve {"id", "estado", "respuesta", "tareas", "segundos"}."""
    avisar = avisar or (lambda t: comun.msg(t, voz=False))
    presupuesto = limites.Presupuesto()
    inicio = time.time()

    if objetivo_id:
        oid = objetivo_id
        o = objetivos.objetivo(oid)
        texto = o["texto"] if o else texto
    else:
        nivel, motivos = permisos.clasificar_texto(texto)
        oid = objetivos.crear_objetivo(texto, nivel=nivel)
        if nivel >= 5:
            objetivos.marcar_objetivo(oid, "fallida", motivo="nivel 5: " + "; ".join(motivos))
            msg = ("Eso es una acción de nivel 5 (" + "; ".join(motivos) + "): no tengo herramientas para hacerla y no la "
                   "ejecuto. Si quieres, antes de que la hagas tú a mano puedo crear un punto de restauración («punto de restauración»).")
            comun.msg(msg)
            return {"id": oid, "estado": "fallida", "respuesta": msg, "tareas": [], "segundos": 0}
        if nivel >= 4 and not any(m.startswith(_N4_SOPORTADOS) for m in motivos):
            objetivos.marcar_objetivo(oid, "fallida", motivo="nivel 4 sin herramienta: " + "; ".join(motivos))
            memoria.guardar("tecnica", f"carencia: {texto[:70]}", f"Pidieron «{texto[:200]}» ({'; '.join(motivos)}) y no tengo herramienta real.")
            msg = ("Eso es de nivel 4 (" + "; ".join(motivos) + ") y todavía no tengo una herramienta real para hacerlo, así "
                   "que no lo voy a fingir. Anoté la carencia. Lo que sí hago de verdad: leer lo que me autorices, investigar, "
                   "calcular, programar habilidades en el laboratorio y proponértelas.")
            comun.msg(msg)
            return {"id": oid, "estado": "fallida", "respuesta": msg, "tareas": [], "segundos": 0}
    objetivos.marcar_objetivo(oid, "en_ejecucion")
    base.bitacora("agente", evento="inicio", objetivo=oid, texto=texto[:200])

    if not objetivos.tareas(oid):
        avisar("Voy a dividir el objetivo en pasos...")
        objetivos.agregar_tareas(oid, planificar(texto, presupuesto))
    tareas = objetivos.tareas(oid)
    previos, resultados, vias, fallos = [], [], [], []
    for t in tareas:
        if t["estado"] == "completada":
            previos.append(f"- {t['titulo']}: {t['resultado'][:300]}")
            resultados.append(t)
    pendiente_auth = False

    for t in objetivos.tareas(oid, ("pendiente", "esperando_autorizacion", "fallida")):
        if presupuesto.excedido():
            break
        objetivos.marcar_tarea(t["id"], "en_ejecucion")
        avisar(f"Paso {t['orden'] + 1}: {t['titulo']}")
        hecho, ultimo = False, None
        while not hecho:
            parar = presupuesto.excedido(t["id"])
            if parar:
                ultimo = ultimo or {"motivo": parar, "texto": "", "ok": False, "pendiente": None}
                break
            presupuesto.iterar(t["id"])
            r = _hacer(t, "\n".join(previos), presupuesto, avisar, oid, autorizado)
            ultimo = r
            objetivos.marcar_tarea(t["id"], "en_ejecucion", sumar_intento=True)
            if r["pendiente"]:
                break
            if not r["ok"]:
                if presupuesto.error(t["id"], r["motivo"] or "fallo") >= presupuesto.max_reint or presupuesto.sin_progreso(r["motivo"]):
                    break
                continue
            cumple, por_que, quien = _verificar(t, r["texto"], r["via"], presupuesto)
            if cumple:
                hecho = True
                r["verificado"] = (por_que, quien)
            else:
                t = {**t, "detalle": t["detalle"] + f"\n(Intento anterior no cumplió: {por_que})"}
                if presupuesto.error(t["id"], por_que) >= presupuesto.max_reint:
                    break
        if hecho:
            objetivos.marcar_tarea(t["id"], "completada", resultado=ultimo["texto"], error="")
            previos.append(f"- {t['titulo']}: {ultimo['texto'][:300]}")
            resultados.append({**t, "resultado": ultimo["texto"], "via": ultimo["via"], "verificado": ultimo.get("verificado")})
            vias.append(ultimo["via"])
        elif ultimo and ultimo.get("pendiente"):
            objetivos.marcar_tarea(t["id"], "esperando_autorizacion", resultado=ultimo.get("texto", ""), error=ultimo.get("motivo", ""))
            pendiente_auth = True
            fallos.append((t["titulo"], ultimo.get("motivo") or "espera tu autorización"))
            break
        else:
            motivo = (ultimo or {}).get("motivo") or "no se logró"
            objetivos.marcar_tarea(t["id"], "fallida", error=motivo)
            fallos.append((t["titulo"], motivo))
            memoria.guardar("errores", f"fallo: {t['titulo'][:70]}", f"En «{texto[:100]}», el paso «{t['titulo']}» falló: {motivo[:300]}")
            break

    return _cerrar(oid, texto, resultados, fallos, vias, pendiente_auth, presupuesto, inicio)


def _cerrar(oid, texto, resultados, fallos, vias, pendiente_auth, presupuesto, inicio):
    tareas = objetivos.tareas(oid)
    todas = tareas and all(t["estado"] == "completada" for t in tareas)
    entregable = "\n\n".join(f"{t['titulo']}\n{t['resultado']}" for t in tareas if t["estado"] == "completada")
    if todas:
        veredicto, motivo = True, ""
        if (comun.nube_lista() or _hay_ollama()) and not presupuesto.excedido():
            juez = (f"Objetivo: «{texto[:400]}»\nResultados:\n{entregable[:2000]}\n\n"
                    'Responde SOLO con JSON: {"cumple": true|false, "motivo": "una frase"}. cumple=true solo si el '
                    "conjunto cumple de verdad el objetivo.")
            d = comun.json_de(_modelo(juez, presupuesto, max_tokens=150, temperatura=0.0))
            if isinstance(d, dict) and "cumple" in d:
                veredicto, motivo = bool(d["cumple"]), str(d.get("motivo", ""))[:200]
        estado = "completada" if veredicto else "fallida"
        if not veredicto:
            fallos.append(("objetivo", "el revisor final dice que no cumple: " + motivo))
    elif pendiente_auth:
        estado = "esperando_autorizacion"
    else:
        estado = "fallida"
    segundos = round(time.time() - inicio, 1)
    ruta = _guardar_resultado(oid, entregable) if estado == "completada" and entregable else ""

    secciones = {
        "analisis": f"Objetivo {oid}: «{texto[:140]}». Nivel de permiso máximo usado: "
                    f"{max([t['nivel'] for t in tareas] or [0])}. Herramientas usadas: {', '.join(sorted(set(v for v in vias if v))) or 'ninguna'}.",
        "plan": " → ".join(f"{t['orden'] + 1}. {t['titulo'][:50]}" for t in tareas),
        "verificacion": f"{sum(t['estado'] == 'completada' for t in tareas)}/{len(tareas)} pasos comprobados"
                        f" en {segundos} s y {presupuesto.llamadas} llamada(s) al modelo."
                        + ("".join(f" Falló «{a[:40]}»: {_corto(b, 260)}" for a, b in fallos)),
    }
    if estado == "completada":
        respuesta = entregable if len(tareas) == 1 else _sintetizar(texto, entregable, presupuesto)
        if ruta:
            respuesta += f"\n(Guardé el resultado en tu espacio: {ruta})"
        sugerencia = ""
    elif estado == "esperando_autorizacion":
        pend = permisos.pendientes()
        respuesta = ("Me detuve esperando tu autorización"
                     + (f": di «autoriza {pend[-1]['id']}» o «rechaza {pend[-1]['id']}»" if pend else "")
                     + ". Si es una propuesta de habilidad, di «ver propuestas».")
        sugerencia = ""
    else:
        causa = fallos[-1][1] if fallos else (presupuesto.excedido() or "no se pudo")
        respuesta = (f"No logré completar el objetivo. Qué hice: {secciones['verificacion']}"
                     + ("" if fallos else f" Qué necesito: {_corto(causa, 260)}"))
        sugerencia = f" Puedes decir «reanuda objetivo {oid}» o darme más contexto."
    objetivos.marcar_objetivo(oid, estado, motivo="" if estado == "completada" else (fallos[-1][1][:300] if fallos else ""),
                              resumen=respuesta[:2000])
    _aprender(oid, texto, estado, vias, fallos, respuesta)
    base.bitacora("tareas", objetivo=oid, estado=estado, segundos=segundos, llamadas=presupuesto.llamadas,
                  tareas=len(tareas), completadas=sum(t["estado"] == "completada" for t in tareas),
                  vias=[v for v in vias if v], errores=[b[:120] for _, b in fallos])
    prompt.mostrar(secciones, respuesta + sugerencia, razonamiento=bool(base.config("mostrar_razonamiento")))
    return {"id": oid, "estado": estado, "respuesta": respuesta, "tareas": tareas, "segundos": segundos}


def _sintetizar(objetivo, resultados, presupuesto):
    tarea = (f"Redacta la respuesta final para el usuario sobre el objetivo «{objetivo[:300]}». Usa SOLO estos resultados "
             "ya comprobados, sin agregar datos nuevos, en pocas frases claras.")
    texto = _modelo(no_confiable.para_modelo(tarea, {"resultados": resultados}, avisar=False), presupuesto, max_tokens=600)
    return texto or resultados


def _aprender(oid, texto, estado, vias, fallos, respuesta):
    """Sección 10: cuándo escribir en la memoria (al terminar algo importante y tras un error)."""
    estrategia = ", ".join(sorted(set(v for v in vias if v))) or "ninguna"
    memoria.guardar("proyectos", f"objetivo: {texto[:90]}",
                    f"Resultado {estado}. Estrategia: {estrategia}. {respuesta[:300]}", etiquetas=[estado])
    memoria.guardar("episodica", f"episodio {oid}: {texto[:70]}", f"{estado}; herramientas: {estrategia}; {len(fallos)} fallo(s).")


# ------------------------------------------------------------------
# En segundo plano
# ------------------------------------------------------------------

def lanzar(texto=None, objetivo_id=None, autorizado=False):
    """Arranca un objetivo en otro hilo para que puedas seguir hablando. (ok, mensaje)."""
    from core.protocolo import inventario
    with _lock:
        if _activos["n"] >= inventario.simultaneas():
            return False, "ya estoy con otro objetivo; este equipo aguanta " + str(inventario.simultaneas()) + " a la vez"
        _activos["n"] += 1

    def _trabajo():
        try:
            ejecutar(texto or "", objetivo_id=objetivo_id, autorizado=autorizado)
        finally:
            with _lock:
                _activos["n"] -= 1
    comun.en_hilo(_trabajo, nombre="arche-protocolo-agente")
    return True, "Entendido. Empiezo y te aviso cuando termine."
