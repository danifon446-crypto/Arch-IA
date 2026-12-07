#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
aplicar_parche_auditoria.py  —  arregla los hallazgos de la auditoría de Arch-IA.

USO (desde la carpeta del repo o desde Arche/):
    python aplicar_parche_auditoria.py              # aplica todo
    python aplicar_parche_auditoria.py --dry-run    # solo muestra qué haría
    python aplicar_parche_auditoria.py --sin-pin    # no rota el PIN del celular
    python aplicar_parche_auditoria.py --probar     # al final corre correr_pruebas.py

QUÉ ARREGLA (IDs del informe):
    H1  prueba_multitarea.py: el simulador de fallo vuelve a hacer `raise`.
    M4  remoto.py: el cálculo de espera del bloqueo global va dentro del candado.
    M1  web.py y canal/fuentes.py: XML remoto sin DTD/entidades (defusedxml si existe).
    M2  core/red_segura.py (nuevo) + main.py: urllib solo permite http/https.
    L6  programas.py: os.system -> subprocess sin shell.
    L2  hashlib.md5/sha1 de uso no criptográfico -> usedforsecurity=False.
    C1  rota celular_pin en core/interfaz/config.json y te muestra el nuevo.

QUÉ NO PUEDE ARREGLAR UN SCRIPT (se imprime al final cómo hacerlo):
    - Borrar el PIN viejo del historial de git (filter-repo).
    - Protección de la rama main en GitHub (H2).
    - Fijar revisiones de modelos y SHA de GitHub Actions (M5, M6): requieren
      hashes reales que hay que consultar.

Seguro: cada archivo se respalda en respaldo_antes_auditoria/<fecha>/ (ya está
en .gitignore), y el script es idempotente (correrlo dos veces no rompe nada).
Respeta el fin de línea (CRLF/LF) y el BOM de cada archivo.
"""

import argparse
import json
import os
import py_compile
import re
import secrets
import shutil
import subprocess
import sys
from datetime import datetime

# ───────────────────────── utilidades ─────────────────────────

APLICADOS = []
OMITIDOS = []
AVISOS = []


def encontrar_raiz():
    """Devuelve (raiz_repo, carpeta_arche). Acepta ejecutarse desde cualquiera de las dos."""
    aqui = os.path.abspath(os.getcwd())
    candidatos = [aqui, os.path.dirname(aqui), os.path.dirname(os.path.abspath(__file__))]
    candidatos.append(os.path.dirname(candidatos[-1]))
    for c in candidatos:
        if os.path.isdir(os.path.join(c, "Arche", "core")):
            return c, os.path.join(c, "Arche")
        if os.path.isdir(os.path.join(c, "core")) and os.path.isfile(os.path.join(c, "main.py")):
            return os.path.dirname(c), c
    sys.exit("No encuentro el repo. Ejecuta el script dentro de Arch-IA o de Arch-IA/Arche.")


def leer(ruta):
    """Lee un archivo de texto. Devuelve (texto con \\n, eol original, tenia_bom)."""
    with open(ruta, "rb") as f:
        crudo = f.read()
    bom = crudo.startswith(b"\xef\xbb\xbf")
    if bom:
        crudo = crudo[3:]
    texto = crudo.decode("utf-8")
    eol = "\r\n" if "\r\n" in texto else "\n"
    return texto.replace("\r\n", "\n"), eol, bom


def escribir(ruta, texto, eol, bom, dry):
    if dry:
        return
    texto = texto.replace("\n", eol)
    datos = texto.encode("utf-8")
    if bom:
        datos = b"\xef\xbb\xbf" + datos
    tmp = ruta + ".tmp_auditoria"
    with open(tmp, "wb") as f:
        f.write(datos)
    os.replace(tmp, ruta)


class Contexto:
    def __init__(self, raiz, arche, dry):
        self.raiz, self.arche, self.dry = raiz, arche, dry
        self.sello = datetime.now().strftime("%Y%m%d_%H%M%S")
        self.respaldo = os.path.join(raiz, "respaldo_antes_auditoria", self.sello)

    def p(self, *partes):
        return os.path.join(self.arche, *partes)

    def respaldar(self, ruta):
        if self.dry or not os.path.exists(ruta):
            return
        rel = os.path.relpath(ruta, self.raiz)
        destino = os.path.join(self.respaldo, rel)
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        if not os.path.exists(destino):
            shutil.copy2(ruta, destino)

    def rel(self, ruta):
        return os.path.relpath(ruta, self.raiz).replace("\\", "/")


def reemplazar(ctx, id_, ruta, viejo, nuevo, ya_aplicado=None):
    """Reemplazo exacto y único. Idempotente: si `ya_aplicado` está en el texto, no hace nada."""
    nombre = ctx.rel(ruta)
    if not os.path.isfile(ruta):
        OMITIDOS.append(f"[{id_}] {nombre}: no existe en tu copia")
        return False
    texto, eol, bom = leer(ruta)
    if ya_aplicado and ya_aplicado in texto:
        OMITIDOS.append(f"[{id_}] {nombre}: ya estaba aplicado")
        return False
    n = texto.count(viejo)
    if n != 1:
        OMITIDOS.append(f"[{id_}] {nombre}: el código cambió (encontré {n} coincidencias, esperaba 1); "
                        "no lo toqué")
        return False
    ctx.respaldar(ruta)
    escribir(ruta, texto.replace(viejo, nuevo), eol, bom, ctx.dry)
    APLICADOS.append(f"[{id_}] {nombre}")
    return True


# ───────────────────────── H1: prueba_multitarea ─────────────────────────

def fix_h1(ctx):
    ruta = ctx.p("prueba_multitarea.py")
    viejo = 'def herramienta_falla(orden):\n    if orden.startswith("explota"):\n        print("falla de prueba")\n    return None\n'
    nuevo = 'def herramienta_falla(orden):\n    if orden.startswith("explota"):\n        raise RuntimeError("falla de prueba")\n    return None\n'
    reemplazar(ctx, "H1", ruta, viejo, nuevo, ya_aplicado='raise RuntimeError("falla de prueba")')


# ───────────────────────── M4: bloqueo global dentro del candado ─────────────────────────

def fix_m4(ctx):
    ruta = ctx.p("core", "interfaz", "remoto.py")
    viejo = (
        "            bloqueado_ip = bool(f and f[0] >= MAX_FALLOS_IP and ahora < f[1])\n"
        "        if bloqueado_todos or bloqueado_ip:\n"
        "            espera = (min(_fallos_globales) + BLOQUEO_GLOBAL - ahora) if bloqueado_todos else (f[1] - ahora)\n"
    )
    nuevo = (
        "            bloqueado_ip = bool(f and f[0] >= MAX_FALLOS_IP and ahora < f[1])\n"
        "            # se calcula DENTRO del candado: otro hilo podria vaciar la lista justo despues\n"
        "            if bloqueado_todos:\n"
        "                espera = min(_fallos_globales) + BLOQUEO_GLOBAL - ahora\n"
        "            elif bloqueado_ip:\n"
        "                espera = f[1] - ahora\n"
        "            else:\n"
        "                espera = 0\n"
        "        if bloqueado_todos or bloqueado_ip:\n"
    )
    reemplazar(ctx, "M4", ruta, viejo, nuevo, ya_aplicado="se calcula DENTRO del candado")


# ───────────────────────── M1: XML seguro ─────────────────────────

AYUDA_XML_WEB = '''

def _xml_seguro(texto):
    """Parsea XML remoto sin permitir DTD ni entidades (anti 'billion laughs')."""
    try:
        from defusedxml.ElementTree import fromstring as _fromstring_seguro
        return _fromstring_seguro(texto)
    except ImportError:
        muestra = texto.decode("utf-8", "ignore") if isinstance(texto, (bytes, bytearray)) else texto
        mayus = muestra.upper()
        if "<!DOCTYPE" in mayus or "<!ENTITY" in mayus:
            raise ValueError("XML con DTD/entidades rechazado")
        return ET.fromstring(texto)
'''

AYUDA_XML_FUENTES = '''

def _xml_seguro(texto):
    """Parsea XML remoto sin permitir DTD ni entidades (anti 'billion laughs')."""
    import xml.etree.ElementTree as _ET
    try:
        from defusedxml.ElementTree import fromstring as _fromstring_seguro
        return _fromstring_seguro(texto)
    except ImportError:
        muestra = texto.decode("utf-8", "ignore") if isinstance(texto, (bytes, bytearray)) else texto
        mayus = muestra.upper()
        if "<!DOCTYPE" in mayus or "<!ENTITY" in mayus:
            raise ValueError("XML con DTD/entidades rechazado")
        return _ET.fromstring(texto)
'''


def fix_m1(ctx):
    # --- core/web.py
    ruta = ctx.p("core", "web.py")
    if os.path.isfile(ruta):
        texto, eol, bom = leer(ruta)
        if "def _xml_seguro(" in texto:
            OMITIDOS.append(f"[M1] {ctx.rel(ruta)}: ya estaba aplicado")
        else:
            m = re.search(r"^(?:import xml\.etree\.ElementTree as ET|from xml\.etree import ElementTree as ET)\s*$",
                          texto, re.M)
            if not m or texto.count("ET.fromstring(_get(url))") != 1:
                OMITIDOS.append(f"[M1] {ctx.rel(ruta)}: el código cambió; no lo toqué")
            else:
                texto = texto.replace("ET.fromstring(_get(url))", "_xml_seguro(_get(url))")
                # la ayuda va justo antes de la primera función/constante tras los imports
                primera_def = re.search(r"^(?:def |class |[A-Z_]+ = )", texto, re.M)
                pos = primera_def.start() if primera_def else len(texto)
                texto = texto[:pos].rstrip("\n") + "\n" + AYUDA_XML_WEB + "\n\n" + texto[pos:]
                ctx.respaldar(ruta)
                escribir(ruta, texto, eol, bom, ctx.dry)
                APLICADOS.append(f"[M1] {ctx.rel(ruta)}")
    else:
        OMITIDOS.append("[M1] core/web.py: no existe")

    # --- core/canal/fuentes.py
    ruta = ctx.p("core", "canal", "fuentes.py")
    if os.path.isfile(ruta):
        texto, eol, bom = leer(ruta)
        if "def _xml_seguro(" in texto:
            OMITIDOS.append(f"[M1] {ctx.rel(ruta)}: ya estaba aplicado")
        elif texto.count("ET.fromstring(r.text)") != 1 or "from .util import normalizar\n" not in texto:
            OMITIDOS.append(f"[M1] {ctx.rel(ruta)}: el código cambió; no lo toqué")
        else:
            texto = texto.replace("ET.fromstring(r.text)", "_xml_seguro(r.text)")
            texto = texto.replace("from .util import normalizar\n",
                                  "from .util import normalizar\n" + AYUDA_XML_FUENTES, 1)
            ctx.respaldar(ruta)
            escribir(ruta, texto, eol, bom, ctx.dry)
            APLICADOS.append(f"[M1] {ctx.rel(ruta)}")
    else:
        OMITIDOS.append("[M1] core/canal/fuentes.py: no existe")

    # --- requirements (opcional, hay respaldo sin la librería)
    req = os.path.join(ctx.raiz, "requirements.txt")
    if os.path.isfile(req):
        texto, eol, bom = leer(req)
        if not re.search(r"^defusedxml\b", texto, re.M | re.I):
            ctx.respaldar(req)
            escribir(req, texto.rstrip("\n") + "\ndefusedxml\n", eol, bom, ctx.dry)
            APLICADOS.append("[M1] requirements.txt (defusedxml)")


# ───────────────────────── M2: solo http/https en urllib ─────────────────────────

RED_SEGURA = '''# -*- coding: utf-8 -*-
"""Red segura: urllib solo puede abrir http:// y https://.

urllib.request.urlopen acepta tambien file:// y ftp://. Si alguna URL llega de
contenido externo (RSS, paginas, mensajes) eso permitiria leer archivos locales.
Este modulo reemplaza esos manejadores por unos que rechazan la peticion.
"""
import urllib.error
import urllib.request


class _SinFile(urllib.request.FileHandler):
    def file_open(self, req):
        raise urllib.error.URLError("esquema file:// bloqueado por Arche")


class _SinFtp(urllib.request.FTPHandler):
    def ftp_open(self, req):
        raise urllib.error.URLError("esquema ftp:// bloqueado por Arche")


_instalado = False


def instalar():
    """Idempotente: instala el abridor global una sola vez."""
    global _instalado
    if _instalado:
        return
    urllib.request.install_opener(urllib.request.build_opener(_SinFile, _SinFtp))
    _instalado = True
'''


def fix_m2(ctx):
    ruta_mod = ctx.p("core", "red_segura.py")
    if os.path.isfile(ruta_mod):
        OMITIDOS.append(f"[M2] {ctx.rel(ruta_mod)}: ya existe")
    else:
        if not ctx.dry:
            with open(ruta_mod, "w", encoding="utf-8", newline="") as f:
                f.write(RED_SEGURA)
        APLICADOS.append(f"[M2] {ctx.rel(ruta_mod)} (nuevo)")

    ruta = ctx.p("main.py")
    viejo = "from core.instalador import verificar_e_instalar\nverificar_e_instalar()\n"
    nuevo = viejo + "\nfrom core import red_segura\nred_segura.instalar()   # urllib: solo http/https\n"
    reemplazar(ctx, "M2", ruta, viejo, nuevo, ya_aplicado="red_segura.instalar()")


# ───────────────────────── L6: os.system -> subprocess ─────────────────────────

def fix_l6(ctx):
    ruta = ctx.p("core", "programas.py")
    viejo = "            os.system(f'explorer.exe shell:AppsFolder\\\\{ruta[4:]}')\n"
    nuevo = ("            # sin shell: un AppID con '&' o ';' ya no puede ejecutar otros comandos\n"
             "            subprocess.Popen([\"explorer.exe\", \"shell:AppsFolder\\\\\" + ruta[4:]])\n")
    reemplazar(ctx, "L6", ruta, viejo, nuevo, ya_aplicado="sin shell: un AppID")


# ───────────────────────── L2: hashlib no criptográfico ─────────────────────────

PAT_HASH = re.compile(r"hashlib\.(md5|sha1)\(")


def _cierre_parentesis(texto, abre):
    """Índice del ')' que cierra el '(' en `abre`, ignorando comillas simples/dobles."""
    prof, i, n = 0, abre, len(texto)
    while i < n:
        c = texto[i]
        if c in "\"'":
            q = c
            i += 1
            while i < n and texto[i] != q:
                i += 2 if texto[i] == "\\" else 1
        elif c == "(":
            prof += 1
        elif c == ")":
            prof -= 1
            if prof == 0:
                return i
        i += 1
    return -1


def _parchear_hashes(texto):
    salida, pos, cuantos = [], 0, 0
    for m in PAT_HASH.finditer(texto):
        abre = m.end() - 1
        cierra = _cierre_parentesis(texto, abre)
        if cierra < 0 or m.start() < pos:
            continue
        args = texto[abre + 1:cierra]
        if "usedforsecurity" in args:
            continue
        extra = "usedforsecurity=False" if not args.strip() else ", usedforsecurity=False"
        salida.append(texto[pos:cierra])
        salida.append(extra)
        pos = cierra
        cuantos += 1
    salida.append(texto[pos:])
    return "".join(salida), cuantos


def fix_l2(ctx):
    total = 0
    for base in (ctx.arche, os.path.join(ctx.raiz, "nube")):
        for carpeta, subs, archivos in os.walk(base):
            subs[:] = [d for d in subs if d not in ("pruebas_aprendidas", "__pycache__", ".git")]
            for nombre in archivos:
                if not nombre.endswith((".py", ".pyw")):
                    continue
                ruta = os.path.join(carpeta, nombre)
                try:
                    texto, eol, bom = leer(ruta)
                except (UnicodeDecodeError, OSError):
                    continue
                if not PAT_HASH.search(texto):
                    continue
                nuevo, n = _parchear_hashes(texto)
                if n:
                    ctx.respaldar(ruta)
                    escribir(ruta, nuevo, eol, bom, ctx.dry)
                    APLICADOS.append(f"[L2] {ctx.rel(ruta)} ({n} hash)")
                    total += 1
    if not total:
        OMITIDOS.append("[L2] hashlib: ya estaba aplicado (o no hay usos)")


# ───────────────────────── C1: rotar el PIN del celular ─────────────────────────

def fix_c1(ctx, sin_pin):
    if sin_pin:
        OMITIDOS.append("[C1] rotación de PIN omitida (--sin-pin). Recuerda rotarlo tú.")
        return
    ruta = ctx.p("core", "interfaz", "config.json")
    if not os.path.isfile(ruta):
        OMITIDOS.append("[C1] no hay core/interfaz/config.json en esta copia; rota el PIN con Arché "
                        "(o corre este script en tu PC).")
        return
    texto, eol, bom = leer(ruta)
    try:
        cfg = json.loads(texto)
    except ValueError:
        OMITIDOS.append("[C1] config.json no es JSON válido; no lo toqué")
        return
    if "celular_pin" not in cfg:
        OMITIDOS.append("[C1] config.json no tiene celular_pin; nada que rotar")
        return
    anterior = cfg["celular_pin"]
    largo = len(str(anterior)) if str(anterior).isdigit() and len(str(anterior)) >= 6 else 6
    nuevo = "".join(secrets.choice("0123456789") for _ in range(largo))
    while nuevo == str(anterior):
        nuevo = "".join(secrets.choice("0123456789") for _ in range(largo))
    cfg["celular_pin"] = int(nuevo) if isinstance(anterior, int) else nuevo
    ctx.respaldar(ruta)
    escribir(ruta, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", eol, bom, ctx.dry)
    APLICADOS.append(f"[C1] core/interfaz/config.json -> PIN nuevo: {nuevo}   (anótalo; cierra Arché antes si estaba abierto)")


# ───────────────────────── verificación ─────────────────────────

def verificar(ctx):
    """Compila lo tocado. Con --dry-run no hay nada que compilar."""
    if ctx.dry:
        return True
    ok = True
    for linea in APLICADOS:
        m = re.match(r"\[\w+\]\s+(\S+\.pyw?)", linea)
        if not m:
            continue
        ruta = os.path.join(ctx.raiz, m.group(1))
        if os.path.isfile(ruta):
            try:
                py_compile.compile(ruta, doraise=True)
            except py_compile.PyCompileError as e:
                ok = False
                AVISOS.append(f"NO COMPILA tras el parche: {m.group(1)} -> {e.msg}")
    return ok


def probar(ctx):
    print("\n▶ Corriendo correr_pruebas.py …")
    r = subprocess.run([sys.executable, "correr_pruebas.py"], cwd=ctx.arche)
    return r.returncode == 0


def instrucciones_manuales():
    return """
PENDIENTE (a mano, un script no puede hacerlo):

 1) C1 — borrar el PIN viejo del historial público. Con el PIN ya rotado, el viejo
    no sirve, pero conviene limpiarlo:
        pip install git-filter-repo
        git filter-repo --invert-paths --path Arche/core/interfaz/config.json
        git push --force --all
    (Hazlo en un clon limpio. Reescribe el historial: avisa a quien tenga clones.
     Alternativa más simple: poner el repo en privado en GitHub → Settings.)

 2) H2 — que el CI rojo no llegue a main:
    GitHub → Settings → Branches → Add rule → main → "Require status checks to pass"
    → marcar el check "Pruebas".

 3) M5 — fijar revisión de modelos: en nube/entrenador/kaggle_entrenar.py y
    kaggle_profesor.py agrega from_pretrained(..., revision="<hash del commit>").

 4) M6 — fijar dependencias y Actions: pip-compile para requirements y reemplazar
    actions/checkout@v4 por su SHA completo en .github/workflows/*.yml.
"""


# ───────────────────────── main ─────────────────────────

def main():
    ap = argparse.ArgumentParser(description="Aplica los arreglos de la auditoría de Arch-IA")
    ap.add_argument("--dry-run", action="store_true", help="no escribe nada, solo informa")
    ap.add_argument("--sin-pin", action="store_true", help="no rotar el PIN del celular")
    ap.add_argument("--probar", action="store_true", help="correr correr_pruebas.py al final")
    args = ap.parse_args()

    raiz, arche = encontrar_raiz()
    ctx = Contexto(raiz, arche, args.dry_run)
    print(f"Repo: {raiz}\n{'(DRY-RUN: no se escribe nada)' if args.dry_run else ''}")

    for paso in (fix_h1, fix_m4, fix_m1, fix_m2, fix_l6, fix_l2):
        paso(ctx)
    fix_c1(ctx, args.sin_pin)

    compila = verificar(ctx)

    print("\n✔ APLICADO" if APLICADOS else "\n(nada nuevo que aplicar)")
    for a in APLICADOS:
        print("  ", a)
    if OMITIDOS:
        print("\n• SIN CAMBIOS")
        for o in OMITIDOS:
            print("  ", o)
    if AVISOS:
        print("\n⚠ AVISOS")
        for a in AVISOS:
            print("  ", a)
    if not args.dry_run and os.path.isdir(ctx.respaldo):
        print(f"\nRespaldo de lo modificado: {os.path.relpath(ctx.respaldo, raiz)}")

    pruebas_ok = probar(ctx) if (args.probar and not args.dry_run) else None
    print(instrucciones_manuales())

    if not compila or pruebas_ok is False:
        sys.exit(1)


if __name__ == "__main__":
    main()
