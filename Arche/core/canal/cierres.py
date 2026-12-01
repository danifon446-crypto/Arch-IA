"""Cierres: siempre invitan a comentar otro tema, pero nunca suenan igual dos veces seguidas."""
import json
import random
import re

from . import config
from .util import leer_json, escribir_json, contar_palabras

BANCO = [
    "¿Qué otro tema te gustaría entender de una vez por todas? Escríbelo en los comentarios y lo traigo en el próximo.",
    "Déjame en los comentarios el trámite, la cifra o la duda que nadie te ha explicado bien.",
    "Si algo de esto te sorprendió, cuéntame en los comentarios qué otro tema quieres que desarme.",
    "Tu turno: ¿sobre qué te gustaría un video igual de claro? Escríbelo en los comentarios.",
    "Mándame en los comentarios el próximo tema. Los que más se repitan, los convierto en video.",
    "¿Qué dato te gustaría que alguien por fin te explicara? Te leo en los comentarios.",
    "Ahora dime tú, en los comentarios: ¿qué cosa usas todos los días y no entiendes del todo?",
    "Cuéntame en los comentarios qué tema sigue, y busco la fuente para explicarlo simple.",
    "Escribe en los comentarios el tema que quieres que explique sin tecnicismos, y lo busco.",
    "¿Hay algo que firmaste, pagaste o aceptaste sin entender? Cuéntamelo en los comentarios.",
    "Pregunta abierta: ¿qué otro tema quieres que expliquemos aquí? Respóndeme en los comentarios.",
    "Cuéntame en los comentarios qué otro tema te da curiosidad, y el próximo puede ser el tuyo.",
    "Si conoces a alguien que necesita saber esto, compártelo, y dime en los comentarios qué tema falta.",
    "Los temas de esta serie salen de lo que ustedes preguntan. Deja el tuyo en los comentarios.",
    "¿Qué otro dato útil quieres que traiga? Escríbelo en los comentarios y lo investigo con su fuente.",
    "Dime en los comentarios cuál es esa duda cotidiana que siempre dejas para después.",
    "El próximo video lo elijo entre tus comentarios. ¿Qué tema quieres que explique?",
    "Gracias por quedarte hasta aquí. Cuéntame en los comentarios qué otro tema te gustaría ver.",
    "Un último paso: dime en los comentarios qué otro tema quieres entender sin letra pequeña.",
    "¿Qué otra cosa te gustaría que te explicaran en menos de un minuto? Los comentarios son tuyos.",
    "Si te quedó una duda, o quieres otro tema, escríbela en los comentarios.",
    "Cada tema de esta serie nace de una pregunta como la tuya. Déjala en los comentarios.",
    "¿Cuál será el siguiente? Tú decides: escribe tu tema en los comentarios.",
    "Dime en los comentarios qué te gustaría saber antes de aprenderlo a la mala.",
    "Cuéntame en los comentarios qué otro tema sufres a diario sin entenderlo, y lo explicamos con fuentes.",
    "Abre los comentarios y cuéntame qué otro tema necesitas ver aquí.",
    "Si hay un tema que te da pereza entender, escríbelo en los comentarios. Ese es el que me interesa.",
    "Tu pregunta de hoy puede ser el video de mañana. Déjala en los comentarios.",
    "Dime en los comentarios qué otro tema quieres que explique, y lo hacemos simple.",
    "¿Qué se te viene a la mente cuando piensas en cosas que nadie explica bien? Cuéntamelo en los comentarios.",
]


def _extra():
    return [c for c in leer_json(config.CIERRES_EXTRA, []) if isinstance(c, str)]


def todos():
    return BANCO + _extra()


def valido(frase):
    f = (frase or "").strip()
    return (6 <= contar_palabras(f) <= 28 and "coment" in f.lower()
            and not re.search(r"https?://|www\.|#|@", f))


def elegir(usados, semilla=None):
    """usados = lista de frases ya usadas (la más reciente al final). Devuelve una que no esté en las últimas N."""
    rnd = random.Random(semilla)
    recientes = set(usados[-config.HISTORIAL_CIERRES:])
    libres = [c for c in todos() if c not in recientes]
    if libres:
        return rnd.choice(libres)
    # todas usadas: la menos reciente
    orden = {c: i for i, c in enumerate(usados)}
    return min(todos(), key=lambda c: orden.get(c, -1))


def agregar_extra(frases):
    nuevas = [f.strip() for f in frases if valido(f) and f.strip() not in todos()]
    if nuevas:
        escribir_json(config.CIERRES_EXTRA, _extra() + nuevas)
    return nuevas

# ---- Finales con formas distintas (el video debe dejar ganas de más) -------------------------------
FORMAS_CIERRE = {
    "adelanto": ("Adelanto del próximo", "En el próximo video: {t1}. Sigue el canal para no perdértelo."),
    "pregunta_abierta": ("Pregunta que responde el siguiente", "Queda una pregunta en el aire, y el siguiente video la responde: {t1}."),
    "reto": ("Mini reto", "Mini reto: antes de que acabe el día, pon esto en práctica y compruébalo tú mismo. Después, cuéntame qué encontraste."),
    "votacion": ("Votación", "Tú eliges el próximo: A, {t1}. B, {t2}. O C, {t3}. Vota con tu letra en los comentarios."),
    "cotidiana": ("Pregunta cotidiana", "¿Te ha pasado algo parecido? Cuéntame tu caso en los comentarios; me sirve para el próximo video."),
    "limpio": ("Cierre limpio", "{resumen}"),
    "comentar": ("Invitar a comentar", None),          # usa las frases de BANCO
}
ORDEN_CIERRE = list(FORMAS_CIERRE)


def _t(s, n=60):
    s = " ".join((s or "").split())
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0]


def elegir_forma(hist, semilla=None, temas_siguientes=(), resumen=""):
    """Devuelve (texto, forma, temas_citados). No repite la forma de los 3 últimos videos ni una frase de los últimos 20."""
    rnd = random.Random(semilla)
    recientes = [v.get("forma_cierre") for v in hist.get("videos", [])][-3:]
    ok = []
    for f in ORDEN_CIERRE:
        if f in recientes:
            continue
        if f in ("adelanto", "pregunta_abierta") and not temas_siguientes:
            continue
        if f == "votacion" and len(temas_siguientes) < 3:
            continue
        if f == "limpio" and not resumen:
            continue
        ok.append(f)
    forma = rnd.choice(ok or ["comentar"])
    if forma == "comentar":
        return elegir(hist.get("cierres", []), semilla), forma, []
    plantilla = FORMAS_CIERRE[forma][1]
    ts = [_t(x) for x in temas_siguientes] + ["", "", ""]
    texto = plantilla.format(t1=ts[0], t2=ts[1], t3=ts[2], resumen=resumen.strip())
    citados = [t for t in ts[:3 if forma == "votacion" else 1] if t] if forma != "reto" and forma != "cotidiana" and forma != "limpio" else []
    return texto, forma, citados
