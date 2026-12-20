"""
prueba_calidad_ejemplos.py
--------------------------
Pruebas de lo nuevo en redes neuronales e intenciones (sin internet, sin Ollama, sin tocar tus redes):
  - calidad_ejemplos.filtrar: descarta frases que chocan con otra intención o que repiten lo que ya sabe
  - calidad_ejemplos.intenciones_debiles: encuentra las intenciones flojas y con cuál se confunden
  - clasificador.compactar / guardar_paquete: la red guardada pesa menos y predice EXACTAMENTE igual
  - clasificador.n_jobs_seguro: un solo núcleo desde hilos de fondo
  - entrenador_masivo: un solo reentreno al final, y el filtro aplicado
  - evolucion._candidatas: la neurogénesis también prueba redes más chicas

Uso (desde la carpeta Arche):   python prueba_calidad_ejemplos.py
"""

import os
import pickle
import sys
import tempfile
import threading
import warnings
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
warnings.filterwarnings("ignore")

from core.IA import calidad_ejemplos, clasificador, entrenador_masivo, catalogo  # noqa: E402

fallos = []


def chequear(nombre, obtenido, esperado):
    if obtenido == esperado:
        print(f"OK    {nombre}")
    else:
        fallos.append(nombre)
        print(f"FALLA {nombre}\n      esperado: {esperado!r}\n      obtenido: {obtenido!r}")


# --- un mundo de juguete: 3 "direcciones" de embedding, una por intención ---
def _vec(*componentes):
    v = np.zeros(8)
    for i, peso in componentes:
        v[i] = peso
    return list(v / np.linalg.norm(v))


EMB = {
    "sube el volumen": _vec((0, 1)),
    "subi el volumen": _vec((0, 1), (5, 0.01)),            # casi igual a la de arriba (misma intención)
    "baja el volumen": _vec((1, 1)),
    "bajale al volumen": _vec((1, 1), (6, 0.02)),           # casi igual a 'baja el volumen' -> otra intención
    "ponle mas fuerte a la musica": _vec((0, 1), (2, 0.8)),  # nueva y de la intención correcta
}
DATOS = [{"pregunta": "sube el volumen", "accion": "subir_volumen", "embedding": EMB["sube el volumen"]},
         {"pregunta": "baja el volumen", "accion": "bajar_volumen", "embedding": EMB["baja el volumen"]}]

print("1) filtro de calidad")
buenas, malas = calidad_ejemplos.filtrar(
    [("subi el volumen", ""), ("bajale al volumen", ""), ("ponle mas fuerte a la musica", "")],
    "subir_volumen", datos=DATOS, embedder=lambda t: EMB[t])
chequear("deja pasar solo la frase nueva y correcta", buenas, [("ponle mas fuerte a la musica", "")])
chequear("descarta la que choca con otra intención y la repetida", len(malas), 2)
chequear("dice con qué intención chocaba", any("bajar_volumen" in m for _, m in malas), True)
b2, _ = calidad_ejemplos.filtrar(["ponle mas fuerte a la musica", "ponle mas fuerte a la musica"],
                                 "subir_volumen", datos=DATOS, embedder=lambda t: EMB[t])
chequear("tampoco deja repetidas dentro del mismo lote", b2, ["ponle mas fuerte a la musica"])
b3, m3 = calidad_ejemplos.filtrar(["hola"], "x", datos=DATOS, embedder=lambda t: 1 / 0)
chequear("sin embedding no descarta nada (como antes)", (b3, m3), (["hola"], []))
b4, _ = calidad_ejemplos.filtrar(["hola"], "x", datos=[], embedder=lambda t: EMB["sube el volumen"])
chequear("sin datos no descarta nada", b4, ["hola"])

print("2) intenciones débiles")
rng = np.random.default_rng(0)
datos_d = []
for k, accion in enumerate(["a", "b", "c"]):
    for j in range(12):
        centro = np.zeros(16)
        centro[k] = 1
        if accion == "c":
            centro[1] = 1            # 'c' se pisa con 'b'
        e = centro + rng.normal(0, 0.3 if accion != "a" else 0.05, 16)
        datos_d.append({"pregunta": f"{accion} {j}", "accion": accion, "embedding": list(e)})
datos_d.append({"pregunta": "d 0", "accion": "d", "embedding": list(rng.normal(0, 1, 16))})
with mock.patch.object(clasificador, "fila_de", lambda d: np.asarray(d["embedding"])):
    debiles = calidad_ejemplos.intenciones_debiles(datos=datos_d)
ids = [d[0] for d in debiles]
chequear("primero la que casi no tiene ejemplos", ids[0], "d")
chequear("la intención clara no está", "a" in ids, False)
chequear("encuentra las que se confunden", {"b", "c"} & set(ids) != set(), True)
chequear("dice con cuál se confunde", all(d[2] in ("b", "c") for d in debiles if d[0] in ("b", "c")), True)

print("3) redes compactas")
from sklearn.preprocessing import LabelEncoder  # noqa: E402
X = np.vstack([rng.normal(i, 0.5, (15, 10)) for i in range(3)])
y = np.repeat(["x", "y", "z"], 15)
cod = LabelEncoder().fit(y)
red = clasificador._nueva_red().set_params(red__hidden_layer_sizes=(64,), red__max_iter=300).fit(X, cod.transform(y))
modelo = clasificador.Conjunto(red, None, 0.0)
antes = modelo.predict_proba(X)
peso_antes = len(pickle.dumps(modelo))
with tempfile.TemporaryDirectory() as d:
    ruta = os.path.join(d, "red.pkl")
    clasificador.guardar_paquete(ruta, modelo, {"score": 1}, cod)
    with open(ruta, "rb") as f:
        paquete = pickle.load(f)
    chequear("no deja el archivo temporal", os.listdir(d), ["red.pkl"])
chequear("predice exactamente igual", bool(np.allclose(paquete["modelo"].predict_proba(X), antes)), True)
chequear("pesa bastante menos", len(pickle.dumps(paquete["modelo"])) < peso_antes * 0.6, True)
chequear("guarda metadata y codificador", (paquete["metadata"], list(paquete["codificador"].classes_)),
         ({"score": 1}, ["x", "y", "z"]))

print("4) núcleos seguros")
chequear("hilo principal: todos los núcleos", clasificador.n_jobs_seguro(), -1)
r = {}
h = threading.Thread(target=lambda: r.setdefault("n", clasificador.n_jobs_seguro()))
h.start(); h.join()
chequear("hilo de fondo: uno solo", r["n"], 1)

print("5) entrenador masivo")
from core.IA import aprendizaje  # noqa: E402
aprendidas, reentrenos, umbrales = [], [], set()


def _aprender(frase, accion, contenido, fuente=""):
    umbrales.add(aprendizaje.UMBRAL_REENTRENO)
    aprendidas.append((frase, accion))


entrada = {"id": "prueba_x", "descripcion": "algo", "semillas": ["haz algo"], "dominio": "arche"}
umbral_antes = aprendizaje.UMBRAL_REENTRENO
with mock.patch.object(entrenador_masivo, "_candidatas_para", lambda e, n: [("frase buena", ""), ("frase mala", "")]), \
     mock.patch.object(calidad_ejemplos, "filtrar", lambda c, i: ([x for x in c if "buena" in x[0]], [("m", "malo")])), \
     mock.patch.object(aprendizaje, "aprender", _aprender), \
     mock.patch.object(aprendizaje, "reentrenar_ahora", lambda: reentrenos.append(1)), \
     mock.patch.object(entrenador_masivo.time, "sleep", lambda s: None), \
     mock.patch.dict(catalogo.POR_ID, {"prueba_x": entrada}):
    res = entrenador_masivo.entrenar_rapido(intenciones=["prueba_x", "prueba_x"], silencioso=True)
chequear("solo aprende lo que pasó el filtro", aprendidas, [("frase buena", "prueba_x")] * 2)
chequear("cuenta las descartadas", (res["aceptadas"], res["descartadas"]), (2, 2))
chequear("sin reentrenos a mitad de camino", umbrales, {float("inf")})
chequear("reentrena UNA sola vez al final", len(reentrenos), 1)
chequear("el umbral vuelve a su valor", aprendizaje.UMBRAL_REENTRENO, umbral_antes)
chequear("el contraste no queda pegado en el catálogo", "_contraste" in entrada, False)

print("6) neurogénesis")
from core import evolucion  # noqa: E402
tipos = [t for t, _ in evolucion._candidatas([128])]
chequear("prueba más grande y más chica", ("más ancha" in tipos, "más angosta" in tipos), (True, True))
chequear("con dos capas también prueba quitar una", "una capa menos" in [t for t, _ in evolucion._candidatas([256, 128])], True)
chequear("nunca baja de MIN_NEURONAS_CAPA",
         all(min(c) >= evolucion.MIN_NEURONAS_CAPA for _, c in evolucion._candidatas([64])), True)

medidas = {(128,): 0.80, (192,): 0.80, (128, 64): 0.79, (96,): 0.80}
with mock.patch.object(evolucion, "_guardar"), mock.patch.object(evolucion, "_diario"), \
     mock.patch.object(evolucion, "_arquitectura", lambda: {"actual": {"hidden_layer_sizes": [128], "alpha": 0.01,
                                                                       "activation": "tanh", "score": None},
                                                            "historial": []}):
    hecho = evolucion.neurogenesis(medir=lambda c, a, act, X, y: medidas[tuple(c)],
                                   datos=(np.zeros((40, 2)), np.array(["a", "b"] * 20)), reentrenar=lambda: None)
chequear("si una más chica acierta igual, se queda con la chica", "(96,)" in hecho[0] and "achicó" in hecho[0], True)

print("7) búsqueda corta de configuración")
import datetime  # noqa: E402
previo = {"hidden_layer_sizes": (128,), "alpha": 0.01, "activation": "tanh"}
corta = clasificador.grilla_corta(previo)
chequear("prueba menos combinaciones que la grilla completa", len(corta) < 8, True)
chequear("la primera es la config actual",
         corta[0], {"red__hidden_layer_sizes": [(128,)], "red__alpha": [0.01], "red__activation": ["tanh"]})
chequear("las vecinas cambian una sola cosa",
         all(sum(c[k][0] != corta[0][k][0] for k in c) == 1 for c in corta[1:]), True)
hoy = datetime.date.today()
chequear("sin red previa: grilla completa", clasificador._toca_busqueda_completa(None), True)
chequear("con búsqueda completa reciente: corta",
         clasificador._toca_busqueda_completa({"hiperparametros": previo, "busqueda_completa": hoy.isoformat()}), False)
viejo = (hoy - datetime.timedelta(days=clasificador.DIAS_BUSQUEDA_COMPLETA)).isoformat()
chequear("cada tanto vuelve a la completa",
         clasificador._toca_busqueda_completa({"hiperparametros": previo, "busqueda_completa": viejo}), True)
chequear("red vieja sin fecha: completa", clasificador._toca_busqueda_completa({"hiperparametros": previo}), True)
Xc = np.vstack([rng.normal(i, 0.5, (12, 6)) for i in range(3)])
yc = np.repeat([0, 1, 2], 12)
with mock.patch.dict(clasificador.GRILLA_HIPERPARAMETROS, {"hidden_layer_sizes": [(16,), (32,)]}):
    _, sc, hp, _ = clasificador._ajustar(Xc, yc, 3, 1, previo={"hidden_layer_sizes": (16,), "alpha": 0.01,
                                                                  "activation": "relu"})
chequear("entrena con la búsqueda corta", sc > 0.8 and "hidden_layer_sizes" in hp, True)

print("8) refuerzo de los exámenes")
from core.IA import examen  # noqa: E402
aprendidas8 = []
with mock.patch.object(aprendizaje, "aprender", lambda f, i, c, fuente="": aprendidas8.append((f, i, fuente))),      mock.patch.object(calidad_ejemplos, "filtrar", lambda c, i: ([x for x in c if "choca" not in x], [])):
    ej = {"frase": "pon musica", "intencion_correcta": "reproducir", "tactica": "completar_oracion"}
    chequear("táctica normal: aprende el fallo", examen.reforzar_fallo(ej, None), True)
    amb = {**ej, "frase": "eso de antes", "tactica": "frase_ambigua"}
    chequear("táctica engañosa sin confirmar: NO aprende", examen.reforzar_fallo(amb, None), False)
    chequear("táctica engañosa confirmada por la nube: aprende", examen.reforzar_fallo(amb, True), True)
    chequear("si choca con otra intención: NO aprende",
             examen.reforzar_fallo({**ej, "frase": "choca con otra"}, True), False)
chequear("solo entraron las buenas", aprendidas8,
         [("pon musica", "reproducir", "examen"), ("eso de antes", "reproducir", "examen")])
chequear("todas las tácticas engañosas existen",
         examen.TACTICAS_ENGANOSAS <= {t[0] for t in examen.TACTICAS}, True)

print()
if fallos:
    print(f"{len(fallos)} FALLO(S)")
    sys.exit(1)
print("TODO OK")
