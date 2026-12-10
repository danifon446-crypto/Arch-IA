# Absorbida por el Depredador de Arché desde https://github.com/dezoito/markitdown-api (licencia MIT).
# La técnica se reescribió para Arché; no es una copia del original.
# NECESITA: archivos, escribir
import os
import re
import tempfile
from pathlib import Path

# conversion libraries (optional)
try:
    from pdf2docx import Converter  # pip install pdf2docx
except Exception:  # pragma: no cover
    Converter = None

try:
    from docx import Document  # pip install python-docx
except Exception:  # pragma: no cover
    Document = None

try:
    from reportlab.lib.pagesizes import LETTER
    from reportlab.pdfgen import canvas  # pip install reportlab
except Exception:  # pragma: no cover
    canvas = None

# función ficticia provista por Arché que devuelve la carpeta de salida
def _salida_arche() -> str:  # pragma: no cover
    raise NotImplementedError

PALABRAS = ["pdf", "word", "docx", "convertir", "a"]
DESCRIPCION = "Convierte archivos PDF a Word (DOCX) y viceversa sin usar subprocess."

def _pdf_a_docx(pdf_path: str, out_path: str) -> None:
    if Converter is None:
        raise RuntimeError("pdf2docx no está disponible")
    cv = Converter(pdf_path)
    cv.convert(out_path, start=0, end=None)
    cv.close()

def _docx_a_pdf(docx_path: str, out_path: str) -> None:
    if Document is None or canvas is None:
        raise RuntimeError("python-docx o reportlab no están disponibles")
    doc = Document(docx_path)
    c = canvas.Canvas(out_path, pagesize=LETTER)
    width, height = LETTER
    y = height - 40
    for para in doc.paragraphs:
        txt = para.text.strip()
        if not txt:
            continue
        # simple wrap at 80 chars
        for line in re.findall(r".{1,80}(?:\s|$)", txt):
            c.drawString(40, y, line.strip())
            y -= 14
            if y < 40:
                c.showPage()
                y = height - 40
    c.save()

def ejecutar(texto: str) -> str:
    txt = texto.lower()          # solo para entender la dirección; la ruta sale de «texto» (respeta mayúsculas)
    if _ruta_ajena(texto, (".pdf", ".docx", ".doc")):
        return None              # la ruta es de otro tipo de archivo (png, xlsx...): esta orden no es para mí
    # ayuda de Arché: ruta de Windows o Linux con o sin comillas, con tildes y espacios
    ruta = _ruta_de(texto, (".pdf", ".docx", ".doc"))
    if not ruta:
        return "No se encontró ningún archivo válido en el mensaje."

    if not os.path.isfile(ruta):
        return f"No se encontró el archivo: {ruta}"

    salida_dir = Path(_salida_arche())
    stem = Path(ruta).stem
    ext = Path(ruta).suffix.lower()

    # dirección de la conversión basada en la extensión del archivo origen
    if ext == ".pdf" and ("word" in txt or "docx" in txt):
        out = salida_dir / f"{stem}.docx"
        _pdf_a_docx(ruta, str(out))
        return f"Archivo convertido a Word: {out}"
    if ext in (".docx", ".doc") and "pdf" in txt:
        out = salida_dir / f"{stem}.pdf"
        _docx_a_pdf(ruta, str(out))
        return f"Archivo convertido a PDF: {out}"
    return None                  # piden otra cosa (p. ej. «pdf a txt»): no es para mí, que pruebe otra habilidad

def probar() -> None:
    # carpeta temporal para todo
    tmp = tempfile.TemporaryDirectory()
    tmp_dir = Path(tmp.name)

    # crear PDF sencillo (requiere reportlab)
    pdf_path = tmp_dir / "prueba.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=LETTER)
    c.drawString(100, 750, "Hola Mundo PDF")
    c.save()

    # crear DOCX sencillo
    docx_path = tmp_dir / "prueba.docx"
    doc = Document()
    doc.add_paragraph("Hola Mundo DOCX")
    doc.save(str(docx_path))

    # simular _salida_arche()
    global _salida_arche
    _salida_arche = lambda: str(tmp_dir)

    # 1️⃣ PDF → DOCX
    r1 = ejecutar(f"convierte pdf a word '{pdf_path}'")
    out1 = Path(r1.split(": ")[1])
    assert out1.suffix == ".docx" and out1.is_file(), "Fallo PDF→DOCX"

    # 2️⃣ DOCX → PDF
    r2 = ejecutar(f"convierte word a pdf '{docx_path}'")
    out2 = Path(r2.split(": ")[1])
    assert out2.suffix == ".pdf" and out2.is_file(), "Fallo DOCX→PDF"

    # 3️⃣ Archivo inexistente
    r3 = ejecutar("convierte pdf a word 'no_existe.pdf'")
    assert "No se encontró el archivo" in r3, "No detecta archivo faltante"

    # 4️⃣ Texto sin ruta
    r4 = ejecutar("por favor conviérteme")
    assert "No se encontró ningún archivo válido" in r4, "No detecta ausencia de ruta"

    # 5️⃣ Ruta SIN comillas, con espacios y tildes (así la escribe la gente en Windows)
    sin_comillas = tmp_dir / "Informe Pérez Final.pdf"
    sin_comillas.write_bytes(pdf_path.read_bytes())
    r5 = ejecutar(f"convierte pdf a word {sin_comillas}")
    out5 = Path(r5.split(": ", 1)[1])
    assert out5.name == "Informe Pérez Final.docx" and out5.is_file(), "Fallo con ruta sin comillas"

    # 6️⃣ Una ruta de otro tipo (imagen) no es para esta habilidad: devuelve None para que Arché busque otra
    assert ejecutar(r"convierte imagen a pdf C:\Users\Ana\foto.png") is None, "Debió declinar una imagen"

    # limpieza
    for p in (pdf_path, docx_path, out1, out2, sin_comillas, out5):
        if p.exists():
            p.unlink()
    tmp.cleanup()


# ---- ayudas de Arché (las agrega el Depredador; no las borres) ----
def _arche_ayudas():
    import contextlib, io, os, re, sys, urllib.parse

    for flujo in (sys.stdout, sys.stderr):      # la consola por tubería de Windows usa cp1252: sin esto las tildes salen rotas
        try:
            flujo.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass

    comillas = {ord(c): '"' for c in "\u201c\u201d\u00ab\u00bb\u201e\u201f"}
    comillas.update({ord(c): "'" for c in "\u2018\u2019\u201a\u201b"})
    ext = r"\.[A-Za-z0-9]{1,5}"
    fin = r"(?=\.?(?:$|[\s,;:!?)\]}\"']))"
    raiz = r"(?:[A-Za-z]:[\\/]|\\\\[^\s\\/]+[\\/]|~[\\/]|%\w+%[\\/]|\.{1,2}[\\/])"
    antes = r"(?:(?<=[\s\"'(\[])|^)"

    def _expandir(c):
        c = re.sub(r"%(\w+)%", lambda m: os.environ.get(m.group(1), m.group(0)), c.strip().strip("\"'"))
        return os.path.expandvars(os.path.expanduser(c))

    def _donde_esta(c):
        if re.search(r"[\\/]", c):
            return c if os.path.isfile(c) else None
        casa = os.path.expanduser("~")
        for carpeta in ("", "Desktop", "Escritorio", "Documents", "Documentos", "Downloads", "Descargas"):
            p = os.path.join(casa, carpeta, c) if carpeta else os.path.abspath(c)
            if os.path.isfile(p):
                return p
        return None

    def _elegir(alts, exts):
        alts = [_expandir(a) for a in alts]
        if exts:
            alts = [a for a in alts if a.lower().endswith(exts)]
        for a in reversed(alts):                 # varias terminaciones posibles: la más larga que exista
            if os.path.isfile(a):
                return a
        buenas = [a for a in alts if re.search(r"\.[A-Za-z]{2,5}$", a)]
        return (buenas or alts or [None])[0]

    def _rutas_de(texto, extensiones=None):
        """Rutas de archivo de la frase (Windows o Linux), con o sin comillas, con tildes y espacios; respeta mayúsculas."""
        exts = tuple(e.lower() if e.startswith(".") else "." + e.lower() for e in (extensiones or ()))
        t = str(texto).translate(comillas)
        era_url = "file:" in t.lower()
        t = re.sub(r"(?i)file:///(?=[A-Za-z]:)", "", t)
        t = re.sub(r"(?i)file://", "", t)
        if era_url:
            t = urllib.parse.unquote(t)
        grupos, tapado = [], list(t)
        for m in re.finditer(r'"([^"\n]+)"|\'([^\'\n]+)\'', t):
            c = (m.group(1) or m.group(2)).strip()
            if re.search(r"[\\/]|^[A-Za-z]:|" + ext + "$", c):
                grupos.append((m.start(), [c]))
                tapado[m.start():m.end()] = " " * (m.end() - m.start())
        t2 = "".join(tapado)
        sin_otra = r"(?:(?!\s+(?:" + raiz + r"|/(?=\S)))[^\"'<>|?*\n])*"       # sin tragarse la ruta siguiente
        for m in re.finditer(antes + "(" + raiz + sin_otra + ")", t2):
            resto = m.group(1)
            alts = [resto[:f.end()] for f in re.finditer(ext + fin, resto)]
            if alts:
                grupos.append((m.start(1), alts))
                tapado[m.start(1):m.end(1)] = " " * (m.end(1) - m.start(1))
        for m in re.finditer(antes + r"(/(?=\S)" + sin_otra + ")", "".join(tapado)):
            resto = m.group(1)
            alts = [resto[:f.end()] for f in re.finditer(ext + fin, resto)]
            if alts:
                grupos.append((m.start(1), alts))
                tapado[m.start(1):m.end(1)] = " " * (m.end(1) - m.start(1))
        for m in re.finditer(antes + r"([^\s\"'<>|?*\\/:]+" + ext + ")" + fin, "".join(tapado)):
            grupos.append((m.start(1), [m.group(1)]))
        salida, vistos = [], set()
        for _pos, alts in sorted(grupos, key=lambda g: g[0]):
            r = _elegir(alts, exts)
            if not r:
                continue
            if not re.search(r"[\\/]", r):       # un nombre suelto solo vale si el archivo existe (o si piden esa extensión)
                hallado = _donde_esta(r)
                if hallado:
                    r = hallado
                elif not exts:
                    continue
            clave = os.path.normcase(r)
            if clave not in vistos:
                vistos.add(clave)
                salida.append(r)
        return salida

    def _ruta_de(texto, extensiones=None):
        """UNA ruta de la frase: la primera que exista; si ninguna existe, la primera. None si no hay."""
        rutas = _rutas_de(texto, extensiones)
        return next((r for r in rutas if os.path.isfile(r)), rutas[0] if rutas else None)

    def _ruta_ajena(texto, extensiones):
        """True si la frase trae una ruta de archivo pero de OTRO tipo que los que maneja esta habilidad
        (ella solo hace .pdf y le piden un .png): la orden no es para ella."""
        return bool(_rutas_de(texto)) and not _rutas_de(texto, extensiones)

    def _texto_limpio(t):
        """Arregla el texto con tildes rotas (UTF-8 leído como cp1252: «convertÃ­»)."""
        t = str(t)
        if any(x in t for x in ("\u00c3", "\u00c2", "\u00e2\u20ac")):
            for codec in ("cp1252", "latin-1"):
                try:
                    arreglado = t.encode(codec).decode("utf-8")
                except (UnicodeEncodeError, UnicodeDecodeError):
                    continue
                if arreglado != t and "\ufffd" not in arreglado:
                    return arreglado
        return t

    def envolver(f):
        def envuelta(*a, **k):
            ruido = io.StringIO()                # avisos de las librerías: no son la respuesta
            with contextlib.redirect_stdout(ruido), contextlib.redirect_stderr(ruido):
                r = f(*a, **k)
            return _texto_limpio(r) if isinstance(r, str) else r
        envuelta.__name__ = f.__name__
        envuelta.__doc__ = f.__doc__
        return envuelta

    return _rutas_de, _ruta_de, _ruta_ajena, _texto_limpio, envolver


_rutas_de, _ruta_de, _ruta_ajena, _texto_limpio, _envolver_ayudas = _arche_ayudas()
ejecutar = _envolver_ayudas(ejecutar)


# ---- guardia de Arché (la agrega el Depredador; no la borres) ----
def _arche_guardia():
    import os, sys, tempfile, threading
    aqui = os.path.abspath(__file__)
    if os.path.basename(os.path.dirname(aqui)) == "habilidades_auto":
        base = os.path.dirname(os.path.dirname(os.path.dirname(aqui)))
        carpeta = os.path.join(base, "Database", "convertidos")
    else:
        carpeta = os.path.join(tempfile.gettempdir(), "arche_convertidos_prueba")
    carpeta = os.path.realpath(carpeta)
    try:
        os.makedirs(carpeta, exist_ok=True)      # la habilidad no puede crearla (la guardia no la deja): se crea aquí, una vez
    except OSError:
        pass
    raices = [carpeta, os.path.realpath(tempfile.gettempdir())]
    estado = threading.local()

    def dentro(ruta):
        try:
            ruta = os.path.realpath(os.fsdecode(ruta))
        except (TypeError, ValueError):
            return True                      # un descriptor ya abierto: no es una ruta
        for raiz in raices:
            try:
                if os.path.commonpath([ruta, raiz]) == raiz:
                    return True
            except ValueError:
                pass
        return False

    siempre = ("os.system", "os.exec", "os.spawn", "os.posix_spawn", "subprocess.Popen", "os.symlink",
               "os.link", "os.startfile", "ctypes.dlopen", "ctypes.dlsym")
    una_ruta = {"os.remove": 0, "os.rmdir": 0, "os.truncate": 0, "os.chmod": 0, "os.mkdir": 0,
                "shutil.rmtree": 0, "shutil.copyfile": 1, "shutil.copytree": 1}
    dos_rutas = ("os.rename", "shutil.move")

    def gancho(evento, args):
        if not getattr(estado, "activo", False):
            return
        if evento in siempre:
            raise PermissionError("Arché: una habilidad no puede lanzar programas")
        if evento == "open":
            ruta, modo, flags = args[0], args[1], args[2]
            escribe = (isinstance(modo, str) and any(c in modo for c in "wax+")) or \
                (isinstance(flags, int) and bool(flags & (os.O_WRONLY | os.O_RDWR | os.O_APPEND | os.O_CREAT | os.O_TRUNC)))
            if escribe and not dentro(ruta):
                raise PermissionError("Arché: una habilidad solo puede crear archivos en Database/convertidos")
        elif evento in dos_rutas:
            if not (dentro(args[0]) and dentro(args[1])):
                raise PermissionError("Arché: una habilidad no puede mover ni renombrar fuera de Database/convertidos")
        elif evento in una_ruta:
            # con dir_fd la ruta es relativa a una carpeta ya abierta (así limpia tempfile sus carpetas)
            con_fd = {"os.remove": 1, "os.rmdir": 1, "os.mkdir": 2}.get(evento)
            if con_fd is not None and len(args) > con_fd and isinstance(args[con_fd], int) and args[con_fd] >= 0:
                return
            if not dentro(args[una_ruta[evento]]):
                raise PermissionError("Arché: una habilidad no puede tocar archivos fuera de Database/convertidos")

    sys.addaudithook(gancho)

    def envolver(f):
        def envuelta(*a, **k):
            antes = getattr(estado, "activo", False)
            estado.activo = True
            try:
                return f(*a, **k)
            finally:
                estado.activo = antes
        envuelta.__name__ = f.__name__
        envuelta.__doc__ = f.__doc__
        return envuelta

    return carpeta, envolver


_CARPETA_SALIDA, _envolver_arche = _arche_guardia()
ejecutar = _envolver_arche(ejecutar)
probar = _envolver_arche(probar)


def _salida_arche():
    """Carpeta donde esta habilidad puede crear archivos nuevos."""
    return _CARPETA_SALIDA
