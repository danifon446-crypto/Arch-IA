"""
prueba_svg_libre.py
-------------------
Ubicacion: Arche/prueba_svg_libre.py

Prueba (sin internet, sin Groq real, sin tocar tu Database): el dibujo libre en SVG del canal (core/canal/svg_libre.py).
  * las revisiones automáticas atrapan: falta una parte, textos montados, viewBox malo, fondo que no es de la paleta
  * el ciclo dibuja, se equivoca, recibe la lista de errores, corrige y aprueba
  * con «visión» simulada: nota baja -> corrige; nota alta -> aprobado y queda como ejemplo propio
  * sin visión queda «aprobado_parcial» y NO se guarda como ejemplo
  * ilustra.resolver usa el SVG cuando las piezas no alcanzan, y la escena se dibuja sin error

Correr:  python prueba_svg_libre.py
"""
import os
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="arche_svg_")
os.environ["ARCHE_CANAL_DIR"] = TMP
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.canal import config, groq, ilustra, svg_libre as S  # noqa: E402

fallos = []


def ok(cond, msg):
    print(("  ✔ " if cond else "  ✘ ") + msg)
    if not cond:
        fallos.append(msg)


EJ = Path(S.EJEMPLOS_INCLUIDOS)
AND = (EJ / "and.svg").read_text(encoding="utf-8")
PART_AND = ["entrada-a", "entrada-b", "cuerpo-d", "salida", "etiqueta"]

print("1) revisiones automáticas")
p, _ = S.validar_estructura(AND, PART_AND)
ok(not p, "el ejemplo AND pasa todo: %s" % p)
p, _ = S.validar_estructura(AND.replace('id="salida"', 'id="x"'), PART_AND)
ok(any("Falta la parte" in x and "salida" in x for x in p), "detecta una parte faltante")
malo = AND.replace("</svg>", '<text x="200" y="150" text-anchor="middle" font-size="24">OR GATE</text><text x="205" y="152" text-anchor="middle" font-size="24">ENTRADAS</text></svg>')
p, _ = S.validar_estructura(malo, PART_AND)
ok(any("se montan" in x for x in p), "detecta textos montados")
p, _ = S.validar_estructura(AND.replace('viewBox="0 0 400 300"', 'viewBox="0 0 100 100"'), PART_AND)
ok(any("viewBox" in x for x in p), "detecta viewBox incorrecto")
ok(S.limpiar_svg('<svg><script>x()</script><image href="http://a/b.png"/><rect onclick="x()"/></svg>').count("script") == 0, "limpia scripts, imágenes y eventos")

print("2) render y píxeles")
ok(S.hay_motor(), "hay motor de render (pip install resvg-py)")
png, motor = S.renderizar(AND)
p, info = S.validar_render(png)
ok(not p, "el render del ejemplo AND pasa: %s" % p)
blanco = AND.replace('fill="#191919"', 'fill="#ffffff"', 1)
p, _ = S.validar_render(S.renderizar(blanco)[0])
ok(any("fondo" in x for x in p), "detecta fondo que no es de la paleta")

print("3) ciclo completo con modelo falso")
estado = {"svgs": 0, "vistas": 0, "notas": [], "ultimo_usuario": ""}


def falso(sistema, usuario):
    if "ilustrador técnico" in sistema:
        return {"partes": [{"id": i, "descripcion": i} for i in PART_AND], "composicion": "centrado", "errores_comunes": []}
    estado["svgs"] += 1
    estado["ultimo_usuario"] = usuario
    if estado["svgs"] == 1:                                    # primer intento defectuoso: falta una parte
        return {"svg": AND.replace('id="salida"', 'id="x-salida"')}
    return {"svg": AND}


groq.simulador = falso
S.conseguir_referencias = lambda consulta, n=3: []
r = S.dibujar("compuerta AND", None, lambda m: None, vision=False)
ok(r["estado"] == "aprobado_parcial", "sin visión termina aprobado_parcial (fue: %s)" % r["estado"])
ok(r["intentos"] == 2, "corrigió en el segundo intento (intentos=%d)" % r["intentos"])
ok("Falta la parte" in estado["ultimo_usuario"], "el segundo intento recibió la lista de errores")
ok(Path(r["png"]).is_file(), "dejó el PNG final")
ok(not (Path(TMP) / "svg_ejemplos" / "indice.json").exists(), "aprobado_parcial NO se guarda como ejemplo")
n0 = estado["svgs"]
r2 = S.dibujar("compuerta AND", None, lambda m: None, vision=False)
ok(estado["svgs"] == n0 and r2["estado"] == "aprobado_parcial", "la segunda vez sale del caché sin llamar al modelo")

print("4) con visión simulada")
estado["svgs"] = 1
S.conseguir_referencias = lambda consulta, n=3: [png, png, png]
notas = iter([5.0, 9.0])
S.consenso_referencias = lambda obj, refs: ([0, 1, 2], "una compuerta con dos entradas y una salida")
S.comparar_con_referencias = lambda obj, p_, refs: {"similitud": next(notas), "partes_que_faltan": ["curva trasera"], "errores": []}
r = S.dibujar("compuerta AND", None, lambda m: None, vision=True, usar_cache=False)
ok(r["estado"] == "aprobado" and r["nota"] == 9.0, "nota baja -> corrige, nota alta -> aprobado (%s, %s)" % (r["estado"], r["nota"]))
ok("Revisión visual 5/10" in estado["ultimo_usuario"] and "curva trasera" in estado["ultimo_usuario"], "el reintento recibe la nota y lo que faltaba")
ok((Path(TMP) / "svg_ejemplos" / "and.svg").exists() or any((Path(TMP) / "svg_ejemplos").glob("*.svg")), "lo aprobado con visión queda como ejemplo propio")
ej = S.elegir_ejemplos("compuerta AND", 2)
ok(len(ej) == 2 and any(e["clave"] != "and" for e in ej), "los ejemplos que guían incluyen incluidos y propios")

print("5) integración con ilustra.resolver")
S._vision_caida["x"] = False
ilustra.generar = lambda *a, **k: None                         # las piezas «no alcanzan»
S.comparar_con_referencias = lambda *a, **k: None
S.conseguir_referencias = lambda consulta, n=3: []
estado["svgs"] = 1
esc = [{"sec": "dato", "tipo": "ilustracion", "objeto": "compuerta AND", "etiquetas": [], "titulo": "Compuerta AND", "libre": True}]
sal = ilustra.resolver(esc, lambda m: None)
ok(sal[0].get("svg_png") and Path(sal[0]["svg_png"]).is_file() and sal[0]["tipo"] == "ilustracion", "la escena recibe svg_png")
from PIL import Image  # noqa: E402
from core.canal import escenas  # noqa: E402
try:
    im = escenas.dibujar(sal[0], 1.0, escenas.fondo_base().copy(), 0.3, 4.0, 0)
    ok(im.size == (config.W, config.H), "la escena SVG se dibuja a %dx%d" % im.size)
except Exception as ex:
    ok(False, "la escena SVG se dibuja: %s" % ex)
config.SVG_LIBRE = "no"
ilustra.generar = lambda *a, **k: None
sal = ilustra.resolver([dict(esc[0], objeto="cosa rara sin dibujo")], lambda m: None)
ok(sal[0]["tipo"] == "icono" and not sal[0].get("svg_png"), "con SVG_LIBRE=no vuelve al icono de siempre")

groq.simulador = None
print()
if fallos:
    print("FALLARON %d:" % len(fallos))
    for f in fallos:
        print(" -", f)
    sys.exit(1)
print("Todo en orden.")
