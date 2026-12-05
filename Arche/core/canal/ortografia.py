"""Corrector de ortografía del guion: tildes olvidadas y erratas, antes de que lleguen al video.

1) Diccionario local de palabras que casi siempre salen sin tilde (rápido y seguro).
2) Una pasada con Groq sobre todos los textos que se ven en pantalla; solo se acepta un cambio si es pequeño
   (misma cantidad de palabras y casi la misma frase): corrige tildes y erratas, no reescribe.
"""
import difflib
import re

SIN_TILDE = {
    "especifico": "específico", "especifica": "específica", "especificos": "específicos", "especificas": "específicas",
    "tambien": "también", "facil": "fácil", "faciles": "fáciles", "util": "útil", "utiles": "útiles", "rapido": "rápido",
    "rapida": "rápida", "basico": "básico", "basica": "básica", "basicos": "básicos", "unico": "único", "unica": "única",
    "practico": "práctico", "practica": "práctica", "electrico": "eléctrico", "electrica": "eléctrica", "electricos": "eléctricos",
    "electronico": "electrónico", "electronica": "electrónica", "automatico": "automático", "automatica": "automática",
    "dinamico": "dinámico", "dinamica": "dinámica", "magnetico": "magnético", "mecanico": "mecánico", "mecanica": "mecánica",
    "numero": "número", "numeros": "números", "metodo": "método", "energia": "energía", "tecnologia": "tecnología",
    "informacion": "información", "conexion": "conexión", "direccion": "dirección", "posicion": "posición", "funcion": "función",
    "funciones": "funciones", "accion": "acción", "reaccion": "reacción", "senal": "señal", "senales": "señales",
    "diseno": "diseño", "codigo": "código", "pagina": "página", "paginas": "páginas", "camara": "cámara", "maquina": "máquina",
    "maquinas": "máquinas", "grafico": "gráfico", "ultimo": "último", "ultima": "última", "proximo": "próximo", "proxima": "próxima",
    "despues": "después", "ademas": "además", "segun": "según", "asi": "así", "aqui": "aquí", "alli": "allí", "ahi": "ahí",
    "pais": "país", "paises": "países", "estan": "están", "tambien ": "también ", "ingles": "inglés", "frances": "francés",
    "algoritmo": "algoritmo", "tension": "tensión", "corriente": "corriente", "resistencia": "resistencia", "bateria": "batería",
    "baterias": "baterías", "telefono": "teléfono", "movil": "móvil", "sensor": "sensor", "electricidad": "electricidad",
    "precision": "precisión", "medicion": "medición", "mediciones": "mediciones", "continuidad": "continuidad", "analogico": "analógico",
    "digitales": "digitales", "estandar": "estándar", "pelicula": "película", "ciencia": "ciencia", "biologico": "biológico",
    "fisico": "físico", "fisica": "física", "quimico": "químico", "quimica": "química", "matematicas": "matemáticas",
    "historico": "histórico", "economico": "económico", "politica": "política", "publico": "público", "publica": "pública",
    "tramite": "trámite", "tramites": "trámites", "pagina web": "página web", "dia": "día", "dias": "días", "mas alla": "más allá",
    "cual": "cuál", "que tal": "qué tal", "limite": "límite", "limites": "límites", "valido": "válido", "invalido": "inválido",
    "rotacion": "rotación", "orientacion": "orientación", "inclinacion": "inclinación", "aceleracion": "aceleración",
    "navegacion": "navegación", "reparacion": "reparación", "instalacion": "instalación", "configuracion": "configuración",
    "ejecucion": "ejecución", "creacion": "creación", "opcion": "opción", "opciones": "opciones", "version": "versión",
    "comunicacion": "comunicación", "decision": "decisión", "decisiones": "decisiones", "vision": "visión", "razon": "razón",
    "corazon": "corazón", "cancion": "canción", "nacion": "nación", "estacion": "estación", "produccion": "producción",
}
# palabras ambiguas o que valen igual con o sin tilde: no se tocan
_NO_TOCAR = {"cual", "que tal", "mas alla", "dia", "limite", "valido", "numero", "especifico", "especifica"}
_NO_TOCAR -= {"numero", "especifico", "especifica", "dia"}      # estas sí: en estos videos casi nunca son verbos
SIN_TILDE = {k: v for k, v in SIN_TILDE.items() if k != v and " " not in k.strip() and k not in {"cual", "limite", "valido"}}
_RX = re.compile(r"\b(" + "|".join(sorted(map(re.escape, SIN_TILDE), key=len, reverse=True)) + r")\b", re.I)


def _caso(orig, nuevo):
    if orig.isupper() and len(orig) > 1:
        return nuevo.upper()
    if orig[:1].isupper():
        return nuevo[:1].upper() + nuevo[1:]
    return nuevo


def arreglar_texto(t):
    if not isinstance(t, str) or not t:
        return t
    return _RX.sub(lambda m: _caso(m.group(0), SIN_TILDE[m.group(0).lower()]), t)


_CAMPOS_TEXTO = ("titulo", "detalle", "texto", "leyenda", "rotulo", "frase", "sello", "nota", "pagina", "hook", "pregunta")
_NO_ARREGLAR = {"archivo", "url", "lineas", "tecla", "campos", "opciones", "botones", "busqueda", "objeto", "icono", "personaje", "etiquetas", "dibujo"}


def _recoger(obj, salida, clave=None, padre=None):
    """Lista de (contenedor, clave, texto) con todo lo visible o hablado."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k in _NO_ARREGLAR:
                continue
            if isinstance(v, str) and (k in _CAMPOS_TEXTO or k in ("gancho", "dato", "usalo", "explica", "resumen", "ancla", "ventana", "dialogo")):
                salida.append((obj, k, v))
            elif isinstance(v, (dict, list)):
                _recoger(v, salida, k, obj)
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            if isinstance(v, str) and clave in ("items", "opciones_quiz", "pasos"):
                salida.append((obj, i, v))
            elif isinstance(v, (dict, list)):
                _recoger(v, salida, clave, obj)


def corregir(g, usar_groq=True, progreso=None):
    """Corrige el guion en sitio y devuelve la lista de cambios [(antes, después)]."""
    cambios = []
    hojas = []
    for k in ("gancho", "dato", "usalo", "resumen"):
        if isinstance(g.get(k), str):
            hojas.append((g, k, g[k]))
    for k in ("pantalla", "alerta", "quiz", "escenas"):
        if isinstance(g.get(k), (dict, list)):
            _recoger(g[k], hojas, k)
    if isinstance(g.get("quiz"), dict):
        ops = g["quiz"].get("opciones")
        if isinstance(ops, list):
            hojas += [(ops, i, o) for i, o in enumerate(ops) if isinstance(o, str)]
    for cont, k, v in hojas:                                   # 1) diccionario
        n = arreglar_texto(v)
        if n != v:
            cont[k] = n
            cambios.append((v, n))
    if not usar_groq:
        return cambios
    try:                                                       # 2) Groq, solo cambios pequeños
        from . import groq
        if not groq.disponible() or groq.simulador:
            return cambios
        textos = []
        idx = []
        for j, (cont, k, v) in enumerate(hojas):
            v = cont[k]
            if k == "ancla" or len(v.split()) < 2:
                continue
            textos.append(v)
            idx.append(j)
        textos = textos[:60]
        r = groq.pedir_json('Eres corrector de ortografía del español. Responde SOLO JSON {"t":["..."]} con la misma cantidad de textos, en el mismo orden.',
                            "Corrige SOLO ortografía, tildes y erratas de cada texto. No cambies palabras, no reescribas, no cambies cifras ni nombres propios, "
                            "no añadas ni quites palabras. Si está bien, devuélvelo igual.\n" + __import__("json").dumps({"t": textos}, ensure_ascii=False),
                            0.0, 1800)
        nuevos = r.get("t") if isinstance(r, dict) else None
        if isinstance(nuevos, list) and len(nuevos) == len(textos):
            for j, antes, ahora in zip(idx, textos, nuevos):
                if not isinstance(ahora, str) or ahora == antes:
                    continue
                if len(ahora.split()) != len(antes.split()):
                    continue
                if difflib.SequenceMatcher(None, antes, ahora).ratio() < 0.85:
                    continue
                cont, k, _ = hojas[j]
                cont[k] = ahora
                cambios.append((antes, ahora))
    except Exception as e:
        if progreso:
            progreso("(corrector de ortografía con Groq no disponible: %s)" % str(e)[:60])
    return cambios
