"""Línea de comandos del canal de Arché.

  python canal.py diagnostico                    revisa que todo esté instalado
  python canal.py simulacro                      prueba el flujo completo SIN internet (video de mentira)
  python canal.py voz ["texto"] [--voz NOMBRE] [--ritmo -8] [--todas] [--comparar] [--eleven]   oye la voz REAL (necesita internet); --todas compara 10 voces; --eleven usa ElevenLabs
  python canal.py groq                           prueba que la clave de Groq funcione
  python canal.py modelos                        muestra qué modelo de Groq usará Arché
  python canal.py fuentes "tema"                 diagnostica la búsqueda y descarga de fuentes
  python canal.py voces [--eleven]               lista las voces en español disponibles (--eleven: las de tu cuenta de ElevenLabs)
  python canal.py temas                          lista de temas
  python canal.py aprender "objeto" | practicar [--n 5] | maestro "objeto" | ensenar archivo.json | lecciones   Arché aprende a dibujar
  python canal.py svg "tema" [--partes a,b,c] [--sin-vision] | svg-aceptar "tema"   dibujo libre en SVG (cualquier tema) con revisiones; aceptar = que guíe los próximos
  python canal.py ia "prompt" [--segundos 6 --audio a.mp3]   texto → video con IA (difusión + optical flow), opcional
  python canal.py producir "tema" [--ia] [--fuente URL] [--toque "frase"] [--voz-web]   --voz-web: la voz la haces tú con Ethan en la web de ElevenLabs
  python canal.py revoz N [--audio ruta.mp3]      rehace la voz de un video con tu audio de ElevenLabs (si no das ruta, espera uno nuevo en Descargas)
  python canal.py estudio [--cel]                abre el Estudio local (http://127.0.0.1:8765); --cel lo abre también desde el celular con clave
  python canal.py lista
  python canal.py revisar 3
  python canal.py toque 3 "mi frase"
  python canal.py aprobar 3 [--confirmo] [--sin-verificar] [--sin-toque]
  python canal.py rechazar 3 "motivo"
  python canal.py comentarios "texto pegado, uno por línea"
  python canal.py estadisticas [resumen|noticias|ranking|peores|funciono|publico|gente|ideas|informe|conectar|video N]   tu canal de YouTube, explicado
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.canal import borrador, comandos, config, groq, temas, util  # noqa: E402


def diagnostico():
    ok = True

    def linea(bien, texto):
        nonlocal ok
        ok = ok and bien
        print(("  OK   " if bien else "  FALTA ") + texto)
    linea(bool(util.ffmpeg_ruta()), "FFmpeg" + ("" if util.ffmpeg_ruta() else "  -> instálalo:  winget install Gyan.FFmpeg"))
    try:
        import numpy, PIL  # noqa
        linea(True, "numpy y Pillow")
    except ImportError:
        linea(False, "numpy / Pillow  -> pip install numpy pillow")
    try:
        import requests  # noqa
        linea(True, "requests")
    except ImportError:
        linea(False, "requests  -> pip install requests")
    from core.canal import voz as _V
    ok_voz, txt_voz = _V.probar_edge()
    linea(ok_voz, "Voz natural de Microsoft: " + txt_voz)
    from core.canal import imagenes
    print("  %s Fotos de stock (Pexels, opcional)%s" % ("OK  " if imagenes.clave_pexels() else "----",
          "" if imagenes.clave_pexels() else "  -> sin clave se usan tarjetas dibujadas; clave gratis en pexels.com/api"))
    linea(groq.disponible(), "Clave de Groq" + ("" if groq.disponible() else "  -> variable GROQ_API_KEY o archivo %s" % config.CLAVE_GROQ))
    f = util.fuente(40)
    linea(True, "Tipografía: %s" % getattr(f, "path", "predeterminada"))
    print("\nTodo listo." if ok else "\nArregla lo que dice FALTA y vuelve a correr el diagnóstico.")


def main():
    ap = argparse.ArgumentParser(description="Canal de Arché")
    sub = ap.add_subparsers(dest="cmd")
    sub.add_parser("diagnostico")
    sp_sim = sub.add_parser("simulacro")
    sp_sim.add_argument("--tema", default=None, help="godot | robot | multimetro | tarjeta | candado (por defecto: actividad física)")
    p = sub.add_parser("voz"); p.add_argument("texto", nargs="?", default="Hola Daniel. Esta es la voz del canal. Cuarenta y cinco segundos para explicar algo que casi nadie te cuenta bien."); p.add_argument("--voz"); p.add_argument("--ritmo", type=int); p.add_argument("--todas", action="store_true"); p.add_argument("--comparar", action="store_true"); p.add_argument("--eleven", action="store_true")
    p = sub.add_parser("voces"); p.add_argument("--eleven", action="store_true")
    sub.add_parser("modelos")
    p = sub.add_parser("fuentes"); p.add_argument("tema")
    sub.add_parser("groq")
    sub.add_parser("temas")
    sub.add_parser("lista")
    pe = sub.add_parser("estudio"); pe.add_argument("--cel", action="store_true", help="abrirlo también desde el celular (misma wifi, con clave)")
    p = sub.add_parser("producir"); p.add_argument("tema"); p.add_argument("--fuente"); p.add_argument("--toque", default=""); p.add_argument("--voz-web", action="store_true", help="la voz la haces tú en la web de ElevenLabs (Arché espera el audio en Descargas)"); p.add_argument("--audio", default=None, help="ruta de un audio ya hecho"); p.add_argument("--ia", action="store_true", help="el gancho se anima con IA generativa (necesita GPU, token de HuggingFace o torch+diffusers)")
    p = sub.add_parser("aprender"); p.add_argument("objeto"); p.add_argument("--partes", default="", help="partes que deben verse, separadas por coma")
    p = sub.add_parser("svg"); p.add_argument("objeto"); p.add_argument("--partes", default=""); p.add_argument("--sin-vision", action="store_true"); p.add_argument("--rehacer", action="store_true")
    p = sub.add_parser("svg-aceptar"); p.add_argument("objeto"); p.add_argument("--partes", default="")
    p = sub.add_parser("practicar"); p.add_argument("--n", type=int, default=5)
    p = sub.add_parser("maestro"); p.add_argument("objeto"); p.add_argument("--partes", default="")
    p = sub.add_parser("ensenar"); p.add_argument("archivo")
    sub.add_parser("lecciones")
    p = sub.add_parser("ia"); p.add_argument("prompt"); p.add_argument("--salida", default="ia_video.mp4"); p.add_argument("--segundos", type=float, default=6.0); p.add_argument("--claves", type=int, default=4); p.add_argument("--audio", default=None)
    p = sub.add_parser("revoz"); p.add_argument("n"); p.add_argument("--audio", default=None, help="ruta del audio; si no, espera uno nuevo en Descargas")
    p = sub.add_parser("revisar"); p.add_argument("n")
    p = sub.add_parser("toque"); p.add_argument("n"); p.add_argument("frase")
    p = sub.add_parser("aprobar"); p.add_argument("n"); p.add_argument("--confirmo", action="store_true")
    p.add_argument("--sin-verificar", action="store_true"); p.add_argument("--sin-toque", action="store_true")
    p = sub.add_parser("rechazar"); p.add_argument("n"); p.add_argument("motivo", nargs="?", default="")
    p = sub.add_parser("comentarios"); p.add_argument("texto")
    p = sub.add_parser("estadisticas", help="analiza tu canal de YouTube"); p.add_argument("que", nargs="?", default="resumen", choices=["resumen", "noticias", "ranking", "peores", "funciono", "publico", "gente", "ideas", "informe", "conectar", "video"]); p.add_argument("ref", nargs="?", default="1")
    a = ap.parse_args()

    if a.cmd == "diagnostico":
        return diagnostico()
    if a.cmd == "groq":
        if not groq.disponible():
            print("No encuentro la clave de Groq. Mira LEEME_CANAL.md, paso 4.")
            return
        try:
            r = groq.pedir_json('Responde solo JSON: {"mensaje":"..."}', "Saluda a Daniel en una frase corta.", 0.3, 100)
            print("Groq funciona. Respuesta:", r.get("mensaje", r))
        except groq.ErrorGroq as e:
            print("Groq respondió con error:", e)
        return
    if a.cmd == "modelos":
        try:
            todos = groq.listar_modelos()
        except Exception as e:
            print("No pude pedirle los modelos a Groq:", e)
            return
        elegidos = groq.elegir_de(todos)
        print("Modelos de tu cuenta:", ", ".join(sorted(todos)))
        print("\nArché usará, en este orden:", ", ".join(elegidos[:4]) or "(ninguno válido)")
        return
    if a.cmd == "fuentes":
        from core.canal import fuentes as F
        print("Buscando «%s»…" % a.tema)
        urls = F.buscar(a.tema, "", "Global")
        for d in F.diag:
            print("  ·", d)
        print("\nEncontré %d páginas:" % len(urls))
        for u in urls:
            print("  -", u)
        F.diag[:] = []
        ok = F.descargar_varias(urls, 3, a.tema)
        for d in F.diag:
            print("  ·", d)
        print("\nSe pudieron leer %d. %s" % (len(ok), "" if ok else
              "Si ninguna se lee, revisa internet/DNS/VPN/antivirus; mientras tanto usa --fuente URL con una página concreta."))
        return
    if a.cmd == "voces" and a.eleven:
        from core.canal import voz as V
        try:
            for v in V.voces_eleven():
                print("%-34s %-24s %s" % (v["nombre"], v["id"], v["etiquetas"]))
        except V.ErrorVoz as e:
            print("No pude listar las voces de ElevenLabs: %s" % e)
        return
    if a.cmd == "voces":
        import asyncio, edge_tts
        lista = asyncio.run(edge_tts.list_voices())
        for v in lista:
            if v["Locale"].startswith("es-"):
                print("%-26s %-8s %s" % (v["ShortName"], v["Gender"], v["Locale"]))
        return
    if a.cmd == "voz":
        from core.canal import voz as V
        if a.comparar:
            print("Comparando 3 ajustes (necesita internet)…")
            for nombre, dur, c, tot, may, ruta in V.comparar(a.texto, config.BASE / "prueba_voz" / "comparar", backend="edge"):
                print("%-38s %5.1fs · %2d silencios · %.1fs de silencio · el mayor %.2fs · %s" % (nombre, dur, c, tot, may, ruta))
            print("Gana el que tenga menos silencios sin sonar atropellado; ajusta PAUSA_FRASE / PAUSAS en config.py.")
            return
        if a.eleven:
            if a.voz:
                config.ELEVENLABS_VOZ, config.ELEVENLABS_VOZ_ID = a.voz, ""
            try:
                info = V.sintetizar({"gancho": a.texto}, config.BASE / "prueba_voz" / "elevenlabs", backend="eleven", ritmo=a.ritmo)
            except V.ErrorVoz as e:
                print("ElevenLabs: no se pudo (%s)" % e)
                return
            print("%-22s -> %s  (motor: %s, %.1f s)" % (config.ELEVENLABS_VOZ, info["audio"], info["backend"], info["duracion"]))
            return
        candidatas = ["es-CO-GonzaloNeural", "es-MX-JorgeNeural", "es-CO-SalomeNeural", "es-MX-DaliaNeural",
                      "es-ES-ElviraNeural", "es-US-AlonsoNeural", "es-AR-TomasNeural", "es-ES-XimenaNeural",
                      "en-US-AndrewMultilingualNeural", "en-US-BrianMultilingualNeural"]
        voces = candidatas if a.todas else [a.voz or config.VOZ_EDGE]
        for nombre in voces:
            config.VOZ_EDGE = nombre
            try:
                info = V.sintetizar({"gancho": a.texto}, config.BASE / "prueba_voz" / nombre, backend="edge", ritmo=a.ritmo)
            except V.ErrorVoz as e:
                print("%s: no se pudo (%s)" % (nombre, str(e)[:90]))
                continue
            print("%-22s -> %s  (motor: %s)" % (nombre, info["audio"], info["backend"]))
            if not a.todas:
                from core.canal import audio as _A
                for nivel in ("suave", "medio", "fuerte"):
                    ruta = _A.robotizar(info["audio"], config.BASE / "prueba_voz" / nombre / ("robot_%s.wav" % nivel), nivel)
                    print("   robot %-7s -> %s" % (nivel, ruta))
        print("\nCon una sola voz también se generan 3 versiones robot (suave, medio, fuerte): elige y pon el nivel en VOZ_ROBOT de config.py.")
        print("\nAbre los audios y elige. Pon la ganadora en VOZ_EDGE (core/canal/config.py). "
              "Para más lenta o más rápida: --ritmo -10 / --ritmo 0 (por defecto %d)." % config.VOZ_RITMO_BASE)
        return
    if a.cmd == "estudio":
        from core.canal import estudio
        return estudio.servir(abrir=not a.cel, red=a.cel)
    if a.cmd == "simulacro":
        from core.canal import simulacro
        from core.canal.simulacro_temas import TEMAS
        simulacro.activar(clave=a.tema)
        print("SIMULACRO: fuente, guion y voz inventados. La voz de este video NO es la real (es un zumbido de prueba); solo prueba el montaje.")
        if a.tema:
            tt, cc, _g, _x = TEMAS[a.tema]
            e = borrador.producir("Simulacro: " + tt, cc, "Global", progreso=print)
        else:
            e = borrador.producir("Simulacro: actividad física semanal", "salud", "Global", progreso=print)
        print("\nListo:", config.VIDEOS / e["id"])
        return
    if a.cmd in ("aprender", "practicar", "maestro", "ensenar", "lecciones"):
        from core.canal import aprender, ilustra
        if a.cmd == "lecciones":
            for l in aprender.lecciones():
                print("%-28s nota %-3s origen %-8s %s" % (l["objeto"], l.get("nota"), l.get("origen"), l.get("fecha", "")))
            print("%d lección(es)." % len(aprender.lecciones()))
        elif a.cmd == "practicar":
            print("Aprendí %d objeto(s)." % len(aprender.practicar(a.n)))
        elif a.cmd == "ensenar":
            print("Aprendí «%s»." % aprender.ensenar(a.archivo))
        elif a.cmd == "maestro":
            aprender.pedir_maestro(a.objeto, [x.strip() for x in a.partes.split(",") if x.strip()] or None, print)
        else:
            partes = [x.strip() for x in a.partes.split(",") if x.strip()] or None
            r = aprender.dibujar(a.objeto, partes, print)
            if not r:
                print("No pude dibujarlo (¿Groq?).")
            else:
                print("Nota %d. %s" % (r["nota"], "; ".join(r["problemas"]) or "sin problemas medibles"))
                aprender.recordar(a.objeto, r, "yo")
                d = ilustra.piezas_a_dibujo(r["spec"], a.objeto)
                ruta = config.BASE / "aprendizaje" / (a.objeto.replace(" ", "_") + ".png")
                ilustra.dibujo_png(ilustra.validar(d), 720).save(ruta)
                print("Mira cómo quedó:", ruta)
        return
    if a.cmd in ("svg", "svg-aceptar"):
        from core.canal import svg_libre
        partes = [x.strip() for x in a.partes.split(",") if x.strip()] or None
        if a.cmd == "svg-aceptar":
            print("Listo: ese dibujo guiará los próximos." if svg_libre.aceptar(a.objeto, partes) else "No hay un dibujo hecho de «%s» (primero: python canal.py svg \"%s\")." % (a.objeto, a.objeto))
            return
        r = svg_libre.dibujar(a.objeto, partes, print, vision=not a.sin_vision, usar_cache=not a.rehacer)
        print("\nEstado: %s%s" % (r["estado"], "" if r.get("nota") is None else " · nota visual %.0f/10" % r["nota"]))
        for x in r.get("notas", []) + r.get("problemas", []):
            print(" -", x)
        if r.get("png"):
            print("Mira cómo quedó:", r["png"])
            if r["estado"] == "aprobado_parcial":
                print("Pasó las revisiones automáticas pero sin comparar con referencias: si te gusta, `python canal.py svg-aceptar \"%s\"` lo vuelve ejemplo." % a.objeto)
        return
    if a.cmd == "ia":
        from core.canal import ia_video
        try:
            ia_video.generar_video(a.prompt, a.salida, a.segundos, a.claves, a.audio)
        except RuntimeError as ex:
            print(ex)
        return
    if a.cmd == "producir":
        if a.ia:
            config.IA_GANCHO = True
        e = borrador.producir(a.tema, None, "Global", a.fuente, a.toque, progreso=print, audio_externo=(a.audio or ("esperar" if a.voz_web else None)))
        print(comandos._resumen_revision(e))
        return
    if a.cmd == "revoz":
        vid = borrador.resolver_id(a.n)
        borrador.revoz(vid, a.audio or "esperar", progreso=print)
        print(comandos._resumen_revision(borrador.leer(vid)))
        return
    if a.cmd == "estadisticas":
        from core.canal import estadisticas as E, youtube_datos as Y
        try:
            if a.que == "conectar":
                Y.conectar_analytics()
                print("Conectado a YouTube Analytics (solo lectura).")
                return
            fn = {"resumen": E.resumen, "noticias": E.noticias, "ranking": E.ranking, "peores": lambda: E.ranking(peores=True),
                  "funciono": E.que_funciono, "publico": E.publico, "gente": E.gente, "ideas": E.ideas,
                  "informe": lambda: "Informe guardado en %s" % E.informe(), "video": lambda: E.video(a.ref)}[a.que]
            print(fn())
        except Y.ErrorYouTube as ex:
            print(ex)
        return
    # el resto reutiliza los comandos de texto
    frases = {"temas": "temas para el canal", "lista": "videos del canal"}
    if a.cmd in frases:
        print(comandos.manejar(frases[a.cmd], segundo_plano=False))
    elif a.cmd == "revisar":
        print(comandos.manejar("revisa el video %s" % a.n, segundo_plano=False))
    elif a.cmd == "toque":
        print(comandos.manejar("toque video %s: %s" % (a.n, a.frase), segundo_plano=False))
    elif a.cmd == "aprobar":
        vid = borrador.resolver_id(a.n)
        print(borrador.aprobar(vid, a.confirmo, a.sin_verificar, a.sin_toque)["mensaje"] if vid else "No encuentro ese video.")
    elif a.cmd == "rechazar":
        vid = borrador.resolver_id(a.n)
        print(borrador.rechazar(vid, a.motivo)["mensaje"] if vid else "No encuentro ese video.")
    elif a.cmd == "comentarios":
        print(comandos.manejar("comentarios: " + a.texto))
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
