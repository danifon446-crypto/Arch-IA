"""Estudio local del canal: una página web que corre SOLO en tu PC (127.0.0.1) para revisar y retocar los borradores.

  python canal.py estudio            (abre el navegador en http://127.0.0.1:8765)

Solo usa la librería estándar de Python + lo que ya usa el canal (Pillow). No publica nada en internet y no aprueba
videos: la aprobación se sigue haciendo a mano con `python canal.py aprobar N --confirmo`.
"""
import hmac
import io
import secrets
import socket
import json
import re
import shutil
import threading
import time
import traceback
import urllib.parse
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import audio, borrador, cierres, config, fuentes, iconos, ilustra, voz
from . import guion as G
from .util import ahora, contar_palabras, escribir_json, escribir_texto, leer_json, normalizar, slug

HOST, PUERTO = "127.0.0.1", 8765
HTML = Path(__file__).with_name("estudio.html")
MAX_CUERPO = 2 * 1024 * 1024                 # tope de una petición (2 MB)
RE_ID = re.compile(r"^[a-z0-9-]{1,80}$")
ARCHIVOS_VIDEO = {"video.mp4": "video/mp4", "portada.png": "image/png", "subtitulos.srt": "text/plain; charset=utf-8",
                  "REVISION.md": "text/plain; charset=utf-8", "voz_info.json": "application/json", "prueba_voz.wav": "audio/wav",
                  "musica.wav": "audio/wav", "mezcla.wav": "audio/wav"}
SECS = ("gancho", "dato", "usalo")
TONOS = ("", "verde", "ambar", "rojo", "azul")
REACCIONES = ("", "duda", "alerta", "ok")
REGIONES = ("", "europa", "mundo", "america_latina", "america_norte", "asia", "africa", "oriente_medio", "oceania")

# ---- esquema de escenas (lo que guion._limpiar_escenas acepta por tipo) ----------------------------------------
_c = lambda k, t="text", **kw: dict(k=k, t=t, **kw)
_ICO, _TXT = _c("icono", "icon"), _c("texto")
ESQUEMA = {
    "icono": dict(info="Un dibujo grande con título.", campos=[_c("icono", "icon"), _c("titulo"), _c("detalle"),
                  _c("efecto", "sel", op=["", "ondas", "pulso"]), _c("color", "sel", op=list(TONOS))]),
    "flujo": dict(info="2 o 3 elementos con flechas.", campos=[_c("titulo")],
                  listas=[dict(k="items", t="obj", max=3, cols=[_ICO, _TXT, _c("via"), _c("color", "sel", op=list(TONOS))])]),
    "hub": dict(info="Algo al centro y cosas alrededor.", campos=[_c("icono", "icon"), _c("titulo"),
                _c("efecto", "sel", op=["", "ondas", "pulso"]), _c("color", "sel", op=list(TONOS))],
                listas=[dict(k="items", t="obj", max=5, cols=[_ICO, _TXT, _c("color", "sel", op=list(TONOS))])]),
    "anatomia": dict(info="Un objeto con sus partes señaladas (x, y entre 0.2 y 0.8).", campos=[_c("icono", "icon"), _c("titulo")],
                     listas=[dict(k="items", t="obj", max=4, cols=[_TXT, _c("x", "num", paso=0.05), _c("y", "num", paso=0.05)])]),
    "proceso": dict(info="3 o 4 pasos en vertical.", campos=[_c("titulo")],
                    listas=[dict(k="items", t="obj", max=4, cols=[_ICO, _TXT, _c("color", "sel", op=list(TONOS))])]),
    "cifra": dict(info="Un número grande.", campos=[_c("titulo"), _c("detalle"), _c("icono", "icon"), _c("color", "sel", op=list(TONOS))]),
    "barras": dict(info="Comparar 2 a 4 cantidades.", campos=[_c("titulo")],
                   listas=[dict(k="items", t="obj", max=4, cols=[_TXT, _c("valor", "num", paso=1)])]),
    "lista": dict(info="2 a 4 puntos.", campos=[_c("titulo")], listas=[dict(k="items", t="str", max=4)]),
    "pasos": dict(info="2 a 4 acciones en orden.", campos=[_c("titulo")], listas=[dict(k="items", t="str", max=4)]),
    "comparar": dict(info="Mito (primero) contra realidad (segundo).", campos=[_c("titulo")],
                     listas=[dict(k="items", t="str", max=2)]),
    "foto": dict(info="Foto de Pexels (necesita clave); si no hay, pasa a icono.", campos=[_c("busqueda"), _c("titulo")]),
    "maqueta": dict(info="Pantalla real (navegador o mensaje) con focos.", campos=[
        _c("modelo", "sel", op=["navegador", "mensaje"]), _c("url"), _c("pagina"), _c("seguro", "bool"), _c("remitente"),
        _c("texto"), _c("enlace")],
        listas=[dict(k="foco", t="obj", max=4, cols=[
            _c("parte", "sel", op=["candado", "esquema", "subdominio", "dominio", "ruta", "pestana", "pagina", "remitente", "texto", "enlace"]),
            _TXT])]),
    "linea_tiempo": dict(info="3 a 5 hechos con fecha.", campos=[_c("titulo")],
                         listas=[dict(k="items", t="obj", max=6, cols=[_c("fecha"), _TXT])]),
    "mapa": dict(info="Países resaltados (nombres en español).", campos=[_c("region", "sel", op=list(REGIONES)), _c("titulo")],
                 listas=[dict(k="items", t="obj", max=8, cols=[_c("pais"), _c("grupo", "num", paso=1), _TXT]),
                         dict(k="leyenda", t="str", max=4),
                         dict(k="flechas", t="obj", max=4, cols=[_c("de"), _c("a")])]),
    "ejemplo": dict(info="Una persona viviendo el caso.", campos=[_c("personaje"), _c("reaccion", "sel", op=["duda", "alerta", "ok"]),
                    _c("icono", "icon"), _c("texto"), _c("titulo")]),
    "vineta": dict(info="Mini historia de 2 o 3 cuadros.", campos=[_c("personaje"), _c("titulo")],
                   listas=[dict(k="items", t="obj", max=3, cols=[_ICO, _TXT, _c("reaccion", "sel", op=list(REACCIONES))])]),
    "ilustracion": dict(info="Dibujo de un objeto con partes rotuladas (se busca en la biblioteca de Ilustraciones).",
                        campos=[_c("objeto"), _c("titulo")], listas=[dict(k="etiquetas", t="str", max=5)]),
}


# ---- utilidades -----------------------------------------------------------------------------------------------
class Error(Exception):
    def __init__(self, msg, codigo=400):
        super().__init__(msg)
        self.codigo = codigo


def id_valido(vid):
    """Solo [a-z0-9-] y debe ser una carpeta que exista DENTRO de config.VIDEOS."""
    if not isinstance(vid, str) or not RE_ID.match(vid):
        raise Error("Identificador de video no válido.", 400)
    raiz = config.VIDEOS.resolve()
    d = (config.VIDEOS / vid).resolve()
    if d.parent != raiz or not (d / "estado.json").is_file():
        raise Error("No existe ese video.", 404)
    return vid


def cargar(vid):
    est = borrador.leer(id_valido(vid))
    if not isinstance(est, dict) or not isinstance(est.get("guion"), dict):
        raise Error("Ese video todavía no tiene guion.", 409)
    return est


def hay_tarea_pesada(vid=None):
    with _LOCK:
        for t in TAREAS.values():
            if t["clase"] == "pesada" and t["estado"] == "corriendo" and (vid is None or t.get("video") == vid):
                return t
    return None


def resumen(est):
    d = borrador.carpeta(est["id"])
    g = est.get("guion") or {}
    return {"id": est["id"], "tema": est.get("tema", ""), "categoria": est.get("categoria", ""), "estado": est.get("estado", ""),
            "duracion": est.get("duracion"), "editado": est.get("editado"), "creado": est.get("creado"),
            "video": (d / "video.mp4").is_file(), "portada": (d / "portada.png").is_file(),
            "verificado": bool((est.get("verificacion") or {}).get("ok")), "titulo": g.get("titulo", ""),
            "escenas": len(g.get("escenas") or []), "error": est.get("error")}


def palabras(g, cierre):
    n = {k: contar_palabras(g.get(k, "")) for k in ("gancho", "dato", "usalo")}
    n["cierre"] = contar_palabras(cierre or "")
    try:
        n["quiz"] = G.palabras_quiz(g) if isinstance(g.get("quiz"), dict) else 0
    except (KeyError, TypeError, IndexError):
        n["quiz"] = 0                                      # quiz a medio escribir
    n["total"] = sum(n.values())
    n["min"], n["max"] = config.PALABRAS_MIN, config.PALABRAS_MAX
    return n


def _txt(v, n=2000):
    return " ".join(str(v if v is not None else "").split())[:n]


def limpiar_guion(nuevo, viejo, nfuentes):
    """Combina lo que mandó la página con el guion guardado. Conserva campos desconocidos; valida los que arman el video."""
    if not isinstance(nuevo, dict):
        raise Error("El guion debe ser un objeto.")
    g = dict(viejo)
    for k in ("gancho", "dato", "usalo"):
        if k in nuevo:
            g[k] = _txt(nuevo[k], 1500)
        if not g.get(k):
            raise Error("El texto de «%s» no puede quedar vacío." % k)
    for k in ("aviso", "titulo", "titulo_publicacion", "descripcion", "angulo", "fuente_corta", "alcance"):
        if k in nuevo:
            g[k] = _txt(nuevo[k], 600)
    if "pantalla" in nuevo and isinstance(nuevo["pantalla"], dict):
        g["pantalla"] = {k: _txt(nuevo["pantalla"].get(k, ""), 120) for k in SECS}
    if "hashtags" in nuevo and isinstance(nuevo["hashtags"], list):
        g["hashtags"] = [_txt(h, 40) for h in nuevo["hashtags"] if _txt(h, 40)][:8]
    if "aperturas" in nuevo and isinstance(nuevo["aperturas"], list):
        g["aperturas"] = [{"forma": _txt(a.get("forma", ""), 60), "frase": _txt(a.get("frase", ""), 200)}
                          for a in nuevo["aperturas"] if isinstance(a, dict)]
    if "alerta" in nuevo:
        a = nuevo["alerta"]
        if not a:
            g.pop("alerta", None)
        elif isinstance(a, dict):
            if a.get("nivel") not in ("cuidado", "atencion") or not _txt(a.get("titulo")) or not _txt(a.get("frase")):
                raise Error("Alerta incompleta: necesita nivel (cuidado o atencion), título y frase. Si no la quieres, desmarca «Incluir alerta».")
            g["alerta"] = {"nivel": a["nivel"], "titulo": _txt(a["titulo"], 16), "frase": _txt(a["frase"], 90)}
    if "quiz" in nuevo:
        q = nuevo["quiz"]
        if not q:
            g.pop("quiz", None)
        elif isinstance(q, dict):
            ops = [_txt(o, 60) for o in (q.get("opciones") or [])]
            try:
                c = int(q.get("correcta"))
            except (TypeError, ValueError):
                c = -1
            if (not _txt(q.get("pregunta")) or len(ops) != 3 or not all(ops) or len({o.lower() for o in ops}) != 3
                    or not 0 <= c <= 2 or not _txt(q.get("explica"))):
                raise Error("Quiz incompleto: pregunta, 3 opciones distintas y no vacías, la correcta (A, B o C) y la explicación. "
                            "Si no lo quieres, desmarca «Incluir quiz».")
            g["quiz"] = {"pregunta": _txt(q["pregunta"], 160), "opciones": ops, "correcta": c, "explica": _txt(q["explica"], 260)}
    if "afirmaciones" in nuevo and isinstance(nuevo["afirmaciones"], list):
        af = []
        for a in nuevo["afirmaciones"]:
            if not isinstance(a, dict) or not _txt(a.get("texto")):
                continue
            try:
                f = int(a.get("fuente", 0))
            except (TypeError, ValueError):
                f = 0
            af.append({"texto": _txt(a["texto"], 400), "fuente": f if f >= 0 else 0, "cita": _txt(a.get("cita", ""), 500)})
        g["afirmaciones"] = af
    if "escenas" in nuevo:
        g["escenas"], aviso = limpiar_escenas(nuevo["escenas"], g)
        g["_avisos_escenas"] = aviso
    return g


def limpiar_escenas(lista, g):
    """Valida la lista. Si guion._limpiar_escenas la deja igual (mismo número y tipos) se guarda la versión normalizada;
    si cambiaría algo, se guarda LO QUE ESCRIBISTE y se devuelve el aviso (así no se pierde nada sin que lo sepas)."""
    if not isinstance(lista, list) or len(lista) > 30:
        raise Error("Las escenas deben ser una lista de hasta 30.")
    crudas = []
    for e in lista:
        if not isinstance(e, dict) or e.get("sec") not in SECS or e.get("tipo") not in ESQUEMA:
            raise Error("Hay una escena sin sección (gancho, dato o usalo) o con un tipo desconocido.")
        crudas.append(json.loads(json.dumps(e)))
    aviso = []
    try:
        limpias = G._limpiar_escenas(dict(g, escenas=json.loads(json.dumps(crudas))))
    except Exception as ex:
        limpias, aviso = None, ["La validación automática falló: %s" % ex]
    if limpias is not None:
        mismas = (len(limpias) == len(crudas) and sorted(e["tipo"] for e in limpias) == sorted(e["tipo"] for e in crudas))
        if mismas:
            return limpias, []
        aviso.append("Guardé tus escenas tal cual, pero el validador del canal las cambiaría (%d → %d escenas; tipos incompletos pasan a «icono» "
                     "y se exige 5 o más escenas en las 3 secciones). Revisa que cada escena tenga sus campos." % (len(crudas), len(limpias)))
    return crudas, aviso


def guardar_video(vid, cuerpo):
    if hay_tarea_pesada(vid):
        raise Error("Hay una tarea en curso para este video; espera a que termine.", 409)
    est = cargar(vid)
    fts = leer_json(borrador.carpeta(vid) / "fuentes_texto.json", [])
    cierre = est.get("cierre", "")
    if "cierre" in cuerpo:
        cierre = _txt(cuerpo["cierre"], 500)
        if not cierre:
            raise Error("El cierre no puede quedar vacío.")
    g = limpiar_guion(cuerpo.get("guion", {}), est["guion"], len(fts))
    try:                                                   # copia de seguridad del estado anterior
        shutil.copy2(borrador.carpeta(vid) / "estado.json", borrador.carpeta(vid) / "estado.previo.json")
    except OSError:
        pass
    avisos = g.pop("_avisos_escenas", [])
    est.update(guion=g, cierre=cierre, editado=ahora())
    if cuerpo.get("toque_humano"):
        est["toque_humano"] = True
    est["verificacion"] = borrador._verificar(g, fts, est["categoria"])
    borrador.guardar(est)
    escribir_texto(borrador.carpeta(vid) / "REVISION.md", borrador.hoja_revision(est))
    return {"ok": True, "avisos": avisos, "verificacion": est["verificacion"], "palabras": palabras(g, cierre),
            "problemas": G.validar(g, contar_palabras(cierre)), "editado": est["editado"], "guion": g, "cierre": cierre}


# ---- tareas largas (hilos) ----------------------------------------------------------------------------------
TAREAS = {}
_LOCK = threading.Lock()
_ULTIMO = [0]


def nueva_tarea(tipo, clase, titulo, video=None):
    with _LOCK:
        for t in TAREAS.values():
            if t["clase"] == clase and t["estado"] == "corriendo":
                raise Error("Ya hay una tarea %s en curso: «%s». Espera a que termine." % (
                    "pesada" if clase == "pesada" else "de dibujo", t["titulo"]), 409)
        _ULTIMO[0] += 1
        tid = "t%d" % _ULTIMO[0]
        TAREAS[tid] = {"id": tid, "tipo": tipo, "clase": clase, "titulo": titulo, "video": video, "estado": "corriendo",
                       "pct": None, "mensajes": [], "inicio": time.time(), "fin": None, "error": None, "resultado": None}
        for k in sorted(TAREAS)[:-30]:                      # no acumular indefinidamente
            if TAREAS[k]["estado"] != "corriendo":
                TAREAS.pop(k, None)
        return TAREAS[tid]


def lanzar(tarea, fn):
    def progreso(msg):
        msg = str(msg)
        m = re.search(r"(\d+)%", msg)
        with _LOCK:
            if m:
                tarea["pct"] = int(m.group(1))
                if tarea["mensajes"] and "%" in tarea["mensajes"][-1][1]:
                    tarea["mensajes"][-1] = (time.time(), msg)
                    return
            tarea["mensajes"].append((time.time(), msg))

    def correr():
        try:
            res = fn(progreso)
            with _LOCK:
                tarea.update(estado="listo", resultado=res, pct=100)
        except Exception as ex:
            traceback.print_exc()
            with _LOCK:
                tarea.update(estado="error", error="%s: %s" % (type(ex).__name__, str(ex)[:500]))
        finally:
            tarea["fin"] = time.time()
    threading.Thread(target=correr, daemon=True).start()


def vista_tarea(t, desde=0):
    with _LOCK:
        d = {k: v for k, v in t.items() if k != "mensajes"}
        d["mensajes"] = [m[1] for m in t["mensajes"][desde:]]
        d["n"] = len(t["mensajes"])
        d["seg"] = round((t["fin"] or time.time()) - t["inicio"], 1)
        return d


# ---- imágenes ---------------------------------------------------------------------------------------------------
_RENDER = threading.Lock()                  # escenas.dibujar usa estado global (FOCO, cachés): una vista previa a la vez
_ICONOS = {}


def png(im):
    b = io.BytesIO()
    im.save(b, "PNG")
    return b.getvalue()


def icono_png(nombre, tono="", s=96):
    if nombre not in iconos.ICONOS or tono not in TONOS:
        raise Error("Icono desconocido.", 404)
    clave = (nombre, tono, s)
    if clave not in _ICONOS:
        im = iconos.icono(nombre, tono)
        _ICONOS[clave] = png(im.resize((s, s)))
    return _ICONOS[clave]


def vista_escena(cuerpo):
    from . import escenas
    if hay_tarea_pesada():
        raise Error("Hay un video montándose: la vista previa de escenas espera a que termine (comparten memoria).", 409)
    e = cuerpo.get("escena")
    if not isinstance(e, dict):
        raise Error("Falta la escena.")
    e = json.loads(json.dumps(e))
    try:
        t = min(max(float(cuerpo.get("t", 1.0)), 0.0), 30.0)
        dur = min(max(float(cuerpo.get("dur", 4.0)), 0.5), 30.0)
        ancho = int(min(max(int(cuerpo.get("ancho", 540)), 180), 1080))
    except (TypeError, ValueError):
        raise Error("Parámetros numéricos no válidos.")
    if e.get("tipo") == "ilustracion" and not ilustra.validar(e.get("dibujo")) and not (e.get("svg_png") and Path(str(e.get("svg_png"))).is_file()):
        e.pop("dibujo", None)
        sp = ilustra.buscar(e.get("objeto") or e.get("titulo") or "")     # solo biblioteca: la vista previa nunca llama a Groq
        if sp:
            e["dibujo"] = sp
        else:
            raise Error("No hay dibujo para «%s» en la biblioteca. Se pedirá a Groq al rehacer; o dibújalo en la pestaña Ilustraciones." % (e.get("objeto") or ""), 422)
    if e.get("tipo") == "foto" and not e.get("archivo"):
        e["tipo"] = "icono"
    with _RENDER:
        try:
            im = escenas.dibujar(e, t, escenas.fondo_base().copy(), 0.3, dur, 0)
        except Exception as ex:
            raise Error("No se pudo dibujar la escena: %s: %s" % (type(ex).__name__, str(ex)[:200]), 422)
        if ancho != im.width:
            im = im.resize((ancho, int(im.height * ancho / im.width)))
        return png(im)


# ---- ilustraciones -----------------------------------------------------------------------------------------------
def ilus_leer(clave):
    bib = ilustra.biblioteca()
    if clave not in bib:
        raise Error("No existe esa ilustración.", 404)
    v = bib[clave]
    return {"clave": clave, "objeto": v.get("objeto", clave), "alias": v.get("alias", []), "formas": v.get("formas", []),
            "etiquetas": v.get("etiquetas", []), "interior": v.get("interior"),
            "propia": (ilustra.carpeta_usuario() / (clave + ".json")).is_file()}


def ilus_guardar(cuerpo):
    objeto = _txt(cuerpo.get("objeto", ""), 40)
    if not objeto:
        raise Error("Ponle un nombre al objeto.")
    spec = {"objeto": objeto, "alias": [_txt(a, 40) for a in (cuerpo.get("alias") or []) if _txt(a, 40)][:8],
            "formas": cuerpo.get("formas"), "etiquetas": cuerpo.get("etiquetas") or []}
    if not ilustra.validar(spec):
        raise Error("El dibujo exterior necesita al menos 5 formas válidas.")
    ruta = ilustra.guardar(objeto, spec)
    inter = cuerpo.get("interior")
    if inter:                                              # ilustra.guardar descarta «interior»: se añade al archivo ya escrito
        v = ilustra.validar(inter)
        if not v:
            raise Error("El interior necesita al menos 5 formas válidas (o quítalo).")
        d = leer_json(ruta, {})
        d["interior"] = {"formas": v["formas"], "etiquetas": v["etiquetas"]}
        escribir_json(ruta, d)
    return {"ok": True, "clave": Path(ruta).stem, "ruta": ruta}


def ilus_png(cuerpo):
    spec = ilustra.validar(cuerpo)
    if not spec:
        raise Error("Con menos de 5 formas válidas no se puede dibujar todavía.", 422)
    return png(ilustra.dibujo_png(spec, 480))


# ---- ajustes ---------------------------------------------------------------------------------------------------------
def ajustes_estado():
    guardados = leer_json(config.AJUSTES_ARCHIVO, {})
    guardados = config.ajustes_validos(guardados) if isinstance(guardados, dict) else {}
    return {"actuales": {k: getattr(config, k) for k in config.AJUSTES_PERMITIDOS}, "defecto": config.AJUSTES_DEFECTO,
            "guardados": guardados, "archivo": str(config.AJUSTES_ARCHIVO), "rangos": config.AJUSTES_RANGOS}


def ajustes_guardar(cuerpo):
    vals = cuerpo.get("valores")
    if not isinstance(vals, dict):
        raise Error("Faltan los valores.")
    validos = config.ajustes_validos(vals)
    rechazados = sorted(k for k in vals if k not in validos)
    previos = config.ajustes_validos(leer_json(config.AJUSTES_ARCHIVO, {}) or {})
    previos.update(validos)
    for k in cuerpo.get("quitar") or []:
        previos.pop(k, None)
    escribir_json(config.AJUSTES_ARCHIVO, previos)
    for k in config.AJUSTES_PERMITIDOS:                   # se aplica ya mismo en este proceso
        setattr(config, k, previos.get(k, config.AJUSTES_DEFECTO.get(k)))
    r = ajustes_estado()
    r["rechazados"] = rechazados
    return r


# ---- acciones sobre un video ------------------------------------------------------------------------------------------
def exportar(vid):
    est = cargar(vid)
    d = borrador.carpeta(vid)
    dest = config.BASE / "exportados" / vid
    dest.mkdir(parents=True, exist_ok=True)
    copiados, faltan = [], []
    for n in ("video.mp4", "portada.png", "subtitulos.srt", "REVISION.md"):
        if (d / n).is_file():
            shutil.copy2(d / n, dest / n)
            copiados.append(n)
        else:
            faltan.append(n)
    return {"ok": bool(copiados), "ruta": str(dest), "copiados": copiados, "faltan": faltan, "estado": est.get("estado")}


def comando_aprobar(vid):
    n = vid.split("-")[0].lstrip("0") or "0"
    est = cargar(vid)
    inf = est.get("verificacion") or {}
    pasos = ["Primero revisa REVISION.md y di: «confirmo los datos del video %s»." % vid.split("-")[0]]
    if not inf.get("ok"):
        pasos.append("La comprobación automática no quedó limpia (%s). Si ya lo verificaste tú a mano, "
                     "di «confirmo los datos del video %s sin verificar»." % (inf.get("motivo") or "…", vid.split("-")[0]))
    if not est.get("toque_humano"):
        pasos.append("Aún no agregaste tu toque. Un video hecho solo por automatismos es justo lo que las plataformas dejan de monetizar. "
                     "Usa «toque video %s: …» o aprueba «sin toque» si lo decides así." % vid.split("-")[0])
    base = "python canal.py aprobar %s --confirmo" % n
    return {"comando": base, "con_sin_verificar": base + " --sin-verificar" if not inf.get("ok") else None,
            "con_sin_toque": base + " --sin-toque" if not est.get("toque_humano") else None,
            "confirmaciones": pasos, "estado": est.get("estado"),
            "texto": "El estudio NO aprueba ni publica nada. Cuando hayas comprobado todo, ejecútalo tú en una terminal."}


# ---- API ------------------------------------------------------------------------------------------------------------------
def _fuente_manual(vid, cuerpo):
    fts = leer_json(borrador.carpeta(vid) / "fuentes_texto.json", [])
    url = _txt(cuerpo.get("url", ""), 500)
    texto = str(cuerpo.get("texto", "") or "").strip()
    if not texto and url:
        if not re.match(r"^https?://", url):
            raise Error("La URL debe empezar por http:// o https://")
        d = fuentes.descargar(url)                         # trae su propia protección contra redes privadas
        if not d:
            raise Error("No pude leer esa página (%s). Pega el texto a mano." % "; ".join(fuentes.diag[-2:])[:200], 422)
        texto = d["texto"]
        url = d["url"]
    if len(texto) < 40:
        raise Error("Pega al menos un párrafo de la fuente (o una URL que se pueda descargar).")
    fz = "fuerte" if cuerpo.get("fuerte") else (fuentes.fuerza(url) if url else "debil")
    fts.append({"url": url or "manual://texto-pegado", "texto": texto[:200000], "fuerza": fz})
    escribir_json(borrador.carpeta(vid) / "fuentes_texto.json", fts)
    est = cargar(vid)
    est["fuentes"] = list(est.get("fuentes") or []) + [{"url": fts[-1]["url"], "fuerza": fz,
                                                        "nombre": fuentes.nombre_corto(url) if url else "Manual"}]
    borrador.guardar(est)
    return {"indice": len(fts) - 1}


def _buscar_cita(vid, cuerpo):
    fts = leer_json(borrador.carpeta(vid) / "fuentes_texto.json", [])
    try:
        i = int(cuerpo.get("fuente", 0))
    except (TypeError, ValueError):
        i = -1
    cita = str(cuerpo.get("cita", "") or "").strip()
    if not 0 <= i < len(fts):
        raise Error("Esa fuente no existe (índice %s)." % cuerpo.get("fuente"), 404)
    if not cita:
        raise Error("La cita está vacía.")
    texto = fts[i]["texto"]
    patron = r"\s+".join(re.escape(w) for w in cita.split())
    m = re.search(patron, texto, re.IGNORECASE)
    return {"literal": bool(m), "inicio": m.start() if m else None, "fin": m.end() if m else None,
            "respaldada": bool(fuentes.cita_respaldada(cita, texto))}


def detalle_video(vid):
    est = cargar(vid)
    d = borrador.carpeta(vid)
    fts = leer_json(d / "fuentes_texto.json", [])
    return {"est": est, "fuentes_texto": fts, "palabras": palabras(est["guion"], est.get("cierre", "")),
            "problemas": G.validar(est["guion"], contar_palabras(est.get("cierre", ""))),
            "archivos": {n: (d / n).is_file() for n in ARCHIVOS_VIDEO}, "tarea": (hay_tarea_pesada(vid) or {}).get("id"),
            "voz_info": leer_json(d / "voz_info.json", None),
            "medios": {"propios": borrador.medios_validos(est.get("medios")),
                       "base": {k: getattr(config, k, None) for k in borrador.MEDIOS_CLAVES},
                       "voces": list(borrador.VOCES_OK), "semilla": est.get("semilla")}}


def api_get(ruta, q):
    if ruta == "/api/videos":
        return {"videos": [resumen(e) for e in borrador.listar()], "tarea": (hay_tarea_pesada() or {}).get("id"),
                "base": str(config.BASE)}
    if ruta == "/api/esquema":
        from . import temas
        return {"categorias": temas.CATEGORIAS, "tipos": ESQUEMA, "secs": SECS, "tonos": TONOS, "iconos": iconos.NOMBRES, "reacciones": REACCIONES}
    if ruta == "/api/cierres":
        return {"cierres": cierres.todos(), "validos": [cierres.valido(c) for c in cierres.todos()]}
    if ruta == "/api/ilustraciones":
        bib = ilustra.biblioteca()
        return {"lista": [{"clave": k, "objeto": v.get("objeto", k), "propia": (ilustra.carpeta_usuario() / (k + ".json")).is_file(),
                           "interior": bool(v.get("interior"))} for k, v in sorted(bib.items())], "paleta": sorted(ilustra.PAL)}
    if ruta == "/api/ajustes":
        return ajustes_estado()
    if ruta == "/api/tareas":
        return {"tareas": [vista_tarea(t) for t in list(TAREAS.values())[-10:]]}
    m = re.fullmatch(r"/api/tareas/(t\d+)", ruta)
    if m:
        t = TAREAS.get(m.group(1))
        if not t:
            raise Error("No existe esa tarea.", 404)
        return vista_tarea(t, int((q.get("desde") or ["0"])[0]) if (q.get("desde") or ["0"])[0].isdigit() else 0)
    m = re.fullmatch(r"/api/ilustracion/([a-z0-9_-]{1,60})", ruta)
    if m:
        return ilus_leer(m.group(1))
    m = re.fullmatch(r"/api/video/([a-z0-9-]{1,80})", ruta)
    if m:
        return detalle_video(m.group(1))
    m = re.fullmatch(r"/api/video/([a-z0-9-]{1,80})/aprobar", ruta)
    if m:
        return comando_aprobar(m.group(1))
    raise Error("No existe ese endpoint.", 404)


def api_post(ruta, c):
    if not isinstance(c, dict):
        raise Error("El cuerpo debe ser un objeto JSON.")
    m = re.fullmatch(r"/api/video/([a-z0-9-]{1,80})/(\w+)", ruta)
    if m:
        vid, accion = m.groups()
        id_valido(vid)
        if accion == "guardar":
            return guardar_video(vid, c)
        if accion == "validar":
            est = cargar(vid)
            g = dict(est["guion"])
            for k in ("gancho", "dato", "usalo"):
                g[k] = _txt((c.get("guion") or {}).get(k, g[k]), 1500)
            for k in ("quiz", "alerta", "afirmaciones", "escenas", "pantalla"):
                if k in (c.get("guion") or {}):
                    g[k] = c["guion"][k]
            cierre = _txt(c.get("cierre", est.get("cierre", "")), 500)
            try:
                probs = G.validar(g, contar_palabras(cierre))
            except Exception as ex:
                probs = ["No pude validar: %s" % ex]
            return {"palabras": palabras(g, cierre), "problemas": probs}
        if accion == "verificar":
            est = cargar(vid)
            fts = leer_json(borrador.carpeta(vid) / "fuentes_texto.json", [])
            g = dict(est["guion"])
            if isinstance(c.get("guion"), dict):
                g = limpiar_guion({k: v for k, v in c["guion"].items() if k != "escenas"}, g, len(fts))
            return {"verificacion": borrador._verificar(g, fts, est["categoria"])}
        if accion == "buscar_cita":
            return _buscar_cita(vid, c)
        if accion == "fuente":
            r = _fuente_manual(vid, c)
            est = cargar(vid)
            fts = leer_json(borrador.carpeta(vid) / "fuentes_texto.json", [])
            est["verificacion"] = borrador._verificar(est["guion"], fts, est["categoria"])
            borrador.guardar(est)
            r.update(fuentes_texto=fts, verificacion=est["verificacion"], fuentes=est["fuentes"])
            return r
        if accion == "medios":
            est = cargar(vid)
            est["medios"] = borrador.medios_validos(c.get("medios") or {})
            est["editado"] = borrador.ahora()
            borrador.guardar(est)
            return {"medios": est["medios"]}
        if accion == "probar_voz":
            est = cargar(vid)
            frase = _txt(c.get("texto", ""), 400) or est["guion"].get("gancho", "")
            if len(frase) < 4:
                raise Error("Escribe una frase para probar.")
            if hay_tarea_pesada(vid):
                raise Error("Hay un trabajo pesado en marcha para este video.", 409)
            t = nueva_tarea("probar_voz", "pesada", "Probar voz: " + vid, vid)

            def hacer(p):
                d = borrador.carpeta(vid)
                with borrador.con_medios(est):
                    p("Generando la frase con la voz elegida…")
                    info = voz.sintetizar({"gancho": frase}, d / "_prueba")
                    sal = audio.robotizar(info["audio"], d / "prueba_voz.wav", config.VOZ_ROBOT) if config.VOZ_ROBOT else info["audio"]
                    if str(sal) != str(d / "prueba_voz.wav"):
                        import shutil
                        shutil.copyfile(sal, d / "prueba_voz.wav")
                return {"id": vid, "duracion": round(info["duracion"], 1)}
            lanzar(t, hacer)
            return {"tarea": t["id"]}
        if accion == "exportar":
            return exportar(vid)
        if accion == "rehacer":
            est = cargar(vid)
            if est.get("estado") not in ("borrador", "error"):
                raise Error("Solo se rehacen borradores (este está en «%s»)." % est.get("estado"), 409)
            t = nueva_tarea("rehacer", "pesada", "Rehacer todo: " + vid, vid)
            lanzar(t, lambda p: {"id": vid, "estado": borrador.armar_medios(vid, p).get("estado")})
            return {"tarea": t["id"]}
        raise Error("No existe esa acción.", 404)
    if ruta == "/api/producir":
        tema = _txt(c.get("tema", ""), 200)
        if len(tema) < 4:
            raise Error("Escribe un tema (al menos 4 letras).")
        cat = _txt(c.get("categoria", ""), 30) or None
        url = _txt(c.get("fuente_url", ""), 500) or None
        if url and not re.match(r"^https?://", url):
            raise Error("La fuente debe ser una URL http(s).")
        toque, alcance = _txt(c.get("toque", ""), 400), _txt(c.get("alcance", "Global"), 40) or "Global"
        t = nueva_tarea("producir", "pesada", "Nuevo video: " + tema)
        lanzar(t, lambda p: {"id": borrador.producir(tema, cat, alcance, url, toque, progreso=p)["id"]})
        return {"tarea": t["id"]}
    if ruta == "/api/escena/vista":
        return ("png", vista_escena(c))
    if ruta == "/api/ilustracion/vista":
        return ("png", ilus_png(c))
    if ruta == "/api/ilustracion/guardar":
        return ilus_guardar(c)
    if ruta == "/api/ilustracion/dibujar":
        objeto = _txt(c.get("objeto", ""), 40)
        if not objeto:
            raise Error("Escribe el nombre del objeto.")
        partes = [_txt(p, 30) for p in (c.get("partes") or []) if _txt(p, 30)][:6] or None
        t = nueva_tarea("dibujar", "dibujo", "Dibujar «%s» con Groq" % objeto)

        def hacer(p):
            sp = ilustra.generar(objeto, partes, p)
            if not sp:
                raise RuntimeError("Groq no devolvió un dibujo válido (¿hay clave y conexión?). Mira los mensajes.")
            return {"clave": slug(normalizar(objeto), 40)}
        lanzar(t, hacer)
        return {"tarea": t["id"]}
    if ruta == "/api/ajustes":
        return ajustes_guardar(c)
    raise Error("No existe ese endpoint.", 404)


# ---- servidor -----------------------------------------------------------------------------------------------------------
PAGINA_CLAVE = """<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Estudio ARCHÉ</title><body style="font-family:system-ui;background:#111;color:#eee;display:grid;place-items:center;min-height:100vh;margin:0">
<form id="f" style="width:min(320px,86vw)"><h2>Estudio ARCHÉ EXPLICA</h2><p>Escribe la clave que sale en la consola del PC.</p>
<input id="p" inputmode="numeric" autocomplete="off" style="width:100%;font-size:28px;padding:10px;text-align:center;box-sizing:border-box">
<button style="width:100%;margin-top:10px;font-size:18px;padding:10px;background:#e8681a;border:0;color:#fff;border-radius:8px">Entrar</button>
<p id="m" style="color:#f77"></p></form><script>
f.onsubmit=async e=>{e.preventDefault();const r=await fetch('/login',{method:'POST',headers:{'Content-Type':'application/json','X-Estudio':'1'},body:JSON.stringify({pin:p.value.trim()})});
if(r.ok)location.reload();else{try{m.textContent=(await r.json()).error}catch(x){m.textContent='Error'}}}</script></body></html>"""


class Manejador(BaseHTTPRequestHandler):
    server_version = "EstudioArche"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):                    # silencio salvo errores
        pass

    def _host_ok(self):
        h = (self.headers.get("Host") or "").lower()
        if getattr(self.server, "red", False):          # modo celular: vale cualquier dirección privada de tu red en este puerto
            nombre, _, pto = h.rpartition(":")
            return pto == str(self.server.server_port) and bool(re.fullmatch(
                r"(127\.0\.0\.1|localhost|10\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)", nombre))
        return h in ("127.0.0.1:%d" % self.server.server_port, "localhost:%d" % self.server.server_port)

    def _enviar(self, codigo, cuerpo, tipo="application/json; charset=utf-8", extra=None):
        self.send_response(codigo)
        self.send_header("Content-Type", tipo)
        self.send_header("Content-Length", str(len(cuerpo)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; media-src 'self'; "
                         "style-src 'self' 'unsafe-inline'; script-src 'self' 'unsafe-inline'; connect-src 'self'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(cuerpo)

    def _autorizado(self):
        """Sin modo celular: siempre. Con modo celular: desde este mismo PC, o con la cookie que da la clave."""
        srv = self.server
        if not getattr(srv, "red", False) or self.client_address[0] in ("127.0.0.1", "::1"):
            return True
        for parte in (self.headers.get("Cookie") or "").split(";"):
            k, _, v = parte.strip().partition("=")
            if k == "estudio_sesion" and any(hmac.compare_digest(v, t) for t in srv.sesiones):
                return True
        return False

    def _login(self):
        srv, ip = self.server, self.client_address[0]
        ahora_t = time.time()
        srv.fallos[ip] = [t for t in srv.fallos.get(ip, []) if ahora_t - t < 600]
        if len(srv.fallos[ip]) >= 5:
            raise Error("Demasiados intentos. Espera 10 minutos.", 429)
        n = int(self.headers.get("Content-Length", "0") or 0)
        try:
            pin = str(json.loads(self.rfile.read(min(n, 500)).decode("utf-8") or "{}").get("pin", ""))
        except ValueError:
            pin = ""
        if not hmac.compare_digest(pin, srv.pin):
            srv.fallos[ip].append(ahora_t)
            raise Error("Clave incorrecta.", 403)
        tok = secrets.token_urlsafe(24)
        srv.sesiones.add(tok)
        self._enviar(200, b'{"ok":true}', extra={"Set-Cookie": "estudio_sesion=%s; HttpOnly; SameSite=Strict; Path=/; Max-Age=2592000" % tok})

    def _json(self, obj, codigo=200):
        self._enviar(codigo, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _error(self, ex):
        if isinstance(ex, Error):
            self._json({"error": str(ex)}, ex.codigo)
        else:
            traceback.print_exc()
            self._json({"error": "Error interno: %s: %s" % (type(ex).__name__, str(ex)[:300])}, 500)

    def _archivo(self, vid, nombre):
        id_valido(vid)
        if nombre not in ARCHIVOS_VIDEO:
            raise Error("Archivo no permitido.", 404)
        p = borrador.carpeta(vid) / nombre
        if not p.is_file():
            raise Error("Ese archivo todavía no existe.", 404)
        tam = p.stat().st_size
        ini, fin, codigo = 0, tam - 1, 200
        rng = self.headers.get("Range")
        if rng and (m := re.fullmatch(r"bytes=(\d*)-(\d*)", rng.strip())) and (m.group(1) or m.group(2)):
            if m.group(1):
                ini = int(m.group(1))
                fin = int(m.group(2)) if m.group(2) else tam - 1
            else:
                ini, fin = max(tam - int(m.group(2)), 0), tam - 1
            fin = min(fin, tam - 1)
            if ini > fin:
                self.send_response(416)
                self.send_header("Content-Range", "bytes */%d" % tam)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            codigo = 206
        n = fin - ini + 1
        self.send_response(codigo)
        self.send_header("Content-Type", ARCHIVOS_VIDEO[nombre])
        self.send_header("Content-Length", str(n))
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Cache-Control", "no-cache")
        if codigo == 206:
            self.send_header("Content-Range", "bytes %d-%d/%d" % (ini, fin, tam))
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(p, "rb") as f:
            f.seek(ini)
            resto = n
            while resto > 0:
                trozo = f.read(min(65536, resto))
                if not trozo:
                    break
                try:
                    self.wfile.write(trozo)
                except (BrokenPipeError, ConnectionResetError):
                    break
                resto -= len(trozo)

    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        try:
            if not self._host_ok():
                raise Error("Host no permitido.", 403)
            u = urllib.parse.urlsplit(self.path)
            ruta, q = u.path, urllib.parse.parse_qs(u.query)
            if not self._autorizado():
                return self._enviar(401, PAGINA_CLAVE.encode("utf-8"), "text/html; charset=utf-8")
            if ruta in ("/", "/index.html"):
                return self._enviar(200, HTML.read_bytes(), "text/html; charset=utf-8")
            m = re.fullmatch(r"/api/icono/([a-z0-9_]{1,40})\.png", ruta)
            if m:
                tono = (q.get("tono") or [""])[0]
                s = 96 if (q.get("s") or ["96"])[0] != "192" else 192
                return self._enviar(200, icono_png(m.group(1), tono, s), "image/png", {"Cache-Control": "max-age=3600"})
            m = re.fullmatch(r"/api/video/([a-z0-9-]{1,80})/archivo/([A-Za-z0-9_.]{1,40})", ruta)
            if m:
                return self._archivo(m.group(1), m.group(2))
            self._json(api_get(ruta, q))
        except Exception as ex:
            self._error(ex)

    def do_POST(self):
        try:
            if not self._host_ok():
                raise Error("Host no permitido.", 403)
            if self.headers.get("X-Estudio") != "1":
                raise Error("Falta la cabecera de seguridad.", 403)
            org = self.headers.get("Origin")
            if org and org != "http://" + (self.headers.get("Host") or ""):
                raise Error("Origen no permitido.", 403)
            if urllib.parse.urlsplit(self.path).path == "/login" and getattr(self.server, "red", False):
                return self._login()
            if not self._autorizado():
                raise Error("Falta iniciar sesión con la clave.", 401)
            try:
                n = int(self.headers.get("Content-Length", "-1"))
            except ValueError:
                n = -1
            if n < 0:
                raise Error("Falta Content-Length.", 411)
            if n > MAX_CUERPO:
                self.close_connection = True
                raise Error("Petición demasiado grande (máx. %d MB)." % (MAX_CUERPO // 1048576), 413)
            crudo = self.rfile.read(n) if n else b"{}"
            try:
                cuerpo = json.loads(crudo.decode("utf-8") or "{}")
            except ValueError:
                raise Error("JSON no válido.")
            r = api_post(urllib.parse.urlsplit(self.path).path, cuerpo)
            if isinstance(r, tuple) and r[0] == "png":
                return self._enviar(200, r[1], "image/png")
            self._json(r)
        except Exception as ex:
            self._error(ex)


class _Servidor(ThreadingHTTPServer):
    daemon_threads = True

    def handle_error(self, request, client_address):
        # El navegador cierra conexiones a mitad (normal en Windows, WinError 10053): no es un fallo, no ensuciar la consola.
        if isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
            return
        super().handle_error(request, client_address)


def _ip_lan():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sk:
            sk.connect(("10.255.255.255", 1))
            return sk.getsockname()[0]
    except OSError:
        return "TU-IP-LOCAL"


def servir(abrir=True, puerto=PUERTO, red=False):
    if not HTML.is_file():
        raise SystemExit("Falta %s" % HTML)
    import os
    if os.environ.get("ARCHE_ESTUDIO_SIMULACRO") == "1":      # solo para pruebas sin internet: voz, fuentes y Groq de mentira
        from . import simulacro
        simulacro.activar()
        print("MODO SIMULACRO: voz, fuentes y Groq son de mentira.")
    config.VIDEOS.mkdir(parents=True, exist_ok=True)
    srv = _Servidor(("0.0.0.0" if red else HOST, puerto), Manejador)
    srv.daemon_threads = True
    srv.red, srv.sesiones, srv.fallos = red, set(), {}
    srv.pin = "%06d" % secrets.randbelow(10**6)
    url = "http://%s:%d/" % (HOST, puerto)
    if red:
        print("MODO CELULAR: abre en el celular (mismo wifi que el PC)  http://%s:%d/" % (_ip_lan(), puerto))
        print("Clave de acceso (cambia cada vez que arrancas): %s   · 5 fallos = bloqueo de 10 min · solo funciona en tu red local." % srv.pin)
        print("Si no abre: permite Python en el Firewall de Windows (red privada).")
    print("Estudio del canal en %s  (Ctrl+C para cerrar). Datos: %s" % (url, config.BASE))
    if abrir:
        import webbrowser
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nEstudio cerrado.")
    finally:
        srv.server_close()


if __name__ == "__main__":
    servir()
