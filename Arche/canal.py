"""Línea de comandos del canal de Arché.

  python canal.py diagnostico                    revisa que todo esté instalado
  python canal.py simulacro                      prueba el flujo completo SIN internet (video de mentira)
  python canal.py voz ["texto"] [--voz NOMBRE] [--ritmo -8] [--todas] [--comparar]   oye la voz REAL (necesita internet); --todas compara 10 voces
  python canal.py groq                           prueba que la clave de Groq funcione
  python canal.py modelos                        muestra qué modelo de Groq usará Arché
  python canal.py fuentes "tema"                 diagnostica la búsqueda y descarga de fuentes
  python canal.py voces                          lista las voces en español disponibles
  python canal.py temas                          lista de temas
  python canal.py producir "tema" [--fuente URL] [--toque "frase"]
  python canal.py estudio [--cel]                abre el Estudio local (http://127.0.0.1:8765); --cel lo abre también desde el celular con clave
  python canal.py lista
  python canal.py revisar 3
  python canal.py toque 3 "mi frase"
  python canal.py aprobar 3 [--confirmo] [--sin-verificar] [--sin-toque]
  python canal.py rechazar 3 "motivo"
  python canal.py comentarios "texto pegado, uno por línea"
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
    sp_sim.add_argument("--tema", default=None, help="multimetro | tarjeta | candado (por defecto: actividad física)")
    p = sub.add_parser("voz"); p.add_argument("texto", nargs="?", default="Hola Daniel. Esta es la voz del canal. Cuarenta y cinco segundos para explicar algo que casi nadie te cuenta bien."); p.add_argument("--voz"); p.add_argument("--ritmo", type=int); p.add_argument("--todas", action="store_true"); p.add_argument("--comparar", action="store_true")
    sub.add_parser("voces")
    sub.add_parser("modelos")
    p = sub.add_parser("fuentes"); p.add_argument("tema")
    sub.add_parser("groq")
    sub.add_parser("temas")
    sub.add_parser("lista")
    pe = sub.add_parser("estudio"); pe.add_argument("--cel", action="store_true", help="abrirlo también desde el celular (misma wifi, con clave)")
    p = sub.add_parser("producir"); p.add_argument("tema"); p.add_argument("--fuente"); p.add_argument("--toque", default="")
    p = sub.add_parser("revisar"); p.add_argument("n")
    p = sub.add_parser("toque"); p.add_argument("n"); p.add_argument("frase")
    p = sub.add_parser("aprobar"); p.add_argument("n"); p.add_argument("--confirmo", action="store_true")
    p.add_argument("--sin-verificar", action="store_true"); p.add_argument("--sin-toque", action="store_true")
    p = sub.add_parser("rechazar"); p.add_argument("n"); p.add_argument("motivo", nargs="?", default="")
    p = sub.add_parser("comentarios"); p.add_argument("texto")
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
    if a.cmd == "producir":
        e = borrador.producir(a.tema, None, "Global", a.fuente, a.toque, progreso=print)
        print(comandos._resumen_revision(e))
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
