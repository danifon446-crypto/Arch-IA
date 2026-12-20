"""Prueba de la calibración de confianza (core/IA/calibracion.py)."""
import os, sys, tempfile, random
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.IA import calibracion as cal

tmp = tempfile.mkdtemp()
cal._archivo = lambda: os.path.join(tmp, "calibracion.json")
fallos = 0

def ok(cond, txt):
    global fallos
    print(("OK   " if cond else "FALLA ") + txt)
    fallos += 0 if cond else 1

rnd = random.Random(1)
# "sobreconfiada": dice c, acierta con probabilidad c**3 (mucho menos)
sobre = [(c, rnd.random() < c ** 3) for c in (rnd.uniform(0.3, 1.0) for _ in range(600))]
# "honesta": dice c, acierta con probabilidad c
honesta = [(c, rnd.random() < c) for c in (rnd.uniform(0.3, 1.0) for _ in range(600))]
pocas = sobre[:50]

ok(cal.aplicar("sobre", 0.8) == 0.8, "1) sin calibración guardada: devuelve la confianza tal cual")
r = cal.calibrar(guardar=True, silencioso=True, pares={"sobre": sobre, "honesta": honesta, "pocas": pocas})
ok(r["sobre"]["calibrada"] and r["sobre"]["ece_despues"] < r["sobre"]["ece_antes"] / 2,
   f"2) sobreconfiada: se calibra y el error baja ({r['sobre']['ece_antes']:.1%} -> {r['sobre']['ece_despues']:.1%})")
ok(not r["honesta"]["calibrada"], "3) ya honesta: no se le aplica curva")
ok(not r["pocas"]["calibrada"] and "mínimo" in r["pocas"]["motivo"], "4) pocas frases: no se calibra")
ok(cal.aplicar("sobre", 0.8) < 0.7, f"5) sobreconfiada: 80% dicho -> {cal.aplicar('sobre', 0.8):.0%} real")
ok(cal.aplicar("honesta", 0.8) == 0.8, "6) honesta: queda igual")
vals = [cal.aplicar("sobre", c / 20) for c in range(21)]
ok(all(a <= b for a, b in zip(vals, vals[1:])), "7) la curva es creciente: nunca cambia qué intención gana")
ok(all(0.0 <= v <= 1.0 for v in vals), "8) siempre entre 0 y 1")
open(cal._archivo(), "w").write("{roto")
cal._cache.clear()
ok(cal.aplicar("sobre", 0.8) == 0.8, "9) archivo roto: no rompe, devuelve la cruda")

from core.IA import aprendizaje
cal.calibrar(guardar=True, silencioso=True, pares={"principal": sobre})
ok(aprendizaje._calibrada("principal", 0.8) < 0.7, "10) aprendizaje usa la confianza calibrada")

print("\nTODO OK" if not fallos else f"\n{fallos} FALLA(S)")
sys.exit(1 if fallos else 0)
