"""
capacidades.py
--------------
Ubicacion: Arche/core/protocolo/capacidades.py

EL CICLO DE AUTO-MEJORA (prompt v4, sección 8): «si te falta una función, NUNCA te limites a decir "no puedo"».

  1. Diagnóstico   ¿ya tengo una habilidad exacta? (habilidades fabricadas o cazadas, y la biblioteca)
  2. Carencia      se dice en voz clara qué capacidad falta y qué se va a construir
  3. Adquisición   en este orden, usando lo que Arché YA tiene:
                     a) habilidades que ya existen            (core/evolucion.py)
                     b) el resolvedor al vuelo para cálculos  (core/nucleo/resolver.py)
                     c) el DEPREDADOR: caza el código en GitHub/GitLab/Codeberg, lo encierra en cuarentena,
                        lo escanea y lo digiere en una habilidad nueva (core/nucleo/depredador.py)
                     d) AUTO-PROGRAMACIÓN en el laboratorio: el modelo escribe la habilidad, se prueba aislada,
                        se corrige con el error real (máx. 3 veces el mismo) y queda como PROPUESTA
  4. Verificación  solo cuenta lo que el programa comprobó (pruebas que corrieron), nunca lo que el modelo afirme
  5. Consolidación una propuesta pasa al sistema principal SOLO con tu «aprueba propuesta N» (nivel 4);
                   antes se hace un punto de restauración y la instalación usa la misma caja de arena,
                   prueba propia y reversa automática de la fábrica de habilidades

Nada se instala en tu Python sin tu aprobación o sin que lo hayas pedido tú con una orden directa.
"""

import os
import re

from core.nucleo import comun
from core.protocolo import base, biblioteca, laboratorio, limites, memoria, no_confiable, permisos, prompt

ARCH_PROPUESTAS = base.ruta("propuestas.json")
MAX_LIBRERIAS = 4

_FORMATO = (
    "Escribe un módulo Python que cumpla ESTE pedido. Debe tener exactamente:\n"
    "  PALABRAS = [...]            palabras clave (específicas, no genéricas) que activan la habilidad\n"
    "  DESCRIPCION = '...'         una frase\n"
    "  def ejecutar(texto: str) -> str    recibe la frase de la persona y devuelve la respuesta\n"
    "  def probar() -> None        3 o más assert que comprueban ejecutar() con datos de ejemplo\n"
    "Reglas: docstrings, try/except con mensajes claros, sin eval/exec/subprocess/ctypes. Si necesita leer archivos, "
    "crear archivos o internet, escribe en las primeras líneas un comentario  # NECESITA: archivos, escribir, red  "
    "(solo lo que de verdad necesite). probar() solo puede escribir dentro de la carpeta actual o en tempfile, y "
    "debe crear sus propios archivos de ejemplo. Si usas una librería externa, que sea una conocida y estable. "
    "Responde SOLO con el código en un bloque ```python, o con la línea  NO_SE_PUEDE: <por qué>.")


# ------------------------------------------------------------------
# Propuestas
# ------------------------------------------------------------------

def _leer():
    return comun.cargar(ARCH_PROPUESTAS, [])


def propuestas(estados=None):
    return [p for p in _leer() if not estados or p["estado"] in estados]


def _propuesta(id_):
    return next((p for p in _leer() if p["id"] == id_), None)


def _actualizar(id_, **cambios):
    with base.lock:
        lista = _leer()
        for p in lista:
            if p["id"] == id_:
                p.update(cambios)
        comun.guardar(ARCH_PROPUESTAS, lista[-100:])


def proponer(paquete, tema, nombre):
    """Guarda la propuesta (lo que una persona necesita para decidir: descripción, archivos, pruebas y riesgos)."""
    with base.lock:
        lista = _leer()
        for p in lista:
            if p["estado"] == "pendiente" and p["nombre"] == nombre:
                return p["id"]
        nuevo = max([p["id"] for p in lista], default=0) + 1
        lista.append({"id": nuevo, "nombre": nombre, "tema": tema[:200], "codigo": paquete["codigo"],
                      "permisos": paquete["permisos"], "dependencias": paquete["dependencias"],
                      "pruebas_ok": paquete["pruebas_ok"], "riesgos": paquete["informe"].get("riesgos", []),
                      "experimento": paquete["experimento"], "estado": "pendiente", "creada": comun.ahora_txt()})
        comun.guardar(ARCH_PROPUESTAS, lista[-100:])
    comun.informe(f"Construí en el laboratorio una habilidad nueva: «{tema[:80]}» (propuesta {nuevo}). Pasó sus pruebas "
                  f"aisladas. Para dejarla en mí necesito tu aprobación: «ver propuesta {nuevo}», «aprueba propuesta {nuevo}» "
                  f"o «rechaza propuesta {nuevo}».", importante=True, origen="protocolo", nivel="logro")
    return nuevo


def texto_propuesta(id_):
    p = _propuesta(id_)
    if not p:
        return f"No tengo la propuesta {id_}."
    riesgos = "; ".join(p["riesgos"]) or "ninguno detectado"
    permisos_txt = ", ".join(p["permisos"]) or "ninguno (solo cálculo y texto)"
    deps = ", ".join(p["dependencias"]) or "ninguna"
    return (f"Propuesta {p['id']} ({p['estado']}): {p['tema']}\n  Archivo: core/habilidades_auto/{p['nombre']}.py\n"
            f"  Pruebas aisladas: {'pasaron' if p['pruebas_ok'] else 'NO pasaron'}\n  Permisos que pide: {permisos_txt}\n"
            f"  Librerías externas: {deps}\n  Riesgos: {riesgos}")


def rechazar(id_):
    p = _propuesta(id_)
    if not p or p["estado"] != "pendiente":
        return False, f"no tengo la propuesta {id_} esperando"
    _actualizar(id_, estado="rechazada")
    return True, f"descarté la propuesta {id_}"


def _huecos_de_nombre(nombre):
    from core import evolucion as evo
    candidato, n = nombre, 2
    while os.path.exists(os.path.join(evo.CARPETA_HABILIDADES, candidato + ".py")):
        candidato, n = f"{nombre}_{n}", n + 1
    return candidato


def _choca_con_otra(codigo, nombre):
    """True si sus PALABRAS se parecen demasiado a las de otra habilidad (se robarían los pedidos)."""
    palabras = biblioteca._ficha_desde_codigo(codigo)["palabras"]
    for otro, f in biblioteca.listar().items():
        if otro != nombre and comun.parecido(" ".join(palabras), " ".join(f.get("palabras", []))) >= 0.6:
            return otro
    return None


def consolidar(id_):
    """Pasa una propuesta aprobada al sistema principal. (ok, explicación). Aquí SÍ se toca el sistema (nivel 4):
    por eso solo se llama desde «aprueba propuesta N»."""
    p = _propuesta(id_)
    if not p or p["estado"] != "pendiente":
        return False, f"no tengo la propuesta {id_} esperando"
    from core import evolucion as evo
    from core.nucleo import analista, cuarentena, depredador
    from core.protocolo import recuperacion
    codigo = p["codigo"]
    ok, por_que = cuarentena.revisar_habilidad(codigo, tuple(p["permisos"]))
    if ok:
        ok, por_que, _ = analista.analizar_habilidad(codigo)
    if not ok:
        _actualizar(id_, estado="fallida", motivo=por_que)
        return False, f"la revisión final la rechazó: {por_que}"
    choca = _choca_con_otra(codigo, p["nombre"])
    if choca:
        _actualizar(id_, estado="fallida", motivo=f"se parece a {choca}")
        return False, f"sus palabras clave se parecen demasiado a las de «{choca}»; se robaría sus pedidos"
    recuperacion.crear_punto("antes_de_" + p["nombre"][:20])
    faltan = depredador._librerias_que_faltan(codigo)
    if len(faltan) > MAX_LIBRERIAS:
        return False, f"necesita demasiadas librerías externas ({len(faltan)})"
    for _, paquete in faltan:
        bueno, motivo = depredador._vetar_paquete(paquete)
        if not bueno:
            _actualizar(id_, estado="fallida", motivo=f"librería {paquete}: {motivo}")
            return False, f"no puedo instalar la librería «{paquete}» ({motivo})"
    for _, paquete in faltan:
        instalada, motivo = depredador._instalar_paquete(paquete)
        if not instalada:
            _actualizar(id_, estado="fallida", motivo=f"pip {paquete}: {motivo}")
            return False, f"no pude instalar «{paquete}» ({motivo})"
    nombre = _huecos_de_nombre(p["nombre"])
    ok, por_que = depredador.instalar_habilidad_nueva(nombre, codigo, f"protocolo v4: {p['tema']}")
    if not ok:
        _actualizar(id_, estado="fallida", motivo=por_que)
        return False, por_que
    with evo._lock:
        registro = evo._cargar(evo.ARCH_HABILIDADES, {})
        registro[nombre] = {"tarea": p["tema"], "creada": comun.ahora_txt(), "usos": 0, "origen": "protocolo",
                            "permisos": p["permisos"]}
        evo._guardar(evo.ARCH_HABILIDADES, registro)
    try:
        analista.registrar_origen(nombre, "protocolo", tarea=p["tema"])
    except Exception:
        pass
    ficha = biblioteca.registrar(nombre, codigo, p["tema"], dependencias=p["dependencias"])
    memoria.guardar("tecnica", f"habilidad {nombre}", f"Habilidad nueva «{p['tema']}» (categoría {ficha['categoria']}, "
                    f"v{ficha['version']}), construida y probada en el laboratorio, aprobada por el usuario.")
    _actualizar(id_, estado="consolidada", nombre_final=nombre)
    base.bitacora("capacidades", evento="consolidada", propuesta=id_, habilidad=nombre)
    return True, f"habilidad «{nombre}» instalada y registrada ({ficha['categoria']}, v{ficha['version']})"


# ------------------------------------------------------------------
# Adquirir
# ------------------------------------------------------------------

def _pedir_codigo(pedido, error_previo, codigo_previo, hecho_por):
    consulta = (f"Pedido: «{pedido}»\n" + _FORMATO)
    if error_previo:
        consulta += (f"\n\nTu intento anterior falló en el laboratorio con este error REAL: {error_previo}\n"
                     f"CÓDIGO ANTERIOR:\n```python\n{codigo_previo[:4000]}\n```\nDevuélvelo corregido.")
    return comun.pensar(consulta, sistema=prompt.sistema(), codigo=True, temperatura=0.2, max_tokens=1800)


def construir(pedido, avisar, presupuesto, objetivo=None):
    """Auto-programación en el laboratorio. Devuelve {"ok", "propuesta", "motivo"}."""
    exp = laboratorio.crear(pedido)
    modulo = ("hab_" + base.slug(pedido, 30))[:36].rstrip("_")
    avisar(f"Me falta esa habilidad: la voy a construir en el laboratorio ({exp}) y probarla aislada.")
    error, codigo = "", ""
    subtarea = f"construir:{exp}"
    while True:
        parar = presupuesto.excedido(subtarea)
        if parar:
            return {"ok": False, "propuesta": None, "motivo": f"me detuve: {parar}. Último problema: {error[:200]}"}
        presupuesto.iterar(subtarea)
        presupuesto.llamar_modelo()
        respuesta = _pedir_codigo(pedido, error, codigo, exp)
        if not respuesta:
            return {"ok": False, "propuesta": None, "motivo": "ningún modelo me respondió (ni la nube ni Ollama)"}
        if re.search(r"\bNO_SE_PUEDE\b", respuesta):
            return {"ok": False, "propuesta": None,
                    "motivo": "no se puede resolver con una habilidad: " + re.sub(r"(?s).*NO_SE_PUEDE\s*:?\s*", "", respuesta)[:200]}
        codigo = comun.extraer_codigo(respuesta)
        problema = _problema_previo(codigo, pedido)
        if not problema:
            laboratorio.escribir(exp, modulo + ".py", codigo)
            problema = _preparar_dependencias(exp, codigo, objetivo)
        if not problema:
            r = laboratorio.probar_habilidad(exp, modulo, objetivo=objetivo)
            if r["ok"]:
                paquete = laboratorio.paquete_para_consolidar(exp, modulo, pruebas_ok=True)
                id_ = proponer(paquete, pedido, modulo)
                return {"ok": True, "propuesta": id_, "motivo": "lista para tu aprobación"}
            problema = ("al correr sus pruebas en el laboratorio: " +
                        " | ".join(l.strip() for l in (r["errores"] or r["salida"]).splitlines() if l.strip())[-400:])
        error = problema
        n = presupuesto.error(subtarea, error)
        avisar(f"Intento {presupuesto.iteraciones[subtarea]}: {error[:140]}. Lo corrijo." if n < presupuesto.max_reint
               else f"El mismo problema {n} veces: {error[:140]}")


def _problema_previo(codigo, pedido):
    """Las mismas revisiones de la fábrica y del Depredador, ANTES de gastar una corrida en el laboratorio."""
    from core.nucleo import analista, depredador
    if not codigo.strip():
        return "no escribiste código"
    permisos_declarados = depredador._permisos_de(codigo)
    from core.nucleo import cuarentena
    ok, motivo = cuarentena.revisar_habilidad(codigo, permisos_declarados)
    if not ok:
        return f"la revisión de seguridad la rechazó: {motivo}"
    ok, motivo, _ = analista.analizar_habilidad(codigo)
    if not ok:
        return f"el análisis del núcleo la rechazó: {motivo}"
    ok, motivo = laboratorio.revisar_codigo(codigo, con_red="red" in permisos_declarados)
    if not ok:
        return f"la revisión del laboratorio la rechazó: {motivo}"
    return ""


def _preparar_dependencias(exp, codigo, objetivo):
    deps = laboratorio.dependencias_de(codigo)
    if len(deps) > MAX_LIBRERIAS:
        return f"usa demasiadas librerías externas ({', '.join(p for _, p in deps)}); usa menos"
    for _, paquete in deps:
        ok, motivo = laboratorio.instalar_dependencia(exp, paquete, objetivo=objetivo)
        if not ok:
            return f"la librería «{paquete}» no se pudo instalar en el laboratorio ({motivo}); usa otra o la estándar"
    return ""


def adquirir(pedido, avisar=print, presupuesto=None, objetivo=None, autorizado=False):
    """Intenta TENER la capacidad que pide el pedido. Devuelve un dict:
        {"ok": bool, "via": 'habilidad'|'resolvedor'|'depredador'|'laboratorio'|None,
         "texto": respuesta si ya se pudo resolver, "propuesta": id si espera tu aprobación,
         "pendiente": 'autorizacion'|'presa'|None, "motivo": por qué no}
    autorizado=True cuando TÚ lo pediste con una orden directa (el Depredador puede instalar librerías verificadas)."""
    presupuesto = presupuesto or limites.Presupuesto()
    vacio = {"ok": False, "via": None, "texto": "", "propuesta": None, "pendiente": None, "motivo": ""}
    from core import evolucion as evo
    from core.nucleo import depredador, resolver

    # 1. diagnóstico: ¿ya sé hacerlo?
    try:
        respuesta = evo.usar_habilidad(pedido)
    except Exception:
        respuesta = None
    if respuesta:
        return {**vacio, "ok": True, "via": "habilidad", "texto": respuesta}

    # 2. cálculos: el resolvedor al vuelo
    if resolver.parece_calculo(pedido):
        presupuesto.llamar_modelo()
        ok, texto, codigo = resolver.resolver(pedido, avisar)
        if ok:
            resolver.anotar_resuelto(pedido, codigo, texto)
            return {**vacio, "ok": True, "via": "resolvedor", "texto": texto}

    # 3. carencia declarada
    duplicada, ficha = biblioteca.buscar_duplicada(pedido)
    if duplicada:
        avisar(f"Ya tengo «{duplicada}» (v{ficha.get('version', 1)}), que hace algo parecido; no creo otra igual. "
               "Si no te sirve, dime qué le falta.")
        return {**vacio, "motivo": f"ya existe la habilidad «{duplicada}», pero no resolvió este pedido"}
    avisar("Me falta la capacidad para esto: " + pedido[:120] + ". Voy a conseguirla.")
    memoria.guardar("tecnica", f"carencia: {pedido[:80]}", f"No tenía ninguna habilidad para «{pedido[:200]}».")

    # 4. el Depredador: la caza (código existente, revisado)
    if depredador.fuentes_activas() and presupuesto.excedido() == "":
        ok_red, _, motivo = permisos.exigir(3, f"buscar «{pedido[:80]}» en GitHub, GitLab y Codeberg", objetivo=objetivo)
        if ok_red:
            ok, explicacion = depredador.cazar(pedido, manual=autorizado, avisar=avisar)
            if ok and explicacion == "absorbida":
                respuesta = evo.usar_habilidad(pedido)
                return {**vacio, "ok": True, "via": "depredador",
                        "texto": respuesta or "Conseguí la habilidad; vuelve a pedírmelo y la uso."}
            if ok:
                return {**vacio, "via": "depredador", "pendiente": "presa", "motivo": explicacion}
            avisar("El Depredador no la consiguió (" + str(explicacion)[:140] + "). Pruebo programándola yo.")
        else:
            avisar("No cazo en internet ahora: " + motivo)

    # 5. auto-programación en el laboratorio
    r = construir(pedido, avisar, presupuesto, objetivo)
    if r["ok"]:
        return {**vacio, "via": "laboratorio", "propuesta": r["propuesta"], "pendiente": "autorizacion",
                "motivo": f"propuesta {r['propuesta']} esperando tu aprobación"}
    memoria.guardar("errores", f"no pude construir: {pedido[:80]}", f"Intenté construir «{pedido[:150]}»: {r['motivo']}")
    return {**vacio, "motivo": r["motivo"]}
