"""
prueba_logica.py
----------------
Ubicacion: Arche/prueba_logica.py

Prueba (sin internet, sin Groq, sin tocar tu Database): las escenas de compuertas y chips lógicos del canal (core/canal/logica.py).
  * reconoce el tema (AND, OR, NOT, NAND, NOR, XOR y los chips 7400/7402/7404/7408/7432/7486)
  * las tablas de verdad se calculan bien y cada chip tiene sus 14 patas, sin repetir ninguna
  * las patas de cada compuerta coinciden con las hojas de datos (7408: 1,2→3 · 4,5→6 · 9,10→8 · 12,13→11)
  * el paquete de conocimiento dice lo mismo que muestran las escenas
  * las escenas se ordenan según dónde nombra la voz cada cosa, y todas se dibujan sin error en varios instantes
  * un tema que no es de lógica no cambia nada

Correr:  python prueba_logica.py
"""
import os
import sys
import tempfile

os.environ["ARCHE_CANAL_DIR"] = tempfile.mkdtemp(prefix="arche_logica_")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from core.canal import escenas, logica as L  # noqa: E402

fallos = []


def ok(cond, msg):
    print(("  ✔ " if cond else "  ✘ ") + msg)
    if not cond:
        fallos.append(msg)


print("Reconocer el tema")
for tema, g, chip in [("Cómo funciona un chip o compuerta lógica AND 7408", "AND", "7408"), ("compuerta OR", "OR", "7432"),
                      ("chip 7404 inversor", "NOT", "7404"), ("74LS00", "NAND", "7400"), ("compuerta XOR explicada", "XOR", "7486"),
                      ("circuito integrado 7402", "NOR", "7402")]:
    d = L.detectar(tema)
    ok(bool(d) and d["g"] == g and d["chip"] == chip, "«%s» → %s %s" % (tema, g, chip))
for tema in ("Cómo funciona un multímetro", "La cuota de manejo de la tarjeta", "Qué es un or exclusivo en la cárcel", "and"):
    ok(L.detectar(tema) is None, "«%s» no es de lógica" % tema)

print("Tablas de verdad")
ok(L.tabla("AND") == [(0, 0, 0), (0, 1, 0), (1, 0, 0), (1, 1, 1)], "AND")
ok(L.tabla("OR") == [(0, 0, 0), (0, 1, 1), (1, 0, 1), (1, 1, 1)], "OR")
ok(L.tabla("NAND") == [(0, 0, 1), (0, 1, 1), (1, 0, 1), (1, 1, 0)], "NAND")
ok(L.tabla("NOR") == [(0, 0, 1), (0, 1, 0), (1, 0, 0), (1, 1, 0)], "NOR")
ok(L.tabla("XOR") == [(0, 0, 0), (0, 1, 1), (1, 0, 1), (1, 1, 0)], "XOR")
ok(L.tabla("NOT") == [(0, 1), (1, 0)], "NOT")

print("Patas de los chips")
for chip, (g, pines) in L.CHIPS.items():
    usadas = [p for tri in pines for p in tri if p] + [L.VCC, L.GND]
    ok(sorted(usadas) == list(range(1, 15)), "%s usa las 14 patas una sola vez (%d compuertas %s)" % (chip, len(pines), g))
ok(L.CHIPS["7408"][1] == [(1, 2, 3), (4, 5, 6), (9, 10, 8), (12, 13, 11)], "7408: 1,2→3 · 4,5→6 · 9,10→8 · 12,13→11")
ok(L.CHIPS["7402"][1][0] == (2, 3, 1), "7402: la salida de la compuerta 1 es la pata 1")
ok(L.CHIPS["7404"][1][3] == (9, None, 8), "7404: la compuerta 4 entra por la 9 y sale por la 8")
ok((L.VCC, L.GND) == (14, 7), "alimentación en la pata 14 y tierra en la 7")
et = L.etiquetas_pines("7408")
ok(et[3] == "1Y" and et[13] == "4B" and et[14] == "VCC" and et[7] == "GND", "rótulos de las patas del 7408")

print("Paquete de conocimiento")
pk = L.paquete_conocimiento(L.detectar("AND 7408"))
ok("A=1 y B=1 da Y=1" in pk["texto"] and "A=0 y B=1 da Y=0" in pk["texto"], "trae la tabla de verdad de la AND")
ok("patas 1 y 2 como entradas" in pk["texto"] and "pata 3 como salida" in pk["texto"], "trae las patas de la compuerta 1")
ok("pata 14 (VCC)" in pk["texto"] and "pata 7 va a tierra" in pk["texto"], "trae la alimentación")

print("Escenas")
g = {"dato": "Una compuerta AND es un circuito. La salida se enciende solo cuando las dos entradas están encendidas. "
             "Eso se resume en una tabla de verdad. El chip 7408 trae cuatro compuertas con catorce patas.", "usalo": "Arma la prueba."}
esc = L.mejorar_escenas([{"sec": "dato", "tipo": "icono"}], g, "chip AND 7408")
tipos = [(e["tipo"], e.get("modo")) for e in esc]
ok(tipos[0] == ("logica_chip", "todo") and esc[0]["sec"] == "gancho", "abre mostrando el chip")
ok(tipos[1] == ("logica_simbolo", "simbolo"), "el dato empieza por la compuerta")
ok([t for t in tipos if t[1] in ("tabla", None) and t[0] != "logica_montaje"][:2] == [("logica_circuito", None), ("logica_simbolo", "tabla")],
   "interruptores y LED antes que la tabla de verdad (como lo dice el texto)")
ok(tipos[-2] == ("logica_chip", "compuerta") and tipos[-1] == ("logica_montaje", None), "termina con las patas y el montaje")
ok(esc[-1]["sec"] == "usalo" and all(e["sec"] in ("gancho", "dato", "usalo") for e in esc), "secciones válidas")
sin_texto = L.mejorar_escenas([], {"dato": "", "usalo": ""}, "compuerta NOT")
ok(len(sin_texto) == 6 and all(not e["ancla"] for e in sin_texto), "sin texto hablado, reparte por partes iguales (sin anclas)")
orig = [{"sec": "dato", "tipo": "foto"}]
ok(L.mejorar_escenas(orig, g, "Cómo funciona un multímetro") is orig, "un tema que no es de lógica no cambia las escenas")

print("Dibujo")
for gate in L.GATES:
    for e in L.mejorar_escenas([], g, "compuerta " + gate):
        for t, dur in ((0.2, 6.0), (2.5, 6.0), (5.8, 6.0)):
            try:
                im = escenas.dibujar(dict(e), t, escenas.fondo_base().copy(), 0.3, dur, 1)
                bien = im.size == (escenas.W, escenas.H)
            except Exception as ex:      # noqa: BLE001
                bien = False
                print("     error:", gate, e["tipo"], e.get("modo"), ex)
            if not bien:
                break
        else:
            continue
        ok(False, "%s %s se dibuja" % (gate, e["tipo"]))
        break
    else:
        ok(True, "%s: sus 6 escenas se dibujan sin error" % gate)

print()
if fallos:
    print("FALLARON %d:" % len(fallos))
    for f in fallos:
        print(" -", f)
    sys.exit(1)
print("Todo en orden.")
