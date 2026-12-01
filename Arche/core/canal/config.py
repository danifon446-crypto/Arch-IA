"""Ajustes del canal. Todo lo que quieras cambiar vive aquí."""
import os
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]            # carpeta Arche/
BASE = Path(os.environ.get("ARCHE_CANAL_DIR", RAIZ / "Database" / "canal"))
VIDEOS = BASE / "videos"            # un subcarpeta por video (borradores)
LISTOS = BASE / "listos"            # videos aprobados por Daniel
COMENTARIOS = BASE / "comentarios"  # aquí caen los comentarios pegados / importados
HISTORIAL = BASE / "historial.json"
CIERRES_EXTRA = BASE / "cierres_extra.json"
CLAVE_GROQ = BASE / "groq_key.txt"  # opcional si no usas la variable GROQ_API_KEY
CLAVE_PEXELS = BASE / "pexels_key.txt"   # opcional: fotos de stock (gratis en pexels.com/api)
CLAVE_YOUTUBE = BASE / "youtube_key.txt"   # opcional (solo para importar comentarios)
CANAL_YOUTUBE = BASE / "youtube_canal.txt" # opcional: ID del canal (empieza con UC...)

# ---- La serie --------------------------------------------------------------
SERIE = "ARCHÉ EXPLICA"          # cámbialo cuando quieras. Alternativas: ARCHÉ EN CLARO · ARCHÉ AL GRANO · ASÍ LO EXPLICA ARCHÉ
SERIE_PANTALLA = "ARCHÉ EXPLICA"
ROTULOS = {"gancho": "", "quiz": "", "dato": "EL DATO", "usalo": "ÚSALO ASÍ HOY", "cierre": "TU TURNO"}

# ---- Video -----------------------------------------------------------------
W, H, FPS = 1080, 1920, 30
CALIDAD = "1080"        # "720" = más rápido de renderizar (mismo video, menos pixeles)
CRF = 21
HILOS = 2               # hilos de FFmpeg. Con 7 GB de RAM y otros programas abiertos, 2 es prudente
DUR_MIN, DUR_MAX = 45.0, 68.0   # con quiz el video llega a ~65 s: Shorts admite hasta 3 min
MUSICA = True           # False = video solo con la voz
MUSICA_VOL = 0.22       # volumen del fondo (0–1); era 0.55 y molestaba
DUR_OBJETIVO = 52.0
PALABRAS_MIN, PALABRAS_MAX = 110, 176   # guion completo (gancho+dato+usalo+cierre) a ritmo explicativo (~3 palabras/s)
PAUSA_INICIO = 0.12
PAUSAS = {"gancho": 0.15, "quiz": 0.12, "dato": 0.12, "usalo": 0.15}   # silencio tras cada sección
PAUSA_FRASE = 0.08       # respiro entre frases dentro de una sección
PANEL = (70, 262, 1010, 902)   # donde van las fotos o tarjetas (940×640)
ORBE_TAM, ORBE_Y = 250, 1290   # el orbe es la guía del video: se desplaza de lado a lado, señala lo que se explica y pulsa con la voz
VOZ_ROBOT = "suave"            # efecto de voz de robot moderno: "suave", "medio", "fuerte" o "" (sin efecto)
VOZ_TANDAS = True              # True = junta frases en tandas (más continuo pero menos respiro; la versión que más te gustó usaba False)
MARCA_SUB = "VOZ E IMÁGENES CON IA"     # línea bajo el nombre del canal (transparencia sobre lo generado con IA); "" para quitarla
AVISOS_CORTOS = {"salud": "Información educativa, no consejo médico", "dinero": "Información educativa, no consejo financiero",
                 "legal": "Información educativa, no consejo legal"}   # etiqueta discreta que sale SOLO en la tarjeta final
AVISO_EN_VIDEO = False         # True = muestra el aviso («Información general…») abajo en pantalla; por defecto va solo en la descripción
SFX = True                     # sonidos cortos en cada cambio de escena (whoosh y un golpe grave al empezar)
SFX_VOL = 0.45
QUIZ = True                    # incluye una pregunta tipo quiz (A-D) a media explicación: la gente se queda a ver la respuesta
ALERTA = True                  # el video abre con una alerta a pantalla completa («¡CUIDADO!») en vez de una tarjeta de título
PAUSA_PIENSALO = 3.0           # silencio (con cuenta atrás) para que el espectador piense antes de la respuesta
ZONA_SEGURA = (80, 940)  # x mínimo y máximo para texto (los botones de la app tapan la derecha)

# ---- Paleta (medida de tu captura) -----------------------------------------
PALETA = {
    "fondo": (25, 25, 25),        # #191919
    "negro": (0, 0, 0),
    "naranja": (232, 112, 25),    # #e87019
    "rojo": (163, 36, 43),        # #a3242b
    "texto": (238, 233, 225),     # blanco cálido para que se lea
    "apagado": (150, 146, 140),
}

# ---- Voz -------------------------------------------------------------------
# Una sola voz para todos los videos (así el canal suena siempre igual).
VOZ_EDGE = "es-CO-GonzaloNeural"       # elegida por Daniel; alternativas: es-MX-JorgeNeural, es-CO-SalomeNeural
VOZ_RITMO_BASE = 6                    # % sobre el ritmo normal: cadencia de quien explica con ganas (+ = más rápido)
VOZ_RITMO_MAS = 5                     # máximo que puede acelerar sobre la base si el video se pasa de 60 s
VOZ_RITMO_MENOS = 8                   # máximo que puede frenar si el video queda corto
# Energía por sección: (ajuste de ritmo %, ajuste de tono en Hz). Varía la entonación para que no suene plano.
VOZ_PERFIL = {"gancho": (6, 4), "quiz": (4, 3), "dato": (0, 0), "usalo": (3, 2), "cierre": (0, 3)}
VOZ_TONO_PREGUNTA = 4                 # Hz extra en las frases que son pregunta
VOZ_PLAN_B = False                    # True = si la voz de Microsoft falla, usa la voz robótica de Windows (NO recomendado)

# ---- Groq ------------------------------------------------------------------
# Si estos nombres cambian, ponlos en la variable de entorno ARCHE_GROQ_MODELO (separados por coma).
GROQ_MODELOS = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"

# ---- Reglas de contenido ---------------------------------------------------
CATEGORIAS_SENSIBLES = {"salud", "dinero", "legal"}   # exigen fuente fuerte y aviso en pantalla
AVISO_SENSIBLE = "Información general. No reemplaza a un profesional."
HISTORIAL_CIERRES = 20        # no repetir un cierre en los últimos N videos
HISTORIAL_ANGULOS = 3


# ---- Ajustes del Estudio (BASE/ajustes.json) -------------------------------
# La pestaña «Ajustes» del Estudio guarda aquí lo que cambias. Al importar este módulo se aplica el JSON sobre las
# constantes de arriba: solo las claves permitidas y con el mismo tipo que la constante original; lo demás se ignora.
# Para volver a los valores de este archivo, borra ajustes.json (o quita la clave).
AJUSTES_PERMITIDOS = ("VOZ_ROBOT", "VOZ_RITMO_BASE", "PAUSA_FRASE", "PAUSAS", "VOZ_TANDAS", "MUSICA", "MUSICA_VOL",
                      "SFX", "SFX_VOL", "QUIZ", "ALERTA", "AVISO_EN_VIDEO", "SERIE", "SERIE_PANTALLA", "MARCA_SUB",
                      "DUR_MAX")
AJUSTES_RANGOS = {"VOZ_RITMO_BASE": (-40, 40), "PAUSA_FRASE": (0.0, 2.0), "MUSICA_VOL": (0.0, 1.0),
                  "SFX_VOL": (0.0, 1.0), "DUR_MAX": (20.0, 180.0)}
AJUSTES_ARCHIVO = BASE / "ajustes.json"
import copy as _copy  # noqa: E402
AJUSTES_DEFECTO = {_k: _copy.deepcopy(globals()[_k]) for _k in AJUSTES_PERMITIDOS if _k in globals()}


def ajustes_validos(datos):
    """Devuelve {clave: valor} solo con lo permitido y del mismo tipo que el valor por defecto (el resto se descarta)."""
    sal = {}
    if not isinstance(datos, dict):
        return sal
    for k, v in datos.items():
        if k not in AJUSTES_DEFECTO:
            continue
        d = AJUSTES_DEFECTO[k]
        if isinstance(d, bool):
            ok = isinstance(v, bool)
        elif isinstance(d, int):
            ok = isinstance(v, int) and not isinstance(v, bool)
        elif isinstance(d, float):
            ok = isinstance(v, (int, float)) and not isinstance(v, bool)
            v = float(v) if ok else v
        elif isinstance(d, str):
            ok = isinstance(v, str) and len(v) <= 80 and (k != "VOZ_ROBOT" or v in ("", "suave", "medio", "fuerte"))
        elif isinstance(d, dict):
            ok = (isinstance(v, dict) and set(v) == set(d)
                  and all(isinstance(x, (int, float)) and not isinstance(x, bool) and 0 <= x <= 5 for x in v.values()))
            v = {a: float(b) for a, b in v.items()} if ok else v
        else:
            ok = False
        if ok and k in AJUSTES_RANGOS and not isinstance(v, (str, dict)):
            ok = AJUSTES_RANGOS[k][0] <= v <= AJUSTES_RANGOS[k][1]
        if ok:
            sal[k] = v
    if "DUR_MAX" in sal and sal["DUR_MAX"] <= DUR_MIN:
        del sal["DUR_MAX"]
    return sal


def _aplicar_ajustes():
    try:
        import json as _json
        if AJUSTES_ARCHIVO.is_file():
            for _k, _v in ajustes_validos(_json.loads(AJUSTES_ARCHIVO.read_text(encoding="utf-8"))).items():
                globals()[_k] = _v
    except Exception:
        pass


_aplicar_ajustes()
