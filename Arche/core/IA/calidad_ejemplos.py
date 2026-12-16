"""
calidad_ejemplos.py
-------------------
Ubicacion: Arche/core/IA/calidad_ejemplos.py

Control de calidad de los ejemplos que Arché se genera sola (Groq / la nube,
Ollama) ANTES de que entren a conocimiento.json, y la lista de intenciones
donde más vale la pena entrenar.

1. filtrar(): la nube y Ollama a veces devuelven frases que en significado
   son de OTRA intención ("apaga la música" generada para 'subir_volumen'),
   o copias casi exactas de lo que ya sabe. evaluar_redes.py ya decía que lo
   que más daña la precisión son los ejemplos contradictorios: dos frases
   casi iguales con intenciones distintas. Antes entraban sin mirar; ahora:
     - se descarta la que se parece >= PARECIDO_CONTRADICCION a un ejemplo de
       OTRA intención (crearía una contradicción),
     - se descarta la que se parece >= PARECIDO_REPETIDA a un ejemplo de la
       MISMA intención (no enseña nada nuevo y sobre-pesa esa forma de decirlo).

2. intenciones_debiles(): en vez de generar 3 frases para CADA una de las
   ~125 intenciones (casi todo el cupo de Groq se iba en intenciones que la
   red ya reconoce bien), mide rápido (regresión logística, segundos) cuáles
   fallan más y con cuál se confunden. Con eso el entrenador pide frases de
   CONTRASTE: "pide A, que no se confunda con B".

Todo falla hacia "no cambiar nada": si no hay embeddings o numpy, filtrar()
deja pasar las candidatas tal cual (como antes) e intenciones_debiles()
devuelve [].
"""

from collections import Counter

PARECIDO_CONTRADICCION = 0.95   # mismo umbral que evaluar_redes.SIMILITUD_SOSPECHOSA
PARECIDO_REPETIDA = 0.985
MIN_EJEMPLOS_SANOS = 8          # por debajo de esto, una intención cuenta como débil


def _matriz(datos):
    import numpy as np
    filas = [d for d in datos if d.get("embedding") and d.get("accion")]
    if not filas:
        return None, []
    try:
        M = np.asarray([d["embedding"] for d in filas], dtype=float)
    except ValueError:            # embeddings de tamaños distintos (cambio de modelo a medias)
        return None, []
    M /= (np.linalg.norm(M, axis=1, keepdims=True) + 1e-9)
    return M, [d["accion"] for d in filas]


def filtrar(candidatas, id_intencion, datos=None, embedder=None):
    """
    candidatas: lista de (frase, contenido) o de frases sueltas.
    Devuelve (aceptadas, descartadas) con el MISMO formato de entrada;
    descartadas es [(candidata, motivo)].
    """
    if not candidatas:
        return [], []
    try:
        import numpy as np
        if datos is None:
            from core.IA.aprendizaje import cargar
            datos = cargar()
        if embedder is None:
            from core.IA.embeddings import calcular_embedding as embedder
        from core.IA.aprendizaje import _normalizar
        M, acciones = _matriz(datos)
    except Exception:
        return list(candidatas), []
    if M is None:
        return list(candidatas), []

    acciones = np.asarray(acciones)
    misma = acciones == id_intencion
    aceptadas, descartadas, nuevas = [], [], []
    for cand in candidatas:
        frase = cand[0] if isinstance(cand, (tuple, list)) else cand
        try:
            v = np.asarray(embedder(_normalizar(frase)), dtype=float)
            if v.shape[0] != M.shape[1]:
                return list(candidatas), []
        except Exception:
            aceptadas.append(cand)          # sin embedding no se puede juzgar: como antes
            continue
        v /= (np.linalg.norm(v) + 1e-9)
        sims = M @ v
        if (~misma).any():
            j = int(np.argmax(np.where(~misma, sims, -1)))
            if sims[j] >= PARECIDO_CONTRADICCION:
                descartadas.append((cand, f"se confunde con '{acciones[j]}' ({sims[j]:.2f})"))
                continue
        # repetida contra lo que ya sabe Y contra las otras candidatas de este mismo lote
        parecidos = [float(n @ v) for n in nuevas]
        if misma.any():
            parecidos.append(float(sims[misma].max()))
        tope_propia = max(parecidos, default=-1.0)
        if tope_propia >= PARECIDO_REPETIDA:
            descartadas.append((cand, "casi igual a un ejemplo que ya tiene"))
            continue
        nuevas.append(v)
        aceptadas.append(cand)
    return aceptadas, descartadas


def intenciones_debiles(maximo=15, datos=None, ids_validos=None):
    """
    Las intenciones donde más rinde entrenar, de la más urgente a la menos:
    [(id, motivo, confundida_con_o_None)].
      - con menos de MIN_EJEMPLOS_SANOS ejemplos
      - con peor acierto en una validación cruzada rápida (regresión logística
        sobre lo mismo que ve la red: embedding + palabras + letras)
    """
    try:
        import numpy as np
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import StratifiedKFold, cross_val_predict
        if datos is None:
            from core.IA.aprendizaje import cargar
            datos = cargar()
        from core.IA.clasificador import fila_de
    except Exception:
        return []

    filas = [d for d in datos if d.get("embedding") and d.get("accion")]
    conteo = Counter(d["accion"] for d in filas)
    ids = set(ids_validos) if ids_validos is not None else set(conteo)
    resultado, vistos = [], set()

    # 1) las que tienen muy pocos ejemplos (incluye las que no tienen ninguno)
    for id_ in sorted(ids, key=lambda i: conteo.get(i, 0)):
        if conteo.get(id_, 0) < MIN_EJEMPLOS_SANOS:
            resultado.append((id_, f"solo {conteo.get(id_, 0)} ejemplo(s)", None))
            vistos.add(id_)

    # 2) las que más se confunden
    medibles = [d for d in filas if conteo[d["accion"]] >= 3]
    if len({d["accion"] for d in medibles}) >= 2:
        try:
            X = np.asarray([fila_de(d) for d in medibles], dtype=float)
            y = np.asarray([d["accion"] for d in medibles])
            cv = StratifiedKFold(n_splits=3, shuffle=True, random_state=42)
            pred = cross_val_predict(LogisticRegression(C=10.0, max_iter=1000), X, y, cv=cv)
            errores = Counter()
            confusion = {}
            for real, dijo in zip(y, pred):
                if real != dijo:
                    errores[real] += 1
                    confusion.setdefault(real, Counter())[dijo] += 1
            peores = sorted(errores, key=lambda c: -errores[c] / conteo[c])
            for id_ in peores:
                if id_ in vistos or id_ not in ids:
                    continue
                acierto = 1 - errores[id_] / conteo[id_]
                if acierto >= 0.9:
                    break
                con = confusion[id_].most_common(1)[0][0]
                resultado.append((id_, f"acierta {acierto:.0%}, se confunde con '{con}'", con))
                vistos.add(id_)
        except Exception:
            pass
    return resultado[:maximo]
