"""
autoevaluacion.py
-----------------
Ubicacion: Arche/core/protocolo/autoevaluacion.py

AUTOEVALUACIÓN Y MEJORA CONTINUA (prompt v4, sección 11), con números reales sacados de lo que el agente anotó:

  metricas()      objetivos completados, tiempo, llamadas al modelo, errores frecuentes, calidad de habilidades,
                  uso de CPU/RAM
  deficiencias()  lo que merece mejora, con su razón (no se «mejora» algo solo porque se pueda)
  comparar()      corre dos versiones de una misma función en el laboratorio con los mismos casos y conserva la
                  que demuestre ser mejor (si empatan, se queda la actual)
"""

import json
from collections import Counter

from core.nucleo import comun
from core.protocolo import base, laboratorio


def metricas(dias=30):
    desde = comun.ahora().strftime("%Y-%m-%d")
    try:
        from datetime import timedelta
        desde = (comun.ahora() - timedelta(days=dias)).strftime("%Y-%m-%d")
    except Exception:
        pass
    reg = base.leer_bitacora("tareas", desde=desde)
    total = len(reg)
    hechos = [r for r in reg if r.get("estado") == "completada"]
    errores = Counter(base.firma_error(e) for r in reg for e in r.get("errores", []) if e)
    vias = Counter(v for r in reg for v in r.get("vias", []))
    habilidades = {}
    try:
        from core.nucleo import analista
        for nombre, h in analista._estado().get("habilidades", {}).items():
            habilidades[nombre] = {"exitos": h.get("exitos", 0), "fallos": h.get("fallos", 0)}
    except Exception:
        pass
    ram = cpu = None
    try:
        import psutil
        ram, cpu = psutil.virtual_memory().percent, psutil.cpu_percent(interval=0.2)
    except Exception:
        pass
    return {"objetivos": total, "completados": len(hechos),
            "porcentaje": round(100 * len(hechos) / total, 1) if total else None,
            "segundos_medio": round(sum(r.get("segundos", 0) for r in reg) / total, 1) if total else None,
            "llamadas_medias": round(sum(r.get("llamadas", 0) for r in reg) / total, 1) if total else None,
            "errores_frecuentes": errores.most_common(5), "herramientas": dict(vias), "habilidades": habilidades,
            "ram_porcentaje": ram, "cpu_porcentaje": cpu}


def deficiencias(m=None):
    m = m or metricas()
    lista = []
    if m["objetivos"] >= 5 and m["porcentaje"] is not None and m["porcentaje"] < 70:
        lista.append({"tipo": "tasa_de_exito", "detalle": f"solo completé {m['porcentaje']}% de {m['objetivos']} objetivos"})
    for firma, veces in m["errores_frecuentes"]:
        if veces >= 3:
            lista.append({"tipo": "error_repetido", "detalle": f"«{firma}» se repitió {veces} veces"})
    for nombre, h in m["habilidades"].items():
        if h["fallos"] >= 3 and h["fallos"] > h["exitos"]:
            lista.append({"tipo": "habilidad_floja", "detalle": f"la habilidad {nombre} falla más de lo que acierta "
                          f"({h['fallos']} fallos, {h['exitos']} aciertos)"})
    return lista


def texto_reporte():
    m = metricas()
    if not m["objetivos"]:
        return "Todavía no tengo objetivos terminados en los últimos 30 días para evaluarme."
    partes = [f"En 30 días: {m['objetivos']} objetivos, {m['completados']} completados ({m['porcentaje']}%). "
              f"Tiempo medio {m['segundos_medio']} s y {m['llamadas_medias']} llamadas al modelo por objetivo."]
    if m["herramientas"]:
        partes.append("Herramientas usadas: " + ", ".join(f"{k} {v}" for k, v in m["herramientas"].items()) + ".")
    if m["errores_frecuentes"]:
        partes.append("Errores más frecuentes: " + "; ".join(f"{f[:50]} ({v})" for f, v in m["errores_frecuentes"][:3]) + ".")
    if m["ram_porcentaje"] is not None:
        partes.append(f"Ahora: RAM {m['ram_porcentaje']}%, CPU {m['cpu_porcentaje']}%.")
    d = deficiencias(m)
    partes.append("Lo que merece mejora: " + "; ".join(x["detalle"] for x in d) + "." if d
                  else "No veo nada que justifique cambiar algo ahora (no toco lo que funciona sin una razón).")
    return " ".join(partes)


_DRIVER = '''import json, time
import ver_a, ver_b
casos = json.loads(open("casos.json", encoding="utf-8").read())
res = {}
for nombre, modulo in (("a", ver_a), ("b", ver_b)):
    ok, t0 = 0, time.perf_counter()
    for entrada, esperado in casos:
        try:
            if str(modulo.ejecutar(entrada)).strip() == str(esperado).strip():
                ok += 1
        except Exception:
            pass
    res[nombre] = {"ok": ok, "seg": round(time.perf_counter() - t0, 4)}
print(json.dumps(res))
'''


def comparar(codigo_a, codigo_b, casos, nombre="comparar"):
    """casos: [(entrada, salida_esperada)]. Devuelve {"ganadora": "a"|"b", "a": {...}, "b": {...}, "motivo": str}.
    «a» es la actual: si empatan, se queda «a»."""
    exp = laboratorio.crear(nombre)
    for cod, archivo in ((codigo_a, "ver_a.py"), (codigo_b, "ver_b.py")):
        ok, motivo = laboratorio.revisar_codigo(cod)
        if not ok:
            return {"ganadora": "a", "motivo": f"{archivo} rechazada por el laboratorio: {motivo}", "a": {}, "b": {}}
        laboratorio.escribir(exp, archivo, cod)
    laboratorio.escribir(exp, "casos.json", json.dumps([list(c) for c in casos], ensure_ascii=False))
    laboratorio.escribir(exp, "comparar.py", _DRIVER)
    r = laboratorio.ejecutar(exp, "comparar.py", timeout=60)
    try:
        datos = json.loads(r["salida"].strip().splitlines()[-1])
    except (ValueError, IndexError, KeyError):
        return {"ganadora": "a", "motivo": "no pude comparar: " + (r.get("errores") or "sin salida")[-150:], "a": {}, "b": {}}
    a, b = datos["a"], datos["b"]
    if b["ok"] > a["ok"]:
        ganadora, motivo = "b", f"acierta más ({b['ok']} vs {a['ok']})"
    elif b["ok"] == a["ok"] and b["seg"] < a["seg"] * 0.9:
        ganadora, motivo = "b", f"acierta lo mismo y es más rápida ({b['seg']} s vs {a['seg']} s)"
    else:
        ganadora, motivo = "a", "la nueva no demostró ser mejor; conservo la actual"
    return {"ganadora": ganadora, "motivo": motivo, "a": a, "b": b}
