"""Ilustraciones de objetos: cuando un tema trata de una COSA (multímetro, router, tarjeta…), se dibuja esa cosa con sus
partes rotuladas y se arma pieza por pieza en pantalla.

Un dibujo es un dict:  {"objeto": "multímetro", "formas": [...], "etiquetas": [{"texto","x","y"}, ...]}
Coordenadas de 0 a 100 dentro de un cuadrado. Formas (de atrás hacia adelante):
  rr  rectángulo redondeado  x y w h r        o  elipse (centro)  x y rx ry          l  línea  x1 y1 x2 y2 g
  p   polígono  pts=[[x,y],…]                 a  arco  x y rx ry a0 a1 g              txt texto  x y s v
Comunes: c = relleno, b = borde, g = grosor, al = opacidad (0-1). Colores: nombres de PAL, "#rrggbb" o [r,g,b].

Dónde se buscan los dibujos: 1) tu carpeta Database/canal/ilustraciones (lo que guardas en el editor), 2) la biblioteca
incluida (datos/ilustraciones.json), 3) Groq los dibuja (y se guardan en tu carpeta para reutilizarlos).
"""
import json
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw

from . import config
from .escenas import APAGADO, CX, FOCO, NARANJA, TEXTO, _caches, brillo, capa_texto, pegar, suave
from .util import fuente, normalizar, slug

PAL = {"naranja": (232, 112, 25), "rojo": (200, 48, 52), "negro": (24, 22, 22), "gris": (120, 116, 112),
       "gris_claro": (190, 186, 180), "gris_osc": (58, 54, 52), "blanco": (240, 236, 228), "verde": (70, 200, 120),
       "azul": (80, 150, 215), "ambar": (240, 180, 50), "pantalla": (34, 70, 64), "cobre": (196, 120, 70),
       "oro": (214, 174, 70), "piel": (226, 176, 140), "marron": (110, 70, 46), "vidrio": (60, 90, 110),
       "borde": (16, 14, 14)}
TIPOS = ("rr", "o", "l", "p", "a", "txt")
BIBLIOTECA = Path(__file__).parent / "datos" / "ilustraciones.json"
S_DIBUJO = 640                       # tamaño del dibujo en pantalla (px)


def carpeta_usuario():
    d = config.BASE / "ilustraciones"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ---- validar / buscar -------------------------------------------------------------------------
def _num(v, d=0.0, lo=-20.0, hi=130.0):
    try:
        return min(max(float(v), lo), hi)
    except (TypeError, ValueError):
        return d


def _col(v):
    if v in (None, "", "none"):
        return None
    if isinstance(v, (list, tuple)) and len(v) == 3:
        return tuple(int(min(max(_num(x, 0, 0, 255), 0), 255)) for x in v)
    if isinstance(v, str):
        if v in PAL:
            return PAL[v]
        m = re.fullmatch(r"#([0-9a-fA-F]{6})", v.strip())
        if m:
            h = m.group(1)
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    return None


def validar(spec, _sub=False):
    """Devuelve un dibujo limpio o None si no sirve (menos de 5 formas válidas)."""
    if isinstance(spec, dict) and isinstance(spec.get("piezas"), list):      # armado con piezas de piezas.py
        from . import piezas
        arm = piezas.armar(spec)
        if not arm:
            return None
        for k in ("interior", "alias"):
            if k in spec:
                arm[k] = spec[k]
        spec = arm
    if not isinstance(spec, dict) or not isinstance(spec.get("formas"), list):
        return None
    formas = []
    for f in spec["formas"][:150]:
        if not isinstance(f, dict) or f.get("t") not in TIPOS:
            continue
        t = f["t"]
        g = {"t": t}
        for k in ("c", "b"):
            if k in f:
                g[k] = f[k] if isinstance(f[k], (str, list)) else None
        if f.get("an") == "gira":
            g.update(an="gira", pid=int(_num(f.get("pid"), 0)), gx=_num(f.get("gx")), gy=_num(f.get("gy")), gr=_num(f.get("gr"), 10, 1, 80),
                     sg=-1 if f.get("sg") == -1 else 1)
        g["g"] = _num(f.get("g", 1.0 if t not in ("l", "a") else 1.6), 1.0, 0.0, 12.0)
        g["al"] = _num(f.get("al", 1.0), 1.0, 0.0, 1.0)
        if t == "rr":
            g.update(x=_num(f.get("x")), y=_num(f.get("y")), w=_num(f.get("w"), 10, 0, 140), h=_num(f.get("h"), 10, 0, 140),
                     r=_num(f.get("r", 0), 0, 0, 60))
        elif t == "o":
            rx = f.get("rx", f.get("r", 5))
            g.update(x=_num(f.get("x")), y=_num(f.get("y")), rx=_num(rx, 5, 0, 80), ry=_num(f.get("ry", rx), 5, 0, 80))
        elif t == "l":
            g.update(x1=_num(f.get("x1")), y1=_num(f.get("y1")), x2=_num(f.get("x2")), y2=_num(f.get("y2")))
        elif t == "a":
            g.update(x=_num(f.get("x")), y=_num(f.get("y")), rx=_num(f.get("rx", 10), 10, 0, 80),
                     ry=_num(f.get("ry", f.get("rx", 10)), 10, 0, 80), a0=_num(f.get("a0", 0), 0, -720, 720),
                     a1=_num(f.get("a1", 180), 180, -720, 720))
        elif t == "p":
            pts = [[_num(p[0]), _num(p[1])] for p in (f.get("pts") or []) if isinstance(p, (list, tuple)) and len(p) == 2]
            if len(pts) < 3:
                continue
            g["pts"] = pts[:40]
        elif t == "txt":
            v = str(f.get("v", ""))[:24]
            if not v:
                continue
            g.update(x=_num(f.get("x")), y=_num(f.get("y")), s=_num(f.get("s", 5), 5, 1, 40), v=v)
        formas.append(g)
    if len(formas) < 5:
        return None
    etiquetas = []
    for et in (spec.get("etiquetas") or [])[:6]:
        if isinstance(et, dict) and str(et.get("texto", "")).strip():
            etiquetas.append({"texto": str(et["texto"])[:30], "x": _num(et.get("x", 50), 50, 0, 100),
                              "y": _num(et.get("y", 50), 50, 0, 100)})
    res = {"objeto": str(spec.get("objeto", ""))[:40], "formas": formas, "etiquetas": etiquetas}
    if spec.get("movimiento") in ("rodar", "balanceo"):
        res["movimiento"] = spec["movimiento"]
        if spec.get("suelo") is not None:
            res["suelo"] = _num(spec.get("suelo"), 98, 0, 120)
    if isinstance(spec.get("interior"), dict) and not _sub:
        inte = validar(spec["interior"], _sub=True)
        if inte:
            res["interior"] = {"formas": inte["formas"], "etiquetas": inte["etiquetas"]}
    if isinstance(spec.get("alias"), list):
        res["alias"] = [str(a)[:40] for a in spec["alias"][:8]]
    return res


def _cargar(ruta):
    try:
        return json.loads(Path(ruta).read_text(encoding="utf-8"))
    except Exception:
        return {}


def biblioteca():
    """{clave: dibujo} — primero lo del usuario, luego lo incluido."""
    todo = {}
    for k, v in _cargar(BIBLIOTECA).items():
        todo[k] = v
    for p in sorted(carpeta_usuario().glob("*.json")):
        v = _cargar(p)
        if v:
            todo[p.stem] = v
    return todo


def nombres():
    return sorted(biblioteca())


def buscar(objeto):
    """Busca por nombre o alias (sin tildes). Devuelve el dibujo validado o None."""
    n = normalizar(objeto)
    if not n:
        return None
    bib = biblioteca()
    for clave, v in bib.items():
        nombres_ = [clave] + [normalizar(a) for a in v.get("alias", [])] + [normalizar(v.get("objeto", ""))]
        if n in nombres_:
            return validar(dict(v, objeto=v.get("objeto") or objeto))
    for clave, v in bib.items():
        for a in [clave] + [normalizar(a) for a in v.get("alias", [])] + [normalizar(v.get("objeto", ""))]:
            if a and (a in n or n in a) and len(a) >= 4:
                return validar(dict(v, objeto=v.get("objeto") or objeto))
    return None


def guardar(objeto, spec):
    ok = validar(spec)
    if not ok:
        raise ValueError("El dibujo no tiene formas válidas.")
    ok["objeto"] = objeto or ok.get("objeto", "")
    ok["alias"] = list(spec.get("alias", [])) if isinstance(spec, dict) else []
    p = carpeta_usuario() / (slug(normalizar(ok["objeto"]) or "objeto", 40) + ".json")
    p.write_text(json.dumps(ok, ensure_ascii=False, indent=1), encoding="utf-8")
    return str(p)


# ---- Groq dibuja el objeto ----------------------------------------------------------------------
SISTEMA_DIBUJO = """Eres un ilustrador vectorial. Dibujas UN objeto cotidiano o técnico, visto de frente, con formas geométricas simples, para un video explicativo. Todo en un cuadrado de 0 a 100 (x hacia la derecha, y hacia abajo). El objeto debe llenar bien el cuadrado y estar centrado.

Formas (se dibujan en orden, de atrás hacia adelante):
 {"t":"rr","x":,"y":,"w":,"h":,"r":,"c":color}   rectángulo redondeado (x,y = esquina superior izquierda; r = redondeo)
 {"t":"o","x":,"y":,"rx":,"ry":,"c":color}       elipse o círculo (x,y = centro)
 {"t":"l","x1":,"y1":,"x2":,"y2":,"g":grosor,"c":color}   línea
 {"t":"p","pts":[[x,y],[x,y],[x,y]],"c":color}  polígono
 {"t":"a","x":,"y":,"rx":,"ry":,"a0":,"a1":,"g":,"c":color}  arco (ángulos en grados, 0 = derecha, 90 = abajo)
 {"t":"txt","x":,"y":,"s":tamaño,"v":"texto corto","c":color}  texto centrado (números, símbolos, siglas)
Colores permitidos: naranja, rojo, negro, gris, gris_claro, gris_osc, blanco, verde, azul, ambar, pantalla, cobre, oro, piel, marron, vidrio.
Reglas: entre 14 y 30 formas; el cuerpo primero y los detalles después; cada parte importante de un color distinto del cuerpo; pantallas con "pantalla" y números en "verde"; botones, puertos, perillas y cables dibujados de verdad (no omitas lo que se va a rotular); simetría cuando el objeto la tiene. "etiquetas": de 3 a 5 nombres de partes (máx. 3 palabras) con el punto (x,y) EXACTO de esa parte dentro del dibujo, útiles para explicar cómo se usa o cómo funciona.
Responde SOLO con JSON: {"objeto":"nombre","formas":[...],"etiquetas":[{"texto":"...","x":0,"y":0}]}"""

EJEMPLO_DIBUJO = {"objeto": "pila", "formas": [
    {"t": "rr", "x": 22, "y": 36, "w": 56, "h": 28, "r": 5, "c": "naranja"},
    {"t": "rr", "x": 78, "y": 43, "w": 7, "h": 14, "r": 2, "c": "gris_claro"},
    {"t": "rr", "x": 22, "y": 36, "w": 14, "h": 28, "r": 5, "c": "negro"},
    {"t": "txt", "x": 29, "y": 50, "s": 9, "v": "-", "c": "blanco"},
    {"t": "txt", "x": 66, "y": 50, "s": 9, "v": "+", "c": "blanco"},
    {"t": "txt", "x": 50, "y": 50, "s": 6, "v": "1.5 V", "c": "blanco"}],
    "etiquetas": [{"texto": "Polo negativo", "x": 29, "y": 56}, {"texto": "Polo positivo", "x": 82, "y": 50}]}


def _sistema_piezas():
    from . import piezas
    ej = json.dumps(biblioteca().get("robot bipedo con ruedas") or {}, ensure_ascii=False)
    return ("Eres un ilustrador técnico. ARMAS un aparato o sistema con PIEZAS ya dibujadas, no con formas sueltas. Todo en un cuadrado de 0 a 100 "
            "(x a la derecha, y hacia abajo); el conjunto llena el cuadrado y está centrado.\n"
            "Piezas disponibles: %s, y \"barra\" (tubo entre dos puntos: usa x1,y1,x2,y2 y g=grosor; sirve para piernas, brazos, ejes y soportes).\n"
            "Cada pieza: {\"p\":nombre,\"x\":centro,\"y\":centro,\"s\":tamaño (4 a 100),\"rot\":grados opcional,\"c\":color,\"etiqueta\":\"nombre de la parte\" opcional}. "
            "\"red_neuronal\" acepta \"capas\":[3,5,2]; cualquier pieza acepta \"texto\":\"AND\" (máx. 8 letras, escrito encima: «7408» en un chip); \"tabla\" acepta \"textos\":[15 textos cortos por filas, 3 columnas x 5 filas, la primera fila es el encabezado]. Colores: naranja, rojo, gris, gris_claro, gris_osc, blanco, verde, azul, ambar, cobre, oro.\n"
            "REGLAS: dibuja el objeto REAL del tema con sus partes reales (si es un robot: cuerpo, sensores, controlador, motores, ruedas; si es un aparato: sus componentes), "
            "nunca una persona, una casa ni un icono genérico. Entre 6 y 16 piezas; lo grande primero (cuerpo/chasis), luego lo que va sobre él. "
            "\"enlaces\": [{\"de\":índice de pieza,\"a\":índice,\"c\":color}] para cables o flujo entre piezas (el índice es la posición en \"piezas\", desde 0). "
            "Pon \"etiqueta\" en 3 a 5 piezas (máx. 3 palabras) con las partes que se van a explicar.\n"
            "Responde SOLO con JSON: {\"objeto\":\"nombre\",\"piezas\":[...],\"enlaces\":[...]}\n"
            "EJEMPLO (otro objeto): %s") % (", ".join(sorted(k for k in piezas.PIEZAS)), ej)


_LIBRE = ("\nESTO ES UNA ESCENA, no un objeto aislado: dibuja lo que describe la frase, con TODOS los elementos que menciona y cómo se relacionan "
          "(p. ej. «un robot recorriendo una pista dentro de la pantalla de un simulador, con una gráfica de error» = pantalla grande + pista + robot "
          "pequeño sobre la pista + grafica + enlaces). Piezas extra para esto: grafica, pista, onda, codigo, barras, mundo, candado, documento, "
          "servidor, nube, flecha, compuerta (símbolo lógico con \"texto\":\"AND\"), tabla (con \"textos\"), interruptor, bombilla. Usa \"flecha\" o \"enlaces\" para mostrar el flujo (de dónde a dónde va la información). Rotula 3 a 5 elementos.")


def piezas_a_dibujo(spec, objeto):
    from . import piezas
    d = piezas.armar(spec) or {}
    for k in ("movimiento", "suelo", "alias"):
        if k in spec:
            d[k] = spec[k]
    d["objeto"] = objeto
    return d


def generar(objeto, partes=None, progreso=lambda m: None, interior_de=None, libre=False):
    """Pide a Groq que dibuje el objeto. Devuelve el dibujo validado (y lo guarda para reutilizarlo) o None."""
    from . import groq
    usuario = "OBJETO: %s\n" % objeto
    sistema = SISTEMA_DIBUJO
    if interior_de:                                      # vista de corte: el mismo contorno, por dentro
        sistema = SISTEMA_DIBUJO + ("\nAhora dibuja la VISTA DE CORTE (el interior) del objeto: el mismo contorno exterior en gris_osc semitransparente"
                                    " (al: 0.45) y dentro sus componentes internos reales (placa, batería, motor, circuito, cables…), cada uno de un color "
                                    "distinto y rotulable. Las etiquetas nombran piezas INTERNAS.")
        usuario += "CONTORNO EXTERIOR YA DIBUJADO (para que el interior coincida): " + json.dumps(
            [f for f in interior_de["formas"][:3]], ensure_ascii=False) + "\n"
    if partes:
        usuario += "PARTES QUE DEBEN ESTAR DIBUJADAS Y ROTULADAS: %s\n" % ", ".join(partes)
    usuario += "EJEMPLO DEL FORMATO (otro objeto, más simple de lo que se pide):\n" + json.dumps(EJEMPLO_DIBUJO, ensure_ascii=False)
    if not interior_de:                                  # aprende: recuerda, planea, dibuja, se critica y guarda CÓMO llegó
        try:
            from . import aprender
            r = aprender.dibujar(objeto, partes, progreso)
            if r and r["nota"] < aprender.UMBRAL and getattr(config, "MAESTRO_AUTO", True):
                aprender.pedir_maestro(objeto, partes, progreso)      # con clave de Anthropic aprende al instante; si no, deja el pedido
                ap = aprender.similares(objeto, partes, 1)
                if ap and aprender.normalizar(ap[0]["objeto"]) == aprender.normalizar(objeto) and ap[0].get("spec"):
                    r = {"spec": ap[0]["spec"], "nota": ap[0]["nota"]}
            if r:
                ok = validar(piezas_a_dibujo(r["spec"], objeto))
                if ok:
                    aprender.recordar(objeto, r, "yo") if ("receta" in r and not libre) else None
                    ok["objeto"], ok["generado"] = objeto, True
                    if not libre:
                        try:
                            guardar(objeto, dict(ok))
                        except Exception:
                            pass
                    return ok
        except Exception as ex:
            progreso("Aprendizaje omitido (%s); uso el método simple." % str(ex)[:80])
    for intento in range(3):
        if intento < 2:                                  # primero: armado con piezas bien dibujadas; si falla, formas sueltas
            sist_i = _sistema_piezas() + (_LIBRE if libre else "") + ("\nAhora arma la VISTA DE CORTE: SOLO los componentes INTERNOS reales, cada uno rotulable." if interior_de else "")
            usr_i = "%s: %s\n%s" % ("ESCENA (UNA imagen que muestra exactamente esto)" if libre else "OBJETO", objeto,
                                    ("PARTES QUE DEBEN ESTAR Y ROTULADAS: %s\n" % ", ".join(partes)) if partes else "")
        else:
            sist_i, usr_i = sistema, usuario
        try:
            spec = groq.pedir_json(sist_i, usr_i, temperatura=0.35, max_tokens=3000)
        except Exception as ex:                          # sin red, sin cuota…: se queda sin dibujo y la escena usa un icono
            progreso("No pude dibujar «%s» con Groq: %s" % (objeto, str(ex)[:100]))
            return None
        ok = validar(spec)
        if ok and interior_de:                           # se guarda dentro del mismo dibujo (clave "interior")
            comp = dict(interior_de, interior={"formas": ok["formas"], "etiquetas": ok["etiquetas"]})
            try:
                guardar(objeto, comp)
            except Exception:
                pass
            return validar(comp)
        if ok:
            ok["objeto"] = objeto
            ok["generado"] = True
            if not libre:                                # las escenas libres son de UN video: no ensucian la biblioteca
                try:
                    guardar(objeto, dict(ok))
                except Exception:
                    pass
            return ok
        usuario += "\nTu dibujo anterior tenía menos de 5 formas válidas: dibuja más partes con las formas permitidas."
    return None


def alinear_etiquetas(spec, pedidas):
    """Deja las etiquetas que el guion pidió (y que la voz va a nombrar), en ese orden; las que no existan en el dibujo se ignoran."""
    if not pedidas or not spec.get("etiquetas"):
        return spec
    usadas, nuevas = set(), []
    for p_ in pedidas:
        toks = {normalizar(w)[:5] for w in re.split(r"[\s()/+\-]+", str(p_)) if len(w) >= 4}
        mejor, pm = None, 0
        for i, et in enumerate(spec["etiquetas"]):
            if i in usadas:
                continue
            tt = {normalizar(w)[:5] for w in re.split(r"[\s()/+\-]+", et["texto"]) if len(w) >= 4}
            sc = len(toks & tt)
            if sc > pm:
                mejor, pm = i, sc
        if mejor is not None:
            usadas.add(mejor)
            nuevas.append(spec["etiquetas"][mejor])
    if len(nuevas) >= 2:
        spec = dict(spec, etiquetas=nuevas)
    return spec


def _svg_libre(e, obj, progreso):
    """Dibujo libre en SVG (svg_libre.py). Devuelve la escena con "svg_png" (ruta del PNG) o None si no salió algo aprobado."""
    try:
        from . import svg_libre
        progreso("Dibujando «%s» en SVG libre…" % obj)
        r = svg_libre.dibujar(obj, e.get("etiquetas") or None, progreso, libre=bool(e.get("libre")), vision=getattr(config, "SVG_VISION", True),
                              consulta=e.get("busqueda") or None)
    except Exception as ex:                              # nunca frena el video: la escena usa su respaldo de siempre (icono)
        progreso("SVG libre omitido para «%s»: %s" % (obj, str(ex)[:100]))
        return None
    if r.get("estado") in ("aprobado", "aprobado_parcial") and r.get("png"):
        nueva = dict(e, svg_png=r["png"], svg_estado=r["estado"])
        if r.get("nota") is not None:
            nueva["svg_nota"] = r["nota"]
        return nueva
    progreso("El dibujo SVG de «%s» no pasó las revisiones (%s)%s." % (obj, r.get("estado"), ": " + r["problemas"][0][:80] if r.get("problemas") else ""))
    return None


def resolver(escenas, progreso=lambda m: None):
    """Deja cada escena «ilustracion» con su dibujo (biblioteca → tu carpeta → Groq). Sin dibujo, pasa a icono."""
    from . import iconos
    salida = []
    for e in escenas:
        if e.get("tipo") == "ilustracion" and not validar(e.get("dibujo")) and not e.get("svg_png"):
            obj = e.get("objeto") or e.get("titulo") or ""
            spec = None if e.get("libre") else buscar(obj)
            e = dict(e)
            modo_svg = getattr(config, "SVG_LIBRE", "respaldo")             # "respaldo" | "primero" | "no"
            if not spec and modo_svg == "primero" and e.get("libre"):
                r_svg = _svg_libre(e, obj, progreso)
                if r_svg:
                    salida.append(r_svg)
                    continue
            if not spec:
                progreso("Dibujando «%s»…" % obj)
                spec = generar(obj, e.get("etiquetas") or None, progreso, libre=bool(e.get("libre")))
            if not spec and modo_svg != "no":                               # las piezas no alcanzaron: dibujo libre en SVG, revisado
                r_svg = _svg_libre(e, obj, progreso)
                if r_svg:
                    salida.append(r_svg)
                    continue
            if spec and e.get("vista") == "interior":
                if not spec.get("interior"):
                    progreso("Dibujando el interior de «%s»…" % obj)
                    spec = generar(obj, e.get("etiquetas") or None, progreso, interior_de=spec) or spec
                inte = spec.get("interior")
                if inte:
                    spec = {"objeto": spec.get("objeto", obj), "formas": inte["formas"], "etiquetas": inte["etiquetas"], "vista": "interior"}
                else:
                    e["sin_interior"] = True
            if spec:
                e["dibujo"] = alinear_etiquetas(spec, e.get("etiquetas"))
            else:
                e.update(tipo="icono", icono=iconos.nombre_valido(obj) or "engranaje", titulo=e.get("titulo") or obj.capitalize(),
                         sin_dibujo=True)
        salida.append(e)
    return salida


# ---- dibujo ---------------------------------------------------------------------------------
def _capa(f, S, SS=2):
    """Una forma → (imagen RGBA recortada, x, y) en píxeles del dibujo final, o None."""
    n = S * SS
    k = n / 100.0
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    rel, borde = _col(f.get("c")), _col(f.get("b", "borde"))
    al = int(255 * f.get("al", 1.0))
    w = max(1, int(f.get("g", 1.0) * k * 0.5))
    t = f["t"]
    if t == "rr":
        d.rounded_rectangle((f["x"] * k, f["y"] * k, (f["x"] + f["w"]) * k, (f["y"] + f["h"]) * k), radius=f["r"] * k,
                            fill=rel + (al,) if rel else None, outline=borde + (al,) if borde else None, width=w)
    elif t == "o":
        d.ellipse(((f["x"] - f["rx"]) * k, (f["y"] - f["ry"]) * k, (f["x"] + f["rx"]) * k, (f["y"] + f["ry"]) * k),
                  fill=rel + (al,) if rel else None, outline=borde + (al,) if borde else None, width=w)
    elif t == "p":
        pts = [(x * k, y * k) for x, y in f["pts"]]
        d.polygon(pts, fill=rel + (al,) if rel else None)
        if borde:
            d.line(pts + [pts[0]], fill=borde + (al,), width=w, joint="curve")
    elif t == "l":
        c = rel or (240, 236, 228)
        gw = max(1, int(f["g"] * k))
        if borde and f.get("b") not in (None, "borde"):
            d.line((f["x1"] * k, f["y1"] * k, f["x2"] * k, f["y2"] * k), fill=borde + (al,), width=gw + w * 2)
        d.line((f["x1"] * k, f["y1"] * k, f["x2"] * k, f["y2"] * k), fill=c + (al,), width=gw)
        for (px, py) in ((f["x1"], f["y1"]), (f["x2"], f["y2"])):
            d.ellipse((px * k - gw / 2, py * k - gw / 2, px * k + gw / 2, py * k + gw / 2), fill=c + (al,))
    elif t == "a":
        c = rel or (240, 236, 228)
        d.arc(((f["x"] - f["rx"]) * k, (f["y"] - f["ry"]) * k, (f["x"] + f["rx"]) * k, (f["y"] + f["ry"]) * k), f["a0"], f["a1"],
              fill=c + (al,), width=max(1, int(f["g"] * k)))
    elif t == "txt":
        c = rel or (240, 236, 228)
        ft = fuente(max(6, int(f["s"] * k)))
        d.text((f["x"] * k, f["y"] * k), f["v"], font=ft, fill=c + (al,), anchor="mm")
    bb = im.getbbox()
    if not bb:
        return None
    l, tp, r, b = bb[0] - bb[0] % SS, bb[1] - bb[1] % SS, bb[2] + (-bb[2]) % SS, bb[3] + (-bb[3]) % SS
    rec = im.crop((l, tp, r, b))
    rec = rec.resize((max(1, (r - l) // SS), max(1, (b - tp) // SS)), Image.LANCZOS)
    return rec, l // SS, tp // SS


def capas(spec, S=S_DIBUJO):
    clave = ("ilus", json.dumps(spec, sort_keys=True, ensure_ascii=False), S)
    c = _caches["img"].get(clave)
    if c is None:
        pares = [(f, _capa(f, S)) for f in spec["formas"]]
        c = [x for _, x in pares if x]
        _caches["img"][("ilusm",) + clave[1:]] = [f for f, x in pares if x]
        if len(_caches["img"]) > 400:
            for kk in [kk for kk in _caches["img"] if isinstance(kk, tuple) and kk and kk[0] == "ilus"][:-4]:
                _caches["img"].pop(kk, None)
        _caches["img"][clave] = c
    return c


def capas_meta(spec, S=S_DIBUJO):
    """Las formas (con su animación) en el mismo orden que devuelve capas()."""
    capas(spec, S)
    return _caches["img"].get(("ilusm", json.dumps(spec, sort_keys=True, ensure_ascii=False), S)) or []


def dibujo_png(spec, S=480):
    """El dibujo completo sobre fondo oscuro (para el editor y las pruebas)."""
    fondo = Image.new("RGB", (S, S), (28, 25, 24))
    for im, x, y in capas(spec, S):
        fondo.paste(im, (x, y), im)
    return fondo


def _pildora(texto, lado):
    clave = ("ilpil", texto, lado)
    c = _caches["img"].get(clave)
    if c is None:
        t = capa_texto(texto, 38, TEXTO, 200, 2, 26, 0)
        w, h = t.width + 44, t.height + 30
        c = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(c)
        d.rounded_rectangle((2, 2, w - 3, h - 3), radius=26, fill=(34, 30, 29, 245), outline=NARANJA + (255,), width=4)
        c.paste(t, (22, 14), t)
        _caches["img"][clave] = c
    return c


def _encaje(spec):
    """Agranda el dibujo hasta llenar la zona (el multímetro es alto y angosto: no debe quedar chiquito).
    Devuelve (tamaño del cuadrado, x, y de su esquina) para que el centro del objeto quede en la pantalla."""
    clave = ("ilenc", json.dumps(spec, sort_keys=True, ensure_ascii=False))
    r = _caches["img"].get(clave)
    if r is None:
        L = capas(spec, 320)
        l = min(x for _, x, _ in L); t = min(y for _, _, y in L)
        rr = max(x + im.width for im, x, _ in L); b = max(y + im.height for im, _, y in L)
        w, h = max(rr - l, 1) / 320.0, max(b - t, 1) / 320.0           # fracción del cuadrado que ocupa el objeto
        S = int(min(740 / w, 540 / h, 1500))
        S = max(S, 500)
        cx, cy = (l + rr) / 2 / 320.0 * S, (t + b) / 2 / 320.0 * S
        r = _caches["img"][clave] = (S, int(CX - cx), int(850 - cy))
    return r


def _tiempos_etiquetas(e, n, t0, dur):
    """Cuándo aparece cada parte rotulada: cuando la voz la nombra (marcas_et); si no, repartidas en el tiempo."""
    m = e.get("marcas_et") or []
    ts, prev = [], t0 - 0.9
    paso = max(0.9, (dur - 0.6 - t0) / max(n, 1))
    for j in range(n):
        t = m[j] if j < len(m) and m[j] is not None else None
        if t is None:
            t = (ts[-1] + paso) if ts else t0
        ts.append(max(t, prev + 0.9))
        prev = ts[-1]
    return ts


_MASK = {}


def _foco_luz(cv, fx, fy, radio, fuerza):
    """Atenúa todo menos un círculo alrededor de (fx, fy): «resto apagado, la parte nombrada con luz»."""
    import numpy as np
    h, w = cv.height, cv.width
    clave = (w, h)
    if clave not in _MASK:
        _MASK[clave] = (np.mgrid[0:h, 0:w][1].astype(np.float32), np.mgrid[0:h, 0:w][0].astype(np.float32))
        if len(_MASK) > 6:
            _MASK.pop(next(iter(_MASK)))
    xx, yy = _MASK[clave]
    d = np.hypot(xx - fx, yy - fy)
    m = 1.0 - fuerza * np.clip((d - radio) / (radio * 0.7), 0, 1)
    a = np.asarray(cv, dtype=np.float32)
    a[..., :3] *= m[..., None]
    return Image.fromarray(a.astype(np.uint8), "RGBA")


_SVG_IMG = {}


def _escena_svg(f, e, tl, dur):
    """Escena «ilustracion» hecha con un SVG libre: tarjeta con el dibujo, entra con zoom suave y respira; el título arriba."""
    ruta = e.get("svg_png")
    im = _SVG_IMG.get(ruta)
    if im is None:
        try:
            im = Image.open(ruta).convert("RGB")
        except Exception:
            return
        _SVG_IMG[ruta] = im
        if len(_SVG_IMG) > 12:
            _SVG_IMG.pop(next(iter(_SVG_IMG)))
    titulo = (e.get("titulo") or e.get("objeto") or "").strip()
    if titulo:
        pegar(f, capa_texto(titulo.upper(), 54, NARANJA, 900, 1, 34, 5), CX, 385, suave(tl / 0.3))
    brillo(f, CX, 850, 430, 0.30 + 0.06 * math.sin(tl * 2))
    a = suave(tl / 0.45)
    w = 940
    h = int(w * im.height / im.width)
    z = 0.94 + 0.06 * a + 0.025 * min(1.0, tl / max(dur, 0.5))          # entra y se acerca despacio
    w2, h2 = int(w * z), int(h * z)
    tarjeta = Image.new("RGBA", (w2 + 16, h2 + 16), (0, 0, 0, 0))
    d = ImageDraw.Draw(tarjeta)
    d.rounded_rectangle((0, 0, w2 + 15, h2 + 15), radius=34, fill=(25, 25, 25, 255), outline=NARANJA + (255,), width=5)
    tarjeta.paste(im.resize((w2, h2), Image.LANCZOS), (8, 8))
    tarjeta.putalpha(tarjeta.getchannel("A").point(lambda v: int(v * a)))
    f.paste(tarjeta, (int(CX - tarjeta.width / 2), int(860 - tarjeta.height / 2 + 5 * math.sin(tl * 1.3))), tarjeta)


def escena(f, e, tl, dur):
    """La escena «ilustracion»: el objeto se arma pieza por pieza; luego cada parte rotulada se ilumina en el instante en
    que la voz la nombra (el resto se apaga, la cámara se acerca y una línea llega hasta ella). Vista «interior» = corte."""
    if e.get("svg_png") and not validar(e.get("dibujo")):
        return _escena_svg(f, e, tl, dur)
    spec = validar(e.get("dibujo"))
    if not spec:
        return
    S, ox, oy = _encaje(spec)
    oy += 5 * math.sin(tl * 1.3)
    interior = (e.get("dibujo") or {}).get("vista") == "interior" or e.get("vista") == "interior"
    titulo = (e.get("titulo") or "").strip() or ((spec.get("objeto", "") + (" · POR DENTRO" if interior else "")).strip())
    pegar(f, capa_texto(titulo.upper(), 54, NARANJA, 900, 1, 34, 5), CX, 385, suave(tl / 0.3))
    brillo(f, CX, 800, 430, 0.30 + 0.06 * math.sin(tl * 2))
    L = capas(spec, S)
    M = capas_meta(spec, S)
    n = max(len(L), 1)
    Tb = min(1.1, max(0.6, dur * 0.25))                  # se arma rápido: la voz ya está hablando
    mov = spec.get("movimiento")
    cv = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    giros = {}
    for i, (im, x, y) in enumerate(L):
        s_i = 0.1 + i * Tb / n
        if tl < s_i:
            break
        p = (tl - s_i) / 0.22
        if p >= 1:
            m_i = M[i] if i < len(M) else {}
            if mov and m_i.get("an") == "gira":
                giros.setdefault(m_i["pid"], [m_i, []])[1].append((im, x, y))
            else:
                cv.alpha_composite(im, (int(x), int(y)))
        else:
            a = suave(p)
            esc = 0.88 + 0.12 * a
            c2 = im.resize((max(1, int(im.width * esc)), max(1, int(im.height * esc))), Image.BILINEAR)
            c2.putalpha(c2.getchannel("A").point(lambda v: int(v * a)))
            cv.alpha_composite(c2, (int(x + (im.width - c2.width) / 2), int(y + (im.height - c2.height) / 2)))
    dx = 0.0
    if mov:                                              # el objeto SE MUEVE: rueda de un lado a otro y se balancea
        t_m = max(0.0, tl - 0.1 - Tb)
        dx = S * 0.07 * math.sin(t_m * 1.15) * min(1.0, t_m / 0.8)
        for pid, (m_i, partes) in giros.items():
            lienzo = Image.new("RGBA", (S, S), (0, 0, 0, 0))
            for im, x, y in partes:
                lienzo.alpha_composite(im, (int(x), int(y)))
            ang = -math.degrees(dx / max(1.0, m_i["gr"] * S / 100.0)) * m_i.get("sg", 1)
            lienzo = lienzo.rotate(ang, center=(m_i["gx"] * S / 100.0, m_i["gy"] * S / 100.0), resample=Image.BILINEAR)
            cv.alpha_composite(lienzo)
        base_y = (spec.get("suelo") or 98) * S / 100.0
        cv = cv.rotate(1.6 * math.sin(t_m * 2.3) * min(1.0, t_m / 0.8), center=(S / 2.0, base_y), resample=Image.BILINEAR)
        cv2 = Image.new("RGBA", (S, S), (0, 0, 0, 0))
        cv2.alpha_composite(cv, (int(dx), 0)) if abs(dx) < S else None
        cv = cv2
    elif giros:
        for pid, (m_i, partes) in giros.items():
            for im, x, y in partes:
                cv.alpha_composite(im, (int(x), int(y)))
    ets = spec.get("etiquetas", [])[:5]
    ts = _tiempos_etiquetas(e, len(ets), 0.1 + Tb + 0.15, dur)
    act = max([j for j, t in enumerate(ts) if tl >= t] or [-1])
    # zoom y foco hacia la parte activa
    z, fx, fy = 1.0, S / 2.0, S / 2.0
    if act >= 0:
        ant = ets[act - 1] if act > 0 else None
        k = suave((tl - ts[act]) / 0.55)
        tx, ty = ets[act]["x"] * S / 100.0, ets[act]["y"] * S / 100.0
        px, py = (ant["x"] * S / 100.0, ant["y"] * S / 100.0) if ant else (S / 2.0, S / 2.0)
        fx, fy = px + (tx - px) * k, py + (ty - py) * k
        z = (1.0 if not ant else 1.18) + (0.18 if not ant else 0.0) * k
        z = 1.0 + 0.12 * (k if not ant else 1.0)
        cv = _foco_luz(cv, tx, ty, S * 0.17, 0.62 * k)
    if z > 1.001:
        cv = cv.resize((int(S * z), int(S * z)), Image.BILINEAR)
    # la esquina del lienzo se coloca para que el foco quede donde estaba (el zoom «entra» hacia la parte)
    cx0, cy0 = ox + fx - fx * z, oy + fy - fy * z
    f.paste(cv, (int(cx0), int(cy0)), cv)
    if mov and spec.get("suelo") is not None:            # el suelo pasa en sentido contrario: se nota que avanza
        y_s = cy0 + spec["suelo"] * S / 100.0 * z
        dd = ImageDraw.Draw(f)
        dd.line((CX - S / 2, y_s, CX + S / 2, y_s), fill=(110, 70, 40), width=4)
        for k_ in range(-8, 9):
            xk = CX + k_ * 70 - (dx * 0.0) + (-dx * 1.0) % 70 - 35
            if abs(xk - CX) < S / 2:
                dd.line((xk, y_s + 12, xk - 26, y_s + 12), fill=(90, 58, 34), width=4)
    if interior and tl < 1.0:                            # barrido tipo rayos X al entrar al corte
        yy = int(oy + (S + 40) * suave(tl / 0.9) - 20)
        ImageDraw.Draw(f).line((CX - S / 2, yy, CX + S / 2, yy), fill=(255, 190, 120), width=6)
    lados = {"izq": [], "der": []}
    for j, et in enumerate(ets):
        lado = "izq" if et["x"] < 48 else "der" if et["x"] > 52 else ("izq" if j % 2 == 0 else "der")
        lados[lado].append((j, et))
    pos = {}
    for lado, lst in lados.items():
        lst.sort(key=lambda p_: p_[1]["y"])
        ult = -999
        for j, et in lst:
            y = max(oy + et["y"] * S / 100.0, ult + 118, 500)
            pos[j] = (lado, y)
            ult = y
    d = ImageDraw.Draw(f)
    ultimo = None
    for j, et in enumerate(ets):
        if tl < ts[j]:
            break
        lado, py = pos[j]
        ax, ay = cx0 + et["x"] * S / 100.0 * z, cy0 + et["y"] * S / 100.0 * z
        pil = _pildora(et["texto"], lado)
        px = 78 + pil.width / 2 if lado == "izq" else 1002 - pil.width / 2
        p = suave((tl - ts[j]) / 0.3)
        ex = px + (pil.width / 2 if lado == "izq" else -pil.width / 2)
        qx, qy = ex + (ax - ex) * p, py + (ay - py) * p
        activo = j == act
        col = NARANJA if activo else (150, 96, 56)
        d.line((ex, py, qx, qy), fill=col, width=6 if activo else 3)
        if p > 0.9:
            r = (13 + 4 * math.sin(tl * 7)) if activo else 8
            d.ellipse((ax - r, ay - r, ax + r, ay + r), fill=col, outline=(255, 255, 255), width=3)
        pegar(f, pil, px, py, (1.0 if activo else 0.55) * p, 0.9 + 0.1 * p + (0.04 if activo else 0))
        if activo:
            ultimo = (ax, ay)
    if ultimo:
        brillo(f, ultimo[0], ultimo[1], 120, 0.55 + 0.15 * math.sin(tl * 7), "ambar")
        FOCO["p"] = ultimo
