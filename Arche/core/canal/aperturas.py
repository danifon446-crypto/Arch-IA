"""Catálogo de formas de ABRIR un video y su rotación.

Reglas: dos videos seguidos no comparten forma ni palabras de arranque; solo la apertura «alerta» usa la alerta a
pantalla completa y solo «alerta» y «mito» llevan el quiz de la mitad. Todas deben ser honestas: lo que se promete
al inicio se cumple en el video y sale de las fuentes.
"""
import random

from . import config
from .util import normalizar

# clave: (nombre, instrucción para el guionista, alerta_en_pantalla, quiz, segundos_de_silencio_inicial)
FORMAS = {
    "alerta": ("Alerta", "Abre con una alerta honesta sobre un riesgo real que respaldan las fuentes («Cuidado: …»). La alerta sale en pantalla "
               "completa y la primera frase dice lo mismo. La segunda promete cómo comprobarlo.", True, True, 0.0),
    "mito": ("Mito contra realidad", "Abre contradiciendo algo que casi todos creen («Ese … no hace lo que crees.»). La segunda frase promete la "
             "realidad con plazo («En 30 segundos sabrás cuál es.»).", False, True, 0.0),
    "cifra": ("Cifra que sorprende", "Abre con UNA cifra concreta de las fuentes y lo que significa para la persona («118 minutos: eso es "
             "lo que …»). La primera escena es la cifra enorme.", False, False, 0.0),
    "persona": ("Escena de una persona", "Abre con una persona de nombre de pila en un problema cotidiano («Ana abre su recibo y no entiende un "
               "cobro.»). La primera escena es una viñeta de esa persona; la regla llega después.", False, False, 0.0),
    "por_dentro": ("Por dentro", "SOLO si el tema es un objeto o aparato: abre mostrando por dentro de golpe («Esto es lo que hay dentro de …»). "
                  "La primera escena es la ilustración en vista de corte.", False, False, 0.0),
    "reto": ("Reto honesto", "Abre con un reto que se puede cumplir al final del video («¿Puedes nombrar …? Al final lo comprobamos.»). Nada de "
            "apuestas falsas: el reto se resuelve en el video.", False, False, 0.0),
    "pregunta": ("Pregunta al espectador", "Abre retando a quien mira con una pregunta directa sobre el tema («¿Sabrías explicar cómo funciona …?», "
                 "«¿Y si te pregunto cómo …?») y la segunda frase dice «Déjame te explico» o algo parecido, con plazo. La pregunta NO es retórica "
                 "vacía: el video la responde.", False, False, 0.0),
    "nadie_sabe": ("Dato que casi nadie sabe", "Abre con un dato concreto y verificable poco conocido («Esto casi nadie lo sabe: …»). Evita "
                  "«casi nadie» si la fuente no lo sostiene; mejor «pocos revisan».", False, False, 0.0),
    "resultado": ("Empezar por el resultado", "Abre diciendo ya el resultado útil («Al terminar sabrás … sin tecnicismos.») y luego lo construye "
                  "paso a paso.", False, False, 0.0),
    "silencio": ("Imagen impactante sin voz", "Abre con 1 segundo de imagen fuerte sin voz (el sistema deja ese silencio); la voz entra con una "
                "frase corta que explica lo que se ve.", False, False, 1.0),
    "simple": ("Directo", "Abre sencillo y directo, sin fórmula: nombra el tema y lo que van a entender («Hoy: cómo funciona …. Mira.»).",
              False, False, 0.0),
}
CLAVES = list(FORMAS)
OBJETOS_ONLY = {"por_dentro"}


def info(clave):
    return FORMAS.get(clave) or FORMAS["simple"]


def lleva_alerta(clave):
    return info(clave)[2]


def lleva_quiz(clave):
    return info(clave)[3]


def silencio_inicial(clave):
    return info(clave)[4]


def inicio_de(texto, n=2):
    return " ".join(normalizar(texto).split()[:n])


def elegir(hist, semilla=None, es_objeto=False):
    """Una forma que no se haya usado en los últimos 3 videos (y sin «por_dentro» si el tema no es un objeto)."""
    rnd = random.Random(semilla)
    recientes = [v.get("tipo_gancho") for v in hist.get("videos", [])][-5:]
    libres = [c for c in CLAVES if c not in recientes and (es_objeto or c not in OBJETOS_ONLY)]
    return rnd.choice(libres or [c for c in CLAVES if c not in OBJETOS_ONLY])


def inicios_recientes(hist, n=6):
    return [v.get("inicio") for v in hist.get("videos", []) if v.get("inicio")][-n:]


def bloque_prompt(clave, recientes):
    nom, ins, *_ = info(clave)
    t = "FORMA DE ABRIR (obligatoria): %s. %s\n" % (nom, ins)
    if recientes:
        t += "NO empieces con estas palabras (ya usadas en videos recientes): %s.\n" % "; ".join(recientes)
    return t
