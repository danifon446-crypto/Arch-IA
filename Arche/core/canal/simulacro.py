"""Simulacro: prueba TODO el flujo sin internet, sin Groq y sin voz real.

La «fuente» y el guion de aquí son inventados para probar la máquina. NO son un video real para publicar.
"""
import os

from . import fuentes, groq, imagenes

EXTRACTO = (
    "Simulacro de fuente. Las recomendaciones para personas adultas indican acumular entre 150 y 300 minutos "
    "de actividad física aeróbica de intensidad moderada por semana. Como alternativa, se pueden acumular "
    "entre 75 y 150 minutos de actividad aeróbica vigorosa. Además, se recomienda hacer actividades de "
    "fortalecimiento muscular de intensidad moderada o mayor dos o más días a la semana. "
    "Cualquier cantidad de actividad es mejor que ninguna, y conviene reducir el tiempo sentado.") * 2

GUION = {
    "titulo": "Simulacro actividad física",
    "angulo": "lo que dice la evidencia contra lo que se cree: no hace falta el gimnasio",
    "alerta": {"nivel": "atencion", "titulo": "¡OJO!", "frase": "quizá te mueves menos de lo que crees"},
    "quiz": {"pregunta": "¿Cuántos minutos por semana recomienda la fuente?",
             "opciones": ["Solo fines de semana", "150 a 300 minutos", "Ninguno, no importa"],
             "correcta": 1, "explica": "Entre 150 y 300 minutos de actividad moderada por semana, según la fuente."},
    "gancho": "Ojo: quizá te mueves menos de lo que crees. Compruébalo en un minuto, te muestro cómo.",
    "dato": ("Eso equivale a caminar rápido, subir escaleras o montar bicicleta. "
             "Si prefieres algo más intenso, bastan entre setenta y cinco y ciento cincuenta minutos. "
             "Y dos días a la semana conviene sumar ejercicios de fuerza."),
    "usalo": ("Hoy mismo, camina rápido veinte minutos, aunque sea en dos tandas de diez. "
              "Anótalo en tu celular y repite mañana, hasta completar tu primera semana."),
    "pantalla": {"gancho": "¿Necesitas gimnasio?", "dato": "150–300 min por semana", "usalo": "20 min de caminata hoy"},
    "escenas": [
        {"sec": "gancho", "ancla": "", "tipo": "cifra", "icono": "reloj", "titulo": "150 min", "detalle": "por semana, no un gimnasio"},
        {"sec": "gancho", "ancla": "te muestro", "tipo": "icono", "icono": "corazon", "color": "verde", "titulo": "Actividad física",
         "efecto": "pulso"},
        {"sec": "dato", "ancla": "", "tipo": "anatomia", "icono": "corazon", "titulo": "Tu cuerpo en movimiento",
         "items": [{"texto": "Corazón", "x": 0.5, "y": 0.3}, {"texto": "Actividad moderada", "x": 0.3, "y": 0.6},
                   {"texto": "Cada semana", "x": 0.7, "y": 0.65}]},
        {"sec": "dato", "ancla": "caminar rápido", "tipo": "hub", "icono": "corazon", "titulo": "Actividad moderada",
         "items": [{"icono": "pin", "texto": "Caminar rápido"}, {"icono": "casa", "texto": "Subir escaleras"},
                   {"icono": "engranaje", "texto": "Montar bicicleta"}], "efecto": "ondas"},
        {"sec": "dato", "ancla": "si prefieres", "tipo": "barras", "titulo": "minutos mínimos por semana",
         "items": [{"texto": "Moderada", "valor": 150}, {"texto": "Vigorosa", "valor": 75}]},
        {"sec": "dato", "ancla": "dos días", "tipo": "flujo",
         "items": [{"icono": "calendario", "texto": "Dos días", "via": "suma"}, {"icono": "escudo", "texto": "Ejercicios de fuerza"}]},
        {"sec": "usalo", "ancla": "", "tipo": "proceso",
         "items": [{"icono": "reloj", "texto": "Camina rápido veinte minutos"},
                   {"icono": "calendario", "texto": "Hazlo en dos tandas de diez"},
                   {"icono": "telefono", "texto": "Anótalo en tu celular"}]},
        {"sec": "dato", "ancla": "montar bicicleta", "tipo": "vineta", "personaje": "Ana", "titulo": "Imagina a Ana",
         "items": [{"icono": "reloj", "texto": "Ana llega tarde y corre al bus", "reaccion": "alerta"},
                   {"icono": "pin", "texto": "Mejor camina rápido hasta la parada", "reaccion": "duda"},
                   {"icono": "corazon", "texto": "Sin darse cuenta, sumó minutos de actividad", "reaccion": "ok"}]},
        {"sec": "usalo", "ancla": "en tu celular", "tipo": "ejemplo", "personaje": "Ana", "reaccion": "ok", "icono": "telefono",
         "texto": "Hoy sí camino mis veinte minutos.", "titulo": "Anótalo y cúmplelo"},
        {"sec": "usalo", "ancla": "repite mañana", "tipo": "maqueta", "modelo": "mensaje", "remitente": "Recordatorio",
         "texto": "Es hora de tu caminata de hoy.", "enlace": "", "foco": [{"parte": "texto", "texto": "Tu aviso diario"}]},
        {"sec": "usalo", "ancla": "", "tipo": "linea_tiempo", "titulo": "Tu primera semana",
         "items": [{"fecha": "Lunes", "texto": "Camina veinte minutos"}, {"fecha": "Miércoles", "texto": "Suma ejercicios de fuerza"},
                   {"fecha": "Sábado", "texto": "Completa tu semana"}]},
    ],
    "fuente_corta": "Simulacro",
    "afirmaciones": [
        {"texto": "Entre 150 y 300 minutos de actividad moderada por semana", "fuente": 0,
         "cita": "acumular entre 150 y 300 minutos de actividad física aeróbica de intensidad moderada por semana"},
        {"texto": "Entre 75 y 150 minutos de actividad vigorosa", "fuente": 0,
         "cita": "entre 75 y 150 minutos de actividad aeróbica vigorosa"},
    ],
    "alcance": "Global", "aviso": "",
    "titulo_publicacion": "No necesitas gimnasio: lo que recomienda la evidencia",
    "descripcion": "Simulacro de prueba del sistema.", "hashtags": ["#salud", "#datosutiles"],
}

estado = {"falsa_primera_vez": False, "llamadas": 0, "clave": None}


def _groq(sistema, usuario):
    estado["llamadas"] += 1
    if "analista de comentarios" in sistema.lower():
        return {"temas": [{"tema": "Cómo saber si una página de compras es segura", "veces": 3,
                           "categoria": "seguridad", "alcance": "Global"},
                          {"tema": "Cuánto me descuentan de mi salario por salud y pensión", "veces": 5,
                           "categoria": "dinero", "alcance": "Colombia"}]}
    if "propones temas" in sistema.lower():
        return {"temas": [{"tema": "Cómo funciona la garantía extendida de un celular", "categoria": "legal",
                           "alcance": "Global"}]}
    if "ilustrador técnico que primero PLANEA" in sistema:      # aprender.py pide un plan
        return {"partes": [{"nombre": "Entradas", "pieza": "interruptor", "zona": "izq", "funcion": "dan 0 o 1"}],
                "composicion": "entradas a la izquierda, bloque al centro, salida a la derecha", "proporciones": "el bloque central es lo más grande"}
    if "ilustrador" in sistema.lower() and ("OBJETO:" in usuario or "ESCENA (" in usuario):  # aprender.py / ilustra.py piden piezas
        from .simulacro_temas import DIB_AND, DIB_TABLA, DIB_CHIP
        u = usuario.lower()
        d = DIB_TABLA if "tabla" in u else DIB_CHIP if "7408" in u or "cuatro" in u else DIB_AND
        return dict(d, objeto="simulacro")
    base = GUION
    if estado.get("clave"):
        from .simulacro_temas import TEMAS
        base = TEMAS[estado["clave"]][2]
    g = dict(base)
    g["pantalla"] = dict(base["pantalla"])
    g["afirmaciones"] = [dict(a) for a in base["afirmaciones"]]
    if estado["falsa_primera_vez"] and "CORRIGE ESTO" not in usuario:
        g["dato"] = g["dato"].replace("trescientos", "cuatrocientos")
        g["afirmaciones"][0]["texto"] = "Entre 150 y 400 minutos de actividad moderada por semana"
    return g


def _foto_falsa(consulta, i):
    """Imagen de mentira (degradado con formas) para probar el flujo de fotos sin internet."""
    from PIL import Image, ImageDraw
    import random
    rnd = random.Random(i * 7 + len(consulta))
    img = Image.new("RGB", (1700, 1150))
    d = ImageDraw.Draw(img)
    c1 = tuple(rnd.randint(60, 200) for _ in range(3))
    c2 = tuple(rnd.randint(20, 120) for _ in range(3))
    for y in range(1150):
        k = y / 1150
        d.line((0, y, 1700, y), fill=tuple(int(a + (b - a) * k) for a, b in zip(c1, c2)))
    for _ in range(14):
        x, y, r = rnd.randint(0, 1700), rnd.randint(0, 1150), rnd.randint(60, 260)
        d.ellipse((x - r, y - r, x + r, y + r), fill=tuple(rnd.randint(30, 230) for _ in range(3)))
    d.text((60, 60), "FOTO DE PRUEBA: " + consulta, fill=(255, 255, 255))
    return img, {"id": 1000 + i, "fotografo": "Fotógrafo de prueba", "pagina": "https://www.pexels.com/prueba/%d" % i,
                 "alt": consulta, "consulta": consulta}


def activar(cifra_falsa_primera_vez=False, clave=None):
    imagenes.simulador_fotos = _foto_falsa
    os.environ["ARCHE_CANAL_VOZ"] = "prueba"
    estado.update(falsa_primera_vez=cifra_falsa_primera_vez, llamadas=0, clave=clave)
    from . import guion as _G
    from .simulacro_temas import TIPOS
    _G.FORZAR_TIPO[0] = TIPOS.get(clave)
    groq.simulador = _groq
    fuentes.buscar = lambda *a, **k: ["https://www.who.int/simulacro"]
    fuentes.descargar_varias = lambda urls, max_ok=3, tema="": [
        {"url": "https://www.who.int/simulacro", "texto": _extracto_actual(), "fuerza": "fuerte"}]


def _extracto_actual():
    if estado.get("clave"):
        from .simulacro_temas import TEMAS
        return TEMAS[estado["clave"]][3]
    return EXTRACTO


def desactivar():
    groq.simulador = None
    imagenes.simulador_fotos = None
    os.environ.pop("ARCHE_CANAL_VOZ", None)
