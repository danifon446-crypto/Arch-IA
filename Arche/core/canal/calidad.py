"""Control de calidad: cada fallo que ya pasó (o que puede pasar) tiene aquí una revisión automática.

`revisar(g, tema)` devuelve los problemas del guion y de las escenas en español, con el código del fallo entre corchetes (ver FALLOS.md).
guion.validar los usa: si hay alguno, Arché rehace SOLO lo que falló (texto o escenas) antes de gastar tiempo montando el video.
`informe(g, tema)` deja el resultado en la carpeta del video (calidad.md) para que veas qué se comprobó y qué quedó pendiente.
"""
import re

from . import config
from .util import normalizar

PARO = set("como funciona funcionan sirve sirven para que cual cuales cuando donde porque explica explican hacer hace hacen puede pueden "
           "tiene tienen entre sobre desde hasta esta este estos estas esto algo cada todo todos todas basado basada usando mediante "
           "chip puerta compuerta logica logico del las los una uno unos unas con sin por".split())
RX_DEF = re.compile(r"\b(es|son|significa|se llama|se define|consiste|sirve para|se trata de|tiene|tienen|combina|contiene|trae|usa|utiliza|permite|mide|está formad[oa]|se compone)\b", re.I)
RX_CATALOGO = re.compile(r"\b\d+(?:[.,]\d+)?\s?(?:mA|µA|uA|V|voltios?|ns|ms|MHz|GHz|kHz|°C|grados|mW|W|vatios?)\b")
RX_PIDE_DATOS = re.compile(r"volt|corriente|consumo|temperatura|velocidad|frecuencia|potencia|precio|costo|cuesta|especificaci|rango|capacidad|autonom", re.I)
ICONOS_VACIOS = {"reloj", "lupa", "laptop", "bateria", "corazon", "ojo", "persona", "casa", "chat", "calendario", "wifi", "escudo", "candado"}


_STOP3 = set("una uno los las que con por del sus mas muy son hay ese esa eso nos les por sin sea ser fue era han has the for yes tan ver dos tres".split())


def _t5(s):
    """Raíces de 5 letras de las palabras de 4+ letras y de las siglas de 3 (AND, USB, LED…)."""
    return {w[:5] for w in re.split(r"[^a-z0-9]+", normalizar(str(s))) if len(w) >= 4 or (len(w) == 3 and w not in _STOP3)}


def _conceptos(tema):
    """Palabras que identifican DE QUÉ trata el tema (sin muletillas)."""
    return {w[:5] for w in re.split(r"[^a-z0-9]+", normalizar(tema)) if (len(w) >= 4 or (len(w) == 3 and w not in _STOP3)) and w not in PARO}


def _frases(t):
    return [x for x in re.split(r"(?<=[.!?…])\s+", str(t).strip()) if x]


def _textos_escena(e):
    v = []
    for k in ("titulo", "objeto", "escena", "detalle", "busqueda", "pregunta", "frase"):
        if e.get(k):
            v.append(str(e[k]))
    for k in ("etiquetas", "items"):
        for it in e.get(k) or []:
            v.append(str(it.get("texto", it.get("v", "")) if isinstance(it, dict) else it))
    return " ".join(v)


def revisar(g, tema, tutorial=False):
    """[(código, mensaje)]: vacío = todo en orden."""
    p = []
    if not tema or not isinstance(g, dict):
        return p
    gan, dat, usa = (str(g.get(k, "")) for k in ("gancho", "dato", "usalo"))
    hablado = " ".join((gan, dat, usa))
    con = _conceptos(tema)
    if not tutorial and con:
        # F20 el gancho debe nombrar de qué trata el video (en sus dos primeras frases)
        letras = {x for x in con if not x.isdigit()} or con            # un número de modelo (7408) solo no basta: debe nombrarse el concepto
        if not (_t5(" ".join(_frases(gan)[:2])) & letras):
            p.append(("F20", "el gancho no nombra de qué trata el video: en sus dos primeras frases di el concepto del tema (%s) con palabras de todos los días" % tema[:50]))
        # F21 definición: quien no sabe nada debe oír QUÉ ES antes del mecanismo
        ini = " ".join(_frases(dat)[:2]) + " " + " ".join(_frases(gan)[:2])
        if not (RX_DEF.search(ini) and (_t5(ini) & letras)):
            p.append(("F21", "falta la definición: en las dos primeras frases del dato di QUÉ ES el concepto (como «X es …», en palabras de todos los días) antes de explicar cómo funciona"))
    # F22 datos de catálogo que nadie pidió
    if len(RX_CATALOGO.findall(hablado)) >= 3 and not RX_PIDE_DATOS.search(tema):
        p.append(("F22", "el texto recita medidas de hoja técnica (voltajes, corrientes, tiempos, temperaturas) que el tema no pide: explica el principio con un caso mínimo"))
    # F23 el quiz debe tratar de lo que el video enseña
    q = g.get("quiz")
    if isinstance(q, dict) and q.get("pregunta"):
        if len(_t5(q["pregunta"]) & (_t5(dat + " " + gan) | con)) < 1 or (RX_CATALOGO.search(q["pregunta"]) and not RX_PIDE_DATOS.search(tema)):
            p.append(("F23", "el quiz pregunta algo que el video no explica o un dato de catálogo: pregunta por el concepto principal que enseña el dato"))
    esc = [e for e in (g.get("escenas") or []) if isinstance(e, dict)]
    from . import logica
    if logica.detectar(tema):                         # las escenas de compuertas y chips las arma logica.py con datos exactos
        esc = []
    campo = con | _t5(hablado) | _t5(" ".join(str(a.get("texto", "")) for a in (g.get("afirmaciones") or []) if isinstance(a, dict)))
    vistos = {}
    for i, e in enumerate(esc):
        tipo, sec = e.get("tipo"), e.get("sec")
        txt = _textos_escena(e)
        # F30 escena sin relación con el tema ni con lo que se dice
        if tipo not in ("icono", "alerta", "resultado") and txt.strip() and not (_t5(txt) & campo):
            p.append(("F30", "la escena %d («%s») no tiene que ver con el tema ni con lo que se dice: cámbiala por algo que muestre lo que dice la frase" % (i + 1, (e.get("titulo") or e.get("objeto") or tipo or "")[:30])))
        # F31 icono suelto en el dato o el úsalo
        if tipo == "icono" and sec in ("dato", "usalo") and (e.get("icono") in ICONOS_VACIOS or not (_t5(txt) & campo)):
            p.append(("F31", "la escena %d es un icono de relleno («%s»): usa «esquema», «ilustracion» o «foto» de lo que dice la frase" % (i + 1, e.get("icono", ""))))
        # F32 escena repetida
        clave = (tipo, normalizar(e.get("objeto") or e.get("titulo") or e.get("busqueda") or ""), e.get("vista", ""))
        if clave[1] and tipo in ("foto", "ilustracion", "esquema", "flujo", "hub", "anatomia"):
            vistos[clave] = vistos.get(clave, 0) + 1
            if vistos[clave] == 2:
                p.append(("F32", "la escena %d repite otra («%s»): muestra una parte o un momento distinto" % (i + 1, clave[1][:30])))
    return p


CODIGOS = {
    "F20": "el gancho nombra de qué trata el video", "F21": "se define el concepto antes de explicarlo", "F22": "sin datos de catálogo que nadie pidió",
    "F23": "el quiz trata de lo que se enseña", "F30": "cada escena tiene que ver con el tema y con la frase", "F31": "sin iconos de relleno en el dato y el úsalo",
    "F32": "sin escenas repetidas",
}


def informe(g, tema, tutorial=False, duracion=None):
    """Texto markdown con lo comprobado (✔) y lo que quedó pendiente (✘)."""
    pend = revisar(g, tema, tutorial)
    malos = {c for c, _ in pend}
    from . import guion as _G
    n = sum(len(re.findall(r"\w+", str(g.get(k, "")))) for k in ("gancho", "dato", "usalo")) + (_G.palabras_quiz(g) if isinstance(g.get("quiz"), dict) else 0)
    lineas = ["## Control de calidad", ""]
    for c, t in CODIGOS.items():
        lineas.append("- %s %s — %s" % ("✘" if c in malos else "✔", c, t))
    dur = duracion or (n + 18) * 0.43 + (1.5 if g.get("alerta") else 0)       # medido: ~0,43 s por palabra hablada
    lineas.append("- %s F01 — duración %s%.0f s (objetivo 44 a 57 s)" % ("✔" if 43 <= dur <= 58 else "✘", "" if duracion else "estimada ", dur))
    if pend:
        lineas += ["", "**Pendiente (revísalo antes de publicar):**"] + ["- [%s] %s" % (c, t) for c, t in pend]
    return "\n".join(lineas) + "\n"
