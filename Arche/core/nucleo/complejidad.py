"""
complejidad.py
--------------
Ubicacion: Arche/core/nucleo/complejidad.py

QUÉ TAN DIFÍCIL ES UN PEDIDO, y con eso decidir quién lo contesta. La idea (medir la complejidad de la
consulta para elegir modelo y presupuesto de palabras) viene de OpenJarvis (Stanford, Apache-2.0); esta
versión está escrita aparte, con patrones en español e inglés.

    analizar(texto)   -> Complejidad(puntaje 0-1, nivel, tokens sugeridos, señales)
    es_simple(texto)  -> True si es trivial o simple (un saludo, un dato, una frase corta)

MODO AHORRO (apagado por defecto): cuando está encendido y la nube está disponible, lo SIMPLE lo contesta
primero el modelo local (Ollama) y la nube se guarda para lo difícil (código, razonamiento, varios pasos).
Si el modelo local no responde, se usa la nube como siempre. Así se gasta menos del cupo gratis de Groq.

Comandos:  modo ahorro encendido / apagado · modo ahorro · mide la complejidad de: <texto>

Este archivo es parte del núcleo protegido: Arché no lo puede modificar sola.
"""

import re
import unicodedata
from dataclasses import dataclass, field

TOKENS_POR_NIVEL = {"trivial": 300, "simple": 600, "moderado": 1200, "complejo": 2500, "muy complejo": 4000}
MAX_LARGO_SIMPLE = 400


def _plano(texto):
    t = unicodedata.normalize("NFD", str(texto or "").lower())
    return "".join(c for c in t if unicodedata.category(c) != "Mn")


_CODIGO = re.compile(r"```|\bdef\s|\bclass\s|\bimport\s|\bfunction\b|=>|#include|\bcodigo\b|\bprograma\b|\bscript\b|"
                     r"\bfuncion\b|\bclase\b|\bpython\b|\bc\+\+|\bjavascript\b|\bhtml\b|\bsql\b|\btraceback\b|\bbug\b|"
                     r"\balgoritmo\b|\bcompila\b|\barduino\b")
_MATEMATICA = re.compile(r"\bintegral\b|\bderivada\b|\blimite\b|\becuacion\b|\bmatriz\b|\bteorema\b|\bprobabilidad\b|"
                         r"\bdemuestra\b|\bsumatoria\b|\bcombinatoria\b|\bconjuntos?\b|\bresuelve\b|\bcalcula\b|"
                         r"\bsolve\b|\bproof\b|\bequation\b")
_RAZONAMIENTO = re.compile(r"\bexplica\b|\banaliza\b|\bcompara\b|\bpor que\b|\bpaso a paso\b|\brazona\b|\bpiensa\b|"
                           r"\bevalua\b|\bventajas\b|\bdesventajas\b|\bpros y contras\b|\bdiferencia entre\b|"
                           r"\bjustifica\b|\bargumenta\b|\bexplain\b|\banalyze\b|\bcompare\b|\bwhy\b|\btrade-?offs?\b")
_VARIOS_PASOS = re.compile(r"\bpaso \d|^\s*\d+[.)]\s|\bademas\b|\by tambien\b|\by luego\b|\bdespues de eso\b|"
                           r"\bprimero\b.{0,200}\b(?:luego|despues|segundo|finalmente)\b|\bstep \d", re.S | re.M)
_CREAR = re.compile(r"\b(?:escribe|redacta|disena|crea|genera|inventa|compon|write|draft|design)\b.{0,60}"
                    r"\b(?:ensayo|historia|cuento|articulo|informe|poema|programa|script|carta|resumen|reporte|"
                    r"essay|story|article|report|poem)\b", re.S)


@dataclass(frozen=True)
class Complejidad:
    puntaje: float
    nivel: str
    tokens: int
    senales: dict = field(default_factory=dict)


def analizar(texto):
    """Puntaje de 0 (trivial) a 1 (muy complejo), con el nivel y cuántos tokens de respuesta conviene dar."""
    original = str(texto or "")
    t = _plano(original)
    senales, puntaje = {}, 0.0

    largo = len(original)
    f_largo = 0.0 if largo < 25 else 0.3 if largo < 120 else 0.6 if largo < 350 else 0.8 if largo < 900 else 1.0
    senales["largo"] = f_largo
    puntaje += 0.20 * f_largo

    codigo, mate = bool(_CODIGO.search(t)), bool(_MATEMATICA.search(t))
    f_dom = 1.0 if (codigo and mate) else 0.8 if mate else 0.7 if codigo else 0.0
    senales.update(dominio=f_dom, codigo=codigo, matematica=mate)
    puntaje += 0.25 * f_dom

    razona, pasos = bool(_RAZONAMIENTO.search(t)), bool(_VARIOS_PASOS.search(t))
    f_raz = 1.0 if (razona and pasos) else 0.8 if (pasos or razona) else 0.0
    senales.update(razonamiento=f_raz, razona=razona, varios_pasos=pasos)
    puntaje += 0.30 * f_raz

    partes = t.count("?") + len(re.findall(r"^\s*(?:\d+[.)]|[-*])\s", original, re.M))
    f_partes = 0.0 if partes <= 1 else 0.5 if partes <= 3 else 1.0
    senales["partes"] = f_partes
    puntaje += 0.15 * f_partes

    crea = bool(_CREAR.search(t))
    senales["creativo"] = crea
    puntaje += 0.15 * (0.7 if crea else 0.0)

    puntaje = round(max(0.0, min(1.0, puntaje)), 3)
    nivel = ("trivial" if puntaje < 0.15 else "simple" if puntaje < 0.30 else "moderado" if puntaje < 0.55
             else "complejo" if puntaje < 0.80 else "muy complejo")
    return Complejidad(puntaje, nivel, TOKENS_POR_NIVEL[nivel], senales)


def es_simple(texto):
    """True si lo puede contestar bien un modelo chico: trivial o simple, corto, sin código, matemática ni razonamiento."""
    if len(str(texto or "")) > MAX_LARGO_SIMPLE:
        return False
    r = analizar(texto)
    return (r.nivel in ("trivial", "simple") and not r.senales["codigo"] and not r.senales["matematica"]
            and not r.senales["razona"] and not r.senales["varios_pasos"])


# ------------------------------------------------------------------
# Comandos
# ------------------------------------------------------------------

_R_MEDIR = re.compile(r"^\s*(?:mide\s+la\s+complejidad\s+de|que\s+tan\s+(?:dificil|complejo)\s+es)\s*:?\s+(.+)$",
                      re.I | re.S)


def modo_ahorro_activo():
    from core.nucleo import comun
    return bool(comun.config("modo_ahorro"))


def manejar(comando):
    from core.nucleo import comun
    texto = (comando or "").strip()
    c = comun.norm(texto)
    if c in ("modo ahorro encendido", "modo ahorro activado", "activa el modo ahorro", "enciende el modo ahorro",
             "ahorra nube", "ahorrar nube"):
        comun.fijar_config("modo_ahorro", True)
        comun.msg("Modo ahorro encendido: lo simple lo contesto con el modelo local y dejo la nube para lo difícil.")
        return True
    if c in ("modo ahorro apagado", "modo ahorro desactivado", "apaga el modo ahorro", "desactiva el modo ahorro"):
        comun.fijar_config("modo_ahorro", False)
        comun.msg("Modo ahorro apagado: vuelvo a usar la nube primero, como antes.")
        return True
    if c in ("modo ahorro", "estado del modo ahorro"):
        comun.msg("El modo ahorro está " + ("encendido" if modo_ahorro_activo() else "apagado") +
                  ". Di «modo ahorro encendido» o «modo ahorro apagado».")
        return True
    m = _R_MEDIR.match(texto)
    if m:
        r = analizar(m.group(1))
        comun.msg(f"Complejidad {r.puntaje} ({r.nivel}); le daría unos {r.tokens} tokens de respuesta. "
                  f"{'Lo contestaría el modelo local en modo ahorro.' if es_simple(m.group(1)) else 'Eso va a la nube.'}",
                  voz=False)
        return True
    return False
