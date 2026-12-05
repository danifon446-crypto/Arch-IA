"""Arché aprende a dibujar: planea, dibuja, se critica, corrige, y GUARDA CÓMO LLEGÓ al resultado (no solo el resultado).

Ciclo para un objeto nuevo (`dibujar`):
  1. RECUERDA   lecciones parecidas (objetos con partes en común) y las usa como ejemplos.
  2. PLANEA     `receta`: qué partes tiene, qué pieza usa para cada una, cómo las compone y con qué proporciones.
  3. DIBUJA     arma el objeto con las piezas siguiendo su plan.
  4. SE CRITICA reglas medibles (llena el cuadro, partes tapadas, piezas flotando, partes pedidas que faltan…) → corrige hasta 2 veces.
  5. APRENDE    guarda objeto + receta + dibujo + lista de arreglos que hicieron falta (lecciones.json). La siguiente vez parte de ahí.
Si aun así no llega a la nota mínima, PIDE AYUDA a un maestro (un modelo más fuerte por la API de Anthropic si hay clave; si no, deja un
pedido en la carpeta «maestro» para que se lo pases a quien quieras) y aprende también el CÓMO de la respuesta (`ensenar`).
`practicar` hace sus propios ejercicios con objetos comunes para aprender sin que haya un video de por medio.
"""
import json
import os
import re
import time
from pathlib import Path

from . import config
from .util import normalizar

UMBRAL = 70                                              # nota mínima (0-100) para darlo por bueno y guardarlo como lección
MAX_LECCIONES_PROMPT = 2

PRACTICA = ["multímetro", "router wifi", "motor eléctrico", "panel solar", "celular", "turbina de viento", "refrigerador", "dron",
            "impresora 3D", "audífonos", "brazo robótico", "cargador de celular", "termómetro digital", "microondas", "cámara de seguridad",
            "lavadora", "bicicleta eléctrica", "altavoz inteligente", "reloj inteligente", "auto eléctrico"]


# ---- almacén de lecciones ---------------------------------------------------------------------------------------------------
def _ruta():
    d = Path(config.BASE) / "aprendizaje"
    d.mkdir(parents=True, exist_ok=True)
    return d / "lecciones.json"


def lecciones():
    try:
        return json.loads(_ruta().read_text(encoding="utf-8"))
    except Exception:
        return []


def _guardar_lecciones(lst):
    _ruta().write_text(json.dumps(lst, ensure_ascii=False, indent=1), encoding="utf-8")


def _toks(s):
    return {w[:5] for w in re.split(r"[^a-z0-9]+", normalizar(str(s))) if len(w) >= 4}


def similares(objeto, partes=None, k=MAX_LECCIONES_PROMPT):
    """Las k lecciones más parecidas (por palabras del objeto, sus partes y su receta), mejor nota primero."""
    q = _toks(objeto) | _toks(" ".join(partes or []))
    pts = []
    for l in lecciones():
        t = _toks(l.get("objeto", "")) | _toks(" ".join(l.get("alias", []))) | _toks(" ".join(p.get("nombre", "") for p in l.get("receta", {}).get("partes", [])))
        n = len(q & t)
        if n:
            pts.append((n * 10 + l.get("nota", 0) / 10.0, l))
    pts.sort(key=lambda x: -x[0])
    return [l for _, l in pts[:k]]


# ---- crítica medible ------------------------------------------------------------------------------------------------------
def _bbox(f):
    t = f.get("t")
    try:
        if t == "rr":
            return f["x"], f["y"], f["x"] + f["w"], f["y"] + f["h"]
        if t == "o":
            return f["x"] - f["rx"], f["y"] - f.get("ry", f["rx"]), f["x"] + f["rx"], f["y"] + f.get("ry", f["rx"])
        if t == "l":
            return min(f["x1"], f["x2"]), min(f["y1"], f["y2"]), max(f["x1"], f["x2"]), max(f["y1"], f["y2"])
        if t == "p":
            xs, ys = [p[0] for p in f["pts"]], [p[1] for p in f["pts"]]
            return min(xs), min(ys), max(xs), max(ys)
    except Exception:
        return None
    return None


def _inter(a, b):
    w, h = min(a[2], b[2]) - max(a[0], b[0]), min(a[3], b[3]) - max(a[1], b[1])
    return max(w, 0) * max(h, 0)


def _area(a):
    return max(a[2] - a[0], 0.01) * max(a[3] - a[1], 0.01)


def criticar(spec, partes=None):
    """(nota 0-100, [problemas en español]) de un armado {"piezas":[...],"enlaces":[...]}."""
    from . import piezas
    probs, nota = [], 100
    its = [p for p in (spec.get("piezas") or []) if isinstance(p, dict)]
    malas = [str(p.get("p")) for p in its if str(p.get("p", "")).lower().replace(" ", "_") not in piezas.PIEZAS and p.get("p") != "barra"]
    if malas:
        probs.append("usaste piezas que no existen (%s): usa solo las de la lista" % ", ".join(sorted(set(malas))[:4]))
        nota -= 15
    arm = piezas.armar(spec)
    if not arm:
        return 0, probs + ["el armado quedó con menos de 5 formas: usa más piezas válidas"]
    cajas = []
    for p in its:
        nom = str(p.get("p", "")).lower().replace(" ", "_")
        if nom == "barra":
            continue
        base = piezas.PIEZAS.get(nom)
        if not base:
            continue
        s = min(max(float(p.get("s", 20) or 20), 4), 120)
        cx, cy = float(p.get("x", 50) or 50), float(p.get("y", 50) or 50)
        cajas.append((nom, str(p.get("etiqueta", "")).strip(), (cx - s / 2, cy - s / 2, cx + s / 2, cy + s / 2)))
    bs = [b for b in (_bbox(f) for f in arm["formas"]) if b]
    x0, y0, x1, y1 = min(b[0] for b in bs), min(b[1] for b in bs), max(b[2] for b in bs), max(b[3] for b in bs)
    w, h = x1 - x0, y1 - y0
    if max(w, h) < 70:
        probs.append("el conjunto ocupa solo %d%% del cuadro: agranda las piezas y sepáralas" % int(max(w, h)))
        nota -= 15
    if x0 < -3 or y0 < -3 or x1 > 103 or y1 > 103:
        probs.append("hay piezas fuera del cuadro 0-100: acércalas al centro")
        nota -= 12
    cx_m = (x0 + x1) / 2
    if abs(cx_m - 50) > 12:
        probs.append("el dibujo está descentrado hacia %s" % ("la derecha" if cx_m > 50 else "la izquierda"))
        nota -= 6
    for i in range(len(cajas)):                          # partes tapadas
        for j in range(i + 1, len(cajas)):
            a, b = cajas[i], cajas[j]
            ar = _inter(a[2], b[2]) / min(_area(a[2]), _area(b[2]))
            if ar > 0.55 and (a[1] or b[1]) and a[0] != "caja" and b[0] != "caja" and a[0] != "torso" and b[0] != "torso":
                probs.append("«%s» y «%s» se tapan casi por completo: sepáralas" % (a[1] or a[0], b[1] or b[0]))
                nota -= 8
    centros = [((c[2][0] + c[2][2]) / 2, (c[2][1] + c[2][3]) / 2) for c in cajas]
    ligadas = set()
    for e in spec.get("enlaces") or []:
        try:
            ligadas |= {int(e["de"]), int(e["a"])}
        except Exception:
            pass
    for i, c in enumerate(cajas):
        if len(cajas) > 3 and i not in ligadas:
            d = min((((c[2][0] - o[2][0]) ** 2 + (c[2][1] - o[2][1]) ** 2) ** 0.5 for k, o in enumerate(cajas) if k != i), default=0)
            if d > 45:
                probs.append("«%s» flota aislada: acércala a lo que la sostiene o únela con un enlace" % (c[1] or c[0]))
                nota -= 5
    etq = arm.get("etiquetas") or []
    if len(etq) < 3:
        probs.append("pon etiqueta en 3 a 5 piezas (las partes que se explican)")
        nota -= 10
    if len(its) < 6:
        probs.append("faltan partes: un aparato real tiene al menos 6 piezas")
        nota -= 10
    if partes:
        tt = _toks(" ".join(e["texto"] for e in etq))
        faltan = [p for p in partes if _toks(p) and not (_toks(p) & tt)]
        if faltan:
            probs.append("faltan estas partes pedidas (con etiqueta): %s" % ", ".join(faltan[:4]))
            nota -= 8 * min(len(faltan), 3)
    return max(nota, 0), probs


# ---- plan, dibujo y corrección con Groq -------------------------------------------------------------------------------------
def _resumen_leccion(l):
    r = l.get("receta", {})
    ps = "; ".join("%s=%s" % (p.get("nombre"), p.get("pieza")) for p in r.get("partes", [])[:8])
    return ("OBJETO «%s» (nota %s). Partes→pieza: %s. Composición: %s. Proporciones: %s. Arreglos que hicieron falta: %s." %
            (l.get("objeto"), l.get("nota"), ps, str(r.get("composicion", ""))[:200], str(r.get("proporciones", ""))[:160],
             "; ".join(l.get("arreglos", [])[:3]) or "ninguno"))


def _planear(objeto, partes, ejemplos, piezas_txt):
    from . import groq
    sis = ("Eres un ilustrador técnico que primero PLANEA. Vas a dibujar un objeto en un cuadrado 0-100 con estas piezas ya dibujadas: %s, barra. "
           "Devuelve el PLAN: qué partes REALES tiene el objeto (de afuera hacia adentro), qué pieza usarás para cada una, dónde va cada una "
           "(zona del cuadrado) y por qué, y qué proporciones lo hacen reconocible. Si hay lecciones parecidas, aprende de su método y de sus arreglos.\n"
           'Responde SOLO con JSON: {"partes":[{"nombre":"...","pieza":"...","zona":"arriba|centro|abajo|izq|der","funcion":"una frase"}],'
           '"composicion":"cómo se ordenan (1-2 frases)","proporciones":"tamaños relativos (1 frase)"}') % piezas_txt
    usr = "OBJETO: %s\n" % objeto
    if partes:
        usr += "PARTES QUE DEBEN VERSE: %s\n" % ", ".join(partes)
    if ejemplos:
        usr += "LECCIONES PARECIDAS:\n" + "\n".join(_resumen_leccion(l) for l in ejemplos) + "\n"
    r = groq.pedir_json(sis, usr, temperatura=0.4, max_tokens=1400)
    return r if isinstance(r, dict) and isinstance(r.get("partes"), list) else {"partes": [], "composicion": "", "proporciones": ""}


def _armar(objeto, partes, plan, ejemplos, problemas, previo, progreso):
    from . import groq, ilustra
    sis = ilustra._sistema_piezas()
    usr = "OBJETO: %s\nPLAN QUE TÚ HICISTE: %s\n" % (objeto, json.dumps(plan, ensure_ascii=False)[:1200])
    if partes:
        usr += "PARTES QUE DEBEN ESTAR Y ROTULADAS: %s\n" % ", ".join(partes)
    if ejemplos and ejemplos[0].get("spec"):
        usr += "EJEMPLO DE UN OBJETO PARECIDO YA RESUELTO: %s\n" % json.dumps(ejemplos[0]["spec"], ensure_ascii=False)[:1500]
    if problemas and previo:
        usr += "TU DIBUJO ANTERIOR: %s\nPROBLEMAS DETECTADOS (corrígelos todos):\n- %s\n" % (json.dumps(previo, ensure_ascii=False)[:1800], "\n- ".join(problemas))
    return groq.pedir_json(sis, usr, temperatura=0.35, max_tokens=2600)


def dibujar(objeto, partes=None, progreso=lambda m: None, vueltas=2):
    """Devuelve {"spec": armado, "nota": n, "problemas": [...], "receta": plan, "arreglos": [...]} o None si Groq no responde."""
    from . import piezas
    piezas_txt = ", ".join(sorted(piezas.PIEZAS))
    ejemplos = similares(objeto, partes)
    if ejemplos:
        progreso("Recuerdo %d lección(es) parecida(s): %s" % (len(ejemplos), ", ".join(l["objeto"] for l in ejemplos)))
    try:
        plan = _planear(objeto, partes, ejemplos, piezas_txt)
        mejor, previo, probs, arreglos = None, None, [], []
        for v in range(vueltas + 1):
            spec = _armar(objeto, partes, plan, ejemplos, probs, previo, progreso)
            if not isinstance(spec, dict):
                continue
            nota, probs_n = criticar(spec, partes)
            progreso("Dibujo de «%s»: intento %d, nota %d%s" % (objeto, v + 1, nota, (" (" + "; ".join(probs_n[:2]) + ")") if probs_n else ""))
            if mejor is None or nota > mejor["nota"]:
                mejor = {"spec": spec, "nota": nota, "problemas": probs_n}
            if v > 0 and probs:
                arreglos.extend(p for p in probs if p not in probs_n)
            if nota >= UMBRAL and not probs_n:
                break
            previo, probs = spec, probs_n
            if not probs_n:
                break
    except Exception as ex:
        progreso("No pude dibujar «%s»: %s" % (objeto, str(ex)[:100]))
        return None
    if not mejor:
        return None
    mejor.update(receta=plan, arreglos=arreglos[:6])
    return mejor


def recordar(objeto, resultado, origen="yo", alias=None):
    """Guarda la lección (objeto + receta + dibujo + arreglos) si la nota es buena; reemplaza una anterior del mismo objeto si la mejora."""
    if not resultado or resultado.get("nota", 0) < UMBRAL:
        return False
    lst = lecciones()
    n = normalizar(objeto)
    nueva = {"objeto": objeto, "alias": alias or [], "nota": resultado["nota"], "origen": origen, "receta": resultado.get("receta", {}),
             "arreglos": resultado.get("arreglos", []), "spec": resultado["spec"], "fecha": time.strftime("%Y-%m-%d")}
    for i, l in enumerate(lst):
        if normalizar(l.get("objeto", "")) == n:
            if l.get("nota", 0) <= nueva["nota"] or origen == "maestro":
                lst[i] = nueva
                _guardar_lecciones(lst)
                return True
            return False
    lst.append(nueva)
    _guardar_lecciones(lst)
    return True


# ---- el maestro: otro modelo (o una persona) que enseña CÓMO -----------------------------------------------------------------
def _carpeta_maestro():
    d = Path(config.BASE) / "maestro"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _clave_maestro():
    return getattr(config, "MAESTRO_CLAVE", "") or os.environ.get("ANTHROPIC_API_KEY", "")


def _instrucciones_maestro(objeto, partes):
    from . import ilustra
    return ("Enseña a Arché (un asistente que hace videos explicativos) a dibujar «%s» con su biblioteca de piezas.\n\n"
            "REGLAS DEL DIBUJO\n%s\n\nPARTES QUE DEBEN VERSE: %s\n\n"
            "RESPONDE SOLO con JSON con esta forma exacta:\n"
            '{"objeto":"%s","receta":{"partes":[{"nombre":"...","pieza":"...","zona":"...","funcion":"..."}],'
            '"composicion":"CÓMO pensaste el orden y la forma, paso a paso","proporciones":"qué tamaños relativos lo hacen reconocible",'
            '"errores_comunes":["lo que suele salir mal y cómo evitarlo"]},'
            '"piezas":[...],"enlaces":[...],"interior":{"piezas":[...],"enlaces":[...]}}\n'
            "Lo más importante es la RECETA: Arché debe poder repetir tu razonamiento con otros objetos, no solo copiar este dibujo.") % (
        objeto, ilustra._sistema_piezas(), ", ".join(partes or []) or "(las que tú consideres esenciales)", objeto)


def pedir_maestro(objeto, partes=None, progreso=lambda m: None):
    """Con clave de Anthropic: lo pide y aprende al instante. Sin clave: deja un pedido listo en Database/canal/maestro/ (devuelve su ruta)."""
    texto = _instrucciones_maestro(objeto, partes)
    k = _clave_maestro()
    if k:
        try:
            import requests
            r = requests.post("https://api.anthropic.com/v1/messages", timeout=120,
                              headers={"x-api-key": k, "anthropic-version": "2023-06-01", "content-type": "application/json"},
                              json={"model": getattr(config, "MAESTRO_MODELO", "claude-sonnet-5-5"), "max_tokens": 4000,
                                    "messages": [{"role": "user", "content": texto}]})
            if r.status_code == 200:
                t = "".join(b.get("text", "") for b in r.json().get("content", []))
                m = re.search(r"\{.*\}", t, re.S)
                if m and ensenar_datos(json.loads(m.group(0)), "maestro"):
                    progreso("El maestro me enseñó «%s» y guardé su receta." % objeto)
                    return "aprendido"
            progreso("El maestro no pudo ayudar (%s)." % r.status_code)
        except Exception as ex:
            progreso("El maestro no respondió: %s" % str(ex)[:100])
    ruta = _carpeta_maestro() / ("pedido-%s.md" % re.sub(r"\W+", "-", normalizar(objeto))[:40])
    ruta.write_text("# Pedido de Arché: dibujar «%s»\n\nPásale esto a un modelo fuerte (o dibújalo tú) y guarda su respuesta JSON en un archivo; "
                    "luego: `python canal.py ensenar archivo.json`\n\n---\n\n%s\n" % (objeto, texto), encoding="utf-8")
    progreso("Pedí ayuda: abre %s, pásaselo a quien quieras y enséñamelo con `python canal.py ensenar`." % ruta)
    return str(ruta)


def ensenar_datos(d, origen="maestro"):
    """Aprende de una respuesta del maestro (dict con objeto, receta, piezas, enlaces[, interior]). True si el dibujo era válido."""
    if not isinstance(d, dict) or not isinstance(d.get("piezas"), list):
        return False
    spec = {"objeto": d.get("objeto", ""), "piezas": d["piezas"], "enlaces": d.get("enlaces") or []}
    nota, probs = criticar(spec)
    if nota <= 0:
        return False
    if isinstance(d.get("interior"), dict) and d["interior"].get("piezas"):
        spec["interior"] = {"piezas": d["interior"]["piezas"], "enlaces": d["interior"].get("enlaces") or []}
    receta = d.get("receta") or {}
    if receta.get("errores_comunes"):
        receta["errores_comunes"] = [str(x)[:140] for x in receta["errores_comunes"][:4]]
    res = {"spec": spec, "nota": max(nota, UMBRAL), "problemas": probs, "receta": receta, "arreglos": receta.get("errores_comunes", [])}
    try:
        from . import ilustra
        ilustra.guardar(d.get("objeto", "objeto"), dict(spec, alias=[]))
    except Exception:
        pass
    return recordar(d.get("objeto", ""), res, origen)


def ensenar(ruta):
    d = json.loads(Path(ruta).read_text(encoding="utf-8"))
    if not ensenar_datos(d, "humano"):
        raise ValueError("El archivo no trae un dibujo válido (necesita 'objeto' y 'piezas').")
    return d.get("objeto", "")


# ---- práctica propia ----------------------------------------------------------------------------------------------------------
def practicar(n=5, progreso=print, pausa=15):
    """Arché se pone ejercicios: dibuja objetos comunes que aún no sabe, se critica y guarda sus lecciones."""
    sabe = {normalizar(l.get("objeto", "")) for l in lecciones()}
    pendientes = [o for o in PRACTICA if normalizar(o) not in sabe][:max(int(n), 1)]
    hechos = []
    for o in pendientes:
        progreso("Practico: %s" % o)
        r = dibujar(o, None, progreso)
        if r and recordar(o, r, "yo"):
            hechos.append((o, r["nota"]))
            progreso("  aprendido (nota %d)." % r["nota"])
        elif r is not None:
            progreso("  no llegué a %d (nota %d): le pido ayuda al maestro." % (UMBRAL, r["nota"]))
            pedir_maestro(o, None, progreso)
        time.sleep(pausa)                                # el plan gratis de Groq limita los tokens por minuto
    return hechos
