"""
Protocolo de autonomía v4
-------------------------
Carpeta: Arche/core/protocolo/

Tu prompt «ARCHÉ v4» convertido en código que de verdad se cumple, reutilizando lo que Arché ya tenía
(núcleo, Depredador, resolvedor, escudo, cuarentena, fábrica de habilidades). El núcleo llama a cuatro cosas:

    protocolo.iniciar()        al arrancar: recupera lo interrumpido y revisa la memoria
    protocolo.manejar(frase)   True si la frase era del protocolo
    protocolo.revisar()        cada minuto (el reloj del núcleo): la iniciativa de la sección 12, si la encendiste
    protocolo.detener()        al decir «adiós»

  base.py            carpeta de datos, configuración, bitácoras
  permisos.py        niveles 0-5 y autorizaciones (nivel 4 te pregunta; nivel 5 está prohibido)
  no_confiable.py    anti-inyección: lo externo es dato, las órdenes escondidas se tachan y se te avisa
  prompt.py          tu prompt v4 (y una versión compacta para Ollama) + inventario real; separa etiquetas
  inventario.py      qué hay de verdad en el equipo, en el núcleo, en las habilidades, en recursos y límites
  laboratorio.py     experimentos con 5 zonas, guardia de auditoría, venv por experimento, Docker opcional
  memoria.py         memoria evolutiva en SQLite (producción / pruebas / experimentos)
  objetivos.py       gestor de objetivos y tareas con estado persistente
  limites.py         10 iteraciones, 3 reintentos por el mismo error, tiempo, costo, detección de bucles
  biblioteca.py      ficha y categorías de habilidades; evita duplicados
  capacidades.py     el ciclo carencia → Depredador / laboratorio → pruebas → propuesta → consolidación
  agente.py          el bucle: entender, planear, hacer, VERIFICAR, aprender
  autoevaluacion.py  métricas reales, deficiencias y comparación de versiones
  proactivo.py       iniciativa no destructiva (apagada por defecto)
  recuperacion.py    puntos de restauración, módulos dañados, tareas interrumpidas
"""

import re

from core.nucleo import comun

AYUDA = """Protocolo v4 (autonomía con permisos):

OBJETIVOS
  objetivo: <lo que quieres> · mis objetivos · objetivo N · reanuda objetivo N · cancela objetivo N
HABILIDADES NUEVAS (si me falta una, la consigo: Depredador, o la programo en el laboratorio y te la propongo)
  adquiere la habilidad de <algo> · necesito que puedas <algo>
  ver propuestas · ver propuesta N · aprueba propuesta N · rechaza propuesta N · mi biblioteca de habilidades
PERMISOS
  estado de los permisos · autoriza N · rechaza N · protocolo con red / sin red
LABORATORIO
  estado del laboratorio · limpia el laboratorio · reconstruye el laboratorio · laboratorio con docker / sin docker
MEMORIA Y EVALUACIÓN
  estado de la memoria evolutiva · memoria evolutiva <tema> · activa memoria <categoría>
  autoevalúate · inventario
RECUPERACIÓN
  punto de restauración · puntos de restauración · restaura el punto N · revisa mis módulos
INICIATIVA
  proactivo encendido / apagado   (apagado por defecto)"""

_R_OBJETIVO = re.compile(r"^\s*objetivo\s*:\s*(.+)$", re.S | re.I)
_R_ADQUIRIR = re.compile(r"^(?:adquiere|consigue|obten|fabrica)\s+(?:la\s+)?habilidad\s*(?:de|para)?\s*:?\s*(.+)$|"
                         r"^(?:necesito|quiero)\s+que\s+(?:puedas|sepas)\s+(.+)$")
_R_N = re.compile(r"(\d+)$")


def _n(c):
    m = _R_N.search(c)
    return int(m.group(1)) if m else None


def iniciar():
    from core.protocolo import recuperacion
    def _arranque():
        nota = recuperacion.al_arrancar()
        if nota:
            comun.informe("Al arrancar el protocolo: " + nota + ".", origen="protocolo")
    comun.en_hilo(_arranque, nombre="arche-protocolo-inicio")


def revisar():
    from core.protocolo import proactivo
    proactivo.revisar()


def detener():
    return None


def _en_hilo_con_aviso(funcion, nombre):
    comun.en_hilo(funcion, nombre=nombre)


def manejar(comando):
    texto = (comando or "").strip()
    c = comun.norm(texto)
    if not c:
        return False
    from core.protocolo import (agente, autoevaluacion, base, biblioteca, capacidades, inventario, laboratorio,
                                memoria, objetivos, permisos, prompt, recuperacion)

    if c in ("ayuda del protocolo", "protocolo ayuda", "que es el protocolo", "comandos del protocolo"):
        comun.msg(AYUDA)
        return True
    if c in ("estado del protocolo", "protocolo estado"):
        comun.msg(inventario.texto() + "\n" + permisos.estado_texto() + "\n" + laboratorio.texto_estado() + "\n"
                  + memoria.texto_estado() + "\n" + recuperacion.texto_estado())
        return True
    if c in ("inventario", "inventario del entorno", "inventario real"):
        comun.msg(inventario.texto())
        return True
    if c in ("protocolo prompt", "estado del prompt v4"):
        modo = "completo (hay nube)" if comun.nube_lista() else "compacto (solo Ollama)"
        comun.msg(f"Uso el prompt v4 en modo {modo}: {len(prompt.sistema(con_inventario=False))} caracteres, solo en el protocolo "
                  "(no en la charla normal, donde la nube solo conversa).")
        return True

    # objetivos
    m = _R_OBJETIVO.match(texto)
    if m:
        comun.msg(agente.lanzar(m.group(1).strip())[1])
        return True
    if c in ("mis objetivos", "objetivos"):
        comun.msg(objetivos.texto_lista())
        return True
    if c.startswith(("objetivo ", "estado del objetivo ")) and _n(c) is not None:
        comun.msg(objetivos.texto_objetivo(_n(c)))
        return True
    if c.startswith(("reanuda objetivo", "reanuda el objetivo")) and _n(c) is not None:
        o = objetivos.objetivo(_n(c))
        if not o:
            comun.msg("No tengo ese objetivo.")
        elif o["estado"] == "completada":
            comun.msg("Ese objetivo ya está completado.")
        else:
            comun.msg(agente.lanzar(objetivo_id=o["id"])[1])
        return True
    if c.startswith(("cancela objetivo", "cancela el objetivo")) and _n(c) is not None:
        comun.msg("Objetivo cancelado." if objetivos.cancelar(_n(c)) else "No pude cancelar ese objetivo.")
        return True

    # permisos
    if c in ("estado de los permisos", "permisos", "mis permisos"):
        comun.msg(permisos.estado_texto())
        return True
    pend = {a["id"] for a in permisos.pendientes()}
    if c.startswith(("autoriza ", "autorizo ")) and _n(c) in pend:
        ok, datos = permisos.autorizar(_n(c))
        if ok:
            comun.msg("Autorizado.")
            if datos.get("objetivo"):
                comun.msg(agente.lanzar(objetivo_id=datos["objetivo"])[1])
        else:
            comun.msg(datos)
        return True
    if c.startswith("rechaza ") and _n(c) in pend and "propuesta" not in c:
        permisos.rechazar(_n(c))
        comun.msg("Rechazado. No lo hago.")
        return True
    if c in ("protocolo con red", "protocolo sin red"):
        base.fijar_config("red_permitida", c.endswith("con red"))
        comun.msg("El protocolo " + ("puede usar internet (se registra cada uso)." if c.endswith("con red")
                                      else "ya no usa internet sin pedirte permiso."))
        return True

    # habilidades y propuestas
    if c in ("ver propuestas", "propuestas", "propuestas del protocolo"):
        ps = capacidades.propuestas(("pendiente",))
        comun.msg("\n".join(f"{p['id']}) {p['tema'][:80]}" for p in ps) if ps else "No hay propuestas esperando.")
        return True
    if c.startswith("ver propuesta ") and _n(c) is not None:
        comun.msg(capacidades.texto_propuesta(_n(c)))
        return True
    if c.startswith(("aprueba propuesta", "aprueba la propuesta")) and _n(c) is not None:
        n = _n(c)
        comun.msg("Aprobada. La reviso una última vez, hago un punto de restauración y la instalo...", voz=False)
        def _consolidar():
            ok, explicacion = capacidades.consolidar(n)
            comun.informe(("Listo: " if ok else "No pude instalarla: ") + explicacion, importante=True,
                          nivel="logro" if ok else "alerta", origen="protocolo")
        _en_hilo_con_aviso(_consolidar, "arche-protocolo-consolidar")
        return True
    if c.startswith("rechaza propuesta") and _n(c) is not None:
        comun.msg(capacidades.rechazar(_n(c))[1].capitalize() + ".")
        return True
    if c in ("mi biblioteca de habilidades", "biblioteca de habilidades", "biblioteca"):
        comun.msg(biblioteca.texto_estado())
        return True
    m = _R_ADQUIRIR.match(c)
    if m:
        tema = (m.group(1) or m.group(2)).strip()
        comun.msg(f"Voy por esa capacidad: {tema}. Primero miro lo que ya tengo, luego caza y, si hace falta, la programo.", voz=False)
        def _adquirir():
            r = capacidades.adquirir(tema, avisar=lambda t: comun.msg(t, voz=False), autorizado=True)
            if r["ok"]:
                comun.msg(r["texto"] or "Listo, ya la tengo.")
            elif r["pendiente"]:
                comun.msg("Avancé, pero necesito algo de ti: " + r["motivo"])
            else:
                comun.msg("No la conseguí todavía: " + (r["motivo"] or "sin más detalle") + ". Quedó anotada como carencia.")
        _en_hilo_con_aviso(_adquirir, "arche-protocolo-adquirir")
        return True

    # laboratorio
    if c in ("estado del laboratorio", "laboratorio"):
        comun.msg(laboratorio.texto_estado())
        return True
    if c in ("limpia el laboratorio", "limpiar el laboratorio"):
        comun.msg(f"Borré {laboratorio.limpiar_antiguos(dias=0)} experimento(s).")
        return True
    if c in ("reconstruye el laboratorio", "reconstruir el laboratorio"):
        laboratorio.reconstruir()
        comun.msg("Laboratorio reconstruido desde cero. Arché no se tocó.")
        return True
    if c in ("laboratorio con docker", "laboratorio sin docker"):
        base.fijar_config("docker", c.endswith("con docker"))
        comun.msg("Laboratorio: " + laboratorio.nivel_aislamiento() + ".")
        return True

    # memoria y evaluación
    if c in ("estado de la memoria evolutiva", "memoria evolutiva"):
        comun.msg(memoria.texto_estado())
        return True
    if c.startswith("memoria evolutiva "):
        encontrados = memoria.buscar(texto[len("memoria evolutiva "):], limite=4)
        comun.msg("\n".join(f"({f['categoria']}) {f['titulo']}: {f['contenido'][:150]}" for f in encontrados)
                  if encontrados else "No encuentro nada parecido en mi memoria evolutiva.")
        return True
    if c.startswith("activa memoria "):
        comun.msg(memoria.activar(c[len("activa memoria "):].strip())[1].capitalize() + ".")
        return True
    if c in ("autoevaluate", "reporte de autoevaluacion", "autoevaluacion"):
        comun.msg(autoevaluacion.texto_reporte())
        return True

    # recuperación
    if c in ("punto de restauracion", "crea un punto de restauracion"):
        import os
        comun.msg("Punto de restauración creado: " + os.path.basename(recuperacion.crear_punto("manual")))
        return True
    if c in ("puntos de restauracion", "mis puntos de restauracion"):
        import os
        ps = recuperacion.puntos()
        comun.msg("\n".join(f"{i}) {os.path.basename(p)}" for i, p in enumerate(ps, 1)) if ps else "No tengo puntos todavía.")
        return True
    if c.startswith(("restaura el punto", "restaurar el punto")) and _n(c) is not None:
        ps = recuperacion.puntos()
        if not 1 <= _n(c) <= len(ps):
            comun.msg("No existe ese punto; di «puntos de restauración».")
        else:
            comun.msg(recuperacion.restaurar_punto(ps[_n(c) - 1])[1].capitalize() + ".")
        return True
    if c in ("revisa mis modulos", "revisa mis modulos danados"):
        reparados, sin = recuperacion.reparar_modulos()
        comun.msg(f"Módulos reparados: {len(reparados)}. Dañados sin remedio: {len(sin)}."
                  + ("" if not sin else " " + ", ".join(sin[:4])))
        return True

    # iniciativa
    if c in ("proactivo encendido", "modo proactivo encendido", "proactivo apagado", "modo proactivo apagado"):
        encendido = "encendido" in c
        base.fijar_config("proactivo", encendido)
        comun.msg("Modo proactivo " + ("encendido: cuando no uses el PC haré revisiones no destructivas y te cuento."
                                       if encendido else "apagado."))
        return True
    return False
