"""Prueba del reentreno selectivo: una red solo se rehace si sus datos cambiaron."""
import os, sys, tempfile
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from core.IA import clasificador as c

tmp = tempfile.mkdtemp()
c._archivo_huellas = lambda: os.path.join(tmp, "huellas.json")
pkl = os.path.join(tmp, "red_prueba.pkl")
fallos = 0

def ok(cond, txt):
    global fallos
    print(("OK   " if cond else "FALLA ") + txt)
    fallos += 0 if cond else 1

rng = np.random.default_rng(0)
X = rng.random((40, 8)); y = np.array(["a", "b"] * 20)
h = c.huella_de(X, y)

ok(c.hace_falta_entrenar(pkl, h)[0], "1) red nueva: hay que entrenarla")
c.anotar_intento(pkl, h, False)
ok(not c.hace_falta_entrenar(pkl, h)[0], "2) mismos datos: se saltea")
ok(c.hace_falta_entrenar(pkl, h, forzar=True)[0], "3) forzar: se entrena igual")

X2 = np.vstack([X, rng.random((1, 8))]); y2 = np.append(y, "a")
ok(c.hace_falta_entrenar(pkl, c.huella_de(X2, y2))[0], "4) un ejemplo nuevo en red chica: se entrena")
y3 = y.copy(); y3[0] = "b"
ok(c.hace_falta_entrenar(pkl, c.huella_de(X, y3))[0], "5) ejemplo corregido (otra etiqueta): se entrena")
y4 = np.append(y, "c"); X4 = np.vstack([X, rng.random((1, 8))])
ok(c.hace_falta_entrenar(pkl, c.huella_de(X4, y4))[1] == "cambiaron las intenciones", "6) intención nueva: se entrena")

# red grande: 1000 ejemplos, 5 nuevos (<3%) espera; 40 nuevos (>3%) entrena
XG = rng.random((1000, 8)); yG = np.array(["a", "b"] * 500)
c.anotar_intento(pkl, c.huella_de(XG, yG), True)
open(pkl, "wb").close()
XG5 = np.vstack([XG, rng.random((5, 8))]); yG5 = np.append(yG, ["a"] * 5)
ok(not c.hace_falta_entrenar(pkl, c.huella_de(XG5, yG5))[0], "7) red grande + 5 ejemplos: espera a juntar más")
XG40 = np.vstack([XG, rng.random((40, 8))]); yG40 = np.append(yG, ["a"] * 40)
ok(c.hace_falta_entrenar(pkl, c.huella_de(XG40, yG40))[0], "8) red grande + 40 ejemplos: se entrena")

# cambio de arquitectura (neurogénesis) obliga a reentrenar
real = c.grilla
c.grilla = lambda: dict(real(), hidden_layer_sizes=[(999,)])
ok(c.hace_falta_entrenar(pkl, c.huella_de(XG, yG))[1] == "cambió la configuración", "9) cambió la arquitectura: se entrena")
c.grilla = real

os.remove(pkl)
ok(c.hace_falta_entrenar(pkl, c.huella_de(XG, yG))[0], "10) se borró el .pkl guardado: se entrena de nuevo")

print("\nTODO OK" if not fallos else f"\n{fallos} FALLA(S)")
sys.exit(1 if fallos else 0)
