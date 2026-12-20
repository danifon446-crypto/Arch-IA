"""
calibracion.py
--------------
Ubicación: Arche/core/IA/calibracion.py

Hace que la CONFIANZA de las redes diga la verdad.

El problema: cuando la red dice "70% segura", eso no significa que acierte
7 de cada 10 veces. Las redes neuronales suelen estar sobreconfiadas (dicen
90% y aciertan 70%) o, con muchas clases y el árbol multiplicando
probabilidades, subconfiadas. Y los umbrales de aprendizaje.py
(CONFIANZA_VETO = 0.70, CONFIANZA_RESCATE = 0.60) suponen que el número es
honesto: si no lo es, la red veta o rescata cuando no debería.

La solución: medir la confianza contra el acierto REAL en frases con la
respuesta conocida (el examen fijo, sin las frases que Arché ya estudió) y
ajustar una curva creciente (regresión isotónica) que traduce "confianza
cruda" -> "probabilidad real de acertar". Como la curva es creciente, nunca
cambia QUÉ intención gana: solo hace honesto el número.

Se calibra por separado cada fuente ("jerarquico" y "principal"), porque son
redes distintas. Se recalibra sola después de cada reentreno que cambia
alguna red (ver aprendizaje.reentrenar_ahora). Sin calibración guardada, o
con muy pocas frases, aplicar() devuelve la confianza tal cual: nunca rompe.

Uso a mano:
    python -m core.IA.calibracion        # mide, muestra y guarda
"""

import json
import os
import random
import unicodedata

import numpy as np

BASE = os.path.dirname(__file__)
ARCHIVO_EXAMEN = os.path.join(BASE, "examen_fijo.jsonl")
MIN_PARES = 150           # con menos frases la curva no es confiable: no se calibra
BINS_ECE = 10
MEJORA_MINIMA = 0.005   # la curva solo se usa si baja el error al menos esto (medido en frases que no vio)


def _archivo():
    try:
        from core.rutas import DATABASE
        return os.path.join(DATABASE, "calibracion_confianza.json")
    except ImportError:
        return os.path.join(BASE, "calibracion_confianza.json")


def _norm(texto):
    t = unicodedata.normalize("NFD", str(texto).lower().strip())
    return " ".join("".join(c for c in t if unicodedata.category(c) != "Mn").split())


def _frases():
    """Frases del examen fijo que Arché NO estudió (las estudiadas dan
    confianza inflada y engañarían la curva)."""
    filas = []
    try:
        with open(ARCHIVO_EXAMEN, encoding="utf-8") as f:
            for linea in f:
                if linea.strip():
                    try:
                        filas.append(json.loads(linea))
                    except ValueError:
                        pass
    except OSError:
        return []
    try:
        from core.IA.aprendizaje import cargar
        vistas = {_norm(d.get("pregunta", "")) for d in cargar()}
    except Exception:
        vistas = set()
    return [(f["frase"], f["intencion"]) for f in filas
            if f.get("frase") and f.get("intencion") and _norm(f["frase"]) not in vistas]


def _predictores():
    from core.IA import clasificador, clasificador_jerarquico

    def jerarquico(emb, texto):
        accion, conf, _ = clasificador_jerarquico.predecir_jerarquico(emb, texto=texto)
        return accion, conf

    return {"jerarquico": jerarquico,
            "principal": lambda emb, texto: clasificador.predecir(emb, texto=texto)}


def medir_pares(frases=None):
    """{fuente: [(confianza_cruda, acerto)]} sobre las frases dadas."""
    from core.IA.embeddings import calcular_embedding
    frases = _frases() if frases is None else frases
    pares = {nombre: [] for nombre in _predictores()}
    predictores = _predictores()
    for frase, correcta in frases:
        texto = _norm(frase)
        try:
            emb = calcular_embedding(texto)
        except Exception:
            continue
        for nombre, predecir in predictores.items():
            try:
                accion, conf = predecir(emb, texto)
            except Exception:
                continue
            if accion is not None:
                pares[nombre].append((float(conf), accion == correcta))
    return pares


def ece(confianzas, aciertos):
    """Error de calibración: cuánto se aleja, en promedio, la confianza
    dicha del acierto real (0 = perfectamente honesta)."""
    c, a = np.asarray(confianzas, float), np.asarray(aciertos, float)
    if len(c) == 0:
        return 0.0
    total = 0.0
    for i in range(BINS_ECE):
        lo, hi = i / BINS_ECE, (i + 1) / BINS_ECE
        en = (c >= lo) & ((c < hi) if i < BINS_ECE - 1 else (c <= hi))
        if en.any():
            total += en.sum() / len(c) * abs(c[en].mean() - a[en].mean())
    return float(total)


def _ajustar_curva(confianzas, aciertos):
    from sklearn.isotonic import IsotonicRegression
    iso = IsotonicRegression(y_min=0.0, y_max=1.0, increasing=True, out_of_bounds="clip")
    iso.fit(np.asarray(confianzas, float), np.asarray(aciertos, float))
    return [float(v) for v in iso.X_thresholds_], [float(v) for v in iso.y_thresholds_]


def _aplicar_curva(curva, conf):
    xs, ys = curva["x"], curva["y"]
    if not xs:
        return conf
    return float(np.interp(conf, xs, ys))


def _precision_desde(confianzas, aciertos, umbral):
    sel = [a for c, a in zip(confianzas, aciertos) if c >= umbral]
    return (sum(sel) / len(sel), len(sel)) if sel else (None, 0)


def calibrar(guardar=True, silencioso=False, pares=None):
    """Mide, ajusta una curva por fuente y (si guardar) la deja en
    Database/calibracion_confianza.json. Devuelve el resumen por fuente."""
    pares = medir_pares() if pares is None else pares
    resumen = {}
    for fuente, lista in pares.items():
        if len(lista) < MIN_PARES:
            resumen[fuente] = {"calibrada": False, "n": len(lista),
                               "motivo": f"solo {len(lista)} frases (mínimo {MIN_PARES})"}
            continue
        conf = [c for c, _ in lista]
        ok = [a for _, a in lista]
        # Estimación honesta de cuánto mejora: ajustar en una mitad y medir
        # en la otra (y al revés). La curva que se guarda usa todas.
        idx = list(range(len(lista)))
        random.Random(0).shuffle(idx)
        mitades = (idx[: len(idx) // 2], idx[len(idx) // 2:])
        ece_cal = []
        for entreno, prueba in (mitades, mitades[::-1]):
            xs, ys = _ajustar_curva([conf[i] for i in entreno], [ok[i] for i in entreno])
            curva = {"x": xs, "y": ys}
            ece_cal.append(ece([_aplicar_curva(curva, conf[i]) for i in prueba], [ok[i] for i in prueba]))
        xs, ys = _ajustar_curva(conf, ok)
        curva = {"x": xs, "y": ys}
        calibradas = [_aplicar_curva(curva, c) for c in conf]
        ece_antes, ece_despues = ece(conf, ok), sum(ece_cal) / len(ece_cal)
        resumen[fuente] = {
            # Si la confianza ya era honesta, la curva solo agrega ruido: no se usa.
            "calibrada": ece_despues < ece_antes - MEJORA_MINIMA,
            "motivo": "ya era honesta; la curva no la mejora", "n": len(lista), "x": xs, "y": ys,
            "acierto": sum(ok) / len(ok),
            "confianza_media": sum(conf) / len(conf),
            "ece_antes": ece_antes,
            "ece_despues": ece_despues,
            "umbrales": {str(u): {"cruda": _precision_desde(conf, ok, u),
                                  "calibrada": _precision_desde(calibradas, ok, u)}
                         for u in (0.5, 0.6, 0.7, 0.8, 0.9)},
        }
    if guardar:
        ruta = _archivo()
        try:
            os.makedirs(os.path.dirname(ruta), exist_ok=True)
            with open(ruta + ".tmp", "w", encoding="utf-8") as f:
                json.dump(resumen, f, ensure_ascii=False)
            os.replace(ruta + ".tmp", ruta)
        except OSError:
            pass
        _cache.clear()
    if not silencioso:
        for fuente, r in resumen.items():
            if "acierto" not in r:
                print(f"Arché: [{fuente}] sin calibrar: {r['motivo']}.")
                continue
            print(f"Arché: [{fuente}] {r['n']} frases no vistas: acierta {r['acierto']:.0%} y decía "
                  f"estar {r['confianza_media']:.0%} segura. Error de calibración "
                  f"{r['ece_antes']:.1%} -> {r['ece_despues']:.1%}"
                  f"{'' if r['calibrada'] else ' (no la uso: ' + r['motivo'] + ')'}.")
    return resumen


_cache = {}


def _curvas():
    ruta = _archivo()
    try:
        fecha = os.path.getmtime(ruta)
    except OSError:
        return {}
    if _cache.get("fecha") != fecha:
        try:
            with open(ruta, encoding="utf-8") as f:
                _cache.update(fecha=fecha, curvas=json.load(f))
        except (OSError, ValueError):
            return {}
    return _cache.get("curvas", {})


def aplicar(fuente, confianza):
    """Confianza cruda de `fuente` -> probabilidad real de acertar.
    Sin calibración disponible, devuelve la confianza tal cual."""
    try:
        curva = _curvas().get(fuente)
        if curva and curva.get("calibrada"):
            return _aplicar_curva(curva, float(confianza))
    except Exception:
        pass
    return confianza


if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(encoding="utf-8")
    r = calibrar()
    for fuente, datos in r.items():
        if "umbrales" in datos:
            print(f"\n[{fuente}] precisión real cuando la confianza supera el umbral (cruda / calibrada):")
            for u, v in datos["umbrales"].items():
                (pc, nc), (pk, nk) = v["cruda"], v["calibrada"]
                fmt = lambda p, n: f"{p:.0%} en {n}" if p is not None else f"-- en {n}"
                print(f"   >= {float(u):.0%}: {fmt(pc, nc):>12}  /  {fmt(pk, nk):>12}")
