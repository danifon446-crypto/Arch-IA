"""
prueba_analisis.py
------------------
Comprueba core/analisis (Arché analiza videos, páginas y documentos) SIN internet, sin Ollama,
sin la nube y sin tocar tus datos (todo se guarda en una carpeta temporal).

    python prueba_analisis.py

Debe terminar diciendo "N/N pruebas pasaron".
"""

import json
import os
import sys
import tempfile
import traceback

AQUI = os.path.dirname(os.path.abspath(__file__))
os.chdir(AQUI)
sys.path.insert(0, AQUI)

_TMP = tempfile.mkdtemp(prefix="arche_prueba_analisis_")
import core.rutas  # noqa: E402
core.rutas.DATABASE = _TMP

from core.nucleo import comun  # noqa: E402
import core.analisis as analisis  # noqa: E402
from core.analisis import cerebro, fuentes  # noqa: E402

_dichos = []
comun.msg = lambda texto, voz=True: _dichos.append(texto)       # sin voz ni consola
comun.nube_lista = lambda: True
PRUEBAS = []


def prueba(fn):
    PRUEBAS.append(fn)
    return fn


def _archivo(nombre, contenido="hola", carpeta=None):
    carpeta = carpeta or _TMP
    os.makedirs(carpeta, exist_ok=True)
    ruta = os.path.join(carpeta, nombre)
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(contenido)
    return ruta


# ------------------------------------------------------------------ reconocer lo que se pide

@prueba
def reconoce_enlaces_de_youtube():
    for url in ("https://www.youtube.com/watch?v=arj7oStGLkU", "https://youtu.be/arj7oStGLkU?t=30",
                "https://youtube.com/shorts/arj7oStGLkU", "https://www.youtube.com/watch?feature=x&v=arj7oStGLkU",
                "https://www.youtube.com/live/arj7oStGLkU"):
        assert fuentes.id_youtube(url) == "arj7oStGLkU", url
    assert fuentes.id_youtube("https://vimeo.com/123") is None


@prueba
def reconoce_otros_videos_y_paginas():
    assert fuentes.es_enlace_de_video("https://www.tiktok.com/@a/video/123")
    assert fuentes.es_enlace_de_video("https://www.instagram.com/reel/abc/")
    assert not fuentes.es_enlace_de_video("https://www.xataka.com/articulo")
    assert fuentes.buscar_url("analiza esto: https://ejemplo.com/a?b=1, porfa") == "https://ejemplo.com/a?b=1"


@prueba
def encuentra_rutas_con_espacios():
    ruta = _archivo("clase 1 final.txt")
    assert fuentes.buscar_ruta(f"analiza {ruta}") == ruta
    assert fuentes.buscar_ruta(f'analiza "{ruta}" y dime algo') == ruta
    assert fuentes.buscar_ruta("analiza C:\\no\\existe.mp4") is None


@prueba
def busca_por_nombre_y_el_ultimo():
    carpeta = os.path.join(_TMP, "Descargas")
    viejo = _archivo("Clase_3_Fisica.mp4", "x", carpeta)
    nuevo = _archivo("receta-pan.mp4", "x", carpeta)
    os.utime(viejo, (1_000_000, 1_000_000))
    fuentes_carpetas = fuentes.carpetas_usuario
    fuentes.carpetas_usuario = lambda: [carpeta]
    try:
        assert fuentes.buscar_por_nombre(["clase", "3"], fuentes.EXT_VIDEO) == [viejo]
        assert fuentes.buscar_por_nombre(["física"], fuentes.EXT_VIDEO) == [viejo]      # sin tildes
        assert fuentes.ultimo_archivo(fuentes.EXT_VIDEO) == nuevo
        assert analisis.resolver_objetivo("analiza el video clase 3", "el video clase 3")[0] == viejo
        assert analisis.resolver_objetivo("analiza el ultimo video", "el ultimo video")[0] == nuevo
        objetivo, problema = analisis.resolver_objetivo("analiza el video zzz", "el video zzz")
        assert objetivo is None and "zzz" in problema
    finally:
        fuentes.carpetas_usuario = fuentes_carpetas


# ------------------------------------------------------------------ órdenes

def _con_lanzar(frases):
    lanzados = []
    original = analisis.lanzar
    analisis.lanzar = lambda objetivo, corto=False, enfoque="", comparar_con=None: lanzados.append((objetivo, corto, enfoque))
    try:
        return [analisis.manejar(f) for f in frases], lanzados
    finally:
        analisis.lanzar = original


@prueba
def analiza_y_resume_lanzan_el_analisis():
    resultados, lanzados = _con_lanzar([
        "analiza https://youtu.be/arj7oStGLkU",
        "Resúmeme este artículo https://ejemplo.com/nota",
        "¿De qué trata https://ejemplo.com/x?",
        "analiza https://youtu.be/arj7oStGLkU enfocándote en los consejos prácticos",
        "https://youtu.be/arj7oStGLkU",
    ])
    assert resultados == [True] * 5
    assert lanzados[0] == ("https://youtu.be/arj7oStGLkU", False, "")
    assert lanzados[1][1] is True                     # resume -> versión corta
    assert lanzados[2][0] == "https://ejemplo.com/x"
    assert lanzados[3][2] == "los consejos practicos"


@prueba
def no_se_roba_otras_ordenes():
    resultados, lanzados = _con_lanzar([
        "resumen de la semana", "analiza mis descargas", "analiza a fondo: mudarme o no",
        "explicame la clase de python", "analiza la funcion manejar", "lee la nota compras",
        "mira el video de gatos", "pon un video de gatos en youtube", "que dice el clima",
    ])
    assert resultados == [False] * len(resultados), resultados
    assert lanzados == []


@prueba
def pide_detalles_si_falta_el_nombre():
    _dichos.clear()
    resultados, lanzados = _con_lanzar(["analiza el video"])
    assert resultados == [True] and lanzados == []
    assert "¿Qué video?" in _dichos[-1]


@prueba
def seguimiento_sin_analisis_previo_avisa():
    _dichos.clear()
    assert analisis.manejar("hazme un quiz")
    assert analisis.manejar("pregúntale al video qué opina de los plazos")
    assert all("Todavía no analicé nada" in d for d in _dichos)


# ------------------------------------------------------------------ leer contenido

@prueba
def pagina_web_sin_menus_ni_referencias():
    html = """<html><head><title>Mi artículo</title><meta name="description" content="Una nota">
    <meta property="og:site_name" content="Revista"></head><body><nav><p>Inicio Contacto Menú principal del sitio web largo</p></nav>
    <article><h1>El cerebro y los hábitos</h1>
    <p>Los hábitos se forman por repetición de una señal, una rutina y una recompensa, según varios estudios.</p>
    <p>Cambiar un hábito exige mantener la señal y la recompensa pero cambiar la rutina intermedia, dice el autor.</p>
    """ + "<p>" + "Relleno con sustancia suficiente para pasar el umbral mínimo de texto. " * 12 + "</p>" + """
    <h2>Referencias</h2><ul><li>↑ Duhigg, C. (2012). The Power of Habit. Random House. ISBN 123.</li></ul>
    </article><footer><p>Copyright 2026 todos los derechos reservados de la revista</p></footer></body></html>"""
    titulo, autor, descripcion, texto = fuentes.texto_de_html(html)
    assert titulo == "Mi artículo" and autor == "Revista" and descripcion == "Una nota"
    assert "## El cerebro y los hábitos" in texto and "señal, una rutina" in texto
    assert "Duhigg" not in texto and "Menú principal" not in texto and "Copyright" not in texto


@prueba
def documentos_de_texto_y_subtitulos():
    c = fuentes.obtener(_archivo("apuntes.md", "# Tema\nLa fotosíntesis convierte luz en energía."))
    assert c["tipo"] == "documento" and "fotosíntesis" in c["texto"] and c["titulo"] == "apuntes"
    srt = "1\n00:00:01,000 --> 00:00:03,000\nHola a todos\n\n2\n00:01:05,000 --> 00:01:07,000\nHoy hablamos de <i>Marte</i>\n"
    c = fuentes.obtener(_archivo("charla.srt", srt))
    assert c["con_tiempos"] and "[00:01] Hola a todos" in c["texto"] and "Marte" in c["texto"]
    assert "<i>" not in c["texto"]


@prueba
def documentos_word_y_pdf():
    import docx
    import fitz
    d = docx.Document()
    d.add_heading("Plan de negocio", 1)
    d.add_paragraph("Vender pan de masa madre en el barrio.")
    ruta = os.path.join(_TMP, "plan.docx")
    d.save(ruta)
    c = fuentes.obtener(ruta)
    assert "masa madre" in c["texto"] and "## Plan de negocio" in c["texto"]
    pdf = fitz.open()
    pagina = pdf.new_page()
    pagina.insert_text((72, 72), "Contrato de arriendo: pago mensual de 300.")
    ruta = os.path.join(_TMP, "contrato.pdf")
    pdf.save(ruta)
    pdf.close()
    c = fuentes.obtener(ruta)
    assert "[pág 1]" in c["texto"] and "arriendo" in c["texto"]


@prueba
def archivo_no_soportado_lo_dice():
    try:
        fuentes.obtener(_archivo("foto.xyz", "x"))
        assert False
    except fuentes.ErrorFuente as e:
        assert "xyz" in str(e)


@prueba
def marcas_de_tiempo_agrupadas():
    trozos = [(0, "Hola"), (5, "[Música]"), (12, "esto es"), (21, "una prueba"), (40, "fin")]
    texto = fuentes._con_marcas(trozos, cada=20)
    assert texto.splitlines() == ["[00:00] Hola esto es una prueba", "[00:40] fin"]
    assert fuentes.mmss(3725) == "1:02:05"
    assert cerebro.segundos("[1:02:05]") == 3725 and cerebro.segundos("") > 10 ** 8


# ------------------------------------------------------------------ pensar

@prueba
def partir_y_muestrear_textos_largos():
    texto = "\n".join(f"[{i:02d}:00] " + "palabra " * 60 for i in range(300))
    partes = cerebro.partir(texto, 5000)
    assert all(len(p) <= 5000 for p in partes) and len(partes) <= cerebro.MAX_PARTES
    assert len(cerebro.partir("x" * 30000 + "\n", 5000)) >= 6           # línea gigante también se parte
    m = cerebro.muestra(texto, 9000)
    assert len(m) < 11000 and "[00:00]" in m and "[...]" in m


ANALISIS_FALSO = {
    "idea_central": "Sin plazos, la procrastinación te roba la vida.",
    "en_30_segundos": "Un mono, un monstruo y un calendario.",
    "ideas_clave": [{"idea": "Calendario de vida", "explicacion": "90 años en cajas", "momento": "[13:19]"},
                    {"idea": "El mono", "explicacion": "gratificación instantánea", "momento": "04:17"}],
    "citas": [{"texto": "El mono es astuto", "momento": "12:52"}],
    "para_que_te_sirve": ["Ponte plazos"], "ojo_critico": ["Sin datos"], "metafora": "Una fiesta",
    "en_un_tuit": "Tuit <b>", "pregunta": "¿Qué postergas?", "publico": "todos", "tono": "humor",
    "temas": ["procrastinación"], "veredicto": {"vale_la_pena": "sí", "por_que": "Claro y útil"},
}
CONTENIDO = {"tipo": "video", "titulo": "Procrastinación <TED>", "origen": "https://youtu.be/arj7oStGLkU",
             "texto": "[00:00] hola\n[04:17] el mono\n[13:19] calendario", "con_tiempos": True,
             "autor": "TED", "duracion": 844, "como": "subtítulos", "extra": {"capitulos": ["[00:00] Inicio"]}}


@prueba
def analizar_ordena_por_minuto_y_arma_informes():
    vistos = []
    original = cerebro.pensar
    cerebro.pensar = lambda prompt, **k: (vistos.append(prompt), "```json\n" + json.dumps(ANALISIS_FALSO) + "\n```")[1]
    try:
        a = cerebro.analizar(dict(CONTENIDO))
    finally:
        cerebro.pensar = original
    assert [i["idea"] for i in a["ideas_clave"]] == ["El mono", "Calendario de vida"]
    assert "Capítulos: [00:00] Inicio" in vistos[0] and "[04:17] el mono" in vistos[0]
    texto = cerebro.texto_consola(CONTENIDO, a)
    assert "💡 IDEA CENTRAL" in texto and "[04:17]" in texto and "¿VALE LA PENA? SÍ" in texto
    html = cerebro.html_informe(CONTENIDO, a)
    assert "watch?v=arj7oStGLkU&t=257s" in html               # el minuto abre el video ahí
    assert "&lt;TED&gt;" in html and "Tuit &lt;b&gt;" in html   # nada se cuela como HTML


@prueba
def analisis_largo_se_hace_por_partes():
    llamadas = []
    original, trozo = cerebro.pensar, cerebro.TROZO
    cerebro.TROZO = 2000

    def falso(prompt, **k):
        llamadas.append(prompt)
        return json.dumps(ANALISIS_FALSO) if "JSON" in prompt else "• nota [00:10]"
    cerebro.pensar = falso
    try:
        c = dict(CONTENIDO, texto="\n".join(f"[{i:02d}:00] " + "texto " * 50 for i in range(30)))
        cerebro.analizar(c)
    finally:
        cerebro.pensar, cerebro.TROZO = original, trozo
    assert len(llamadas) >= 4 and "NOTAS POR PARTES" in llamadas[-1]


@prueba
def modelo_local_que_no_da_json_igual_sirve():
    original = cerebro.pensar
    cerebro.pensar = lambda prompt, **k: "**Resumen**: trata de hábitos."
    try:
        a = cerebro.analizar(dict(CONTENIDO))
    finally:
        cerebro.pensar = original
    assert a["texto_libre"] == "Resumen: trata de hábitos." or "trata de hábitos" in a["texto_libre"]
    assert "trata de hábitos" in cerebro.texto_consola(CONTENIDO, a)
    assert "trata de hábitos" in cerebro.html_informe(CONTENIDO, a)


@prueba
def nube_agotada_pasa_al_modelo_local_sin_esperar_de_nuevo():
    from core.IA import nube
    llamadas = {"nube": 0}

    class Error429(Exception):
        codigo = 429

    def responder(*a, **k):
        llamadas["nube"] += 1
        raise Error429("llegué al límite gratuito de la nube")
    originales = (nube.responder, cerebro.ESPERAS_LIMITE, cerebro.pensar_local)
    nube.responder, cerebro.ESPERAS_LIMITE = responder, (0,)
    cerebro.pensar_local = lambda prompt, **k: "local"
    cerebro._local.pop("nube_en_pausa_hasta", None)
    try:
        assert cerebro.pensar("hola") == "local" and llamadas["nube"] == 2
        assert cerebro.pensar("hola otra vez") == "local" and llamadas["nube"] == 2   # no insiste
        assert not cerebro.usa_nube()
    finally:
        nube.responder, cerebro.ESPERAS_LIMITE, cerebro.pensar_local = originales
        cerebro._local.pop("nube_en_pausa_hasta", None)


@prueba
def trabajo_completo_guarda_y_permite_seguir():
    originales = (fuentes.obtener, cerebro.analizar, comun.informe, comun.decir_en_voz)
    avisos = []
    fuentes.obtener = lambda objetivo, avisar=None: dict(CONTENIDO)
    cerebro.analizar = lambda c, avisar=None, enfoque="": dict(ANALISIS_FALSO)
    comun.informe = lambda texto, **k: avisos.append(texto)
    comun.decir_en_voz = lambda texto: None
    try:
        analisis._trabajo("https://youtu.be/arj7oStGLkU")
    finally:
        fuentes.obtener, cerebro.analizar, comun.informe, comun.decir_en_voz = originales
    assert avisos and "IDEA CENTRAL" in avisos[0]
    carpeta = analisis._estado["carpeta"]
    for nombre in ("contenido.json", "analisis.json", "informe.html", "informe.txt"):
        assert os.path.exists(os.path.join(carpeta, nombre)), nombre
    # Arché se reinicia: lo recupera del disco
    analisis._estado.update(contenido=None, analisis=None, carpeta=None)
    assert analisis._cargar_ultimo() and analisis._estado["contenido"]["titulo"] == CONTENIDO["titulo"]
    _dichos.clear()
    assert analisis.manejar("mis análisis") and "Procrastinación" in _dichos[-1]
    assert analisis.manejar("análisis completo") and "IDEA CENTRAL" in _dichos[-1]


@prueba
def error_de_fuente_se_explica_y_libera():
    originales = fuentes.obtener
    dichos = []
    avisar = analisis._avisar
    analisis._avisar = dichos.append

    def falla(objetivo, avisar=None):
        raise fuentes.ErrorFuente("esa página pide iniciar sesión")
    fuentes.obtener = falla
    analisis._estado["ocupado"] = "x"
    try:
        analisis._trabajo("https://ejemplo.com")
    finally:
        fuentes.obtener, analisis._avisar = originales, avisar
    assert dichos == ["No pude analizarlo: esa página pide iniciar sesión."]
    assert analisis._estado["ocupado"] is None


@prueba
def parche_de_main_es_idempotente():
    import aplicar_parche_analisis as parche
    base = ("from core import vision as vision_arche             # ojos\n"
            "while True:\n"
            "        if vision_arche.manejar(comando_original):\n"
            "            continue\n\n"
            "        # NÚCLEO (core/nucleo): anota la hora (aprende tu ritmo)\n"
            "        nucleo_arche.registrar_actividad(comando_original)\n")
    nuevo, cambio = parche.parchar(base)
    assert cambio and "from core import analisis as analisis_arche" in nuevo
    assert "        if analisis_arche.manejar(comando_original):\n            continue" in nuevo
    assert nuevo.index("analisis_arche.manejar") < nuevo.index("# NÚCLEO")
    assert parche.parchar(nuevo) == (nuevo, False)
    compile(nuevo.replace("while True:", "for _ in []:"), "main", "exec")


def main():
    pasaron = 0
    for fn in PRUEBAS:
        try:
            fn()
            pasaron += 1
            print(f"  ok   {fn.__name__}")
        except Exception:
            print(f"  FALLA {fn.__name__}")
            traceback.print_exc()
    print(f"\n{pasaron}/{len(PRUEBAS)} pruebas pasaron")
    sys.exit(0 if pasaron == len(PRUEBAS) else 1)


if __name__ == "__main__":
    main()
