"""
prompt.py
---------
Ubicacion: Arche/core/protocolo/prompt.py

El PROMPT v4 de Arché (core/protocolo/prompt_arche_v4.md, tu texto tal cual) y cómo se usa.

IMPORTANTE: este prompt se usa SOLO en el camino del protocolo (planear, escribir código, resumir), donde
el programa de verdad ejecuta, prueba y verifica. NO se mete en la charla normal de la nube
(core/IA/cerebro.py), porque ahí la regla es «la nube solo conversa, no finge haber hecho cosas».

  sistema()            el prompt completo si hay nube; una versión compacta si solo hay Ollama (un modelo
                       chico no aguanta 3 mil palabras de instrucciones). Siempre con el inventario real
                       al final (sección 5 del prompt: «al inicio se te inyecta un inventario real»).
  parsear(texto)       saca las etiquetas <analisis>, <plan>, <accion>, <codigo_nuevo>, <verificacion>,
                       <respuesta> y <pensamiento> de lo que respondió el modelo.
  solo_respuesta(t)    lo que se puede leer en voz alta (sin etiquetas ni código).
"""

import os
import re

from core.nucleo import comun

AQUI = os.path.dirname(os.path.abspath(__file__))
ARCH_COMPLETO = os.path.join(AQUI, "prompt_arche_v4.md")
ARCH_COMPACTO = os.path.join(AQUI, "prompt_arche_v4_compacto.md")

ETIQUETAS = ("pensamiento", "analisis", "plan", "accion", "codigo_nuevo", "verificacion", "respuesta")


def _leer(ruta):
    try:
        with open(ruta, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def completo():
    return _leer(ARCH_COMPLETO)


def compacto():
    return _leer(ARCH_COMPACTO)


def sistema(con_inventario=True, forzar=None):
    """forzar: 'completo' | 'compacto' | None (elige según haya nube o no)."""
    modo = forzar or ("completo" if comun.nube_lista() else "compacto")
    texto = (completo() if modo == "completo" else compacto()) or compacto() or completo()
    if con_inventario:
        try:
            from core.protocolo import inventario
            texto += "\n\nINVENTARIO ACTUAL (real, medido ahora):\n" + inventario.texto()
        except Exception:
            texto += "\n\nINVENTARIO ACTUAL: no disponible; inspecciona el entorno antes de actuar."
    return texto


def parsear(texto):
    """{etiqueta: contenido} con lo que haya. Tolera la etiqueta final sin cerrar (respuesta cortada)."""
    salida = {}
    t = texto or ""
    for etiqueta in ETIQUETAS:
        partes = re.findall(rf"<{etiqueta}\b[^>]*>(.*?)</{etiqueta}>", t, re.S | re.I)
        if not partes:
            m = re.search(rf"<{etiqueta}\b[^>]*>(.*)$", t, re.S | re.I)
            partes = [m.group(1)] if m else []
        if partes:
            salida[etiqueta] = "\n".join(p.strip() for p in partes if p.strip())
    return salida


def solo_respuesta(texto):
    """Lo que se puede decir en voz alta: la <respuesta> si hay etiquetas; si no, el texto sin <pensamiento>."""
    t = texto or ""
    partes = parsear(t)
    if "respuesta" in partes:
        return partes["respuesta"]
    t = re.sub(r"<pensamiento\b[^>]*>.*?</pensamiento>", "", t, flags=re.S | re.I)
    t = re.sub(r"</?(?:analisis|plan|accion|codigo_nuevo|verificacion|respuesta|pensamiento)\b[^>]*>", "", t, flags=re.I)
    return t.strip()


def mostrar(secciones, respuesta, razonamiento=True):
    """Imprime las secciones (sin ángulos, en texto plano) y dice en voz alta SOLO la respuesta."""
    nombres = {"analisis": "Análisis", "plan": "Plan", "accion": "Acción", "verificacion": "Verificación"}
    if razonamiento:
        for clave, titulo in nombres.items():
            if secciones.get(clave):
                comun.msg(f"{titulo}: {secciones[clave]}", voz=False)
    comun.msg(respuesta, voz=True)
