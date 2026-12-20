import json
import os
import re
import threading
import time
import unicodedata
from difflib import SequenceMatcher

from core.IA import rapido      # lectura en memoria y comparación rápida (no cambia lo que se decide)

BASE = os.path.dirname(__file__)
ARCHIVO = os.path.join(BASE, "conocimiento.json")

_lock = threading.Lock()  # protege conocimiento.json de escrituras concurrentes (ej. modo estudio en background)

UMBRAL_SIMILITUD = 0.85  # qué tan parecida debe ser una frase para aceptarla por similitud (caracteres)
UMBRAL_SEMANTICO = 0.78  # qué tan parecida debe ser en SIGNIFICADO para aceptarla (embeddings)
try:
    # Cada modelo de embeddings da números distintos: si se cambió de
    # modelo, recalcular_embeddings.py guardó un umbral calibrado para él.
    from core.IA.embeddings import umbral_configurado as _umbral_configurado
    UMBRAL_SEMANTICO = _umbral_configurado(UMBRAL_SEMANTICO)
except Exception:
    pass

ARCHIVO_META = os.path.join(BASE, "meta.json")
UMBRAL_REENTRENO = 5  # cada cuántos comandos nuevos se reentrena el clasificador automáticamente


def _reentrenar_si_corresponde():
    """
    Lleva la cuenta de comandos nuevos aprendidos desde el último
    reentrenamiento. Al llegar a UMBRAL_REENTRENO, reentrena el
    clasificador solo (en silencio si no hay datos suficientes todavía,
    para no llenar la consola de avisos en cada comando).

    Reentrena TANTO el clasificador de siempre (clasificador.py) COMO
    el jerárquico (clasificador_jerarquico.py, si está instalado) --
    así el jerárquico se mantiene al día automáticamente, sin que haga
    falta acordarse de correr 'entrenar jerarquico' a mano cada vez.
    Un fallo al entrenar el jerárquico (ej. todavía no tiene datos
    suficientes en algún dominio) no afecta al reentrenamiento normal.
    """
    meta = {"pendientes": 0}
    if os.path.exists(ARCHIVO_META):
        try:
            with open(ARCHIVO_META, "r", encoding="utf-8") as f:
                meta = json.load(f)
        except Exception:
            pass

    meta["pendientes"] = meta.get("pendientes", 0) + 1

    if meta["pendientes"] >= UMBRAL_REENTRENO:
        reentrenar_ahora()
        # Se reinicia SIEMPRE tras intentar. Antes solo se reiniciaba si el
        # clasificador clásico devolvía True: cuando conservaba el modelo
        # actual (o le faltaban datos) el contador quedaba pegado y CADA
        # ejemplo nuevo disparaba un reentreno completo de todas las redes.
        meta["pendientes"] = 0

    with open(ARCHIVO_META, "w", encoding="utf-8") as f:
        json.dump(meta, f)


def reentrenar_ahora(forzar=False):
    """
    Reentrena YA, una sola vez, el clasificador de siempre y el jerárquico,
    e imprime UNA línea de resumen (en vez de una por cada red). Lo usan
    tanto el reentreno automático (cada UMBRAL_REENTRENO ejemplos) como
    'importar ejemplos', que carga muchos de golpe y reentrena al final.

    Solo rehace las redes cuyos datos cambiaron (forzar=True: todas).
    """
    import warnings
    # Con pocos ejemplos, sklearn avisa "The least populated class in y has
    # only 1 members" por cada red -- es normal al empezar (esas redes no se
    # activan hasta tener datos) y el resumen de abajo ya lo cuenta.
    warnings.filterwarnings("ignore", message="The least populated class", category=UserWarning)

    algo_cambio = False
    try:
        from core.IA.clasificador import entrenar
        algo_cambio = bool(entrenar(silencioso=True, forzar=forzar))
    except Exception as e:
        print(f"Arché: No se pudo reentrenar el clasificador ({e}).")

    try:
        from core.IA.clasificador_jerarquico import entrenar_jerarquico
        saltadas = []
        resultado = entrenar_jerarquico(silencioso=True, forzar=forzar, saltadas=saltadas)
        actualizadas = sum(1 for ok in resultado.values() if ok)
        algo_cambio = algo_cambio or actualizadas > 0
        sin_cambios = len(resultado) - actualizadas - len(saltadas)
        print(f"Arché: Reentrené las redes: {actualizadas} actualizada(s), {sin_cambios} sin cambios "
              f"(se conserva el modelo actual o todavía faltan ejemplos), {len(saltadas)} salteada(s) "
              f"porque sus ejemplos no cambiaron.")
    except ImportError:
        pass  # el clasificador jerárquico es opcional, todavía puede no estar instalado
    except Exception as e:
        print(f"Arché: No se pudo reentrenar el clasificador jerárquico ({e}).")

    # Si cambió alguna red, su confianza puede haber cambiado de "carácter":
    # se vuelve a medir contra el examen fijo (ver calibracion.py).
    try:
        if algo_cambio:
            from core.IA.calibracion import calibrar
            calibrar(silencioso=True)
    except Exception as e:
        print(f"Arché: No se pudo recalibrar la confianza de las redes ({e}).")

    try:
        with open(ARCHIVO_META, "w", encoding="utf-8") as f:
            json.dump({"pendientes": 0}, f)
    except OSError:
        pass


# ----------------------------------------------------------------------
# Normalización de texto (se usa en todo el módulo)
# ----------------------------------------------------------------------
def _normalizar(texto):
    """minúsculas + sin tildes, para comparar de forma consistente."""
    texto = texto.strip().lower()
    texto = unicodedata.normalize("NFKD", texto)
    texto = "".join(c for c in texto if not unicodedata.combining(c))
    return texto


# ----------------------------------------------------------------------
# Persistencia (igual que antes, sin cambios de comportamiento)
# ----------------------------------------------------------------------
def _con_reintentos(accion, intentos=6, pausa=0.5):
    """OneDrive / el antivirus / otro proceso bloquean un archivo unos instantes
    (PermissionError, WinError 32): se reintenta antes de rendirse."""
    ultimo = None
    for i in range(intentos):
        try:
            return accion()
        except PermissionError as e:
            ultimo = e
            time.sleep(pausa * (i + 1))
    raise ultimo


def _unificar_acciones(datos):
    """Los ejemplos guardados con una intencion que se unio con otra
    (catalogo.UNIFICADAS) se leen con el nombre vigente. Al guardar,
    quedan ya con el nombre nuevo."""
    try:
        from core.IA.catalogo import unificar
    except Exception:
        return datos
    for dato in datos:
        if isinstance(dato, dict) and dato.get("accion"):
            dato["accion"] = unificar(dato["accion"])
    return datos


def cargar(estricto=False):

    if not os.path.exists(ARCHIVO):
        return []

    def _leer():
        with open(ARCHIVO, "r", encoding="utf-8") as archivo:
            return json.load(archivo)

    try:
        # rapido.cargar solo llama a _leer si el archivo cambió en el disco;
        # si no, entrega una copia de lo que ya está en memoria (ver core/IA/rapido.py)
        return rapido.cargar(ARCHIVO, lambda: _unificar_acciones(_con_reintentos(_leer)))
    except PermissionError:
        # Bloqueado de verdad. Para ESCRIBIR hay que fallar (devolver [] y guardar borraria lo aprendido);
        # para solo consultar se sigue sin datos.
        if estricto:
            raise
        return []
    except Exception:
        # Lo mismo con un archivo roto o a medio escribir (JSON inválido): antes
        # devolvía [] AUNQUE fuera estricto, y quien carga para ESCRIBIR (aprender,
        # memoria en la nube, compartir...) guardaba esa lista vacía + lo nuevo,
        # borrando todo lo aprendido. Para escribir, mejor fallar que borrar.
        if estricto:
            raise
        return []


def guardar(datos):
    """Escribe en un temporal y lo cambia por el real (nunca deja el archivo a medias);
    con reintentos si OneDrive/antivirus lo tienen bloqueado un momento."""
    tmp = ARCHIVO + ".tmp"
    texto, lineas = rapido.a_texto(ARCHIVO, datos)      # un ejemplo por línea; no reconvierte lo que no cambió

    def _escribir():
        with open(tmp, "w", encoding="utf-8") as archivo:
            archivo.write(texto)
        try:
            os.replace(tmp, ARCHIVO)
        except PermissionError:
            with open(ARCHIVO, "w", encoding="utf-8") as archivo:
                archivo.write(texto)
            try:
                os.remove(tmp)
            except OSError:
                pass

    try:
        _con_reintentos(_escribir)
    except BaseException:
        rapido.olvidar(ARCHIVO)
        raise
    rapido.guardado(ARCHIVO, datos, lineas)      # lo recién guardado queda en memoria: no hay que releerlo


# ----------------------------------------------------------------------
# Generalización por plantillas
# ----------------------------------------------------------------------
def _extraer_template(pregunta_norm, contenido_norm):
    """
    Dada la pregunta normalizada y el contenido (parte variable), genera
    un patrón tipo "abre {X}". Devuelve None si no se puede generalizar
    (ej: intenciones sin contenido variable, como "hora" o "saludo").
    """
    if not contenido_norm or contenido_norm not in pregunta_norm:
        return None

    return pregunta_norm.replace(contenido_norm, "{X}", 1)


def _template_a_regex(template):
    """Convierte "abre {X}" en un regex que capture la parte variable."""
    partes = template.split("{X}")
    partes_escapadas = [re.escape(p) for p in partes]
    patron = "(.+)".join(partes_escapadas)
    return f"^{patron}$"


def _cobertura(pregunta_norm, parte):
    """Qué tan presente está 'parte' (fragmento fijo) dentro de la pregunta."""
    if not parte:
        return 0.0
    m = SequenceMatcher(None, pregunta_norm, parte)
    bloque = m.find_longest_match(0, len(pregunta_norm), 0, len(parte))
    return bloque.size / len(parte)


# Intenciones donde el "contenido" no varía de forma significativa entre
# preguntas (o directamente no se usa) -> es seguro reutilizarlo aunque
# no se pueda extraer de la pregunta actual.
ACCIONES_SIN_CONTENIDO_VARIABLE = {
    "saludo", "presentacion", "hora", "fecha", "ayuda",
    "mostrar_memoria", "mostrar_recordatorios",
}


def _contenido_seguro(pregunta_norm, dato):
    """
    Decide qué contenido devolver para un 'dato' candidato, SIN asumir
    que el contenido guardado de la vieja pregunta sirve para la actual.

    - Si el template tiene parte variable ({X}), se intenta extraer el
      contenido de LA PREGUNTA ACTUAL (no la vieja) usando esa estructura.
    - Si la acción no depende de contenido variable, se reutiliza el
      contenido guardado (es seguro, no cambia el significado).
    - En cualquier otro caso (contenido "inventado"/resumido por Ollama,
      sin estructura extraíble) se devuelve None: NO se debe confiar en
      ese contenido para esta pregunta nueva, aunque la pregunta se
      parezca a la que se aprendió.
    """
    template = dato.get("template", "")

    if "{X}" in template:
        regex = dato.get("regex") or _template_a_regex(template)
        match = rapido.patron(regex).match(pregunta_norm)      # patrón ya compilado
        if match and match.groups():
            return match.group(1).strip()
        return None

    if dato["accion"] in ACCIONES_SIN_CONTENIDO_VARIABLE:
        return dato["contenido"]

    # Órdenes SIN dato variable que main.py ejecuta con un comando fijo
    # ("pon el examen", "muestra el escritorio", "pausa la musica"...): no
    # hay contenido que inventar, así que reutilizarlas es seguro. Antes
    # quedaban afuera, y TODA frase nueva para ellas se iba a la nube /
    # Ollama aunque Arché ya tuviera ejemplos casi iguales.
    if not dato.get("contenido"):
        try:
            from core.IA import catalogo
            entrada = catalogo.POR_ID.get(dato["accion"])
        except Exception:
            entrada = None
        if entrada and entrada.get("comando") and "{X}" not in entrada["comando"]:
            return ""

    return None


# ----------------------------------------------------------------------
# Aprender (misma firma de siempre, ahora guarda también template/regex)
# ----------------------------------------------------------------------
def aprender(pregunta, accion, contenido, fuente="ollama"):

    try:
        from core.IA.catalogo import unificar
        accion = unificar(accion)
    except Exception:
        pass
    pregunta_norm = _normalizar(pregunta)
    contenido_norm = _normalizar(contenido) if contenido else ""

    template = _extraer_template(pregunta_norm, contenido_norm)
    if template is None:
        # No generaliza (ej. "hora", "saludo") -> se guarda como plantilla literal
        template = pregunta_norm

    regex = _template_a_regex(template)

    # Embedding semántico (capa 3). Si la librería no está instalada o falla
    # por cualquier razón, seguimos sin él: las capas 1 y 2 igual funcionan.
    embedding = None
    try:
        from core.IA.embeddings import calcular_embedding
        embedding = calcular_embedding(pregunta_norm)
    except Exception as e:
        print(f"Arché: No se pudo calcular el embedding ({e}). Sigo sin él.")

    with _lock:
        datos = cargar(estricto=True)

        for dato in datos:

            if dato["pregunta"] == pregunta_norm:

                dato["accion"] = accion
                dato["contenido"] = contenido
                dato["fuente"] = fuente
                dato["template"] = template
                dato["regex"] = regex
                if embedding is not None:
                    dato["embedding"] = embedding

                guardar(datos)

                _reentrenar_si_corresponde()
                return

        nuevo_dato = {
            "pregunta": pregunta_norm,
            "accion": accion,
            "contenido": contenido,
            "fuente": fuente,
            "template": template,
            "regex": regex,
        }
        if embedding is not None:
            nuevo_dato["embedding"] = embedding

        datos.append(nuevo_dato)

        guardar(datos)

    _reentrenar_si_corresponde()


# ----------------------------------------------------------------------
# Resolver: reemplaza la comparación exacta por matching de plantillas
# ----------------------------------------------------------------------
def resolver(pregunta, umbral_similitud=UMBRAL_SIMILITUD):
    """
    Intenta resolver la pregunta usando lo aprendido hasta ahora.

    1. Match exacto por regex de plantilla (rápido y preciso). Cubre
       tanto frases literales ya vistas como variaciones de su parte
       variable (ej. "abre spotify" resuelve con el patrón de "abre youtube").
    2. Si no hay match exacto, similitud aproximada sobre la parte fija
       (tolera pequeños errores de tipeo en la parte fija).

    Devuelve {"accion":..., "contenido":...} o None si no hay nada
    suficientemente parecido -> en ese caso se debe consultar a Ollama.
    """
    pregunta_norm = _normalizar(pregunta)
    datos = cargar()

    # --- Paso 0: frase EXACTA ya aprendida ---
    # Lo que el usuario enseñó tal cual (o que ya se vio idéntico) gana
    # siempre a cualquier plantilla con "{X}". Sin esto, el paso 1 devuelve
    # la PRIMERA plantilla del archivo que encaje, y una plantilla amplia
    # (ej. "dime {X}") le ganaba a la frase exacta enseñada a mano.
    for dato in datos:
        if dato.get("pregunta") == pregunta_norm and dato.get("accion"):
            regex = dato.get("regex")
            match = rapido.patron(regex).match(pregunta_norm) if regex else None
            contenido = match.group(1).strip() if match and match.groups() else dato.get("contenido", "")
            return {"accion": dato["accion"], "contenido": contenido}

    # --- Paso 1: match exacto por regex ---
    for dato in datos:
        regex = dato.get("regex")
        if not regex:
            # Datos viejos guardados antes de este cambio, sin template/regex
            if dato["pregunta"] == pregunta_norm:
                return {"accion": dato["accion"], "contenido": dato["contenido"]}
            continue

        match = rapido.patron(regex).match(pregunta_norm)      # patrón ya compilado
        if match:
            contenido = match.group(1).strip() if match.groups() else dato["contenido"]
            return {"accion": dato["accion"], "contenido": contenido}

    # --- Paso 2: similitud aproximada ---
    mejor_score = 0.0
    mejor_resultado = None

    for dato in datos:
        template = dato.get("template")
        if not template:
            continue

        partes_fijas = [p for p in template.split("{X}") if p.strip()]
        if not partes_fijas:
            continue

        # Filtro rápido: solo sirve un candidato que llegue al umbral. Si ninguna
        # parte fija puede llegar (no hay un trozo seguido lo bastante largo en la
        # frase), ni se llama al comparador lento. El resultado final es el mismo.
        if not any(rapido.puede_cubrir(pregunta_norm, parte, umbral_similitud) for parte in partes_fijas):
            continue

        score = max(_cobertura(pregunta_norm, parte) for parte in partes_fijas)

        if score > mejor_score:
            contenido_seguro = _contenido_seguro(pregunta_norm, dato)
            if contenido_seguro is None:
                # No podemos confiar en el contenido de este candidato
                # para la pregunta actual -> no lo usamos como resultado,
                # aunque la parte fija se parezca mucho.
                continue
            mejor_score = score
            mejor_resultado = {"accion": dato["accion"], "contenido": contenido_seguro}

    if mejor_score >= umbral_similitud:
        # Segunda opinión: el parecido por LETRAS confunde "activa" con
        # "desactiva" (una contiene a la otra). Si la red, segura, dice
        # otra intención, no se acepta acá y se deja decidir al paso 3.
        vector = _embedding_o_none(pregunta_norm)
        if vector is None:
            return mejor_resultado
        accion_red, confianza_red = _predecir_con_clasificador(vector, texto=pregunta_norm)
        if not (accion_red and accion_red != mejor_resultado["accion"] and confianza_red >= CONFIANZA_VETO):
            return mejor_resultado
        resultado_semantico = _resolver_semantico(pregunta_norm, datos, vector_pregunta=vector)
        if resultado_semantico is None:
            _anotar_duda(pregunta_norm, mejor_resultado["accion"], mejor_score, accion_red, confianza_red)
        return resultado_semantico

    # --- Paso 3: similitud semántica (embeddings) ---
    # Entiende significado, no solo caracteres. Cubre sinónimos y
    # reformulaciones que las capas 1 y 2 no detectan
    # (ej. "prende spotify" ~ "abre spotify").
    resultado_semantico = _resolver_semantico(pregunta_norm, datos)
    if resultado_semantico is not None:
        return resultado_semantico

    return None


def _embedding_o_none(texto):
    try:
        from core.IA.embeddings import calcular_embedding
        return calcular_embedding(texto)
    except Exception:
        return None


def _predecir_con_clasificador(vector_pregunta, texto=None):
    """
    Le pide al clasificador su opinión sobre `vector_pregunta`, usando
    PRIMERO el jerárquico (clasificador_jerarquico.py, dominio + red
    de intención) y, si no está instalado o todavía no tiene un modelo
    entrenado para el dominio que corresponda, cae automáticamente al
    clasificador de siempre (clasificador.py) -- exactamente el mismo
    comportamiento que había antes de que existiera el jerárquico.

    Devuelve (accion_predicha, confianza). (None, 0.0) si ninguno de
    los dos pudo opinar.
    """
    try:
        from core.IA.clasificador_jerarquico import predecir_jerarquico
        accion, confianza, _dominio = predecir_jerarquico(vector_pregunta, texto=texto)
        if accion is not None:
            return accion, _calibrada("jerarquico", confianza)
    except ImportError:
        pass  # el jerárquico es opcional, todavía puede no estar instalado
    except Exception:
        pass  # cualquier otro problema del jerárquico: no debe tapar al de siempre

    try:
        from core.IA.clasificador import predecir
        accion, confianza = predecir(vector_pregunta, texto=texto)
        return accion, _calibrada("principal", confianza)
    except Exception:
        return None, 0.0


def _calibrada(fuente, confianza):
    """Confianza cruda -> probabilidad real de acertar (ver calibracion.py),
    para que CONFIANZA_VETO / CONFIANZA_RESCATE signifiquen lo que dicen."""
    try:
        from core.IA.calibracion import aplicar
        return aplicar(fuente, confianza)
    except Exception:
        return confianza


# Segunda opinión de la red (ver _resolver_semantico).
CONFIANZA_VETO = 0.70      # la red debe estar así de segura para llevarle la contraria al vecino
CONFIANZA_RESCATE = 0.60   # ... o para aceptar un vecino que no llegó al umbral
MARGEN_RESCATE = 0.08      # cuánto por debajo del umbral se acepta un vecino si la red lo respalda


def _resolver_semantico(pregunta_norm, datos, umbral_semantico=UMBRAL_SEMANTICO, vector_pregunta=None):
    """
    Paso 3: el vecino más cercano en SIGNIFICADO (embeddings), con la red
    como segunda opinión.

    El problema que resuelve: el vecino más cercano solo mira el
    embedding, y para el embedding "pon el examen" y "detén el examen"
    son 98% iguales. Antes se aceptaba el vecino sin preguntar, y Arché
    podía ENCENDER algo que le pediste apagar. La red mira también las
    palabras (y letras) de la frase, así que ahora:

    - Vecino y red de acuerdo  -> se acepta.
    - Red segura y en contra   -> se usa el ejemplo más parecido de la
      intención que dice la red; si no hay ninguno razonable, NO se
      decide nada (devuelve None) y la frase pasa a la nube / Ollama.
      Eso es el "no sé": mejor preguntar que ejecutar mal.
    - Vecino algo por debajo del umbral, pero la red respalda una
      intención con ejemplos cercanos -> se acepta (rescate).
    """
    try:
        from core.IA.embeddings import calcular_embedding, similitud_coseno
    except Exception:
        # Librería no instalada o modelo no disponible -> esta capa se
        # salta silenciosamente, el resto de Arché sigue funcionando.
        return None

    entradas_con_embedding = [d for d in datos if d.get("embedding")]
    if not entradas_con_embedding:
        return None

    if vector_pregunta is None:
        try:
            vector_pregunta = calcular_embedding(pregunta_norm)
        except Exception as e:
            print(f"Arché: No se pudo calcular el embedding de la pregunta ({e}).")
            return None

    # Mejor vecino (con contenido usable) en total y por intención.
    mejor_por_accion = {}
    # Camino rápido: todos los parecidos de una sola multiplicación (core/IA/rapido.py).
    # Se recorren del más parecido al menos parecido: el primero con contenido usable
    # de cada intención es exactamente el que elegía el recorrido uno por uno.
    rapidos = rapido.puntajes(datos, vector_pregunta)
    if rapidos is not None:
        import numpy as np
        indices, scores = rapidos
        for k in np.argsort(-scores, kind="stable"):
            dato = datos[indices[k]]
            accion = dato["accion"]
            if accion in mejor_por_accion:
                continue
            contenido_seguro = _contenido_seguro(pregunta_norm, dato)
            if contenido_seguro is None:
                continue
            mejor_por_accion[accion] = (float(scores[k]), {"accion": accion, "contenido": contenido_seguro})
        entradas_con_embedding = []      # ya está hecho: el recorrido de abajo no corre
    for dato in entradas_con_embedding:
        score = similitud_coseno(vector_pregunta, dato["embedding"])
        actual = mejor_por_accion.get(dato["accion"])
        if actual is not None and score <= actual[0]:
            continue
        contenido_seguro = _contenido_seguro(pregunta_norm, dato)
        if contenido_seguro is None:
            # La pregunta se parece en SIGNIFICADO, pero no podemos
            # confiar en que el contenido guardado sirva para esta
            # pregunta nueva (ej. "buscar"/"conversar" con contenido
            # resumido por Ollama, no extraíble). No lo usamos.
            continue
        mejor_por_accion[dato["accion"]] = (score, {"accion": dato["accion"], "contenido": contenido_seguro})

    if not mejor_por_accion:
        return None
    mejor_score, mejor_resultado = max(mejor_por_accion.values(), key=lambda par: par[0])

    accion_red, confianza_red = _predecir_con_clasificador(vector_pregunta, texto=pregunta_norm)

    def _vecino_de(accion):
        par = mejor_por_accion.get(accion)
        if par and par[0] >= umbral_semantico - MARGEN_RESCATE:
            return par[1]
        return None

    if mejor_score >= umbral_semantico:
        if accion_red and accion_red != mejor_resultado["accion"] and confianza_red >= CONFIANZA_VETO:
            _anotar_duda(pregunta_norm, mejor_resultado["accion"], mejor_score, accion_red, confianza_red)
            return _vecino_de(accion_red)  # None = "no sé" -> nube / Ollama
        return mejor_resultado

    # --- Rescate por clasificador (paso 3.5) ---
    if accion_red and confianza_red >= CONFIANZA_RESCATE:
        return _vecino_de(accion_red)

    return None


def _anotar_duda(frase, accion_vecino, score_vecino, accion_red, confianza_red):
    """Deja la frase en la lista de 'para revisar' (ver revisar_fallos.py).
    Nunca debe romper la respuesta."""
    try:
        from core.IA import revisar_fallos
        revisar_fallos.anotar(frase, motivo="vecino y red no coinciden",
                              opciones=[accion_red, accion_vecino],
                              detalle={"vecino": [accion_vecino, round(score_vecino, 3)],
                                       "red": [accion_red, round(confianza_red, 3)]})
    except Exception:
        pass
