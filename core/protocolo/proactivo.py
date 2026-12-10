"""
proactivo.py
------------
Ubicacion: Arche/core/protocolo/proactivo.py

INICIATIVA (prompt v4, sección 12): solo si TÚ lo enciendes («proactivo encendido»). Entonces, cuando no estás
usando el PC, hace revisiones NO destructivas y te cuenta; no cambia nada del sistema, no instala, no publica.

  * un punto de restauración por día
  * se mira a sí misma (autoevaluación) y te avisa de lo que merece mejora, con su razón
  * te recuerda objetivos bloqueados y propuestas sin aprobar
  * borra experimentos viejos del laboratorio (solo su propia carpeta)
Cada cosa se avisa como máximo una vez al día. Lo llama el reloj del núcleo cada minuto; aquí se frena sola.
"""

import time

from core.nucleo import comun
from core.protocolo import autoevaluacion, base, capacidades, laboratorio, objetivos, recuperacion

ARCH = base.ruta("proactivo.json")
CADA_SEGUNDOS = 3 * 3600
MINUTOS_INACTIVO = 10


def _estado():
    return comun.cargar(ARCH, {})


def revisar(forzar=False):
    """Devuelve la lista de cosas que hizo o avisó (vacía si no tocaba o no está encendido)."""
    if not forzar:
        if not base.config("proactivo"):
            return []
        e = _estado()
        if time.time() - e.get("ultima", 0) < CADA_SEGUNDOS:
            return []
        try:
            from core.nucleo import ritmo
            if ritmo.minutos_inactivo() < MINUTOS_INACTIVO:
                return []
        except Exception:
            return []
    e = _estado()
    hoy = comun.hoy()
    hecho = []
    if e.get("punto") != hoy:
        recuperacion.crear_punto("diario")
        e["punto"] = hoy
        hecho.append("hice mi punto de restauración del día")
    if e.get("aviso") != hoy:
        avisos = []
        for d in autoevaluacion.deficiencias():
            avisos.append(d["detalle"])
        bloqueos = objetivos.bloqueos()
        if bloqueos:
            avisos.append(f"{len(bloqueos)} paso(s) de mis objetivos están bloqueados (di «mis objetivos»)")
        sin_aprobar = capacidades.propuestas(("pendiente",))
        if sin_aprobar:
            avisos.append(f"tengo {len(sin_aprobar)} habilidad(es) nueva(s) esperando tu aprobación (di «ver propuestas»)")
        if avisos:
            comun.informe("Revisando por mi cuenta encontré: " + "; ".join(avisos) + ".", origen="protocolo")
            hecho.append("te avisé de: " + "; ".join(avisos))
        e["aviso"] = hoy
    borrados = laboratorio.limpiar_antiguos()
    if borrados:
        hecho.append(f"borré {borrados} experimento(s) viejo(s) del laboratorio")
    e["ultima"] = time.time()
    comun.guardar(ARCH, e)
    if hecho:
        base.bitacora("proactivo", hecho=hecho)
    return hecho
