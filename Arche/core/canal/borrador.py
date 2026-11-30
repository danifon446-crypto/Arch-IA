"""Tubería completa: tema -> fuentes -> guion -> voz -> música -> video -> BORRADOR -> aprobación de Daniel.

Arché nunca publica: lo máximo que hace es dejar el video en «listos/» cuando Daniel lo aprueba.
"""
import random
import shutil
import time
from pathlib import Path

from . import audio, cierres, config, fuentes, groq, imagenes, subs, temas, video, voz
from . import guion as G
from .util import ahora, contar_palabras, escribir_json, escribir_texto, leer_json


# ---- estado de cada video -------------------------------------------------------
def carpeta(vid):
    return config.VIDEOS / vid


def leer(vid):
    return leer_json(carpeta(vid) / "estado.json", None)


def guardar(est):
    escribir_json(carpeta(est["id"]) / "estado.json", est)


def listar():
    salida = []
    if config.VIDEOS.exists():
        for p in sorted(config.VIDEOS.iterdir()):
            e = leer_json(p / "estado.json", None)
            if e:
                salida.append(e)
    return salida


def resolver_id(ref):
    """Acepta '3', '003' o '003-tema'. Devuelve el id completo o None."""
    ref = str(ref).strip()
    for e in listar():
        if e["id"] == ref or e["id"].split("-")[0] == ref.zfill(3):
            return e["id"]
    return None


def _nuevo_id(tema):
    from .util import slug
    n = len(listar()) + 1
    return "%03d-%s" % (n, slug(tema, 30))


def _noop(_msg):
    pass


# ---- producir -----------------------------------------------------------------
def _correcciones(informe):
    c = []
    for a in informe.get("afirmaciones", []):
        if a["cifras_faltantes"]:
            c.append("La afirmación «%s» usa cifras que no están en el extracto %s: %s. Quítalas o cámbialas por lo que sí dice la fuente."
                     % (a["texto"], a["fuente"], ", ".join(a["cifras_faltantes"])))
        if not a["cita_en_fuente"]:
            c.append("La cita de «%s» no aparece literal en el extracto %s. Copia una frase literal real." % (a["texto"], a["fuente"]))
    if informe.get("numeros_sin_respaldo"):
        c.append("El texto hablado menciona cifras que no están en ninguna fuente: %s." % ", ".join(informe["numeros_sin_respaldo"]))
    return c


def _verificar(g, fts, categoria):
    if not fts:
        return {"afirmaciones": [], "numeros_sin_respaldo": [], "ok": False,
                "motivo": "NO VERIFICADO: no hubo fuentes utilizables (no se pudieron descargar o no alcanzaban para el tema). Comprueba cada dato en una fuente oficial antes de publicar."}
    inf = fuentes.verificar(g, fts)
    if categoria in config.CATEGORIAS_SENSIBLES and not any(f["fuerza"] == "fuerte" for f in fts):
        inf["ok"] = False
        inf["motivo"] = (inf.get("motivo", "") + " Tema sensible sin fuente oficial o institucional.").strip()
    return inf


def _generar_verificado(tema, cat, alcance, fts, tipo, fam, toque, pc, progreso):
    g = G.generar(tema, cat, alcance, fts, tipo, fam, toque, palabras_cierre=pc)
    inf = _verificar(g, fts, cat)
    if fts and not inf["ok"]:
        progreso("Hay cifras sin respaldo; le pido a Groq que corrija…")
        g = G.generar(tema, cat, alcance, fts, tipo, fam, toque, _correcciones(inf), palabras_cierre=pc)
        inf = _verificar(g, fts, cat)
    return g, inf


def producir(tema, categoria=None, alcance="Global", fuente_url=None, toque="", progreso=_noop,
             semilla=None, backend=None):
    cat = categoria or temas.clasificar_libre(tema)
    semilla = semilla if semilla is not None else random.randint(1, 99999)
    hist = temas.historial()
    vid = _nuevo_id(tema)
    carpeta(vid).mkdir(parents=True, exist_ok=True)
    est = {"id": vid, "tema": tema, "categoria": cat, "alcance": alcance, "estado": "produciendo",
           "creado": ahora(), "semilla": semilla, "toque": toque or "", "toque_humano": bool(toque)}
    guardar(est)
    try:
        progreso("Buscando y leyendo fuentes…")
        propia = fuentes.descargar_varias([fuente_url], 1) if fuente_url else []    # la que eliges tú no se filtra
        if fuente_url and not propia:
            progreso("No pude leer la fuente que indicaste (%s). Sigo con la búsqueda." % fuente_url[:60])
        urls = fuentes.buscar(tema, cat, alcance)
        fts = propia + fuentes.descargar_varias(urls, 3 - len(propia), tema)
        escribir_json(carpeta(vid) / "fuentes_texto.json", fts)
        est["fuentes"] = [{"url": f["url"], "fuerza": f["fuerza"], "nombre": fuentes.nombre_corto(f["url"])} for f in fts]
        tipo, fam = G.elegir_variacion(hist, semilla)
        cierre = cierres.elegir(hist["cierres"], semilla)
        pc = contar_palabras(cierre)
        progreso("Escribiendo el guion con Groq…")
        try:
            g, inf = _generar_verificado(tema, cat, alcance, fts, tipo, fam, toque, pc, progreso)
        except G.FuentesInsuficientes as ex:
            # las páginas que bajaron no alcanzan: no se detiene todo; se escribe sin fuentes y queda marcado NO VERIFICADO
            progreso("Las fuentes no alcanzan para este tema (%s). Escribo el guion con el conocimiento del modelo y lo dejo marcado NO VERIFICADO." % str(ex)[:120])
            fts = []
            escribir_json(carpeta(vid) / "fuentes_texto.json", [])
            est["fuentes"] = []
            g, inf = _generar_verificado(tema, cat, alcance, [], tipo, fam, toque, pc, progreso)
        est.update(guion=g, cierre=cierre, verificacion=inf)
        guardar(est)
        armar_medios(vid, progreso, backend)
        est = leer(vid)
        temas.registrar_video(hist, id=vid, tema=tema, fecha=ahora(), angulo=g.get("angulo", ""),
                              angulo_familia=fam, tipo_gancho=tipo, cierre=cierre)
        hist = temas.historial()
        hist["cierres"].append(cierre)
        escribir_json(config.HISTORIAL, hist)
        return est
    except Exception as e:
        est = leer(vid) or est
        est.update(estado="error", error=str(e))
        guardar(est)
        raise


def _siguiente_tema(actual):
    """Avance del próximo video del banco de temas (da una razón para volver); si no hay, nada."""
    try:
        h = temas.historial()
        for tema, _cat, _alc in temas.BANCO:
            if tema != actual and not temas.ya_hecho(tema, h):
                return tema if len(tema) <= 46 else tema[:46].rsplit(" ", 1)[0] + "…"
    except Exception:
        pass
    return ""


def armar_medios(vid, progreso=_noop, backend=None):
    """Voz + música + video + portada + subtítulos + hoja de revisión, a partir del guion guardado."""
    est = leer(vid)
    g, d = est["guion"], carpeta(vid)
    secciones = {"gancho": g["gancho"]}
    if g.get("quiz"):
        secciones["quiz"] = G.frases_quiz(g)
    secciones.update(dato=g["dato"], usalo=g["usalo"], cierre=est["cierre"])
    progreso("Generando la voz…")
    info = voz.sintetizar_ajustada(secciones, d, backend)
    alertas = []
    if not info["en_rango"]:
        alertas.append("La duración quedó en %.1f s (fuera de 45–60 s). Edita el guion o dímelo." % info["duracion"])
    progreso("Componiendo la música y el efecto de voz…")
    audio.generar_musica(info["duracion"], est["semilla"], d / "musica.wav")
    voz_mix = audio.robotizar(info["audio"], d / "voz_robot.wav", config.VOZ_ROBOT) if config.VOZ_ROBOT else info["audio"]
    escenas = list(g.get("escenas") or imagenes.respaldo_desde_pantalla(g))
    if g.get("alerta"):                                  # la alerta abre el video (dura lo que la primera frase)
        if len([e for e in escenas if e.get("sec") == "gancho"]) >= 2:
            escenas.remove(next(e for e in escenas if e.get("sec") == "gancho"))
        a = g["alerta"]
        escenas.insert(0, {"sec": "gancho", "ancla": "", "tipo": "alerta", "hook": True, "nivel": a["nivel"],
                           "titulo": a["titulo"], "frase": a["frase"], "icono": "", "detalle": "", "items": [],
                           "busqueda": "", "efecto": ""})
    if g.get("quiz"):
        q = g["quiz"]
        escenas.append({"sec": "quiz", "ancla": "", "tipo": "pregunta", "pregunta": q["pregunta"], "opciones": q["opciones"],
                        "correcta": q["correcta"], "icono": "", "titulo": "", "detalle": "", "items": [], "busqueda": "",
                        "efecto": ""})
    siguiente = _siguiente_tema(est["tema"])
    escenas.append({"sec": "cierre", "ancla": "", "tipo": "icono", "icono": "sobre", "titulo": "¿Qué tema sigue?",
                    "detalle": ("Próximo: " + siguiente) if siguiente else "Escríbelo en los comentarios",
                    "items": [], "busqueda": "", "efecto": "pulso"})
    prep = imagenes.preparar(d, escenas, progreso)
    sfx = audio.generar_sfx(video.eventos_sfx(prep, info), info["duracion"], d / "sfx.wav") if config.SFX else None
    audio.mezclar(voz_mix, d / "musica.wav", d / "mezcla.wav", sfx)
    sin_foto = [e for e in prep if e.get("sin_foto")]
    if sin_foto:
        alertas.append("%d foto(s) no se encontraron en Pexels y se cambiaron por ilustraciones." % len(sin_foto))
    progreso("Montando el video (unos minutos; puedes seguir usando el PC)…")
    video.renderizar(g, info, d / "mezcla.wav", d / "video.mp4", est["semilla"],
                     progreso=lambda p: progreso("Montando el video… %d%%" % p), escenas=prep)
    video.portada(g, info, d / "portada.png", est["semilla"], escenas=prep)
    grupos = subs.agrupar([dict(p) for p in info["palabras"]])
    escribir_texto(d / "subtitulos.srt", subs.srt(grupos))
    escribir_json(d / "voz_info.json", {k: info[k] for k in ("duracion", "secciones", "backend", "ritmo")})
    est = leer(vid)
    est.update(estado="borrador", duracion=round(info["duracion"], 1), voz=info["backend"], alertas=alertas,
               listo_en=ahora(),
               imagenes=[{"sec": e["sec"], "tipo": e["tipo"], "busqueda": e.get("busqueda", ""), "icono": e.get("icono", ""),
                          "titulo": e.get("titulo", ""), "credito": e.get("credito")} for e in prep])
    guardar(est)
    escribir_texto(d / "REVISION.md", hoja_revision(est))
    return est


# ---- hoja de revisión ----------------------------------------------------------
def hoja_revision(est):
    g, inf = est["guion"], est.get("verificacion", {})
    sens = est["categoria"] in config.CATEGORIAS_SENSIBLES
    n = est["id"].split("-")[0]
    L = ["# Borrador %s — %s" % (n, est["tema"]),
         "",
         "**Estado: BORRADOR. No se ha publicado nada.**",
         "Duración %.1f s · voz: %s · alcance: %s · categoría: %s%s" % (
             est.get("duracion", 0), est.get("voz", "?"), est["alcance"], est["categoria"],
             " (SENSIBLE: revisa dos veces)" if sens else ""),
         "", "## Lo que dice el video", "",
         "**Alerta de apertura:** " + (("%s %s" % (g["alerta"]["titulo"], g["alerta"]["frase"])) if g.get("alerta") else "—"), "",
         "**Gancho:** " + g["gancho"], "",
         ("**Quiz:** %s  %s — correcta: %s. %s" % (g["quiz"]["pregunta"], " / ".join("%s) %s" % ("ABC"[i], o) for i, o in enumerate(g["quiz"]["opciones"])),
                                                   "ABC"[g["quiz"]["correcta"]], g["quiz"]["explica"]) if g.get("quiz") else "**Quiz:** —"), "",
         "**El dato:** " + g["dato"], "",
         "**Úsalo así hoy:** " + g["usalo"], "", "**Cierre:** " + est["cierre"], ""]
    if est.get("alertas"):
        L += ["## Alertas", ""] + ["- " + a for a in est["alertas"]] + [""]
    L += ["## Lo que tienes que comprobar (con la fuente abierta)", ""]
    if inf.get("ok"):
        L.append("✅ Comprobación automática: cada cifra y cada cita aparece escrita en las fuentes descargadas.")
    else:
        L.append("⚠️ **%s**" % (inf.get("motivo") or "Hay puntos sin respaldo en las fuentes."))
    L += ["", "| # | Afirmación | Fuente | Cita en la fuente | Cifras que no aparecen |", "|---|---|---|---|---|"]
    for i, a in enumerate(inf.get("afirmaciones", []), 1):
        L.append("| %d | %s | %s | %s | %s |" % (i, a["texto"], a["fuente"], "sí" if a["cita_en_fuente"] else "NO",
                                                  ", ".join(a["cifras_faltantes"]) or "—"))
    if inf.get("numeros_sin_respaldo"):
        L += ["", "Cifras habladas sin respaldo: " + ", ".join(inf["numeros_sin_respaldo"])]
    if inf.get("cifras_accion"):
        L += ["", "Cifras de la acción sugerida (no vienen de la fuente; confirma que sean razonables y seguras): "
              + ", ".join(inf["cifras_accion"])]
    L += ["", "**Fuentes usadas:**"]
    for i, f in enumerate(est.get("fuentes", [])):
        L.append("%d. %s (%s) — %s" % (i, f["nombre"], f["fuerza"], f["url"]))
    if not est.get("fuentes"):
        L.append("(ninguna: el guion salió del conocimiento del modelo y debe comprobarse entero)")
    L += ["", "## Imágenes del video", ""]
    for im in est.get("imagenes", []):
        if im["tipo"] == "foto" and im.get("credito"):
            c = im["credito"]
            L.append("- [%s] foto «%s» — %s (Pexels) %s" % (im["sec"], im["busqueda"], c.get("fotografo", "?"), c.get("pagina", "")))
        else:
            L.append("- [%s] %s: %s" % (im["sec"], im["tipo"], im.get("titulo") or im.get("icono") or "—"))
    L += ["", "_La comprobación automática solo ve que la cifra esté escrita en la página; no sabe si el video la interpreta bien. "
              "Eso lo revisas tú._", "",
          "## Tu toque (lo que lo hace tuyo)", "",
          "Ángulo de este video: %s" % (g.get("angulo") or "—"),
          "Toque tuyo agregado: %s" % (est.get("toque") or "AÚN NO"),
          "", "Agrega una observación propia (algo que viviste, un caso real, una corrección local) con:",
          "`toque video %s: <tu frase>`  — o cambia cualquier parte con `edita video %s gancho: <texto nuevo>`" % (n, n),
          "", "## Antes de aprobar", "",
          "- [ ] Comparé cada cifra con la fuente",
          "- [ ] El gancho no promete más de lo que dice el dato",
          "- [ ] La acción de «úsalo así hoy» es segura y realista",
          "- [ ] Las imágenes corresponden a lo que se dice y no sugieren algo falso",
          "- [ ] Agregué mi toque",
          "- [ ] Revisé si la plataforma me pide marcarlo como contenido hecho con IA (voz sintética)",
          "", "Para aprobar: `aprueba el video %s` y después `confirmo los datos del video %s`." % (n, n), ""]
    return "\n".join(L)


# ---- rehacer (toque o ediciones de Daniel) ---------------------------------------
def rehacer(vid, toque=None, ediciones=None, progreso=_noop, backend=None):
    est = leer(vid)
    if not est or est["estado"] not in ("borrador", "error"):
        raise ValueError("Solo se pueden rehacer borradores.")
    fts = leer_json(carpeta(vid) / "fuentes_texto.json", [])
    g = est["guion"]
    if toque:
        est["toque"], est["toque_humano"] = toque, True
        progreso("Reescribiendo el guion con tu toque…")
        g, inf = _generar_verificado(est["tema"], est["categoria"], est["alcance"], fts,
                                     g.get("tipo_gancho", G.TIPOS_GANCHO[0]), g.get("angulo_familia", G.ANGULOS[0]),
                                     toque, contar_palabras(est["cierre"]), progreso)
    if ediciones:
        for sec, texto in ediciones.items():
            texto = " ".join(str(texto).split())
            if sec == "cierre":
                est["cierre"] = texto
            elif sec in ("gancho", "dato", "usalo"):
                g[sec] = texto
        est["toque_humano"] = True
        est["editado"] = ahora()
    est["guion"] = g
    est["verificacion"] = _verificar(g, fts, est["categoria"])
    guardar(est)
    return armar_medios(vid, progreso, backend)


# ---- aprobar / rechazar ----------------------------------------------------------
def aprobar(vid, confirmo_datos=False, acepto_sin_verificar=False, acepto_sin_toque=False):
    est = leer(vid)
    if not est:
        return {"ok": False, "mensaje": "No encuentro ese video."}
    if est["estado"] != "borrador":
        return {"ok": False, "mensaje": "El video %s está en estado «%s»; solo se aprueban borradores." % (vid, est["estado"])}
    n = vid.split("-")[0]
    faltan = []
    if not confirmo_datos:
        faltan.append("Primero revisa REVISION.md y di: «confirmo los datos del video %s»." % n)
    if not est.get("verificacion", {}).get("ok") and not acepto_sin_verificar:
        faltan.append("La comprobación automática no quedó limpia (%s). Si ya lo verificaste tú a mano, "
                      "di «confirmo los datos del video %s sin verificar»." % (est["verificacion"].get("motivo", "…"), n))
    if not est.get("toque_humano") and not acepto_sin_toque:
        faltan.append("Aún no agregaste tu toque. Un video hecho solo por automatismos es justo lo que las plataformas "
                      "dejan de monetizar. Usa «toque video %s: …» o aprueba «sin toque» si lo decides así." % n)
    if faltan:
        return {"ok": False, "mensaje": " ".join(faltan)}
    dest = config.LISTOS / vid
    dest.mkdir(parents=True, exist_ok=True)
    d = carpeta(vid)
    for nombre in ("video.mp4", "portada.png", "subtitulos.srt"):
        shutil.copy2(d / nombre, dest / nombre)
    g = est["guion"]
    fuentes_txt = "\n".join("- %s: %s" % (f["nombre"], f["url"]) for f in est.get("fuentes", []))
    creditos = "\n".join("- %s (Pexels): %s" % (i["credito"].get("fotografo", "?"), i["credito"].get("pagina", ""))
                         for i in est.get("imagenes", []) if i.get("credito"))
    publicacion = "%s\n\n%s\n\nFuentes:\n%s\n\n%s%s\n\nHecho con voz sintética." % (
        g.get("titulo_publicacion", est["tema"]), g.get("descripcion", ""), fuentes_txt or "(sin fuentes descargadas)",
        " ".join(g.get("hashtags", [])), ("\n\nFotos:\n" + creditos) if creditos else "")
    escribir_texto(dest / "publicacion.txt", publicacion)
    est.update(estado="aprobado", aprobado=ahora())
    guardar(est)
    return {"ok": True, "mensaje": "Video %s aprobado. Está en %s. Súbelo tú a YouTube Shorts y TikTok; "
                                    "yo no publico nada." % (n, dest), "ruta": str(dest)}


def rechazar(vid, motivo=""):
    est = leer(vid)
    if not est:
        return {"ok": False, "mensaje": "No encuentro ese video."}
    est.update(estado="rechazado", motivo_rechazo=motivo, rechazado=ahora())
    guardar(est)
    h = temas.historial()               # el tema y el cierre quedan libres otra vez
    h["videos"] = [v for v in h["videos"] if v.get("id") != vid]
    if est.get("cierre") in h["cierres"]:
        h["cierres"].remove(est["cierre"])
    escribir_json(config.HISTORIAL, h)
    return {"ok": True, "mensaje": "Video %s rechazado. El tema queda libre para otra versión." % vid.split("-")[0]}
