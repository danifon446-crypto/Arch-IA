"""
mercados.py
-----------
Ubicacion: Arche/core/nucleo/mercados.py

LA BOLSA EN TU RESUMEN: cómo cerraron los índices, el dólar en Colombia y las
acciones que sigues. Sin claves ni cuentas (Yahoo Finance, el mismo que usan
muchas apps). Solo informa cifras: no da consejos de inversión.

Por defecto sigue:
  S&P 500 (^GSPC) · Nasdaq (^IXIC) · Dow Jones (^DJI)
  iShares COLCAP (ICOLCAP.CL, sigue al índice de la Bolsa de Colombia) · Ecopetrol (ECOPETROL.CL)
  Dólar en Colombia (COP=X) · Bitcoin (BTC-USD) · NVIDIA (NVDA, el termómetro de la IA)

Comandos (en cronista.py):
  como va la bolsa / la bolsa hoy / mercados        mi bolsa (qué sigo)
  agrega TSLA a mi bolsa                            quita TSLA de mi bolsa

Toda la red pasa por web._get() (y por el escudo), así que se prueba sin conexión.
"""

import json
import re
import urllib.parse
from concurrent.futures import ThreadPoolExecutor

from core.nucleo import comun

ARCH = comun.ruta("mercados.json")

PREDETERMINADOS = [
    {"simbolo": "^GSPC", "nombre": "S&P 500"},
    {"simbolo": "^IXIC", "nombre": "Nasdaq"},
    {"simbolo": "^DJI", "nombre": "Dow Jones"},
    {"simbolo": "ICOLCAP.CL", "nombre": "COLCAP (iShares)"},
    {"simbolo": "ECOPETROL.CL", "nombre": "Ecopetrol"},
    {"simbolo": "COP=X", "nombre": "Dólar en Colombia"},
    {"simbolo": "BTC-USD", "nombre": "Bitcoin"},
    {"simbolo": "NVDA", "nombre": "NVIDIA"},
]
MAX_SIMBOLOS = 15
_SIMBOLO_VALIDO = re.compile(r"^[A-Z0-9^][A-Z0-9.^=\-]{0,14}$")
# nombres comunes -> símbolo, para «agrega apple a mi bolsa»
ALIAS = {
    "sp500": "^GSPC", "s&p 500": "^GSPC", "s&p500": "^GSPC", "s y p 500": "^GSPC", "sp 500": "^GSPC",
    "nasdaq": "^IXIC", "dow jones": "^DJI", "dow": "^DJI", "colcap": "ICOLCAP.CL",
    "dolar": "COP=X", "dólar": "COP=X", "euro": "EURCOP=X", "bitcoin": "BTC-USD", "ethereum": "ETH-USD",
    "apple": "AAPL", "microsoft": "MSFT", "google": "GOOGL", "alphabet": "GOOGL", "amazon": "AMZN",
    "meta": "META", "tesla": "TSLA", "nvidia": "NVDA", "amd": "AMD", "intel": "INTC", "netflix": "NFLX",
    "ecopetrol": "ECOPETROL.CL", "bancolombia": "CIB", "oro": "GC=F", "petroleo": "BZ=F", "petróleo": "BZ=F",
}


def _estado():
    e = comun.cargar(ARCH, {})
    if not isinstance(e.get("simbolos"), list) or not e["simbolos"]:
        e["simbolos"] = [dict(s) for s in PREDETERMINADOS]
    return e


def _guardar(e):
    e["simbolos"] = e["simbolos"][:MAX_SIMBOLOS]
    comun.guardar(ARCH, e)


def _web():
    from core import web
    return web


# ------------------------------------------------------------------
# Cotizaciones
# ------------------------------------------------------------------

def cotizacion(simbolo):
    """{simbolo, precio, cambio_pct, moneda} o None si no hay dato."""
    url = ("https://query1.finance.yahoo.com/v8/finance/chart/" + urllib.parse.quote(simbolo, safe="")
           + "?range=5d&interval=1d")
    try:
        datos = json.loads(_web()._get(url, timeout=8))
        r = datos["chart"]["result"][0]
        meta = r["meta"]
        precio = float(meta["regularMarketPrice"])
    except Exception:
        return None
    cambio = meta.get("regularMarketChangePercent")
    if cambio is None:
        try:   # el cierre anterior al último en la serie de 5 días
            cierres = [c for c in r["indicators"]["quote"][0]["close"] if c]
            previo = cierres[-2] if len(cierres) >= 2 else meta.get("chartPreviousClose")
            cambio = (precio - float(previo)) / float(previo) * 100 if previo else None
        except Exception:
            cambio = None
    return {"simbolo": simbolo, "precio": precio, "cambio_pct": None if cambio is None else float(cambio),
            "moneda": meta.get("currency") or ""}


def traer(simbolos=None):
    """[{nombre, simbolo, precio, cambio_pct, moneda}] en el orden de la lista. Salta los que fallan."""
    lista = simbolos or _estado()["simbolos"]
    if not lista or not _web().hay_internet():
        return []
    with ThreadPoolExecutor(max_workers=min(8, len(lista))) as ex:
        datos = list(ex.map(lambda s: cotizacion(s["simbolo"]), lista))
    return [dict(c, nombre=s["nombre"]) for s, c in zip(lista, datos) if c]


def _numero(valor):
    """1234567.8 -> '1.234.567,80' (formato colombiano)."""
    decimales = 2 if valor < 10_000 else 0
    txt = f"{valor:,.{decimales}f}"
    return txt.replace(",", "_").replace(".", ",").replace("_", ".")


def linea(c):
    if c["cambio_pct"] is None:
        flecha, cambio = "•", "sin cambio conocido"
    else:
        flecha = "▲" if c["cambio_pct"] > 0.05 else ("▼" if c["cambio_pct"] < -0.05 else "■")
        cambio = f"{c['cambio_pct']:+.2f}%".replace(".", ",")
    moneda = {"USD": "US$", "COP": "$"}.get(c["moneda"], c["moneda"] + " " if c["moneda"] else "")
    if c["simbolo"].startswith("^"):
        moneda = ""                         # un índice son puntos, no dinero
    return f"{flecha} {c['nombre']}: {moneda}{_numero(c['precio'])} ({cambio})"


def resumen(cotizaciones=None):
    """Texto con una línea por instrumento, o '' si no hay datos."""
    cotizaciones = traer() if cotizaciones is None else cotizaciones
    if not cotizaciones:
        return ""
    return "\n".join("  " + linea(c) for c in cotizaciones)


# ------------------------------------------------------------------
# Lista que sigues
# ------------------------------------------------------------------

def _a_simbolo(texto):
    t = (texto or "").strip()
    if comun.norm(t) in ALIAS:
        return ALIAS[comun.norm(t)], t.strip().capitalize()
    if t.lower() in ALIAS:
        return ALIAS[t.lower()], t.strip()
    s = t.upper().replace(" ", "")
    return (s, s) if _SIMBOLO_VALIDO.match(s) else (None, None)


def agregar(texto):
    """(ok, mensaje)."""
    simbolo, nombre = _a_simbolo(texto)
    if not simbolo:
        return False, f"«{texto}» no parece un símbolo de bolsa. Prueba con el código, por ejemplo TSLA o AAPL."
    e = _estado()
    if any(s["simbolo"] == simbolo for s in e["simbolos"]):
        return True, f"Ya sigo {nombre} ({simbolo})."
    if len(e["simbolos"]) >= MAX_SIMBOLOS:
        return False, f"Ya sigo {MAX_SIMBOLOS} cosas; quita alguna primero («quita X de mi bolsa»)."
    if _web().hay_internet() and cotizacion(simbolo) is None:
        return False, f"No encontré cotización para «{simbolo}». Revisa el código (en Yahoo Finance)."
    e["simbolos"].append({"simbolo": simbolo, "nombre": nombre})
    _guardar(e)
    return True, f"Listo, ahora sigo {nombre} ({simbolo}) en tu resumen de la bolsa."


def quitar(texto):
    simbolo, _ = _a_simbolo(texto)
    e = _estado()
    antes = len(e["simbolos"])
    clave = comun.norm(texto)
    e["simbolos"] = [s for s in e["simbolos"] if s["simbolo"] != simbolo and comun.norm(s["nombre"]) != clave]
    if len(e["simbolos"]) == antes:
        return False, "No estaba siguiendo eso. Di «mi bolsa» para ver la lista."
    if not e["simbolos"]:
        comun.guardar(ARCH, {"simbolos": []})
        return True, "Quitado. Como la lista quedó vacía, vuelvo a la lista de siempre."
    _guardar(e)
    return True, "Quitado de tu bolsa."


def describir():
    return "En la bolsa sigo: " + ", ".join(f"{s['nombre']} ({s['simbolo']})" for s in _estado()["simbolos"]) + "."
