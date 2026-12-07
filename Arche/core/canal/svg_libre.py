"""Ilustrador libre en SVG: dibuja CUALQUIER tema (también conceptos abstractos) cuando las piezas de ilustra.py no alcanzan.

Viene del proyecto de prueba «ilustrador_prueba» y funciona así:

  1. REFERENCIAS  busca imágenes reales del tema (Wikimedia Commons) para tener contra qué comparar.
  2. PARTES       pide la lista de partes que el dibujo debe tener sí o sí (cada una con su id).
  3. DIBUJA       el modelo escribe un SVG con la paleta del canal, guiado por ejemplos verificados parecidos.
  4. REVISA       revisiones automáticas SIN modelo de visión: XML válido, viewBox, están todas las partes, textos que no se
                  montan ni se salen, no está vacío, no toca el borde, fondo de la paleta.
  5. COMPARA      (opcional, si hay modelo de visión en Groq) lo compara con las referencias y le pone nota de 0 a 10.
  6. CORRIGE      si algo falla, se vuelve al paso 3 con la lista de errores y el dibujo anterior (máx. `max_intentos`).

Estados: aprobado (pasó todo, con comparación visual) · aprobado_parcial (solo revisiones automáticas) · rechazado · omitido.
Los dibujos «aprobado» se guardan solos como ejemplos propios (Database/canal/svg_ejemplos) y guían los siguientes: así aprende.
Los «aprobado_parcial» se pueden promover a mano con `python canal.py svg-aceptar "objeto"` después de mirarlos.
Render: necesita resvg-py (pip install resvg-py) o cairosvg; sin ninguno, el módulo avisa y la escena usa su respaldo de siempre.
"""
import io
import json
import re
import shutil
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

from . import config
from .util import escribir_json, leer_json, slug

LIENZO = (400, 300)
EJEMPLOS_INCLUIDOS = Path(__file__).parent / "datos" / "svg_ejemplos"
FORMAS = {"path", "rect", "circle", "ellipse", "line", "polyline", "polygon"}
UMBRAL_VISION = 7.0


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(rgb)


def paleta():
    p = config.PALETA
    return {"fondo": _hex(p["fondo"]), "naranja": _hex(p["naranja"]), "rojo": _hex(p["rojo"]), "texto": _hex(p["texto"])}


def carpeta_cache():
    return Path(config.BASE) / "svg_libre"


def carpeta_ejemplos_propios():
    return Path(config.BASE) / "svg_ejemplos"


class ErrorRender(Exception):
    pass


# ---------------------------------------------------------------- limpiar
def extraer_svg(texto):
    if not texto:
        return None
    m = re.search(r"<svg\b.*?</svg>", str(texto), flags=re.DOTALL | re.IGNORECASE)
    return m.group(0).strip() if m else None


def limpiar_svg(svg):
    """Quita lo peligroso o externo: scripts, imágenes, foreignObject, eventos y enlaces."""
    svg = re.sub(r"<script\b.*?</script\s*>", "", svg, flags=re.DOTALL | re.IGNORECASE)
    svg = re.sub(r"<foreignObject\b.*?</foreignObject\s*>", "", svg, flags=re.DOTALL | re.IGNORECASE)
    svg = re.sub(r"<image\b[^>]*?/>", "", svg, flags=re.DOTALL | re.IGNORECASE)
    svg = re.sub(r"<image\b.*?</image\s*>", "", svg, flags=re.DOTALL | re.IGNORECASE)
    svg = re.sub(r"\son\w+\s*=\s*(\"[^\"]*\"|'[^']*')", "", svg, flags=re.IGNORECASE)
    svg = re.sub(r"\s(?:xlink:)?href\s*=\s*(\"(?!#)[^\"]*\"|'(?!#)[^']*')", "", svg, flags=re.IGNORECASE)
    svg = re.sub(r"url\(\s*['\"]?https?:[^)]*\)", "none", svg, flags=re.IGNORECASE)
    if "xmlns=" not in svg[:300]:
        svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    return svg


def _etiqueta(el):
    return el.tag.split("}")[-1] if isinstance(el.tag, str) else ""


def _num(valor, defecto=0.0):
    if valor is None:
        return defecto
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(valor))
    return float(m.group(1)) if m else defecto


def _componer(m, t):
    return (m[0] * t[0], m[1] * t[1], m[0] * t[2] + m[2], m[1] * t[3] + m[3])


def _transform_de(el):
    texto = el.get("transform")
    if not texto:
        return (1.0, 1.0, 0.0, 0.0)
    m = (1.0, 1.0, 0.0, 0.0)
    for nombre, args in re.findall(r"(\w+)\s*\(([^)]*)\)", texto):
        nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", args)]
        if nombre == "translate":
            m = _componer(m, (1.0, 1.0, nums[0] if nums else 0.0, nums[1] if len(nums) > 1 else 0.0))
        elif nombre == "scale":
            sx = nums[0] if nums else 1.0
            m = _componer(m, (sx, nums[1] if len(nums) > 1 else sx, 0.0, 0.0))
        else:
            return None                                  # rotate, matrix…: no se estima la caja del texto
    return m


def _estilo(el, clave):
    m = re.search(r"(?:^|;)\s*%s\s*:\s*([^;]+)" % clave, el.get("style") or "")
    return m.group(1).strip() if m else None


def _recorrer(el, padre_m=(1.0, 1.0, 0.0, 0.0), fs=16.0, anchor="start"):
    t = _transform_de(el)
    m = None if (padre_m is None or t is None) else _componer(padre_m, t)
    fs_el = _estilo(el, "font-size") or el.get("font-size")
    fs = _num(fs_el, fs) if fs_el else fs
    an = _estilo(el, "text-anchor") or el.get("text-anchor") or anchor
    yield el, m, fs, an
    for hijo in el:
        yield from _recorrer(hijo, m, fs, an)


def cajas_de_texto(root):
    """Estima la caja de cada <text> en coordenadas del lienzo (sin renderizar)."""
    cajas = []
    for el, m, fs, an in _recorrer(root):
        if _etiqueta(el) != "text" or m is None:
            continue
        contenido = "".join(el.itertext()).strip()
        if not contenido:
            continue
        x, y = _num(el.get("x")), _num(el.get("y"))
        ancho = 0.58 * fs * len(contenido)
        x0 = x - ancho / 2 if an == "middle" else x - ancho if an == "end" else x
        a, d, e, f = m
        xs = sorted((x0 * a + e, (x0 + ancho) * a + e))
        ys = sorted(((y - 0.8 * fs) * d + f, (y + 0.25 * fs) * d + f))
        cajas.append({"texto": contenido, "x0": xs[0], "x1": xs[1], "y0": ys[0], "y1": ys[1], "fs": fs * abs(d)})
    return cajas


def _solapan(a, b, tol=1.0):
    return min(a["x1"], b["x1"]) - max(a["x0"], b["x0"]) > tol and min(a["y1"], b["y1"]) - max(a["y0"], b["y0"]) > tol


# ---------------------------------------------------------------- revisiones automáticas
def validar_estructura(svg, partes=(), lienzo=None):
    """(problemas, info): frases claras para devolverle al modelo."""
    lienzo = lienzo or LIENZO
    problemas, info = [], {}
    try:
        root = ET.fromstring(svg)
    except ET.ParseError as e:
        return ["SVG mal formado: %s" % e], info
    if _etiqueta(root) != "svg":
        return ["La raíz del documento no es <svg>"], info
    vb = (root.get("viewBox") or "").replace(",", " ").split()
    if [_num(v) for v in vb] != [0.0, 0.0, float(lienzo[0]), float(lienzo[1])]:
        problemas.append('El viewBox debe ser exactamente "0 0 %d %d"' % lienzo)
    ids = [el.get("id") for el, *_ in _recorrer(root) if el.get("id")]
    for i in sorted({i for i in ids if ids.count(i) > 1}):
        problemas.append('El id "%s" está repetido; cada id debe ser único' % i)
    for parte in partes:
        if parte not in ids:
            problemas.append('Falta la parte "%s": ningún elemento tiene id="%s"' % (parte, parte))
    n_formas = sum(1 for el, *_ in _recorrer(root) if _etiqueta(el) in FORMAS)
    info["formas"] = n_formas
    if n_formas < 5:
        problemas.append("El dibujo es demasiado simple (solo %d formas)" % n_formas)
    cajas = cajas_de_texto(root)
    info["textos"] = len(cajas)
    W, H = lienzo
    for i, c in enumerate(cajas):
        if c["fs"] < 7:
            problemas.append("El texto «%s» es demasiado pequeño (menos de 7 px en el lienzo)" % c["texto"])
        if c["x0"] < -1 or c["y0"] < -1 or c["x1"] > W + 1 or c["y1"] > H + 1:
            problemas.append("El texto «%s» se sale del lienzo" % c["texto"])
        for otra in cajas[i + 1:]:
            if _solapan(c, otra):
                problemas.append("Los textos «%s» y «%s» se montan uno sobre otro" % (c["texto"], otra["texto"]))
    return problemas, info


# ---------------------------------------------------------------- render
def _render_resvg(svg, ancho):
    import resvg_py
    return bytes(resvg_py.svg_to_bytes(svg_string=svg, width=ancho))


def _render_cairosvg(svg, ancho):
    import cairosvg
    return cairosvg.svg2png(bytestring=svg.encode("utf-8"), output_width=ancho)


BACKENDS = [("resvg", _render_resvg), ("cairosvg", _render_cairosvg)]


def renderizar(svg, ancho=800):
    """SVG → (bytes PNG, nombre del motor). ErrorRender si ningún motor sirve."""
    errores = []
    for nombre, fn in BACKENDS:
        try:
            datos = fn(svg, ancho)
            if datos and datos[:4] == b"\x89PNG":
                return datos, nombre
            errores.append("%s: salida no válida" % nombre)
        except ImportError:
            errores.append("%s: no instalado" % nombre)
        except Exception as e:  # noqa: BLE001 - un motor que falla no frena a los demás
            errores.append("%s: %s" % (nombre, str(e)[:100]))
    raise ErrorRender("No pude renderizar el SVG (instala resvg-py: pip install resvg-py). " + " | ".join(errores))


def hay_motor():
    mini = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><rect width="10" height="10" fill="red"/></svg>'
    try:
        renderizar(mini, 20)
        return True
    except ErrorRender:
        return False


def _hex_a_rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def validar_render(png):
    """(problemas, info) mirando los píxeles: fondo de la paleta, no vacío, no toca el borde."""
    from PIL import Image, ImageChops
    img = Image.open(io.BytesIO(png)).convert("RGB")
    w, h = img.size
    esquinas = [img.getpixel(p) for p in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1))]
    fondo = max(set(esquinas), key=esquinas.count)
    dif = ImageChops.difference(img, Image.new("RGB", img.size, fondo)).convert("L")
    mascara = dif.point(lambda v: 255 if v > 24 else 0)
    ocupacion = mascara.histogram()[255] / float(w * h)
    anillo = max(2, w // 200)
    bordes = [mascara.crop(b) for b in ((0, 0, w, anillo), (0, h - anillo, w, h), (0, 0, anillo, h), (w - anillo, 0, w, h))]
    toca = sum(b.histogram()[255] for b in bordes)
    problemas = []
    esperado = _hex_a_rgb(paleta()["fondo"])
    if any(abs(a - b) > 12 for a, b in zip(fondo, esperado)):
        problemas.append("El fondo no es el de la paleta (%s): agrega un <rect> de fondo completo" % paleta()["fondo"])
    if ocupacion < 0.02:
        problemas.append("El dibujo se ve casi vacío al renderizarlo")
    if toca > 40:
        problemas.append("El dibujo toca o se sale del borde del lienzo; deja un margen de al menos 12 px")
    return problemas, {"fondo": fondo, "ocupacion": ocupacion, "toca_borde": toca}


# ---------------------------------------------------------------- ejemplos que guían (los incluidos + los que Arché aprobó)
def _tokens(texto):
    texto = unicodedata.normalize("NFD", str(texto).lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return {t for t in re.findall(r"[a-z0-9]{3,}", texto)}


def _indices():
    """[(carpeta, clave, datos)] de los ejemplos incluidos y los propios."""
    salida = []
    for carpeta in (EJEMPLOS_INCLUIDOS, carpeta_ejemplos_propios()):
        idx = leer_json(carpeta / "indice.json", {})
        if isinstance(idx, dict):
            salida += [(carpeta, k, v) for k, v in idx.items() if isinstance(v, dict) and (carpeta / (k + ".svg")).is_file()]
    return salida


def elegir_ejemplos(tema, n=2, excluir=()):
    buscado = _tokens(tema)
    punt = []
    for carpeta, clave, d in _indices():
        if clave in excluir:
            continue
        propios = _tokens(d.get("tema", "")) | _tokens(" ".join(d.get("tags", [])))
        punt.append((len(buscado & propios), 0 if carpeta == EJEMPLOS_INCLUIDOS else 1, clave, carpeta, d))
    punt.sort(key=lambda x: (-x[0], -x[1], x[2]))               # a igual parecido, ganan los propios (aprobados con visión o por ti)
    salida = []
    for _, _, clave, carpeta, d in punt[:n]:
        try:
            salida.append({"clave": clave, "tema": d.get("tema", clave), "partes": d.get("partes", []),
                           "svg": (carpeta / (clave + ".svg")).read_text(encoding="utf-8")})
        except OSError:
            pass
    return salida


def guardar_ejemplo(clave, tema, partes, svg, tags=None):
    """Convierte un dibujo bueno en ejemplo propio: guiará los próximos."""
    c = carpeta_ejemplos_propios()
    c.mkdir(parents=True, exist_ok=True)
    (c / (clave + ".svg")).write_text(svg, encoding="utf-8")
    idx = leer_json(c / "indice.json", {})
    idx = idx if isinstance(idx, dict) else {}
    idx[clave] = {"tema": tema, "tags": sorted(tags or _tokens(tema)), "partes": list(partes)}
    escribir_json(c / "indice.json", idx)


# ---------------------------------------------------------------- pedir al modelo
def _id_limpio(texto):
    texto = unicodedata.normalize("NFD", str(texto).lower())
    texto = "".join(c for c in texto if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", texto).strip("-")


def pedir_checklist(objeto, etiquetas=None, contexto=""):
    """{'partes': [{'id','descripcion'}], 'composicion', 'errores_comunes'}: lo que el dibujo debe tener sí o sí."""
    from . import groq
    sistema = ("Eres un ilustrador técnico. Piensas qué partes debe tener sí o sí un dibujo esquemático. "
               'Responde SOLO JSON: {"partes":[{"id":"kebab-case","descripcion":"qué es y dónde va"}],'
               '"composicion":"una frase sobre cómo se distribuye el dibujo","errores_comunes":["error típico al dibujarlo"]}. '
               "Entre 3 y 10 partes; id solo con minúsculas, números y guiones; solo partes visibles y esenciales para reconocer el tema. "
               "Si el tema es un concepto o una escena (no un objeto), las partes son los elementos y sus conexiones (entradas, bloque, salida, flechas).")
    usuario = 'TEMA: "%s"\n' % objeto
    if etiquetas:
        usuario += "El video va a nombrar estas partes (inclúyelas, con ids propios): %s\n" % ", ".join(map(str, etiquetas))
    if contexto:
        usuario += "Descripción observada en imágenes de referencia reales: %s\n" % contexto
    ultimo = None
    for _ in range(2):
        try:
            datos = groq.pedir_json(sistema, usuario, temperatura=0.2, max_tokens=1500)
        except groq.ErrorGroq as e:
            ultimo = e
            continue
        partes, vistos = [], set()
        for p in (datos.get("partes") if isinstance(datos, dict) else None) or []:
            pid = _id_limpio(p.get("id", "") if isinstance(p, dict) else p)
            if pid and pid not in vistos:
                vistos.add(pid)
                partes.append({"id": pid, "descripcion": str(p.get("descripcion", ""))[:140] if isinstance(p, dict) else ""})
        if len(partes) >= 2:
            datos["partes"] = partes[:10]
            return datos
        ultimo = ValueError("La lista de partes salió vacía")
    raise ultimo


def _reglas():
    p = paleta()
    W, H = LIENZO
    return (
        "Reglas obligatorias:\n"
        '1. Responde SOLO JSON {"svg":"<svg ...>...</svg>"} con UN único <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d"> (comillas simples dentro del SVG si prefieres).\n' % (W, H)
        + "2. Sin <script>, sin <image>, sin enlaces ni fuentes externas.\n"
        '3. Primer elemento: <rect width="%d" height="%d" fill="%s"/> como fondo.\n' % (W, H, p["fondo"])
        + '4. Paleta: naranja %s para trazos, rojo oscuro %s para rellenos (con fill-opacity), texto %s. Trazos de 3 px con stroke-linecap y stroke-linejoin redondeados.\n' % (p["naranja"], p["rojo"], p["texto"])
        + "5. Cada parte de la lista es un elemento (o un <g>) con el id EXACTO indicado. Los id no se repiten.\n"
        "6. Dibujo centrado, margen de al menos 12 px; nada fuera del lienzo.\n"
        '7. Textos: font-family="DejaVu Sans, Arial, sans-serif", tamaño mínimo 10, text-anchor siempre explícito, sin montarse con otros textos ni con formas importantes. Pocos textos y cortos.\n'
        "8. Dibuja la forma real y reconocible con coordenadas calculadas; no inventes partes que no existen.\n")


def pedir_svg(objeto, checklist, ejemplos, notas="", problemas_previos=None, svg_previo=None, libre=False):
    """Devuelve (svg limpio o None, texto bruto)."""
    from . import groq
    partes_txt = "\n".join('- id="%s": %s' % (p["id"], p.get("descripcion", "")) for p in checklist["partes"])
    bloques = ['Dibuja un esquema vectorial limpio de: "%s".' % objeto]
    if libre:
        bloques.append("Es una ESCENA, no un objeto aislado: muestra todos los elementos de la frase y cómo se relacionan (flechas, cables, flujo).")
    bloques.append("Partes obligatorias (cada una con su id):\n" + partes_txt)
    if checklist.get("composicion"):
        bloques.append("Composición: " + str(checklist["composicion"]))
    if checklist.get("errores_comunes"):
        bloques.append("Errores típicos que debes evitar: " + "; ".join(map(str, checklist["errores_comunes"])))
    if notas:
        bloques.append("Indicaciones extra: " + notas)
    bloques.append(_reglas())
    for ej in ejemplos:
        bloques.append('Ejemplo ya verificado y bien hecho ("%s"). Imita su estilo y su forma de usar ids, NO copies su forma:\n```svg\n%s\n```'
                       % (ej["tema"], ej["svg"].strip()))
    if problemas_previos:
        bloques.append("Tu intento anterior tuvo estos problemas; corrígelos todos:\n- " + "\n- ".join(problemas_previos))
        if svg_previo:
            bloques.append("Este fue tu intento anterior (corrígelo en vez de empezar de cero):\n```svg\n" + svg_previo.strip()[:7000] + "\n```")
    sistema = "Eres un ilustrador vectorial experto en SVG. Respondes SOLO con el JSON pedido."
    r = groq.pedir_json(sistema, "\n\n".join(bloques), temperatura=0.35, max_tokens=6000)
    texto = r.get("svg") if isinstance(r, dict) else None
    if not isinstance(texto, str):
        texto = json.dumps(r, ensure_ascii=False)
    svg = extraer_svg(texto)
    return (limpiar_svg(svg) if svg else None), texto


# ---------------------------------------------------------------- referencias y visión (opcional)
def _modelo_vision():
    import os
    return os.environ.get("ARCHE_GROQ_VISION", "meta-llama/llama-4-scout-17b-16e-instruct")


_vision_caida = {"x": False}


def _pedir_vision(texto, imagenes_png, max_tokens=700):
    """JSON de un modelo con visión de Groq, o None si no hay clave, modelo o red (nunca frena el dibujo)."""
    if _vision_caida["x"]:
        return None
    import base64
    from . import groq
    if not groq.clave():
        return None
    import requests
    from PIL import Image
    contenido = [{"type": "text", "text": texto}]
    for datos in imagenes_png:
        im = Image.open(io.BytesIO(datos)).convert("RGB")
        im.thumbnail((512, 512))
        b = io.BytesIO()
        im.save(b, format="JPEG", quality=82)
        contenido.append({"type": "image_url", "image_url": {"url": "data:image/jpeg;base64," + base64.b64encode(b.getvalue()).decode()}})
    cuerpo = {"model": _modelo_vision(), "temperature": 0.1, "max_tokens": max_tokens,
              "messages": [{"role": "user", "content": contenido}], "response_format": {"type": "json_object"}}
    try:
        r = requests.post(groq.BASE + "/chat/completions", headers=groq._cabeceras(), json=cuerpo, timeout=90)
    except requests.RequestException:
        return None
    if r.status_code != 200:
        if r.status_code in (400, 403, 404):                     # modelo sin acceso o dado de baja: no insistir en esta sesión
            _vision_caida["x"] = True
        return None
    try:
        return groq._extraer_json(r.json()["choices"][0]["message"]["content"])
    except Exception:  # noqa: BLE001
        return None


def conseguir_referencias(consulta, n=3):
    """Hasta n imágenes reales (bytes PNG) del tema desde Wikimedia Commons. Lista vacía si no hay red o resultados."""
    try:
        from . import wikimedia
    except Exception:  # noqa: BLE001
        return []
    usadas, refs = set(), []
    for _ in range(n):
        try:
            r = wikimedia.buscar_imagen(consulta, usadas, minimo=1)
        except Exception:  # noqa: BLE001
            r = None
        if not r:
            break
        b = io.BytesIO()
        r[0].convert("RGB").save(b, format="PNG")
        refs.append(b.getvalue())
    return refs


def consenso_referencias(objeto, refs):
    """Quédate solo con las referencias que de verdad muestran el tema y coinciden entre sí. (índices válidos, descripción) o None."""
    d = _pedir_vision(
        'Te paso %d imágenes numeradas desde 0. Busco referencias de: "%s". Indica cuáles muestran realmente ese objeto, símbolo o esquema '
        "y describe qué tienen en común (forma general y partes clave; ignora colores y estilo). "
        'Responde SOLO JSON: {"indices_validos":[0,1],"descripcion":"...","partes_clave":["..."]}' % (len(refs), objeto), refs, 900)
    if not isinstance(d, dict):
        return None
    ok = [i for i in d.get("indices_validos", []) if isinstance(i, int) and 0 <= i < len(refs)]
    ctx = (str(d.get("descripcion", "")) + " Partes clave: " + ", ".join(map(str, d.get("partes_clave", [])))).strip()
    return ok, ctx


def comparar_con_referencias(objeto, png, refs):
    """{'similitud': 0-10, 'partes_que_faltan': [...], 'errores': [...]} o None si no hay visión."""
    d = _pedir_vision(
        'La PRIMERA imagen es un dibujo esquemático hecho por una IA de: "%s". Las %d siguientes son referencias reales. '
        "Evalúa si el dibujo representa correctamente el objeto: forma general, partes clave, proporciones y conexiones. "
        "No juzgues colores ni estilo. Sé exigente: 10 = indistinguible en estructura, 7 = correcto con detalles menores, 4 = reconocible pero con errores graves, 0 = no se parece. "
        'Responde SOLO JSON: {"similitud":0-10,"partes_que_faltan":["..."],"errores":["..."]}' % (objeto, len(refs)), [png] + list(refs), 900)
    if not isinstance(d, dict):
        return None
    try:
        d["similitud"] = float(d.get("similitud", 0))
    except (TypeError, ValueError):
        d["similitud"] = 0.0
    return d


# ---------------------------------------------------------------- el ciclo completo
def dibujar(objeto, etiquetas=None, progreso=lambda m: None, max_intentos=3, vision=True, libre=False, notas="", consulta=None, usar_cache=True):
    """Dibuja `objeto` en SVG. Devuelve {'estado','svg','png' (ruta),'problemas','nota','notas','intentos'} (png/svg vacíos si no hubo nada usable)."""
    from . import groq
    res = {"estado": "omitido", "svg": "", "png": "", "problemas": [], "nota": None, "notas": [], "intentos": 0, "objeto": objeto}
    clave = slug(objeto + ("|" + "|".join(map(str, etiquetas)) if etiquetas else ""), 60)
    carpeta = carpeta_cache() / clave
    if usar_cache and (carpeta / "resultado.json").is_file() and (carpeta / "final.png").is_file():
        antes = leer_json(carpeta / "resultado.json", {})
        if isinstance(antes, dict) and antes.get("estado") in ("aprobado", "aprobado_parcial"):
            antes["svg"], antes["png"] = (carpeta / "final.svg").read_text(encoding="utf-8"), str(carpeta / "final.png")
            return antes
    if not hay_motor():
        res["notas"].append("Falta un motor de render de SVG: pip install resvg-py")
        return res
    if not groq.disponible():
        res["notas"].append("Sin Groq no se puede dibujar en SVG.")
        return res
    carpeta.mkdir(parents=True, exist_ok=True)

    refs, ctx = [], ""
    if vision:                                           # referencias reales + comprobar que muestran el tema
        refs = conseguir_referencias(consulta or objeto, 3)
        if len(refs) >= 2:
            c = consenso_referencias(objeto, refs)
            if c:
                ok, ctx = c
                refs = [refs[i] for i in ok]
                progreso("   referencias reales: %d válidas" % len(refs))
            else:
                refs = []                                # sin visión no se puede saber si sirven
        else:
            refs = []
    comparar = vision and len(refs) >= 2

    try:
        checklist = pedir_checklist(objeto, etiquetas, ctx)
    except Exception as e:  # noqa: BLE001
        res["notas"].append("No pude obtener la lista de partes: %s" % str(e)[:120])
        return res
    ids = [p["id"] for p in checklist["partes"]]
    ejemplos = elegir_ejemplos(objeto, 2)
    probl_prev, svg_prev, mejor, mejor_clave = None, None, None, None
    for n in range(1, max_intentos + 1):
        res["intentos"] = n
        progreso("   SVG de «%s»: intento %d/%d" % (objeto, n, max_intentos))
        try:
            svg, bruto = pedir_svg(objeto, checklist, ejemplos, notas, probl_prev, svg_prev, libre)
        except Exception as e:  # noqa: BLE001
            res["notas"].append("Error del modelo en el intento %d: %s" % (n, str(e)[:120]))
            break
        if not svg:
            probl_prev, svg_prev = ["La respuesta no contenía un SVG válido (<svg>...</svg>)"], None
            continue
        probs, _ = validar_estructura(svg, ids)
        png = None
        try:
            png, _motor = renderizar(svg)
            if not any(p.startswith("SVG mal formado") for p in probs):
                probs += validar_render(png)[0]
        except ErrorRender as e:
            if not any(p.startswith("SVG mal formado") for p in probs):
                res["notas"].append(str(e))
                return res
        nota = None
        if not probs and png is not None and comparar:
            v = comparar_con_referencias(objeto, png, refs)
            if v is None:
                comparar = False
                res["notas"].append("Sin modelo de visión: se aprueba solo con las revisiones automáticas.")
            else:
                nota = v["similitud"]
                progreso("   revisión visual: %.0f/10" % nota)
                if nota < UMBRAL_VISION:
                    probs += ["Revisión visual %.0f/10 (se pide al menos %.0f)." % (nota, UMBRAL_VISION)]
                    probs += ["Falta: %s" % x for x in v.get("partes_que_faltan", [])[:4]] + ["Error: %s" % x for x in v.get("errores", [])[:4]]
        k = (len(probs), -(nota or 0))
        if png is not None and (mejor is None or k < mejor_clave):
            mejor, mejor_clave = (svg, png, probs, nota), k
        if not probs:
            break
        progreso("   %d problema(s): %s" % (len(probs), probs[0][:90]))
        probl_prev, svg_prev = probs, svg

    if mejor is None:
        return res
    svg, png, probs, nota = mejor
    res.update(svg=svg, problemas=probs, nota=nota)
    (carpeta / "final.svg").write_text(svg, encoding="utf-8")
    (carpeta / "final.png").write_bytes(png)
    res["png"] = str(carpeta / "final.png")
    if probs:
        res["estado"] = "rechazado"
    else:
        res["estado"] = "aprobado" if nota is not None else "aprobado_parcial"
        if res["estado"] == "aprobado":                  # lo verificado con referencias reales guía los próximos dibujos
            try:
                guardar_ejemplo(clave, objeto, ids, svg)
            except OSError:
                pass
    escribir_json(carpeta / "resultado.json", {k: v for k, v in res.items() if k not in ("svg",)})
    return res


def aceptar(objeto, etiquetas=None):
    """Promueve a ejemplo propio un dibujo ya hecho (después de que lo miraste). Devuelve True si existía."""
    clave = slug(objeto + ("|" + "|".join(map(str, etiquetas)) if etiquetas else ""), 60)
    carpeta = carpeta_cache() / clave
    if not (carpeta / "final.svg").is_file():
        return False
    svg = (carpeta / "final.svg").read_text(encoding="utf-8")
    ids = [el.get("id") for el, *_ in _recorrer(ET.fromstring(svg)) if el.get("id")]
    guardar_ejemplo(clave, objeto, ids, svg)
    shutil.copyfile(carpeta / "final.png", carpeta / "aceptado.png")
    return True
