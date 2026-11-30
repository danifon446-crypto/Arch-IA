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
SERIE = "Sin Letra Pequeña"          # cámbialo cuando quieras
SERIE_PANTALLA = "SIN LETRA PEQUEÑA"
ROTULOS = {"gancho": "", "quiz": "", "dato": "EL DATO", "usalo": "ÚSALO ASÍ HOY", "cierre": "TU TURNO"}

# ---- Video -----------------------------------------------------------------
W, H, FPS = 1080, 1920, 30
CALIDAD = "1080"        # "720" = más rápido de renderizar (mismo video, menos pixeles)
CRF = 21
HILOS = 2               # hilos de FFmpeg. Con 7 GB de RAM y otros programas abiertos, 2 es prudente
DUR_MIN, DUR_MAX = 45.0, 60.0
MUSICA = True           # False = video solo con la voz
MUSICA_VOL = 0.22       # volumen del fondo (0–1); era 0.55 y molestaba
DUR_OBJETIVO = 52.0
PALABRAS_MIN, PALABRAS_MAX = 110, 152   # guion completo (gancho+dato+usalo+cierre) a ritmo explicativo (~3 palabras/s)
PAUSA_INICIO = 0.12
PAUSAS = {"gancho": 0.15, "quiz": 0.12, "dato": 0.12, "usalo": 0.15}   # silencio tras cada sección
PAUSA_FRASE = 0.06       # respiro entre frases dentro de una sección
PANEL = (70, 262, 1010, 902)   # donde van las fotos o tarjetas (940×640)
ORBE_TAM, ORBE_Y = 250, 1290   # el orbe es la guía del video: se desplaza de lado a lado, señala lo que se explica y pulsa con la voz
VOZ_ROBOT = "suave"            # efecto de voz de robot moderno: "suave", "medio", "fuerte" o "" (sin efecto)
SFX = True                     # sonidos cortos en cada cambio de escena (whoosh y un golpe grave al empezar)
SFX_VOL = 0.45
QUIZ = True                    # incluye una pregunta tipo quiz (A-D) a media explicación: la gente se queda a ver la respuesta
ALERTA = True                  # el video abre con una alerta a pantalla completa («¡CUIDADO!») en vez de una tarjeta de título
PAUSA_PIENSALO = 1.5           # silencio (con cuenta atrás) para que el espectador piense antes de la respuesta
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
VOZ_RITMO_BASE = 9                    # % sobre el ritmo normal: cadencia de quien explica con ganas (+ = más rápido)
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
