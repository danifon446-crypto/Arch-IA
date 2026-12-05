"""Cliente mínimo de Groq (API compatible con OpenAI). Solo pide respuestas en JSON.

Los nombres de modelos de Groq cambian con el tiempo, así que en vez de fijarlos se le pregunta a Groq
qué modelos tiene tu cuenta y se elige el mejor para escribir. Puedes forzar uno con la variable
de entorno ARCHE_GROQ_MODELO (varios separados por coma).
"""
import json
import os
import re
import time

from . import config

BASE = "https://api.groq.com/openai/v1"


class ErrorGroq(Exception):
    pass


simulador = None            # las pruebas ponen aquí una función (sistema, usuario) -> dict
_descubiertos = None        # lista cacheada de modelos de la cuenta
_sin_formato_json = set()   # modelos que no aceptan response_format
_sin_razonamiento = set()   # modelos que no aceptan reasoning_effort


def clave():
    k = os.environ.get("GROQ_API_KEY", "").strip().strip('"')
    if not k and config.CLAVE_GROQ.exists():
        k = config.CLAVE_GROQ.read_text(encoding="utf-8").strip().strip('"')
    return k


def disponible():
    return bool(simulador or clave())


# ---- elegir modelo --------------------------------------------------------------
_EXCLUIR = ("whisper", "guard", "tts", "orpheus", "embed", "playai", "distil-whisper", "vision-preview", "safeguard")
_VALIDOS = ("llama", "qwen", "gpt-oss", "kimi", "deepseek", "mixtral", "gemma", "mistral")


def puntaje(mid):
    m = mid.lower()
    if any(x in m for x in _EXCLUIR) or not any(x in m for x in _VALIDOS):
        return None
    p = 0
    if re.search(r"(70|72|120|235|405)b|versatile|kimi|maverick", m):
        p += 30
    elif re.search(r"(27|30|32|20)b|scout", m):
        p += 20
    elif re.search(r"(8|9|7)b|instant", m):
        p += 5
    if "gpt-oss" in m:
        p += 3
    if "preview" in m:
        p -= 4
    return p


def elegir_de(lista_ids):
    cand = [(puntaje(i), i) for i in lista_ids]
    cand = [(p, i) for p, i in cand if p is not None]
    cand.sort(key=lambda x: (-x[0], x[1]))
    return [i for _, i in cand]


def _cabeceras():
    return {"Authorization": "Bearer " + clave(), "Content-Type": "application/json"}


def listar_modelos():
    """IDs de todos los modelos de tu cuenta."""
    import requests
    r = requests.get(BASE + "/models", headers=_cabeceras(), timeout=30)
    if r.status_code == 401:
        raise ErrorGroq("Groq rechazó tu clave (401). Revisa que esté completa y sin espacios.")
    r.raise_for_status()
    return [m["id"] for m in r.json().get("data", [])]


_fallo_descubrir = ""


def _archivo_modelos():
    return config.BASE / "groq_modelos.json"


def modelos():
    """Modelos de TU cuenta, del mejor al peor. Se piden a Groq (con reintentos, el DNS de algunas casas falla a ratos) y se
    guardan en un archivo: si luego no hay red, se usa la última lista buena en vez de adivinar nombres que quizá no tengas."""
    global _descubiertos, _fallo_descubrir
    env = os.environ.get("ARCHE_GROQ_MODELO", "").strip()
    if env:
        return [m.strip() for m in env.split(",") if m.strip()]
    if _descubiertos:
        return _descubiertos
    ult = None
    for i in range(3):
        try:
            _descubiertos = elegir_de(listar_modelos())
            if _descubiertos:
                try:
                    _archivo_modelos().parent.mkdir(parents=True, exist_ok=True)
                    _archivo_modelos().write_text(json.dumps(_descubiertos), encoding="utf-8")
                except OSError:
                    pass
                return _descubiertos
        except ErrorGroq:
            raise
        except Exception as e:
            ult = e
            time.sleep(1.5 * (i + 1))
    _fallo_descubrir = "%s: %s" % (type(ult).__name__, str(ult)[:150]) if ult else ""
    try:
        guardados = json.loads(_archivo_modelos().read_text(encoding="utf-8"))
        if guardados:
            return guardados
    except (OSError, ValueError):
        pass
    return list(config.GROQ_MODELOS)


# ---- pedir ----------------------------------------------------------------------
def _extraer_json(txt):
    txt = (txt or "").strip()
    txt = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt).strip()
    try:
        return json.loads(txt)
    except ValueError:
        m = re.search(r"\{.*\}", txt, re.S)
        if not m:
            raise
        return json.loads(m.group(0))


def pedir_json(sistema, usuario, temperatura=0.7, max_tokens=2200):
    if simulador is not None:
        return simulador(sistema, usuario)
    if not clave():
        raise ErrorGroq("Falta la clave de Groq. Ponla en la variable GROQ_API_KEY "
                        "o en el archivo %s" % config.CLAVE_GROQ)
    import requests
    errores = []
    probados = modelos()
    for modelo in probados[:4]:                        # con los mejores 4 basta
        for intento in range(3):
            cuerpo = {"model": modelo, "temperature": temperatura, "max_tokens": max_tokens,
                      "messages": [{"role": "system", "content": sistema},
                                   {"role": "user", "content": usuario}]}
            if modelo not in _sin_formato_json:
                cuerpo["response_format"] = {"type": "json_object"}
            if modelo not in _sin_razonamiento:               # los modelos que «piensan» gastan la salida pensando y devuelven vacío: pensar poco
                if "gpt-oss" in modelo:
                    cuerpo["reasoning_effort"] = "low"
                elif "qwen" in modelo:
                    cuerpo["reasoning_effort"] = "none"
            try:
                r = requests.post(BASE + "/chat/completions", headers=_cabeceras(), json=cuerpo, timeout=90)
            except requests.RequestException as e:
                errores.append("%s: sin conexión (%s)" % (modelo, str(e)[:110]))
                time.sleep(2 * (intento + 1))           # fallos momentáneos de DNS/red
                continue
            if r.status_code == 200:
                try:
                    return _extraer_json(r.json()["choices"][0]["message"]["content"])
                except (ValueError, KeyError) as e:
                    errores.append("%s: respuesta no era JSON (%s)" % (modelo, e))
                    continue
            detalle = r.text[:200].replace("\n", " ")
            if r.status_code == 401:
                raise ErrorGroq("Groq rechazó tu clave (401). Revisa que esté completa y sin espacios.")
            if r.status_code in (404, 403):
                global _descubiertos
                _descubiertos = None
                errores.append("%s: Groq respondió %s: %s" % (modelo, r.status_code, detalle))
                break                                   # siguiente modelo
            if r.status_code == 400 and "reasoning" in r.text.lower() and modelo not in _sin_razonamiento:
                _sin_razonamiento.add(modelo)
                continue
            if r.status_code == 400:
                errores.append("%s: 400 %s" % (modelo, detalle))
                if "response_format" in r.text or "json" in r.text.lower():
                    _sin_formato_json.add(modelo)       # reintenta sin pedir formato JSON
                    continue
                break
            if r.status_code == 429 or r.status_code >= 500:
                errores.append("%s: %s %s" % (modelo, r.status_code, detalle[:90]))
                m = re.search(r"try again in ([0-9.]+)\s*(ms|s|m)", r.text)
                espera = 3 * (intento + 1)
                if m:                                    # Groq dice cuánto esperar (límite por minuto)
                    espera = float(m.group(1)) * {"ms": 0.001, "s": 1, "m": 60}[m.group(2)] + 1
                time.sleep(min(espera, 40))
                continue
            errores.append("%s: %s %s" % (modelo, r.status_code, detalle))
            break
    raise ErrorGroq("No pude hablar con Groq. Modelos probados: %s. Detalle: %s%s" % (
        ", ".join(probados[:4]) or "ninguno", " | ".join(errores[-4:]) or "sin detalle",
        ("  [No pude listar los modelos de tu cuenta: %s]" % _fallo_descubrir) if _fallo_descubrir else ""))
